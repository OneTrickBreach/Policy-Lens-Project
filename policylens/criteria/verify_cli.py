"""Sign off and freeze criteria tree v1 (A7.1, docs/specs/criteria.md, D-032).

The steward reviews every node of the tree built from `tree_source.v1.json`, in the policy's
own words, and signs it off (`NodeSignoff`). A sign-off covers the node exactly as it was
shown, so changing the node voids it. The tree is frozen only when every node is signed off
as it now stands, stage 1 passes and the coverage check passes. Its hash is then recorded, and
the frozen files never change: a change is a new version, with an ADR.

    uv run python -m policylens.criteria.verify_cli sign       # the steward's session; resumable
    uv run python -m policylens.criteria.verify_cli status     # signed, changed since, rejected
    uv run python -m policylens.criteria.verify_cli coverage   # PLAN.md §9.1 and draft.md's table
    uv run python -m policylens.criteria.verify_cli freeze     # write v1 and record its hash
    uv run python -m policylens.criteria.verify_cli check      # v1 is still what was frozen
"""

import argparse
import hashlib
import itertools
import json
import sys
from collections.abc import Callable, Collection
from datetime import date
from pathlib import Path

from policylens import decide
from policylens.config import CRITERIA_DIR
from policylens.criteria import tree as tree_mod
from policylens.criteria.extract import DRAFTS_DIR, MODEL_NAME, SAMPLES, overlap
from policylens.ingest import lcd, parse
from policylens.schemas import CriteriaTree, Criterion, CriterionType, Document, NodeSignoff

VERSION = "v1"


def signoffs_path(version: str) -> Path:
    return tree_mod.CRITERIA_DIR / f"signoffs.{version}.json"


SOURCE_PATH, TREE_PATH, RED_FLAGS_PATH = tree_mod.paths(VERSION)
SIGNOFFS_PATH = signoffs_path(VERSION)
FROZEN_PATH = CRITERIA_DIR / "frozen.json"
SIGNED_BY = "policy steward"  # a role, not a name: no personal information in the repo

AUTOMATABLE = {CriterionType.OBJECTIVE, CriterionType.TEMPORAL}


# ---- What a sign-off covers --------------------------------------------------------------


def fingerprint(node: Criterion, red_flags: Collection[str]) -> str:
    """The node as the session shows it, with its children by ID. Any change to it, or to the
    policy text its span points into (a new `document_id`), voids its sign-off."""
    shown = {
        "id": node.id,
        "operator": node.operator,
        "policy_source": node.policy_source.model_dump(mode="json"),
        "type": node.type.value if node.type else None,
        "claim": node.claim,
        "red_flag": node.id in red_flags,
        "children": [c.id for c in node.children],
    }
    return hashlib.sha256(json.dumps(shown, sort_keys=True).encode("utf-8")).hexdigest()


def empty_record() -> dict:
    return {"tree_version": VERSION, "signoffs": [], "rejected": []}


def load_record(path: Path | None = None) -> dict:
    path = path or SIGNOFFS_PATH
    if not path.exists():
        return empty_record()
    record = json.loads(path.read_text(encoding="utf-8"))
    for s in record["signoffs"]:
        _signoff(s)  # each one must still be a valid NodeSignoff
    return record


def save_record(record: dict, path: Path | None = None) -> None:
    (path or SIGNOFFS_PATH).write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n",
                                       encoding="utf-8", newline="\n")  # fmt: skip


def _signoff(entry: dict) -> NodeSignoff:
    return NodeSignoff.model_validate({k: v for k, v in entry.items() if k != "node_sha256"})


def node_status(tree: CriteriaTree, red_flags: Collection[str], record: dict) -> dict[str, str]:
    """For every node: signed, changed since its sign-off or rejection, rejected (with the
    reason), or not reviewed."""
    signed = {s["criterion_id"]: s for s in record["signoffs"]}
    rejected = {r["criterion_id"]: r for r in record["rejected"]}
    out = {}
    for n in tree.nodes():
        fp = fingerprint(n, red_flags)
        if n.id in signed:
            same = signed[n.id]["node_sha256"] == fp
            out[n.id] = "signed" if same else "changed since its sign-off"
        elif n.id in rejected:
            same = rejected[n.id]["node_sha256"] == fp
            out[n.id] = (
                f"rejected: {rejected[n.id]['reason']}" if same else "changed since its rejection"
            )
        else:
            out[n.id] = "not reviewed"
    return out


def stale(tree: CriteriaTree, record: dict) -> list[str]:
    """Sign-offs and rejections naming nodes the tree no longer has."""
    ids = {n.id for n in tree.nodes()}
    return sorted({e["criterion_id"] for e in record["signoffs"] + record["rejected"]} - ids)


def report(state: dict[str, str], stale_ids: list[str], say: Callable = print) -> None:
    signed = sum(s == "signed" for s in state.values())
    say(f"Signed off as they now stand: {signed} of {len(state)} nodes.")
    for node_id, s in state.items():
        if s != "signed":
            say(f"  {node_id}: {s}")
    if stale_ids:
        say(f"  No longer in the tree, ignored: {', '.join(stale_ids)}")
    if signed == len(state):
        say("Every node is signed off. Next: verify_cli coverage, then verify_cli freeze.")
    elif any(s.startswith("rejected") for s in state.values()):
        say(f"To fix a rejected node, edit {SOURCE_PATH.name} (and draft.md), then run sign "
            "again: only nodes that aren't signed off come up.")  # fmt: skip


# ---- The steward's session ---------------------------------------------------------------


def load_drafts(policy_document_id: str, drafts_dir: Path | None = None) -> list[tuple[int, list]]:
    """Nemotron's placed leaves for the sign-off (samples 0-2, never card F1's), from the
    drafts whose tree points into this same policy text."""
    out = []
    for i in range(SAMPLES):
        path = (drafts_dir or DRAFTS_DIR) / f"{MODEL_NAME}.v0.s{i}.json"
        if not path.exists():
            continue
        d = json.loads(path.read_text(encoding="utf-8"))
        if d["tree"] and d["tree"]["policy_document_id"] == policy_document_id:
            out.append((d["sample_index"], d["leaves"]))
    return out


def context(text: str, start: int, end: int, width: int = 160) -> str:
    """The clause marked [[ ]] inside its own lines, with the end of the line before it and the
    start of the line after it (`width` characters of each)."""
    lo = text.rfind("\n", 0, start) + 1
    hi = text.find("\n", end)
    hi = len(text) if hi < 0 else hi
    before = text[:lo].rstrip("\n").rpartition("\n")[2]
    after = text[hi:].lstrip("\n").partition("\n")[0]
    before = "..." + before[-width:] if len(before) > width else before
    after = after[:width] + "..." if len(after) > width else after
    marked = text[lo:start] + "[[" + text[start:end] + "]]" + text[end:hi]
    rows = [before] * bool(before) + marked.split("\n") + [after] * bool(after)
    return "\n".join(f"    | {r}" for r in rows)


def show(node: Criterion, parent: str | None, policy: Document, red_flags: Collection[str],
         drafts: list[tuple[int, list]]) -> str:  # fmt: skip
    s = node.policy_source
    head = node.id + ": " + node.operator
    head += f", {node.type.value.upper()}" if node.type else ""
    head += f", parent {parent}" if parent else ""
    lines = [head, f"Policy characters {s.start_char}-{s.end_char}, the clause between [[ and ]]:",
             context(policy.text, s.start_char, s.end_char)]  # fmt: skip
    if node.operator != "LEAF":
        return "\n".join(lines + [f"Children: {', '.join(c.id for c in node.children)}"])
    lines += [f"Claim:    {node.claim}", f"Red flag: {'yes' if node.id in red_flags else 'no'}"]
    for i, leaves in drafts:
        best = max(leaves, key=lambda d: overlap(d, node), default=None)
        if best is None or overlap(best, node) < 0.5:
            lines.append(f"Nemotron sample {i}: no draft leaf shares 50% of this clause")
        else:
            lines.append(f"Nemotron sample {i}: {best['id']} ({best['type']}): {best['claim']}")
    return "\n".join(lines)


def _drop(record: dict, node_id: str) -> None:
    for key in ("signoffs", "rejected"):
        record[key] = [e for e in record[key] if e["criterion_id"] != node_id]


def sign(
    tree: CriteriaTree,
    red_flags: Collection[str],
    policy: Document,
    record: dict,
    *,
    today: date,
    by: str = SIGNED_BY,
    redo: bool = False,
    drafts: list[tuple[int, list]] = (),
    ask: Callable[[str], str] = input,
    say: Callable = print,
    save: Callable[[dict], None] = save_record,
) -> dict:
    """Walk the nodes not yet signed off as they stand (every node with `redo`), and record
    each answer as it is given, so stopping at any point loses nothing."""
    parents = {c.id: n.id for n in tree.nodes() for c in n.children}
    state = node_status(tree, red_flags, record)
    todo = [n for n in tree.nodes() if redo or state[n.id] != "signed"]
    say(f"Tree {tree.tree_version}: {len(state)} nodes, {len(todo)} to review.")
    try:
        for k, node in enumerate(todo, 1):
            say(f"\n[{k}/{len(todo)}] " + show(node, parents.get(node.id), policy, red_flags,
                                              drafts))  # fmt: skip
            if state[node.id] != "not reviewed":
                say(f"Before: {state[node.id]}")
            answer = ""
            while answer not in {"y", "n", "s", "q"}:
                answer = ask("Sign off? y = yes, n = no (say why), s = skip, q = quit: ")
                answer = answer.strip().lower()
            if answer == "q":
                break
            if answer == "s":
                continue
            fp = fingerprint(node, red_flags)
            if answer == "y":
                note = ask("Note (optional, Enter for none): ").strip()
                s = NodeSignoff(criterion_id=node.id, verified_by=by, verified_on=today, note=note)
                key, entry = "signoffs", s.model_dump(mode="json") | {"node_sha256": fp}
            else:
                reason = ""
                while not reason:
                    reason = ask("What is wrong with it? ").strip()
                key, entry = "rejected", {"criterion_id": node.id, "on": today.isoformat(),
                                          "reason": reason, "node_sha256": fp}  # fmt: skip
            _drop(record, node.id)  # only once the answer is complete
            record[key].append(entry)
            save(record)
    except (EOFError, KeyboardInterrupt):
        say("\nStopped. Every answer given so far is saved.")
    say("")
    report(node_status(tree, red_flags, record), stale(tree, record), say)
    return record


# ---- Coverage (PLAN.md §9.1) -------------------------------------------------------------


def approval_paths(node: Criterion) -> list[frozenset[str]]:
    """Every set of leaves that satisfies the node when all of them are MET: an OR takes any
    child's path, an AND one path from every child."""
    if node.operator == "LEAF":
        return [frozenset([node.id])]
    parts = [approval_paths(c) for c in node.children]
    if node.operator == "OR":
        return [p for part in parts for p in part]
    return [frozenset().union(*combo) for combo in itertools.product(*parts)]


ND, NM, NJ = "NOT_DOCUMENTED", "NOT_MET", "NEEDS_JUDGMENT"
INSUFFICIENT = "INSUFFICIENT_DOCUMENTATION"

# draft.md's coverage table, row by row; a test keeps the two in step. Every row starts from
# the same statuses: each leaf MET, except JUDGMENT and UNRESOLVABLE leaves (NEEDS_JUDGMENT,
# as always) and the red flags (NOT_MET, "no red flags"). A leaf is named by its ID up to the
# dot. Each row: (scenario, the statuses that differ, expected outcome, leaves to request).
SCENARIOS: list[tuple[str, dict[str, str], str, list[str]]] = [
    ("Nothing changed: conservative care met", {}, "AUTO_APPROVE", []),
    ("C6 met; C2 and C15 not documented", {"C6": "MET", "C2": ND, "C15": ND}, "AUTO_APPROVE", []),
    ("Acceptance criterion 5: C2 not documented", {"C2": ND}, INSUFFICIENT, ["C2"]),
    ("Red flags and C2 not documented", {"C4": ND, "C5": ND, "C6": ND, "C2": ND},
     INSUFFICIENT, ["C2"]),
    ("Acceptance criterion 4: a planted negation, symptoms under four weeks", {"C2": NM},
     "ESCALATE", []),
    ("C2 NOT_MET, red flags not documented", {"C2": NM, "C4": ND, "C5": ND, "C6": ND},
     INSUFFICIENT, ["C4"]),
    ("C15 NOT_MET", {"C15": NM}, "ESCALATE", []),
    ("C15 not documented", {"C15": ND}, INSUFFICIENT, ["C15"]),
    ("Acceptance criterion 6: C12 NOT_MET", {"C12": NM}, "ESCALATE", []),
    ("C6 NEEDS_JUDGMENT; C2 not documented", {"C6": NJ, "C2": ND}, "ESCALATE", []),
    ("C6 met; C2 and C12 not documented", {"C6": "MET", "C2": ND, "C12": ND},
     INSUFFICIENT, ["C12"]),
    ("C8 not documented", {"C8": ND}, INSUFFICIENT, ["C8"]),
]  # fmt: skip


def coverage(
    tree: CriteriaTree, red_flags: Collection[str], scenarios=None
) -> tuple[list[str], list[str]]:
    """(report lines, problems). PLAN.md §9.1's rule: at least one approval path is made only
    of OBJECTIVE and TEMPORAL leaves. Then each scenario (default: `SCENARIOS`) through
    Track C's tree walk."""
    scenarios = SCENARIOS if scenarios is None else scenarios
    leaves = tree.leaves()
    order = {leaf.id: i for i, leaf in enumerate(leaves)}
    short = {leaf.id.split(".")[0]: leaf.id for leaf in leaves}
    if len(short) != len(leaves):
        return [], ["two leaves share the name before the dot, so the scenarios are ambiguous"]
    paths = approval_paths(tree.root)
    auto = [p for p in paths if all(tree.node(i).type in AUTOMATABLE for i in p)]
    lines = [f"Approval paths: {len(paths)}; made only of OBJECTIVE and TEMPORAL leaves: "
             f"{len(auto)}"]  # fmt: skip
    lines += ["  - " + ", ".join(sorted(p, key=order.get)) for p in auto]
    problems = [] if auto else ["no approval path is made only of OBJECTIVE and TEMPORAL leaves"]
    base = {leaf.id: NJ if leaf.type not in AUTOMATABLE else NM if leaf.id in red_flags
            else "MET" for leaf in leaves}  # fmt: skip
    lines.append("Scenarios (draft.md's coverage table), on Track C's tree walk:")
    for label, changes, want, want_missing in scenarios:
        if unknown := (set(changes) | set(want_missing)) - short.keys():
            problems.append(f"{label}: names leaves the tree doesn't have: {sorted(unknown)}")
            continue
        status = base | {short[k]: v for k, v in changes.items()}
        got, missing = decide.status_outcome(tree, status, red_flags=red_flags)
        got_missing = [m.split(".")[0] for m in missing]
        ok = (got, got_missing) == (want, want_missing)
        shown = got + (f", missing {', '.join(got_missing)}" if got_missing else "")
        lines.append(f"  {'ok  ' if ok else 'FAIL'} {label}: {shown}")
        if not ok:
            problems.append(f"{label}: expected {want} {want_missing}, got {shown}")
    return lines, problems


# ---- Freezing ----------------------------------------------------------------------------


def freeze(
    tree: CriteriaTree, red_flags: dict, record: dict, frozen: dict, *, today: date,
    scenarios=None,
) -> tuple[CriteriaTree, dict]:  # fmt: skip
    """The signed tree and its `frozen.json` entry. Raises unless every node is signed off as
    it now stands and the coverage check passes, and never changes a version already frozen."""
    flags = red_flags["red_flags"]
    state = node_status(tree, flags, record)
    if unsigned := {i: s for i, s in state.items() if s != "signed"}:
        raise ValueError(f"not every node is signed off as it now stands: {unsigned}")
    if problems := coverage(tree, flags, scenarios)[1]:
        raise ValueError(f"the coverage check fails: {problems}")
    by_id = {s["criterion_id"]: s for s in record["signoffs"]}
    signoffs = [_signoff(by_id[n.id]).model_dump(mode="json") for n in tree.nodes()]
    signed = CriteriaTree.model_validate(tree.model_dump(mode="json") | {"signoffs": signoffs})
    assert signed.is_signed_off()
    entry = {"tree_sha256": decide.tree_sha256(signed), "red_flags": flags,
             "policy_document_id": signed.policy_document_id,
             "frozen_on": today.isoformat()}  # fmt: skip
    if old := frozen.get(signed.tree_version):
        if (old["tree_sha256"], old["red_flags"]) != (entry["tree_sha256"], flags):
            sha = old["tree_sha256"][:12]
            raise ValueError(f"{signed.tree_version} is already frozen as {sha}: a change is a "
                             "new version, with an ADR")  # fmt: skip
        entry = old
    return signed, entry


def load_frozen(path: Path | None = None) -> dict:
    path = path or FROZEN_PATH
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def check_frozen(frozen: dict) -> list[str]:
    """No tree past v0 exists without being frozen, and each frozen tree as committed still
    hashes to its record, with its recorded red flags and sign-off record, signed off on every
    node. Needs no policy text, so CI runs it. These are all files in the repo, so an edit to
    every one of them at once would pass; it shows in review instead (D-032)."""
    written = sorted(p.name.split(".")[1] for p in tree_mod.CRITERIA_DIR.iterdir()
                     if p.name.startswith("criteria_tree.v") and p.suffix == ".json")  # fmt: skip
    unfrozen = [v for v in written if v != "v0" and v not in frozen]
    problems = [f"trees not recorded in frozen.json: {unfrozen}"] if unfrozen else []
    for version, entry in sorted(frozen.items()):
        _, tree_path, red_flags_path = tree_mod.paths(version)
        try:
            t = tree_mod.load_tree(tree_path)
            red_flags = json.loads(red_flags_path.read_text(encoding="utf-8"))
            record = json.loads(signoffs_path(version).read_text(encoding="utf-8"))
            signed = {s["criterion_id"]: s for s in record["signoffs"]}
        except (OSError, ValueError, KeyError) as e:  # missing, or no longer valid
            problems.append(f"{version} can't be read: {type(e).__name__}")
            continue
        if t.tree_version != version or decide.tree_sha256(t) != entry["tree_sha256"]:
            problems.append(f"{tree_path.name} isn't the tree frozen as {version}")
        if red_flags != {"tree_version": version, "red_flags": entry["red_flags"]}:
            problems.append(f"{red_flags_path.name} isn't the red-flag list frozen with {version}")
        if not t.is_signed_off():
            problems.append(f"{tree_path.name} isn't signed off on every node")
        in_tree = {s.criterion_id: s for s in t.signoffs}
        if any(n.id not in signed or _signoff(signed[n.id]) != in_tree.get(n.id)
               or signed[n.id]["node_sha256"] != fingerprint(n, entry["red_flags"])
               for n in t.nodes()):  # fmt: skip
            problems.append(f"{signoffs_path(version).name} isn't the sign-off record of {version}")
    return problems


def main(argv: list[str], today: date | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["sign", "status", "coverage", "freeze", "check"])
    p.add_argument("--redo", action="store_true", help="sign: review every node, even signed ones")
    args = p.parse_args(argv)
    today = today or date.today()
    frozen = load_frozen()
    source = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    if source["tree_version"] != VERSION:
        print(f"{SOURCE_PATH.name} says tree_version {source['tree_version']!r}, not {VERSION!r}")
        return 1
    policy = parse.load_policy()
    tree, red_flags = tree_mod.build(source, policy, lcd.load_manifest())
    flags = red_flags["red_flags"]
    record = load_record()

    if args.command == "sign":
        if VERSION in frozen:
            print(f"{VERSION} is frozen, so its sign-offs can't change: a change is a new "
                  "version, with an ADR")  # fmt: skip
            return 1
        sign(tree, flags, policy, record, today=today, redo=args.redo,
             drafts=load_drafts(policy.document_id))  # fmt: skip
        return 0
    if args.command == "status":
        report(node_status(tree, flags, record), stale(tree, record))
        return 0
    if args.command == "coverage":
        lines, problems = coverage(tree, flags)
        print("\n".join(lines))
        print("FAIL: " + "; ".join(problems) if problems else "OK: the coverage check passes")
        return 1 if problems else 0
    if args.command == "check":
        problems = check_frozen(frozen)
        if VERSION in frozen:  # and a rebuild from the source and sign-offs is byte-identical
            try:
                signed, _ = freeze(tree, red_flags, record, frozen, today=today)
            except ValueError as e:
                problems.append(f"the source and sign-offs no longer rebuild {VERSION}: {e}")
            else:
                texts = tree_mod.dumps(signed, red_flags)
                for path, text in zip((TREE_PATH, RED_FLAGS_PATH), texts, strict=True):
                    if path.read_text(encoding="utf-8") != text:
                        problems.append(f"{path.name} doesn't match a rebuild from the source")
        print("FAIL: " + "; ".join(problems) if problems else "OK: every frozen tree is intact")
        return 1 if problems else 0

    try:
        signed, entry = freeze(tree, red_flags, record, frozen, today=today)
    except ValueError as e:
        print(f"Not frozen: {e}")
        return 1
    for path, text in zip((TREE_PATH, RED_FLAGS_PATH), tree_mod.dumps(signed, red_flags),
                          strict=True):  # fmt: skip
        path.write_text(text, encoding="utf-8", newline="\n")
    frozen[VERSION] = entry
    FROZEN_PATH.write_text(json.dumps(frozen, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                           newline="\n")  # fmt: skip
    print(f"Froze {VERSION}: {len(signed.nodes())} nodes, every one signed off; "
          f"tree_sha256 {entry['tree_sha256']}")  # fmt: skip
    print(f"Wrote {TREE_PATH.name}, {RED_FLAGS_PATH.name} and {FROZEN_PATH.name}")
    print("Write this tree_sha256 into the ADR that records the freeze; a test checks it.")
    return 0


if __name__ == "__main__":
    # The policy's curly quotes out, and the steward's notes in, even when redirected or piped.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
