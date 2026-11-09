"""The policy steward's scrub check (WA5; D-014, D-020, NDA C4 and C5).

It scans every file version reachable from any ref you have (branches, tags and the PR refs
you fetched), and every commit message, for:
- **tokens:** OpenRouter, Hugging Face, GitHub and other `sk-` API keys, and any committed `.env`;
- **licensed text:** the AMA's CPT notice, the ACR Appropriateness Criteria's rating table,
  and a commercial guideline's copyright notice.

It also lists, for a person to look at, files that name a commercial guideline's publisher or
a lumbar MRI CPT code. Those are often fine: the plan and the contract name them to rule them out.

It prints paths and rule names only, never the text that matched, so its output can be shared.
The holdout files are never read: they are skipped by path (`data_version.GUARDED`), and only
the evaluation steward opens them (NDA §3).

    git fetch origin "+refs/pull/*/head:refs/remotes/origin/pr/*"    # the PR refs too
    uv run python scripts/scrub_check.py

It exits 1 if any FAIL rule matches.
"""

import re
import subprocess
from collections import defaultdict
from pathlib import Path

from policylens import config
from policylens.eval.data_version import GUARDED

MAX_BYTES = 20_000_000
ENV_FILE = "." + "env"  # the git-ignored key file (`.env.example` is the committed template)
# Its own source and test name the patterns, so they are the two files it doesn't scan.
SELF = ("policylens/scrub.py", "tests/test_scrub.py")

FAIL: dict[str, re.Pattern[bytes]] = {
    "OpenRouter key": re.compile(rb"sk-or-v1-[0-9a-f]{64}"),
    "Hugging Face token": re.compile(rb"\bhf_[A-Za-z0-9]{34,}\b"),
    "GitHub token": re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{60,}"),
    "other sk- API key": re.compile(rb"\bsk-(?!or-v1-)(?:ant-|proj-)?[A-Za-z0-9_-]{32,}"),
    "AMA CPT notice": re.compile(
        rb"(?i)CPT[^\n]{0,60}copyright|American Medical Association[.,]? All rights reserved"
    ),
    "ACR rating table": re.compile(
        rb"Usually (?:Not )?Appropriate|May Be Appropriate|Relative Radiation Level"
    ),
    "commercial guideline notice": re.compile(
        rb"(?i)\b(?:carelon|evicore|aim specialty|aetna|cigna|unitedhealth(?:care)?|optum)\b"
        rb"[^\n]{0,80}(?:all rights reserved|\xc2\xa9|copyright)"
    ),
}
REVIEW: dict[str, re.Pattern[bytes]] = {
    "names a commercial guideline's publisher": re.compile(
        rb"(?i)\b(?:carelon|evicore|aim specialty health|aetna|cigna|unitedhealthcare)\b"
    ),
    "a lumbar MRI CPT code": re.compile(rb"(?<![0-9.])(?:72148|72149|72158)(?![0-9])"),
}
TOKENS = ("OpenRouter key", "Hugging Face token", "GitHub token", "other sk- API key")


def _git(repo: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], cwd=repo, input=data, capture_output=True,
                          check=True).stdout  # fmt: skip


def _guarded() -> tuple[str, ...]:
    """The holdout paths, relative to the repository: the same in any clone."""
    out = []
    for p in GUARDED:
        try:
            out.append(Path(p).resolve().relative_to(Path(config.REPO_ROOT).resolve()).as_posix())
        except ValueError:
            continue
    return tuple(out)


def skipped(path: str, guarded: tuple[str, ...]) -> bool:
    return path in SELF or any(path == g or path.startswith(f"{g}/") for g in guarded)


def _blobs(repo: Path, guarded: tuple[str, ...]) -> dict[str, set[str]]:
    """Blob id → the paths it appears under, for every blob reachable from any ref, leaving
    out the guarded paths: a blob seen only under them is never listed, so never read."""
    paths: dict[str, set[str]] = defaultdict(set)
    for line in (
        _git(repo, "rev-list", "--objects", "--all").decode("utf-8", "replace").splitlines()
    ):
        sha, _, path = line.partition(" ")
        if path and not skipped(path, guarded):
            paths[sha].add(path)
    if not paths:
        return {}
    check = _git(repo, "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
                 data="".join(f"{s}\n" for s in paths).encode())  # fmt: skip
    keep = {}
    for line in check.decode().splitlines():
        sha, kind, size = line.split()
        if kind == "blob" and int(size) <= MAX_BYTES:
            keep[sha] = paths[sha]
    return keep


def _contents(repo: Path, shas: list[str]):
    raw = _git(repo, "cat-file", "--batch", data="".join(f"{s}\n" for s in shas).encode())
    i = 0
    while i < len(raw):
        nl = raw.index(b"\n", i)
        sha, _, size = raw[i:nl].decode().split()
        start = nl + 1
        yield sha, raw[start : start + int(size)]
        i = start + int(size) + 1


def scan(repo: Path = config.REPO_ROOT) -> dict[str, dict[str, set[str]]]:
    """{"fail" | "review": {rule: paths}}. Paths only; nothing that matched is kept."""
    found: dict[str, dict[str, set[str]]] = {"fail": defaultdict(set), "review": defaultdict(set)}
    guarded = _guarded()
    blobs = _blobs(repo, guarded)
    for sha, body in _contents(repo, sorted(blobs)):
        if b"\0" in body[:8000]:
            continue  # binary
        for level, rules in (("fail", FAIL), ("review", REVIEW)):
            for rule, pattern in rules.items():
                if pattern.search(body):
                    found[level][rule] |= blobs[sha]
    for paths in blobs.values():
        found["fail"]["a committed env file"] |= {p for p in paths if Path(p).name == ENV_FILE}
    if not found["fail"]["a committed env file"]:
        del found["fail"]["a committed env file"]
    messages = _git(repo, "log", "--all", "--format=%H%x00%B%x00")
    parts = messages.split(b"\0")
    for commit, body in zip(parts[0::2], parts[1::2], strict=False):
        for rule in TOKENS:
            if FAIL[rule].search(body):
                found["fail"][rule].add(f"commit message {commit.decode().strip()[:12]}")
    return {k: dict(v) for k, v in found.items()}


def report(found: dict[str, dict[str, set[str]]], refs: int) -> str:
    lines = [f"Scrub check over {refs} refs (branches, tags and fetched PR refs); the holdout "
             "files are skipped, never read."]  # fmt: skip
    for level, title in (("fail", "FAIL"), ("review", "To look at")):
        rules = found.get(level, {})
        if not rules:
            lines.append(f"{title}: none")
            continue
        for rule, paths in sorted(rules.items()):
            lines.append(f"{title}: {rule}, in {len(paths)} path(s):")
            lines += [f"  {p}" for p in sorted(paths)]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    repo = Path(config.REPO_ROOT)
    found = scan(repo)
    refs = len(_git(repo, "for-each-ref", "--format=%(refname)").splitlines())
    print(report(found, refs))
    return 1 if found["fail"] else 0
