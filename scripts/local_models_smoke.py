"""Load the four local models and run 8 hand-written pairs through each (task C5.5).

Records load time, VRAM, throughput and single-call latency, plus what each model says about
the pairs, to evals/results/env/<date>-local-models-smoke.json. Track C machine only (GPU,
weights from scripts/fetch_models.py). The pairs are synthetic, written for this test; the
predictions are a sanity check on 8 examples, not a result. VRAM is in MiB.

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
# The reranker's model card example: logits about 5.26 (panda) and -8.2 (hi).
CARD_EXAMPLE = [
    ("what is panda?", "hi"),
    ("what is panda?", "The giant panda (Ailuropoda melanoleuca), sometimes called a panda "
                       "bear or simply panda, is a bear species endemic to China."),
]  # fmt: skip
# One criterion, three spans, three ways of phrasing the query.
RERANK_SPANS = {
    "support": PAIRS[0][0],
    "near-miss": PAIRS[1][0],
    "unrelated": PAIRS[7][0],
}
RERANK_QUERIES = {
    "claim": CLAIM_CONSERVATIVE,
    "question": "Did the patient complete at least four weeks of conservative management "
    "such as physical therapy?",
    "keywords": "conservative management physical therapy duration weeks",
}
REPEATS = 20


def sync():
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


def mib(n_bytes: float) -> float:
    return round(n_bytes / 2**20, 1)


def free_gpu():
    gc.collect()  # Hugging Face models hold reference cycles; del alone doesn't free them
    torch.cuda.empty_cache()


def dtype_of(model) -> str:
    return str(next(model.parameters()).dtype).removeprefix("torch.")


def measure(role, load, run_batch, run_one, describe, *, unit, batch_size):
    """Load one model alone and time it. `unit` names what a batch item is."""
    free_gpu()
    torch.cuda.reset_peak_memory_stats()
    before = torch.cuda.memory_allocated()
    t = time.perf_counter()
    model = load()
    sync()
    load_s = time.perf_counter() - t
    after_load = torch.cuda.memory_allocated()
    batch_s = timed(partial(run_batch, model))
    one_s = timed(partial(run_one, model))
    m = local_models.MODELS[role]
    out = {
        "repo": m.repo,
        "revision": m.revision,
        "license": m.license,
        "dtype": dtype_of(model[1] if isinstance(model, tuple) else model),
        "load_seconds": round(load_s, 2),
        "vram_weights_mib": mib(after_load - before),
        "vram_peak_mib": mib(torch.cuda.max_memory_allocated() - before),
        f"{unit}_per_second_batch{batch_size}": round(batch_size / batch_s, 1),
        "latency_one_call_ms": round(one_s * 1000, 1),
        "outputs": describe(model),
    }
    del model
    free_gpu()
    return out


def load_embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        str(local_models.path("embedder")), device="cuda", model_kwargs={"dtype": torch.bfloat16}
    )


def embedder():
    texts = [t for p in PAIRS for t in p[:2]]  # 16 sequences: each span and its claim

    def describe(model):
        v = model.encode(texts, normalize_embeddings=True, convert_to_tensor=True).float()
        sims = (v[0::2] * v[1::2]).sum(dim=1).tolist()
        return [{"pair": p[3], "cosine": round(s, 4)} for p, s in zip(PAIRS, sims, strict=True)]

    return measure(
        "embedder",
        load_embedder,
        lambda m: m.encode(texts, normalize_embeddings=True),
        lambda m: m.encode(texts[:1], normalize_embeddings=True),
        describe,
        unit="sequences",
        batch_size=len(texts),
    )


def load_reranker():
    from sentence_transformers import CrossEncoder

    # Identity: raw logits, so tiny sigmoid scores don't all round to 0.000.
    return CrossEncoder(
        str(local_models.path("reranker")),
        device="cuda",
        model_kwargs={"dtype": torch.bfloat16},
        activation_fn=torch.nn.Identity(),
    )


def reranker():
    pairs = [(claim, span) for span, claim, *_ in PAIRS]  # (query, passage)

    def describe(model):
        logits = model.predict(pairs).tolist()
        card = model.predict(CARD_EXAMPLE).tolist()
        phrasing = {
            qn: {sn: round(float(x), 3) for sn, x in
                 zip(RERANK_SPANS, model.predict([(q, s) for s in RERANK_SPANS.values()]),
                     strict=True)}
            for qn, q in RERANK_QUERIES.items()
        }  # fmt: skip
        return {
            "pairs_logit": [
                {"pair": p[3], "logit": round(x, 3)} for p, x in zip(PAIRS, logits, strict=True)
            ],
            "model_card_logits": {"hi": round(card[0], 3), "panda": round(card[1], 3)},
            "query_phrasing_logits": phrasing,
        }

    return measure(
        "reranker",
        load_reranker,
        lambda m: m.predict(pairs),
        lambda m: m.predict(pairs[:1]),
        describe,
        unit="pairs",
        batch_size=len(pairs),
    )


def load_nli(role, dtype=torch.bfloat16):
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    where = local_models.path(role)
    tok = AutoTokenizer.from_pretrained(where)
    model = AutoModelForSequenceClassification.from_pretrained(where, dtype=dtype)
    return tok, model.to("cuda").eval()


def nli_probs(bundle, pairs):
    tok, model = bundle
    enc = tok([p[0] for p in pairs], [p[1] for p in pairs], return_tensors="pt",
              padding=True, truncation=True).to("cuda")  # fmt: skip
    with torch.inference_mode():
        return model(**enc).logits.float().softmax(dim=-1)


def nli(role):
    stored = None

    def describe(bundle):
        nonlocal stored
        labels = bundle[1].config.id2label
        stored = nli_probs(bundle, PAIRS)
        rows = []
        for p, pr in zip(PAIRS, stored, strict=True):
            rows.append({
                "pair": p[3],
                "expected": p[2],
                "predicted": NLI_TO_VERDICT[labels[int(pr.argmax())].lower()],
                "probs": {labels[i].lower(): round(float(x), 3) for i, x in enumerate(pr)},
            })  # fmt: skip
        return rows

    out = measure(
        role,
        partial(load_nli, role),
        lambda b: nli_probs(b, PAIRS),
        lambda b: nli_probs(b, PAIRS[:1]),
        describe,
        unit="pairs",
        batch_size=len(PAIRS),
    )
    rows = out["outputs"]
    out["agreement_with_expected"] = f"{sum(r['expected'] == r['predicted'] for r in rows)}/8"
    # What gating needs: does stage 2 accept the support (ENTAILED) or reject it? A near-miss
    # read as CONTRADICTED is still caught.
    accepts = [(r["expected"] == "ENTAILED", r["predicted"] == "ENTAILED") for r in rows]
    out["accept_reject_agreement"] = f"{sum(e == p for e, p in accepts)}/8"
    # bf16 is what we run. The checkpoints are stored in fp16, so the fp32 reference is the
    # stored weights upcast: a check of bf16 compute, on unrounded probabilities.
    fp32 = load_nli(role, torch.float32)
    config = json.loads((local_models.path(role) / "config.json").read_text(encoding="utf-8"))
    out["checkpoint_dtype"] = config.get("torch_dtype") or config.get("dtype")
    out["bf16_vs_fp32_max_prob_diff"] = round(
        float((stored - nli_probs(fp32, PAIRS)).abs().max()), 4
    )
    del fp32
    free_gpu()
    return out


def all_four_at_once() -> dict:
    """Every model loaded together, as the pipeline will hold them, with one inference each."""
    free_gpu()
    torch.cuda.reset_peak_memory_stats()
    models = [load_embedder(), load_reranker(), load_nli("nli_large"), load_nli("nli_base")]
    loaded = torch.cuda.memory_allocated()
    models[0].encode([p[0] for p in PAIRS])
    models[1].predict([(c, s) for s, c, *_ in PAIRS])
    nli_probs(models[2], PAIRS)
    nli_probs(models[3], PAIRS)
    sync()
    out = {
        "vram_loaded_mib": mib(loaded),
        "vram_peak_mib": mib(torch.cuda.max_memory_allocated()),
        "note": "8-pair inference only; fine-tuning memory is not measured here",
    }
    del models
    free_gpu()
    return out


def main() -> None:
    if not torch.cuda.is_available():
        raise SystemExit("No CUDA device: run this on the Track C machine.")
    props = torch.cuda.get_device_properties(0)
    import sentence_transformers
    import transformers

    out = {
        "date": date.today().isoformat(),
        "machine": {
            "gpu": props.name,
            "capability": ".".join(map(str, torch.cuda.get_device_capability(0))),
            "vram_total_mib": mib(props.total_memory),
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
            "transformers": transformers.__version__,
            "sentence_transformers": sentence_transformers.__version__,
            "python": platform.python_version(),
        },
        "pairs": [{"span": s, "claim": c, "expected": e, "tests": t} for s, c, e, t in PAIRS],
        "models": {
            "embedder": embedder(),
            "reranker": reranker(),
            "nli_large": nli("nli_large"),
            "nli_base": nli("nli_base"),
        },
        "all_four_loaded": all_four_at_once(),
    }
    path = RESULTS_DIR / "env" / f"{out['date']}-local-models-smoke.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
