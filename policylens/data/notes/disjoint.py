"""Template disjointness across partitions (B8.2; docs/specs/template-disjointness.md): every
template a generation record names belongs to the record's own partition, and no planted
template quote is written again, word for word or nearly, in a partition systems tune on.

    uv run python -m policylens.data.notes.disjoint dev       # dev records; lists close matches
    uv run python -m policylens.data.notes.disjoint holdout   # a person runs it; counts only

The holdout check reads the guarded holdout, so it refuses inside Claude Code (D-031).
"""

import argparse
import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from policylens.data.notes import templates as tpl
from policylens.data.pt_missing import SENTENCE

TUNING = ("train", "validation")
CLOSE = 0.8  # token-set Jaccard at or above this is a close match, for a person to judge
MIN_TOKENS = 6  # shorter quotes ("No fever.") recur in any chart and say nothing about leaks


def record_problems(record: Mapping) -> list[str]:
    """What breaks disjointness in one generation record, as check names (no case text)."""
    part, out = record["partition"], []
    named = [p["template_id"] for p in record["planted"] if p["template_id"]]
    named += list(record.get("near_miss", []))
    for tid in named:
        t = tpl.BY_ID.get(tid)
        if t is None:
            out.append("a template outside the catalog")
        elif t.status != "active":
            out.append("an inactive template")
        elif t.partition != part:
            out.append(f"a {t.partition} template")
    if any(p["injection"] == "NEAR_MISS" and not p["template_id"] for p in record["planted"]):
        out.append("a near-miss span without a template")
    return out


def check_records(records: Iterable[Mapping]) -> Counter:
    """{check name: number of records that failed it}."""
    failed = Counter()
    for r in records:
        failed.update(set(record_problems(r)))
    return failed


def tokens(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"[a-z0-9]+", text.lower()))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.findall(text) if s.strip()]


@dataclass(frozen=True)
class Match:
    template_id: str
    quote: str
    sentence: str
    case_id: str
    score: float  # token-set Jaccard; 1.0 with equal text is an exact duplicate

    @property
    def exact(self) -> bool:
        return self.quote.casefold() == self.sentence.casefold()


def leaks(quotes: Sequence[tuple[str, str]], notes: Mapping[str, Sequence[str]],
          close: float = CLOSE, min_tokens: int = MIN_TOKENS) -> list[Match]:  # fmt: skip
    """Each (template ID, planted quote) against every sentence of the other partitions' notes
    ({case ID: note texts}): the best match per quote and case, at or above `close`. Quotes
    shorter than `min_tokens` are skipped."""
    pool = [(cid, s, tokens(s)) for cid, texts in notes.items() for t in texts
            for s in sentences(t)]  # fmt: skip
    out = []
    for tid, quote in quotes:
        q = tokens(quote)
        if len(q) < min_tokens:
            continue
        best: dict[str, Match] = {}
        for cid, s, toks in pool:
            score = len(q & toks) / len(q | toks)
            if score >= close and (cid not in best or score > best[cid].score):
                best[cid] = Match(tid, quote, s, cid, round(score, 3))
        out += best.values()
    return sorted(out, key=lambda m: (-m.score, m.template_id, m.case_id))


def templated_quotes(records: Iterable[Mapping]) -> list[tuple[str, str]]:
    """(template ID, quote) of every planted span that realizes a catalog template, once each."""
    seen = {(p["template_id"], p["quote"]) for r in records for p in r["planted"]
            if p["template_id"]}  # fmt: skip
    return sorted(seen)


def note_texts(case_lines: Iterable[str]) -> dict[str, list[str]]:
    """{case ID: its generated notes' texts}, from case-file lines. The order and the rendered
    record are written by code, so they aren't scanned."""
    out = {}
    for line in case_lines:
        c = json.loads(line)
        out[c["case_id"]] = [d["text"] for d in c["documents"]
                             if d["kind"] == "note" and d["source"] != "imaging_order"]  # fmt: skip
    return out


def _lines(path: Path) -> list[str]:
    return [x for x in path.read_text(encoding="utf-8").splitlines() if x]


def _records(path: Path) -> list[dict]:
    return [json.loads(x) for x in _lines(path)]


def dev_report(record_paths: Mapping[str, Path], case_paths: Mapping[str, Path],
               out=print) -> int:  # fmt: skip
    """Dev: the record check on every partition, and dev-test's template quotes against the
    tuning partitions' notes, with each close match listed (dev text only). 1 on a failed
    record check or an exact duplicate."""
    records = {p: _records(path) for p, path in record_paths.items()}
    failed = check_records(r for rs in records.values() for r in rs)
    n = sum(map(len, records.values()))
    out(f"records: {n}, failed checks: {dict(failed) or 'none'}")
    notes = {cid: t for p in TUNING for cid, t in note_texts(_lines(case_paths[p])).items()}
    quotes = templated_quotes(records["dev-test"])
    found = leaks(quotes, notes)
    exact = [m for m in found if m.exact]
    out(
        f"dev-test template quotes: {len(quotes)}; against {len(notes)} train and validation "
        f"cases: {len(exact)} exact duplicates, {len(found) - len(exact)} close matches"
    )
    for m in found:
        out(f"  {m.score:.2f} {m.template_id} {m.case_id}\n    quote:    {m.quote}\n"
            f"    sentence: {m.sentence}")  # fmt: skip
    return 1 if failed or exact else 0


def holdout_report(record_path: Path, dev_case_paths: Sequence[Path], *,
                   environ=os.environ, out=print) -> int:  # fmt: skip
    """Holdout, by a person in their own terminal: the record check, and the holdout's template
    quotes against every dev note systems may see. Prints counts only, never a case ID, a
    template ID or text (D-031). 1 on a failed check or an exact duplicate."""
    if environ.get("CLAUDECODE"):
        raise SystemExit("this reads the holdout: run it in your own terminal (D-031)")
    if not record_path.exists():
        raise SystemExit("no holdout generation records yet: generate the holdout first")
    records = _records(record_path)
    if any(r["partition"] != "holdout" for r in records):
        raise SystemExit("the holdout records name another partition: stop and tell Track B")
    failed = check_records(records)
    notes = {cid: t for path in dev_case_paths for cid, t in note_texts(_lines(path)).items()}
    found = leaks(templated_quotes(records), notes)
    exact = sum(m.exact for m in found)
    out(f"holdout: {len(records)} records, failed checks: {dict(failed) or 'none'}; every "
        f"template from holdout's catalog: {'no' if failed else 'yes'}")  # fmt: skip
    out(f"holdout template quotes against {len(notes)} dev cases: {exact} exact duplicates, "
        f"{len(found) - exact} close matches")  # fmt: skip
    return 1 if failed or exact else 0


def main(argv: list[str] | None = None) -> int:
    from policylens.data import cases as case_io
    from policylens.data import splits
    from policylens.data.notes import generate as g

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("which", choices=["dev", "holdout"])
    a = ap.parse_args(argv)
    dev = [p for p in splits.PARTITIONS if p != "holdout"]
    cases = {p: case_io.dev_path(p) for p in dev}
    if a.which == "holdout":
        return holdout_report(g.record_path("holdout"), list(cases.values()))
    return dev_report({p: g.record_path(p) for p in dev}, cases)


if __name__ == "__main__":
    raise SystemExit(main())
