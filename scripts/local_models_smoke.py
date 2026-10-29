"""Load the four local models and run 8 hand-written pairs through each (task C5.5).

Records load time, VRAM, pairs per second and single-pair latency to
evals/results/env/<date>-local-models-smoke.json. Track C machine only (GPU, weights from
scripts/fetch_models.py). The pairs are synthetic, written for this test; the predictions
are a sanity check on 8 examples, not a result.

    uv run python scripts/local_models_smoke.py
"""

import gc
import json
import platform
import statistics
import time
from datetime import date
from functools import partial

import torch

from policylens import local_models
from policylens.config import RESULTS_DIR

CLAIM_CONSERVATIVE = "The patient completed at least four weeks of conservative management."
# (chart span, criterion claim, what a correct stage 2 says, what the pair tests)
PAIRS = [
    ("Completed six weeks of supervised physical therapy with minimal improvement.",
     CLAIM_CONSERVATIVE, "ENTAILED", "plain support"),
    ("Started physical therapy last week.",
     CLAIM_CONSERVATIVE, "NOT_ENTAILED", "near-miss: duration too short"),
    ("Referred to PT in March.",
     CLAIM_CONSERVATIVE, "NOT_ENTAILED", "vague duration"),
    ("Patient denies saddle anesthesia and any bowel or bladder dysfunction.",
     "The patient has saddle anesthesia.", "CONTRADICTED", "negation"),
    ("No history of cancer. Never smoker.",
     "The patient has a history of cancer.", "CONTRADICTED", "negation"),
    ("Progressive weakness of left ankle dorsiflexion, worse over two weeks.",
     "The patient has a progressive neurological deficit.", "ENTAILED", "red flag"),
    ("Pain radiates down the right leg below the knee; straight leg raise positive at 40 degrees.",
     "The patient has signs of lumbar radiculopathy.", "ENTAILED", "paraphrase"),
    ("Blood pressure 128/82, afebrile, ambulating without assistance.",
     "The patient has signs of lumbar radiculopathy.", "NOT_ENTAILED", "unrelated"),
]  # fmt: skip
NLI_TO_VERDICT = {"entailment": "ENTAILED", "neutral": "NOT_ENTAILED",
                  "contradiction": "CONTRADICTED"}  # fmt: skip
REPEATS = 20


def sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def timed(fn, repeats=REPEATS):
    fn()  # warm-up
    sync()
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn()
        sync()
        times.append(time.perf_counter() - t)
    return statistics.median(times)


def vram_mb():
    return round(torch.cuda.memory_allocated() / 2**20, 1) if torch.cuda.is_available() else 0


def free_gpu():
    gc.collect()  # Hugging Face models hold reference cycles; del alone doesn't free them
    torch.cuda.empty_cache()


def measure(role, load, run_batch, run_one, describe):
    free_gpu()
    torch.cuda.reset_peak_memory_stats()
    before = vram_mb()
    t = time.perf_counter()
    model = load()
    sync()
    load_s = time.perf_counter() - t
    after_load = vram_mb()
    batch_s = timed(partial(run_batch, model))
    one_s = timed(partial(run_one, model))
    m = local_models.MODELS[role]
    out = {
        "repo": m.repo,
        "revision": m.revision,
        "license": m.license,
        "dtype": "bfloat16",
        "load_seconds": round(load_s, 2),
        "vram_before_load_mb": before,
        "vram_weights_mb": round(after_load - before, 1),
        "vram_peak_mb": round(torch.cuda.max_memory_allocated() / 2**20 - before, 1),
        "pairs_per_second_batch8": round(len(PAIRS) / batch_s, 1),
        "latency_one_pair_ms": round(one_s * 1000, 1),
        "outputs": describe(model),
    }
    del model
    free_gpu()
    return out


def embedder():
    from sentence_transformers import SentenceTransformer

    def load():
        return SentenceTransformer(
            str(local_models.path("embedder")),
            device="cuda",
            model_kwargs={"dtype": torch.bfloat16},
        )

    texts = [t for p in PAIRS for t in p[:2]]

    def describe(model):
        v = model.encode(texts, normalize_embeddings=True, convert_to_tensor=True).float()
        sims = (v[0::2] * v[1::2]).sum(dim=1).tolist()
        return [{"pair": p[3], "cosine": round(s, 3)} for p, s in zip(PAIRS, sims, strict=True)]

    return measure(
        "embedder",
        load,
        lambda m: m.encode(texts, normalize_embeddings=True),
        lambda m: m.encode(texts[:2], normalize_embeddings=True),
        describe,
    )


def reranker():
    from sentence_transformers import CrossEncoder

    def load():
        return CrossEncoder(
            str(local_models.path("reranker")),
            device="cuda",
            model_kwargs={"dtype": torch.bfloat16},
        )

    pairs = [(claim, span) for span, claim, *_ in PAIRS]  # (query, passage)

    def describe(model):
        scores = model.predict(pairs).tolist()
        return [{"pair": p[3], "score": round(s, 3)} for p, s in zip(PAIRS, scores, strict=True)]

    return measure(
        "reranker", load, lambda m: m.predict(pairs), lambda m: m.predict(pairs[:1]), describe
    )


def nli(role):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    def load(dtype=torch.bfloat16):
        where = local_models.path(role)
        tok = AutoTokenizer.from_pretrained(where)
        model = AutoModelForSequenceClassification.from_pretrained(where, dtype=dtype)
        return tok, model.to("cuda").eval()

    def run(bundle, pairs):
        tok, model = bundle
        enc = tok([p[0] for p in pairs], [p[1] for p in pairs], return_tensors="pt",
                  padding=True, truncation=True).to("cuda")  # fmt: skip
        with torch.inference_mode():
            return model(**enc).logits.float().softmax(dim=-1)

    def describe(bundle):
        labels = bundle[1].config.id2label
        probs = run(bundle, PAIRS)
        rows = []
        for p, pr in zip(PAIRS, probs, strict=True):
            verdict = NLI_TO_VERDICT[labels[int(pr.argmax())].lower()]
            rows.append({
                "pair": p[3],
                "expected": p[2],
                "predicted": verdict,
                "probs": {labels[i].lower(): round(float(x), 3) for i, x in enumerate(pr)},
            })  # fmt: skip
        return rows

    out = measure(role, load, lambda b: run(b, PAIRS), lambda b: run(b, PAIRS[:1]), describe)
    rows = out["outputs"]
    out["agreement_with_expected"] = f"{sum(r['expected'] == r['predicted'] for r in rows)}/8"
    # What gating needs: does stage 2 accept the support (ENTAILED) or reject it? A near-miss
    # read as CONTRADICTED is still caught.
    accepts = [(r["expected"] == "ENTAILED", r["predicted"] == "ENTAILED") for r in rows]
    out["accept_reject_agreement"] = f"{sum(e == p for e, p in accepts)}/8"
    # bf16 is what we run; check it against fp32 on the same pairs.
    bf16 = [r["probs"] for r in rows]
    fp32_bundle = load(torch.float32)
    fp32 = run(fp32_bundle, PAIRS).tolist()
    del fp32_bundle
    free_gpu()
    labels = list(bf16[0])  # in id2label order
    out["bf16_vs_fp32_max_prob_diff"] = round(
        max(
            abs(b[k] - f[i]) for b, f in zip(bf16, fp32, strict=True) for i, k in enumerate(labels)
        ),
        3,
    )
    return out


def main() -> None:
    if not torch.cuda.is_available():
        raise SystemExit("No CUDA device: run this on the Track C machine.")
    props = torch.cuda.get_device_properties(0)
    out = {
        "date": date.today().isoformat(),
        "machine": {
            "gpu": props.name,
            "capability": ".".join(map(str, torch.cuda.get_device_capability(0))),
            "vram_total_mb": round(props.total_memory / 2**20),
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
            "python": platform.python_version(),
        },
        "pairs": [{"span": s, "claim": c, "expected": e, "tests": t} for s, c, e, t in PAIRS],
        "models": {
            "embedder": embedder(),
            "reranker": reranker(),
            "nli_large": nli("nli_large"),
            "nli_base": nli("nli_base"),
        },
    }
    path = RESULTS_DIR / "env" / f"{out['date']}-local-models-smoke.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
