"""Fetch and pin LCD L34220 version 40 (A5.1, D-014, D-026).

The CMS page carries two values that change on every request, so its raw bytes never hash
the same twice. The pin hashes the page with those two values blanked, and nothing else
changed. The page itself stays local (git-ignored); only the manifest is committed.

    uv run python -m policylens.ingest.lcd           # fetch, save the page, write the manifest
    uv run python -m policylens.ingest.lcd --check   # fetch again; exit 1 unless the hash matches
"""

import argparse
import hashlib
import re
import sys
from datetime import date

import httpx

from policylens.config import POLICIES_DIR
from policylens.schemas import PolicyManifest

POLICY_ID = "LCD L34220"
VERSION = "40"
URL = "https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=34220&ver=40"
PAGE_PATH = POLICIES_DIR / "L34220-v40.html"
MANIFEST_PATH = POLICIES_DIR / "manifest.json"
USER_AGENT = "PolicyLens/0.1 (policy pin)"

# The per-request values, each matched only inside a tag: a fresh CSP nonce on every script
# tag, and a fresh anti-forgery token in a hidden form field.
_VOLATILE = (
    re.compile(rb'(<[^<>]*\snonce=")[^"]*(")'),
    re.compile(rb'(<input\b[^<>]*\sname="__RequestVerificationToken"[^<>]*\svalue=")[^"]*(")'),
)
_VERSION = re.compile(rb"\bdocumentVersion\s*=\s*(\d+)\s*;")
_LCD_ID = re.compile(rb'"id"\s*:\s*"L34220"')


def normalized(page: bytes) -> bytes:
    """The page with its per-request values blanked; every other byte is kept."""
    for pattern in _VOLATILE:
        page = pattern.sub(rb"\1\2", page)
    return page


def page_sha256(page: bytes) -> str:
    """The pinned hash (D-026): SHA-256 of the page with its per-request values blanked."""
    return hashlib.sha256(normalized(page)).hexdigest()


def check_page(page: bytes) -> None:
    """Refuse anything but LCD L34220 version 40: a revision is never a silent change."""
    versions = sorted({v.decode() for v in _VERSION.findall(page)})
    if versions != [VERSION]:
        raise ValueError(f"expected {POLICY_ID} version {VERSION}; the page states {versions}")
    if not _LCD_ID.search(page):
        raise ValueError(f"the page is not {POLICY_ID}")


def fetch(url: str = URL) -> bytes:
    response = httpx.get(
        url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=60.0
    )
    response.raise_for_status()
    return response.content


def pin(page: bytes, retrieved_on: date) -> PolicyManifest:
    check_page(page)
    return PolicyManifest(
        id=POLICY_ID, url=URL, version=VERSION, sha256=page_sha256(page), retrieved_on=retrieved_on
    )


def load_manifest() -> PolicyManifest:
    return PolicyManifest.model_validate_json(MANIFEST_PATH.read_text(encoding="utf-8"))


def _mismatch(label: str, got: PolicyManifest, pinned: PolicyManifest, advice: str) -> str:
    return f"{label}: the page hashes to {got.sha256}\nthe manifest pins {pinned.sha256}\n{advice}"


def main(argv: list[str], today: date | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="fetch again and compare with the manifest")
    p.add_argument(
        "--repin",
        action="store_true",
        help="replace a manifest whose hash differs (only after docs/specs/ingest.md's check)",
    )
    args = p.parse_args(argv)
    page = fetch()
    manifest = pin(page, today or date.today())
    pinned = load_manifest() if MANIFEST_PATH.exists() else None

    if args.check:
        if pinned is None:
            print(f"No manifest at {MANIFEST_PATH}: pin first.")
            return 1
        if manifest.sha256 != pinned.sha256:
            print(
                _mismatch(
                    "MISMATCH", manifest, pinned, "See docs/specs/ingest.md before re-pinning."
                )
            )
            return 1
        print(f"OK: {POLICY_ID} v{VERSION} still hashes to {manifest.sha256}")
        return 0

    if pinned is not None and pinned.sha256 != manifest.sha256 and not args.repin:
        print(_mismatch("REFUSED", manifest, pinned, "Follow docs/specs/ingest.md, then --repin."))
        return 1
    PAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PAGE_PATH.write_bytes(page)
    if pinned is not None and pinned.sha256 == manifest.sha256:
        # Same page: keep the original retrieval date, so a rerun changes nothing in git.
        print(f"Saved the page to {PAGE_PATH}; the manifest already pins it ({manifest.sha256})")
        return 0
    MANIFEST_PATH.write_text(
        manifest.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"Pinned {POLICY_ID} v{VERSION}: {manifest.sha256}\nWrote {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
