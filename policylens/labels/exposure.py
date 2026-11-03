"""Dev-test exposure check (D-042): does any row's frozen rules, word lists, prompts or few-shot
examples carry a phrase that only the dev-test charts read before the row freeze contain?
(docs/specs/dev-test-exposure.md)

    uv run python -m policylens.labels.exposure [--targets <path> ...] [--n 5]

Round 1 dealt 20 dev-test gold cases as singles before any row was frozen, so each labeler read
some dev-test charts. A phrase is *exposed-only* when it occurs, as n words in a row, in one of
those charts and in no train or validation chart, the criteria tree, its source or the rubric.
The check lists each place a target file holds one. It prints file, line and how many exposed
cases hold the phrase, never the phrase itself, so the report repeats no dev-test text. A
person from another track reads each hit in the target file and judges it.

Reads dev cases only. A target under the holdout directory, or named like a holdout file, is
refused (D-008).
"""

import argparse
import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from policylens import config
from policylens.data import cases as case_io
from policylens.labels import batches

N = 5
TEXT_SUFFIXES = {".py", ".json", ".jsonl", ".txt", ".md", ".yaml", ".yml", ".toml", ".j2",
                 ".jinja", ".tex"}  # fmt: skip
PACKAGE = config.REPO_ROOT / "policylens"
# Every row's rules, word lists and prompts live in the package. The generator (data/) holds
# each partition's templates and wording banks by design, and the labeling tools hold no rule.
DEFAULT_TARGETS = (PACKAGE,)
DEFAULT_EXCLUDE = (PACKAGE / "data", PACKAGE / "labels")
REFERENCE_PARTITIONS = ("train", "validation")
REFERENCE_FILES = tuple(
    config.CRITERIA_DIR / f
    for f in ("criteria_tree.v1.json", "tree_source.v1.json", "rubric.v1.md")
)
WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Hit:
    path: str
    line: int
    cases: int  # exposed cases holding the phrase
    readers: tuple[str, ...]  # who read those cases


def tokens(text: str) -> list[tuple[str, int]]:
    """(word, line number) for each word, lowercased."""
    out, line, last = [], 1, 0
    for m in WORD.finditer(text.lower()):
        line += text.count("\n", last, m.start())
        last = m.start()
        out.append((m.group(), line))
    return out


def ngrams(text: str, n: int = N) -> set[tuple[str, ...]]:
    words = [w for w, _ in tokens(text)]
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


def exposed_cases(plan: Mapping, partition_of: Mapping[str, str]) -> dict[str, str]:
    """{case: reader} of round 1's dev-test singles: the dev-test charts read before the freeze."""
    return {c: h for h, cs in plan["single"].items() for c in cs
            if partition_of.get(c) == "dev-test"}  # fmt: skip


def exposed_only(exposed: Mapping[str, str], reference: Iterable[str],
                 n: int = N) -> dict[tuple[str, ...], set[str]]:  # fmt: skip
    """{phrase: exposed cases holding it}, for the phrases no reference text holds."""
    seen: set[tuple[str, ...]] = set()
    for text in reference:
        seen |= ngrams(text, n)
    out: dict[tuple[str, ...], set[str]] = defaultdict(set)
    for cid, text in exposed.items():
        for g in ngrams(text, n) - seen:
            out[g].add(cid)
    return dict(out)


def scan(targets: Mapping[str, str], phrases: Mapping[tuple[str, ...], set[str]],
         readers: Mapping[str, str], n: int = N) -> list[Hit]:  # fmt: skip
    """Each (target file, line) where an exposed-only phrase starts."""
    hits = {}
    for name, text in sorted(targets.items()):
        toks = tokens(text)
        for i in range(len(toks) - n + 1):
            g = tuple(w for w, _ in toks[i : i + n])
            if g in phrases and (name, toks[i][1]) not in hits:
                cs = phrases[g]
                hits[(name, toks[i][1])] = Hit(name, toks[i][1], len(cs),
                                               tuple(sorted({readers[c] for c in cs})))  # fmt: skip
    return list(hits.values())


def _guarded(p: Path) -> bool:
    r = p.resolve()
    return ("holdout" in r.name.lower() or config.CASES_HOLDOUT_DIR.resolve() in r.parents
            or r in {config.GOLD_HOLDOUT.resolve(), config.SILVER_HOLDOUT.resolve()})  # fmt: skip


def target_files(paths: Sequence[Path], exclude: Sequence[Path] = ()) -> list[Path]:
    """Text files under the targets, minus the excluded trees. A guarded target is refused; a
    guarded file met while walking a directory is skipped unread."""
    if bad := [p for p in paths if _guarded(p)]:
        raise SystemExit(f"refused: {bad[0]} is a holdout path (D-008)")
    ex = [e.resolve() for e in exclude]
    out = []
    for p in paths:
        files = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())
        for f in files:
            r = f.resolve()
            if (f.suffix in TEXT_SUFFIXES and not _guarded(f) and "__pycache__" not in f.parts
                    and not any(e == r or e in r.parents for e in ex)):  # fmt: skip
                out.append(f)
    return out


def _chart(case) -> str:
    return "\n".join(d.text for d in case.documents)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--targets", type=Path, nargs="+", default=list(DEFAULT_TARGETS),
                    help="the rows' frozen rules, word lists, prompts and examples "
                    "(default: policylens/, without data/ and labels/)")  # fmt: skip
    ap.add_argument("--exclude", type=Path, nargs="*", default=list(DEFAULT_EXCLUDE))
    ap.add_argument("--n", type=int, default=N, help="words in a row that make a phrase")
    a = ap.parse_args()
    files = target_files(a.targets, a.exclude)
    plan = json.loads(batches.PLAN.read_text(encoding="utf-8"))
    dev_test = {c.case_id: c for c in case_io.read_cases(case_io.dev_path("dev-test"))}
    readers = exposed_cases(plan, {c: "dev-test" for c in dev_test})
    reference = [_chart(c) for p in REFERENCE_PARTITIONS
                 for c in case_io.read_cases(case_io.dev_path(p))]  # fmt: skip
    reference += [f.read_text(encoding="utf-8") for f in REFERENCE_FILES if f.exists()]
    phrases = exposed_only({c: _chart(dev_test[c]) for c in readers}, reference, a.n)
    root = config.REPO_ROOT.resolve()
    texts = {}
    for f in files:
        r = f.resolve()
        texts[str(r.relative_to(root)) if root in r.parents else str(f)] = f.read_text(
            encoding="utf-8", errors="replace")  # fmt: skip
    hits = scan(texts, phrases, readers, a.n)
    print(f"{len(readers)} dev-test charts read before the freeze; {len(phrases)} exposed-only "
          f"{a.n}-word phrases; {len(files)} target files")  # fmt: skip
    for h in hits:
        print(f"  {h.path}:{h.line}  in {h.cases} exposed case(s), read by {', '.join(h.readers)}")
    if hits:
        raise SystemExit(f"{len(hits)} place(s) to review: open each line and judge it (D-042)")
    print("no exposed-only phrase in any target")


if __name__ == "__main__":
    main()
