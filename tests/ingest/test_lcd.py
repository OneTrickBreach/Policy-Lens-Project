"""The policy pin hashes the CMS page with its two per-request values blanked, and only those."""

import subprocess
from datetime import date

import pytest

from policylens.config import REPO_ROOT
from policylens.ingest import lcd
from policylens.schemas import PolicyManifest

BODY = "Imaging is covered after a trial of conservative management lasting four weeks."


def page(nonce="MXUjS7F/Hc4XWJOA41k/rA==", token="CfDJ8HYSQNaOU1Z-a", version="40",
         lcd_id="L34220", body=BODY, script="/js/a.js?v=8NPylCzD0S") -> bytes:  # fmt: skip
    """A small page shaped like the CMS one: nonces on script tags, a version marker, the
    LCD's basket JSON, policy text, and the anti-forgery token."""
    return (
        f'<html><head><script src="{script}" nonce="{nonce}"></script>\n'
        f'<script type="text/javascript" nonce="{nonce}">documentVersion = {version};</script>'
        f'</head><body><script nonce="{nonce}">basketJson = {{"documents":[{{"docType":"LCD",'
        f'"id":"{lcd_id}","version":{version}}}]}};</script>\n<p>{body}</p>\n'
        f'<form><input name="__RequestVerificationToken" type="hidden" value="{token}" />'
        f"</form></body></html>"
    ).encode()


def test_per_request_values_do_not_change_the_hash():
    a = page(nonce="MXUjS7F/Hc4XWJOA41k/rA==", token="CfDJ8-first")
    b = page(nonce="ee8bxSJtuvTQcY9PkfRxGA==", token="CfDJ8-second")
    assert a != b
    assert lcd.page_sha256(a) == lcd.page_sha256(b)


def test_only_the_two_values_are_blanked():
    assert lcd.normalized(page()) == page(nonce="", token="")


@pytest.mark.parametrize(
    "changed",
    [
        page(body=BODY.replace("four", "six")),
        page(body=BODY + " "),
        page(script="/js/a.js?v=Q2"),  # a CMS site deploy: the page changed, maybe not the policy
        page().replace(b"<html>", b"<html >"),
    ],
)
def test_any_other_change_changes_the_hash(changed):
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
        (page(lcd_id="L35936"), "is not LCD L34220"),
    ],
)
def test_other_policies_and_versions_are_refused(bad, message):
    with pytest.raises(ValueError, match=message):
        lcd.check_page(bad)
    with pytest.raises(ValueError, match=message):
        lcd.pin(bad, date(2026, 10, 29))


def test_pin_builds_a_valid_manifest():
    manifest = lcd.pin(page(), date(2026, 10, 29))
    assert manifest == PolicyManifest(
        id="LCD L34220", url=lcd.URL, version="40", sha256=lcd.page_sha256(page()),
        retrieved_on=date(2026, 10, 29),
    )  # fmt: skip


def test_committed_manifest_pins_this_policy():
    manifest = lcd.load_manifest()
    assert (manifest.id, manifest.url, manifest.version) == (lcd.POLICY_ID, lcd.URL, lcd.VERSION)
    assert "lcdid=34220&ver=40" in manifest.url


def test_saved_page_is_git_ignored():
    # The policy is cited by ID and offsets, never redistributed (D-014).
    rel = lcd.PAGE_PATH.relative_to(REPO_ROOT).as_posix()
    result = subprocess.run(["git", "check-ignore", "-q", rel], cwd=REPO_ROOT)
    assert result.returncode == 0, f"{rel} would be committed"


@pytest.fixture
def local(tmp_path, monkeypatch):
    """Point the pin at tmp_path and serve `served[0]` instead of the network."""
    served = [page()]
    monkeypatch.setattr(lcd, "PAGE_PATH", tmp_path / "L34220-v40.html")
    monkeypatch.setattr(lcd, "MANIFEST_PATH", tmp_path / "manifest.json")
    monkeypatch.setattr(lcd, "fetch", lambda url=lcd.URL: served[0])
    return served


def test_first_pin_saves_the_page_and_writes_the_manifest(local):
    assert lcd.main([], today=date(2026, 10, 29)) == 0
    assert lcd.PAGE_PATH.read_bytes() == page()
    raw = lcd.MANIFEST_PATH.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n")
    assert lcd.load_manifest() == lcd.pin(page(), date(2026, 10, 29))


def test_rerun_on_the_same_page_keeps_the_manifest(local):
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = page(nonce="another-request", token="another-token")
    assert lcd.main([], today=date(2026, 11, 2)) == 0
    assert lcd.MANIFEST_PATH.read_bytes() == before  # the retrieval date stays Oct 29


def test_a_changed_page_is_refused_unless_repinned(local):
    lcd.main([], today=date(2026, 10, 29))
    before = lcd.MANIFEST_PATH.read_bytes()
    local[0] = page(body=BODY.replace("four", "six"))
    assert lcd.main([], today=date(2026, 11, 2)) == 1
    assert lcd.MANIFEST_PATH.read_bytes() == before
    assert lcd.PAGE_PATH.read_bytes() == page()
    assert lcd.main(["--repin"], today=date(2026, 11, 2)) == 0
    assert lcd.load_manifest().sha256 == lcd.page_sha256(local[0])


def test_check_compares_with_the_manifest(local):
    assert lcd.main(["--check"]) == 1  # nothing pinned yet
    lcd.main([], today=date(2026, 10, 29))
    local[0] = page(nonce="another-request", token="another-token")
    assert lcd.main(["--check"]) == 0
    local[0] = page(body=BODY.replace("four", "six"))
    assert lcd.main(["--check"]) == 1


@pytest.mark.slow
def test_the_live_page_hashes_to_the_manifest():
    # The "reproducible from the URL" test (A5.1): two fetches, one hash, the pinned one.
    first, second = lcd.fetch(), lcd.fetch()
    assert lcd.page_sha256(first) == lcd.page_sha256(second) == lcd.load_manifest().sha256
