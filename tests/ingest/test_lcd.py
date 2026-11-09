"""The policy pin hashes the CMS page with its two per-request values blanked, and only those."""

import subprocess
from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from policylens.config import REPO_ROOT
from policylens.criteria import tree
from policylens.ingest import lcd, parse
from policylens.schemas import PolicyManifest
from tests.ingest.test_parse import PAGE as PARSE_PAGE

BODY = "Imaging is covered after a trial of conservative management lasting four weeks."


def page(nonce="MXUjS7F/Hc4XWJOA41k/rA==", token="CfDJ8HYSQNaOU1Z-a", version="40",
         document_id="34220", body=BODY, script="/js/a.js?v=8NPylCzD0S") -> bytes:  # fmt: skip
    """A small page shaped like the CMS one: nonces on script tags, the document and version
    markers, the two policy sections (`body` is in the policy text), a search field, and the
    anti-forgery token."""
    return (
        f'<html><head><script src="{script}" nonce="{nonce}"></script>\n'
        f'<script type="text/javascript" nonce="{nonce}">documentId = {document_id};\n'
        f"documentVersion = {version};</script></head><body>\n"
        f'<span id="lblCoverageIndication"><p>{body}</p></span>\n'
        f'<span id="lblAssociatedInformation"><p>An order is required.</p></span>\n'
        f'<form><input name="q" type="text" value="lumbar mri" />\n'
        f'<input name="__RequestVerificationToken" type="hidden" value="{token}" />'
        f"</form></body></html>"
    ).encode()


def test_per_request_values_do_not_change_the_hash():
    a = page(nonce="MXUjS7F/Hc4XWJOA41k/rA==", token="CfDJ8-first")
    b = page(nonce="ee8bxSJtuvTQcY9PkfRxGA==", token="CfDJ8-second")
    assert a != b
    assert lcd.page_sha256(a) == lcd.page_sha256(b)


def test_only_the_two_values_are_blanked():
    assert lcd.normalized(page()) == page(nonce="", token="")
    assert b'name="q" type="text" value="lumbar mri"' in lcd.normalized(page())


@given(st.data())
def test_a_change_anywhere_else_changes_the_hash(data):
    # Any one byte changed outside the two per-request values, anywhere on the page.
    raw = page()
    values = [(m.end(1), m.start(2)) for pattern in lcd._VOLATILE for m in pattern.finditer(raw)]
    outside = [i for i in range(len(raw)) if not any(a <= i < b for a, b in values)]
    i = data.draw(st.sampled_from(outside))
    byte = data.draw(st.integers(0, 255).filter(lambda b: b != raw[i]))
    changed = raw[:i] + bytes([byte]) + raw[i + 1 :]
    assert lcd.page_sha256(changed) != lcd.page_sha256(raw)


@pytest.mark.parametrize(
    "changed",
    [
        page(body=BODY.replace("four", "six")),
        page(body=BODY + " "),
        page(script="/js/a.js?v=Q2"),  # a CMS site deploy: the page changed, maybe not the policy
    ],
)
def test_content_and_page_changes_change_the_hash(changed):
    assert lcd.page_sha256(changed) != lcd.page_sha256(page())


def test_text_that_looks_like_a_value_is_kept():
    # Outside a tag, nonce="..." is page text, not a per-request value.
    text = 'The word nonce="keep-me" in a paragraph.'
    assert b'nonce="keep-me"' in lcd.normalized(page(body=text))


def test_the_token_is_blanked_wherever_its_value_sits_in_the_tag():
    tag = b'<input type="hidden" name="__RequestVerificationToken" id="t" value="CfDJ8-x" />'
    assert lcd.normalized(tag) == tag.replace(b"CfDJ8-x", b"")


@pytest.mark.parametrize(
    "bad, message",
    [
        (page(version="41"), "version 40"),
        (page().replace(b"documentVersion = 40;", b""), "version 40"),
        (page().replace(b"documentVersion = 40;", b"documentVersion = 40; documentVersion = 41;"),
         "version 40"),
        (page(document_id="35936"), "is not LCD L34220"),
        (page().replace(b"documentId = 34220;", b""), "is not LCD L34220"),
        (page().replace(b"documentId = 34220;", b"documentId = 34220; documentId = 35936;"),
         "is not LCD L34220"),
    ],
)  # fmt: skip
def test_other_policies_and_versions_are_refused(bad, message):
    with pytest.raises(ValueError, match=message):
        lcd.check_page(bad)
    with pytest.raises(ValueError, match=message):
        lcd.pin(bad, date(2026, 10, 29))


def test_pin_builds_a_valid_manifest():
    manifest = lcd.pin(page(), date(2026, 10, 29))
    assert manifest == PolicyManifest(
        id="LCD L34220", url=lcd.URL, version="40", sha256=lcd.page_sha256(page()),
        policy_text_sha256=parse.parse_page(page())[0].sha256, retrieved_on=date(2026, 10, 29),
    )  # fmt: skip


def test_pin_refuses_a_page_whose_policy_text_doesnt_parse():
    with pytest.raises(ValueError, match="can't be parsed"):
        lcd.pin(page().replace(b'id="lblCoverageIndication"', b'id="moved"'), date(2026, 10, 29))


def test_committed_manifest_pins_this_policy():
    manifest = lcd.load_manifest()
    assert (manifest.id, manifest.url, manifest.version) == (lcd.POLICY_ID, lcd.URL, lcd.VERSION)
    assert "lcdid=34220&ver=40" in manifest.url
    # Its full text hash is the one every committed tree cites by its first 12 digits (WA3).
    cited = {tree.load_tree(tree.paths(v)[1]).policy_document_id for v in ("v0", "v1")}
    assert cited == {f"policy:L34220-v40:{manifest.policy_text_sha256[:12]}"}


BACKUP_PATH = lcd.PAGE_PATH.with_name("L34220-v40.0123456789ab.html")


@pytest.mark.parametrize("path", [lcd.PAGE_PATH, lcd.CANDIDATE_PATH, BACKUP_PATH])
def test_saved_pages_are_git_ignored(path):
    # The policy is cited by ID and offsets, never redistributed (D-014).
    rel = path.relative_to(REPO_ROOT).as_posix()
    result = subprocess.run(["git", "check-ignore", "-q", rel], cwd=REPO_ROOT)
    assert result.returncode == 0, f"{rel} would be committed"


@pytest.fixture
def local(tmp_path, monkeypatch):
    """Point the pin at tmp_path and serve `served[0]` instead of the network."""
    served = [page()]
    monkeypatch.setattr(lcd, "PAGE_PATH", tmp_path / "L34220-v40.html")
    monkeypatch.setattr(lcd, "CANDIDATE_PATH", tmp_path / "L34220-v40.candidate.html")
    monkeypatch.setattr(lcd, "MANIFEST_PATH", tmp_path / "manifest.json")
    monkeypatch.setattr(lcd, "fetch", lambda url=lcd.URL: served[0])
    return served


SIX_WEEKS = page(body=BODY.replace("four", "six"))
SIX = lcd.page_sha256(SIX_WEEKS)[:12]  # what the steward reads off the refusal and passes back


def test_first_pin_saves_the_page_and_writes_the_manifest(local):
    assert lcd.main([], today=date(2026, 10, 29)) == 0
    assert lcd.PAGE_PATH.read_bytes() == page()
    raw = lcd.MANIFEST_PATH.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n")
    assert lcd.load_manifest() == lcd.pin(page(), date(2026, 10, 29))


def test_repin_with_no_manifest_says_it_is_a_first_pin(local, capsys):
    assert lcd.main(["--repin", "0123456789ab"], today=date(2026, 10, 29)) == 0
    assert "first pin" in capsys.readouterr().out
    assert lcd.load_manifest() == lcd.pin(page(), date(2026, 10, 29))


def test_rerun_on_the_same_page_keeps_the_manifest(local):
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = page(nonce="another-request", token="another-token")
    assert lcd.main([], today=date(2026, 11, 2)) == 0
    assert lcd.MANIFEST_PATH.read_bytes() == before  # the retrieval date stays Oct 29
    assert not lcd.CANDIDATE_PATH.exists()


def test_a_stale_candidate_is_cleared_when_the_page_matches_again(local):
    lcd.main([], today=date(2026, 10, 29))
    local[0] = SIX_WEEKS
    assert lcd.main([], today=date(2026, 11, 2)) == 1  # a passing mismatch
    local[0] = page()
    assert lcd.main([], today=date(2026, 11, 3)) == 0
    assert not lcd.CANDIDATE_PATH.exists()


def test_a_changed_page_is_kept_as_a_candidate_and_the_pin_is_untouched(local):
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = SIX_WEEKS
    assert lcd.main([], today=date(2026, 11, 2)) == 1
    assert lcd.MANIFEST_PATH.read_bytes() == before
    assert lcd.PAGE_PATH.read_bytes() == page()
    assert lcd.CANDIDATE_PATH.read_bytes() == SIX_WEEKS


def test_repin_pins_the_compared_candidate_and_keeps_the_old_page(local):
    lcd.main([], today=date(2026, 10, 29))
    local[0] = SIX_WEEKS
    assert lcd.main([], today=date(2026, 11, 2)) == 1  # saved as the candidate, then compared
    local[0] = page(body=BODY.replace("four", "six"), nonce="later-request")  # same page
    assert lcd.main(["--repin", SIX], today=date(2026, 11, 3)) == 0
    assert lcd.PAGE_PATH.read_bytes() == local[0]
    assert lcd.load_manifest() == lcd.pin(SIX_WEEKS, date(2026, 11, 3))
    backup = lcd.PAGE_PATH.with_name(f"L34220-v40.{lcd.page_sha256(page())[:12]}.html")
    assert backup.read_bytes() == page()
    assert not lcd.CANDIDATE_PATH.exists()  # it is the pinned page now


def test_repin_refuses_a_download_nobody_compared(local):
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = SIX_WEEKS
    assert lcd.main(["--repin", SIX], today=date(2026, 11, 2)) == 1  # no candidate yet
    assert lcd.CANDIDATE_PATH.read_bytes() == SIX_WEEKS
    assert lcd.main(["--repin", "0123456789ab"], today=date(2026, 11, 2)) == 1  # not its hash
    local[0] = page(body=BODY.replace("four", "eight"))  # CMS changed the page again
    assert lcd.main(["--repin", SIX], today=date(2026, 11, 3)) == 1
    assert lcd.MANIFEST_PATH.read_bytes() == before
    assert lcd.PAGE_PATH.read_bytes() == page()
    assert lcd.CANDIDATE_PATH.read_bytes() == local[0]  # the newest download, to compare


@pytest.mark.parametrize("bad", ["", "abc", "0123456789AB", "0123456789ag"])
def test_repin_needs_a_hash(local, bad):
    lcd.main([], today=date(2026, 10, 29))
    local[0] = SIX_WEEKS
    lcd.main([], today=date(2026, 11, 2))
    assert lcd.main(["--repin", bad], today=date(2026, 11, 2)) == 2
    assert lcd.load_manifest().sha256 == lcd.page_sha256(page())


@pytest.mark.parametrize("pinned_first", [False, True])
@pytest.mark.parametrize("argv", [[], ["--repin", "0123456789ab"], ["--check"]])
def test_a_wrong_page_is_never_pinned(local, pinned_first, argv):
    if pinned_first:
        lcd.main([], today=date(2026, 10, 29))
    before = {p: p.read_bytes() for p in (lcd.PAGE_PATH, lcd.MANIFEST_PATH) if p.exists()}
    local[0] = page(version="41")
    assert lcd.main(argv, today=date(2026, 11, 2)) == 1
    assert {p: p.read_bytes() for p in (lcd.PAGE_PATH, lcd.MANIFEST_PATH) if p.exists()} == before
    assert lcd.CANDIDATE_PATH.read_bytes() == local[0]  # kept for the steward to inspect


def test_check_compares_with_the_manifest(local):
    assert lcd.main(["--check"]) == 1  # nothing pinned yet
    lcd.main([], today=date(2026, 10, 29))
    local[0] = page(nonce="another-request", token="another-token")
    assert lcd.main(["--check"]) == 0
    local[0] = SIX_WEEKS
    before = lcd.MANIFEST_PATH.read_bytes()
    assert lcd.main(["--check"]) == 1
    assert lcd.CANDIDATE_PATH.read_bytes() == SIX_WEEKS
    # Even with a matching candidate on disk, --check never re-pins.
    assert lcd.main(["--check", "--repin", SIX], today=date(2026, 11, 2)) == 1
    assert lcd.MANIFEST_PATH.read_bytes() == before
    assert lcd.PAGE_PATH.read_bytes() == page()


# ---- --check guards the policy text, not the page around it (D-038) ------------------------

# A page that parses: the identity script, then test_parse's two policy sections and footer.
POLICY_PAGE = PARSE_PAGE.replace(
    "<body>", '<body><script nonce="n1">documentId = 34220;\ndocumentVersion = 40;</script>', 1
).encode()  # fmt: skip
NEW_FOOTER = POLICY_PAGE.replace(b"Contact CMS", b"Contact us")  # outside the policy text
NEW_TEXT = POLICY_PAGE.replace(b"Normally only one MRI.", b"Normally two MRIs.")  # inside it


def test_check_passes_when_only_the_page_around_the_policy_changed(local, capsys):
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = NEW_FOOTER
    assert lcd.main(["--check"]) == 0
    out = capsys.readouterr().out
    assert "OK: the page changed, but its policy text did not (policy:L34220-v40:" in out
    assert lcd.page_sha256(NEW_FOOTER) in out and lcd.page_sha256(POLICY_PAGE) in out
    assert lcd.MANIFEST_PATH.read_bytes() == before and lcd.PAGE_PATH.read_bytes() == POLICY_PAGE
    assert not lcd.CANDIDATE_PATH.exists()


def test_check_fails_when_the_policy_text_changed(local, capsys):
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    local[0] = NEW_TEXT
    assert lcd.main(["--check"]) == 1
    assert "The policy text changed" in capsys.readouterr().out
    assert lcd.CANDIDATE_PATH.read_bytes() == NEW_TEXT
    assert lcd.PAGE_PATH.read_bytes() == POLICY_PAGE


def test_check_needs_no_pinned_page_on_disk(local, capsys):
    # The manifest holds the text's full hash, so a fresh clone can check too (WA3).
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    lcd.PAGE_PATH.unlink()
    local[0] = NEW_FOOTER
    assert lcd.main(["--check"]) == 0
    assert not lcd.PAGE_PATH.exists()  # --check never writes the page
    local[0] = NEW_TEXT
    assert lcd.main(["--check"]) == 1
    assert "The policy text changed" in capsys.readouterr().out


def test_a_page_that_doesnt_parse_is_refused(local, capsys):
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = POLICY_PAGE.replace(b'id="lblCoverageIndication"', b'id="moved"')
    assert lcd.main([]) == 1 and lcd.main(["--check"]) == 1
    assert "can't be parsed" in capsys.readouterr().out
    assert lcd.MANIFEST_PATH.read_bytes() == before and lcd.PAGE_PATH.read_bytes() == POLICY_PAGE


def test_a_plain_run_never_repins_or_replaces_the_page_for_an_unchanged_text(local):
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = NEW_FOOTER
    assert lcd.main([], today=date(2026, 11, 1)) == 0
    assert lcd.MANIFEST_PATH.read_bytes() == before  # the Oct 29 pin stands
    assert lcd.PAGE_PATH.read_bytes() == POLICY_PAGE  # the pinned page is kept


def test_a_fresh_clone_restores_the_page_from_a_download_of_the_pinned_text(local, capsys):
    # A clone has only the manifest: the page is git-ignored (D-014). CMS's page bytes have
    # changed since the pin, but its policy text hasn't, so this download restores it (WA3).
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    lcd.PAGE_PATH.unlink()
    local[0] = NEW_FOOTER
    assert lcd.main([], today=date(2026, 11, 9)) == 0
    assert "Restored" in capsys.readouterr().out
    assert lcd.PAGE_PATH.read_bytes() == NEW_FOOTER and lcd.MANIFEST_PATH.read_bytes() == before
    assert not lcd.CANDIDATE_PATH.exists()
    # ...and the trees rebuild from it: the same policy Document as the pinned page's.
    assert parse.load_policy() == parse.parse_page(POLICY_PAGE)[0]


def test_a_fresh_clone_never_restores_a_changed_text(local):
    local[0] = POLICY_PAGE
    lcd.main([], today=date(2026, 10, 29))
    lcd.PAGE_PATH.unlink()
    local[0] = NEW_TEXT
    assert lcd.main([], today=date(2026, 11, 9)) == 1
    assert not lcd.PAGE_PATH.exists() and lcd.CANDIDATE_PATH.read_bytes() == NEW_TEXT


@pytest.mark.slow
def test_the_live_policy_text_is_the_frozen_trees():
    # The "reproducible from the URL" test (A5.1, D-038): two fetches hash the same, and the
    # live policy text is the one every committed tree cites. The page around it may change
    # (it did on Nov 1). It needs the network, so CI skips it; run it with
    # `uv run pytest -m slow tests/ingest`.
    first, second = lcd.fetch(), lcd.fetch()
    assert lcd.page_sha256(first) == lcd.page_sha256(second)
    cited = {tree.load_tree(tree.paths(v)[1]).policy_document_id for v in ("v0", "v1")}
    assert cited == {lcd.policy_text_id(first)}
    # ...and the full hash, so a fresh clone restores the page from this download (WA3).
    assert lcd.pin(first, date.today()).policy_text_sha256 == lcd.load_manifest().policy_text_sha256
