"""Fetch and pin LCD L34220 version 40 (A5.1, D-014, D-026).

The CMS page carries two values that change on every request, so its raw bytes never hash
the same twice. The pin hashes the page with those two values blanked, and nothing else
changed. The page itself stays local (git-ignored); only the manifest is committed.

    uv run python -m policylens.ingest.lcd           # fetch, save the page, write the manifest
    uv run python -m policylens.ingest.lcd --check   # fetch again; exit 1 unless the policy matches

A page that no longer matches the manifest is saved beside the pinned one as a candidate,
and the pinned page is never overwritten until `--repin`, which keeps it as a backup.

The pin guards the policy text, not the page around it (D-038). The manifest records the text's
full SHA-256 too, so when the page hash differs, the live page's text is compared with it:
- **the same text passes,** printing both hashes, and the pin stands. In a fresh clone, where
  the git-ignored page isn't on disk, a plain run saves this download as the page (WA3);
- **a different text, or a page that doesn't parse, fails** as before, kept as a candidate.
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
DOCUMENT_ID = "34220"
VERSION = "40"
URL = "https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=34220&ver=40"
PAGE_PATH = POLICIES_DIR / "L34220-v40.html"
CANDIDATE_PATH = POLICIES_DIR / "L34220-v40.candidate.html"
MANIFEST_PATH = POLICIES_DIR / "manifest.json"
USER_AGENT = "PolicyLens/0.1 (policy pin)"

# The per-request values, each matched only inside a tag: a fresh CSP nonce on every script
# tag, and a fresh anti-forgery token in a hidden form field.
_VOLATILE = (
    re.compile(rb'(<[^<>]*\snonce=")[^"]*(")'),
    re.compile(rb'(<input\b[^<>]*\sname="__RequestVerificationToken"[^<>]*\svalue=")[^"]*(")'),
)
# The page's own script states which document and version it shows.
_DOCUMENT_ID = re.compile(rb"\bdocumentId\s*=\s*(\d+)\s*;")
_VERSION = re.compile(rb"\bdocumentVersion\s*=\s*(\d+)\s*;")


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
    ids = sorted({v.decode() for v in _DOCUMENT_ID.findall(page)})
    if ids != [DOCUMENT_ID]:
        raise ValueError(f"the page is not {POLICY_ID}; it states document IDs {ids}")
    versions = sorted({v.decode() for v in _VERSION.findall(page)})
    if versions != [VERSION]:
        raise ValueError(f"expected {POLICY_ID} version {VERSION}; the page states {versions}")


def fetch(url: str = URL) -> bytes:
    response = httpx.get(
        url, headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=60.0
    )
    response.raise_for_status()
    return response.content


def pin(page: bytes, retrieved_on: date) -> PolicyManifest:
    check_page(page)
    if (doc := _policy_text(page)) is None:
        raise ValueError("the policy text can't be parsed from the page")
    return PolicyManifest(id=POLICY_ID, url=URL, version=VERSION, sha256=page_sha256(page),
                          policy_text_sha256=doc.sha256, retrieved_on=retrieved_on)  # fmt: skip


def load_manifest() -> PolicyManifest:
    return PolicyManifest.model_validate_json(MANIFEST_PATH.read_text(encoding="utf-8"))


def _policy_text(page: bytes):
    """The policy Document on this page, or None if the page doesn't parse."""
    from policylens.ingest import parse  # parse imports this module

    try:
        return parse.parse_page(page)[0]
    except ValueError:
        return None


def policy_text_id(page: bytes) -> str | None:
    """The `document_id` of the policy text on this page, or None if the page doesn't parse."""
    doc = _policy_text(page)
    return doc.document_id if doc else None


def _save_candidate(page: bytes) -> None:
    CANDIDATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CANDIDATE_PATH.write_bytes(page)


def main(argv: list[str], today: date | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="fetch again and compare with the manifest")
    p.add_argument(
        "--repin",
        metavar="HASH",
        help="pin the candidate you compared (docs/specs/ingest.md), named by its hash: "
        "at least its first 12 hex characters, as the refusal printed them",
    )
    args = p.parse_args(argv)
    if args.repin is not None and not re.fullmatch(r"[0-9a-f]{12,64}", args.repin):
        print("--repin needs the candidate's hash: at least its first 12 hex characters.")
        return 2
    page = fetch()
    try:
        manifest = pin(page, today or date.today())
    except ValueError as err:
        _save_candidate(page)
        print(f"REFUSED: {err}. Nothing was pinned.")
        print(f"Saved the page to {CANDIDATE_PATH} for inspection.")
        return 1
    pinned = load_manifest() if MANIFEST_PATH.exists() else None
    if args.check and pinned is None:
        print(f"No manifest at {MANIFEST_PATH}: pin first.")
        return 1
    if args.repin and pinned is None:
        print("No manifest yet, so --repin has nothing to replace: this is a first pin.")
    changed = pinned is not None and pinned.sha256 != manifest.sha256

    if changed and args.repin and not args.check:
        # Re-pin only the page the steward compared and named: the candidate on disk, this
        # download and the hash given must all agree.
        compared = CANDIDATE_PATH.read_bytes() if CANDIDATE_PATH.exists() else None
        if (
            compared is None
            or page_sha256(compared) != manifest.sha256
            or not manifest.sha256.startswith(args.repin)
        ):
            _save_candidate(page)
            print("REFUSED: --repin pins only the candidate you compared, named by its hash, and")
            print(f"this download ({manifest.sha256}) isn't that one.")
            print(f"Saved it to {CANDIDATE_PATH}; compare it as docs/specs/ingest.md says.")
            return 1
    elif changed:
        # The texts are compared by their full SHA-256, not the ID's 12-digit prefix (D-038).
        live = policy_text_id(page)
        if manifest.policy_text_sha256 == pinned.policy_text_sha256:
            # Only the page around the policy changed: the pin stands (D-038).
            CANDIDATE_PATH.unlink(missing_ok=True)
            print(f"OK: the page changed, but its policy text did not ({live}).")
            print(f"The page hashes to {manifest.sha256}; the pin {pinned.sha256} stands.")
            if not args.check and not PAGE_PATH.exists():
                # A fresh clone: the page is git-ignored, so this download restores it (WA3).
                PAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
                PAGE_PATH.write_bytes(page)
                print(f"Restored {PAGE_PATH}: it carries the pinned policy text.")
            return 0
        # Keep the new page for the comparison; the pinned page is left exactly as it was.
        _save_candidate(page)
        print(f"{'MISMATCH' if args.check else 'REFUSED'}: the page hashes to {manifest.sha256}")
        print(f"the manifest pins {pinned.sha256}")
        print(f"The policy text changed: pinned {pinned.policy_text_sha256[:12]}, live {live}. "
              "That is a policy revision: tell the policy steward.")  # fmt: skip
        print(f"Saved the new page to {CANDIDATE_PATH}; the pinned page is untouched.")
        print("Follow docs/specs/ingest.md before rerunning with --repin.")
        return 1
    if args.check:
        print(f"OK: {POLICY_ID} v{VERSION} still hashes to {manifest.sha256}")
        return 0

    PAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
    if changed and PAGE_PATH.exists():
        old = PAGE_PATH.read_bytes()
        backup = PAGE_PATH.with_name(f"{PAGE_PATH.stem}.{page_sha256(old)[:12]}.html")
        backup.write_bytes(old)
        print(f"Kept the previously pinned page as {backup}")
    PAGE_PATH.write_bytes(page)
    if pinned is not None and not changed:
        # Same page: keep the original retrieval date, so a rerun changes nothing in git. A
        # candidate left from an earlier mismatch no longer matches the live page.
        CANDIDATE_PATH.unlink(missing_ok=True)
        print(f"Saved the page to {PAGE_PATH}; the manifest already pins it ({manifest.sha256})")
        return 0
    MANIFEST_PATH.write_text(
        manifest.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    CANDIDATE_PATH.unlink(missing_ok=True)  # it is the pinned page now
    print(f"Pinned {POLICY_ID} v{VERSION}: {manifest.sha256}\nWrote {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
