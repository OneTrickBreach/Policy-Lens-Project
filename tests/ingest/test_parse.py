"""The pinned page becomes one policy Document; every line's offsets quote it exactly."""

import html
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from policylens.ingest import lcd, parse
from policylens.schemas import Document
from policylens.text import normalize_line

# Shaped like the CMS page: nav text outside the sections, <br> lines inside <p>s, bold runs,
# entities, and the red-flag list as one-item <ul>s nested in another <ul>.
PAGE = """<html><body><nav>Medicare Coverage Database</nav>
<span id="lblCoverageIndicationSubheader">Coverage Indications</span>
<span id="lblCoverageIndication"><p>MRI of the spinal canal.<br />
Lumbar MRI may be indicated for a &ldquo;red-flag&rdquo; condition , such as a tumor.<br>
<br>"Red flags" include:</p>
<ul><ul><li>Major&nbsp;trauma</li></ul><ul><li>Fever</li></ul>
<ul><li>Clinically significant motor weakness, or</li><li>Other nerve root compromise</li></ul></ul>
<p>Without one, a <strong>four weeks</strong> trial of the patient&rsquo;s care.</p></span>
<span id="lblSummaryOfEvidence"><p>Left out.</p></span>
<span id="lblAssociatedInformation"><p><strong>Documentation Requirements</strong><br />
An order is required.<br /><span class="x">Signed</span> and dated.<br /><br />
<strong>Utilization Guidelines</strong><br />Normally only one MRI.</p></span>
<footer>Contact CMS</footer></body></html>"""

EXPECTED = """MRI of the spinal canal.
Lumbar MRI may be indicated for a “red-flag” condition , such as a tumor.
"Red flags" include:

Major trauma
Fever
Clinically significant motor weakness, or
Other nerve root compromise

Without one, a four weeks trial of the patient’s care.

Documentation Requirements
An order is required.
Signed and dated.
Utilization Guidelines
Normally only one MRI."""


def test_the_text_format():
    doc, lines = parse.parse_page(PAGE.encode())
    assert doc.text == EXPECTED
    assert doc.kind == "policy" and doc.case_id is None and doc.source == lcd.URL
    assert doc.document_id.startswith("policy:L34220-v40:")
    assert {ln.source["section"] for ln in lines} == set(parse.SECTIONS)
    for line in lines:
        assert doc.text[line.start : line.end] == line.text


def test_list_items_are_consecutive_lines_without_bullets():
    doc, _ = parse.parse_page(PAGE.encode())
    quote = "Major trauma\nFever\nClinically significant motor weakness, or"
    assert doc.text.count(quote) == 1 and "- " not in doc.text and "•" not in doc.text


def test_lines_point_back_to_the_page():
    _, lines = parse.parse_page(PAGE.encode())
    page_lines = PAGE.splitlines()
    for line in lines:
        start_of_line = page_lines[line.source["page_line"] - 1][line.source["page_col"] :]
        assert normalize_line(html.unescape(start_of_line))[:4] == line.text[:4]


@pytest.mark.parametrize(
    "page, message",
    [
        (PAGE.replace('id="lblAssociatedInformation"', 'id="other"'), "not found"),
        (PAGE.replace('id="lblSummaryOfEvidence"', 'id="lblCoverageIndication"'), "twice"),
        (PAGE.replace('<span id="lblCoverageIndication">', '<div id="lblCoverageIndication">'),
         "not a <span>"),
        # A kept section's ID inside another section (Track B's review of A6.1):
        (PAGE.replace('<span class="x">', '<span id="lblCoverageIndication">'),
         "lblCoverageIndication opens inside section lblAssociatedInformation"),
        (PAGE.replace("<strong>four weeks</strong>",
                      '<b id="lblAssociatedInformation">four weeks</b>'),
         "lblAssociatedInformation opens inside section lblCoverageIndication"),
    ],
)  # fmt: skip
def test_malformed_pages_are_refused(page, message):
    with pytest.raises(ValueError, match=message):
        parse.parse_page(page.encode())


def test_a_section_that_never_closes_is_refused():
    # An unclosed <span> would carry the rest of the page (coding tables too) into the text.
    page = PAGE.replace('<span class="x">Signed</span>', '<span class="x">Signed')
    with pytest.raises(ValueError, match="lblAssociatedInformation never closes"):
        parse.parse_page(page.encode())


def _one(body: str) -> str:
    """The text of a page whose first section holds `body`."""
    page = (f'<span id="lblCoverageIndication">{body}</span>'
            '<span id="lblAssociatedInformation"><p>End.</p></span>')  # fmt: skip
    return parse.parse_page(page.encode())[0].text.removesuffix("\n\nEnd.")


@pytest.mark.parametrize(
    "body, text",
    [
        ("<p>Policy.<script>var x = 1;</script><style>p {}</style></p>", "Policy."),
        ("<p>Intro:<ul><li>a</li><li>b</li></ul>", "Intro:\n\na\nb"),  # no </p> before the list
        ("<table><tr><td>a</td><td>b</td></tr></table>", "a\nb"),
        ("<p>a\x0bb\x1cc</p>", "a b c"),  # characters str.splitlines would split on
        ("<p>one<br/>two<br><br>three</p>", "one\ntwo\nthree"),
        ("<!-- a comment --><p>kept</p>", "kept"),
    ],
)
def test_edge_cases_of_the_text_format(body, text):
    assert _one(body) == text


@pytest.mark.parametrize(
    "lead, visible",
    [
        ("&nbsp; &nbsp;", "lead"),
        ("\xa0　&ensp;&#10;&#x20;", "lead"),  # whitespace as itself or as any entity
        ("", "&#321;odz"),  # an entity that only starts like "&#32" is not whitespace
        ("", "&#x20AC;5"),
        ("&#32;", "&#90;ebra"),
        ("\n   ", "next"),  # past a newline in the source
    ],
)
def test_a_line_points_at_its_first_visible_character(lead, visible):
    page = (f'<span id="lblCoverageIndication"><p>{lead}{visible}</p></span>'
            '<span id="lblAssociatedInformation"><p>End.</p></span>')  # fmt: skip
    _, lines = parse.parse_page(page.encode())
    rows = page.split("\n")
    first = lines[0]
    assert rows[first.source["page_line"] - 1][first.source["page_col"] :].startswith(visible)


_LINE = st.text(
    alphabet=st.one_of(
        st.characters(blacklist_categories=("Cs", "Cc")),  # < > & are escaped as entities
        st.sampled_from([" ", "\t", "\n", "\r", "\xa0", "\x0b", "’", "“", "́", "𝔸"]),
    ),
    max_size=30,
)
_BLOCK = st.one_of(
    st.tuples(st.just("p"), st.lists(_LINE, min_size=1, max_size=4)),
    st.tuples(st.integers(1, 3), st.lists(_LINE, min_size=1, max_size=4)),  # a list, nested
)


def _render(blocks) -> tuple[str, list[list[str]]]:
    """An HTML section holding `blocks`, and the lines each block should become."""
    out, expected = [], []
    for kind, lines in blocks:
        cells = [html.escape(s, quote=False).replace("\xa0", "&nbsp;").replace("’", "&rsquo;")
                 for s in lines]  # fmt: skip
        if kind == "p":
            out.append("<p>" + "<br />".join(cells) + "</p>")
        else:
            items = "".join(f"<li>{c}</li>" for c in cells)
            out.append("<ul>" * kind + items + "</ul>" * kind)
        expected.append([n for s in lines if (n := normalize_line(s))])
    return "".join(out), expected


@given(st.lists(_BLOCK, min_size=1, max_size=6), st.lists(_BLOCK, min_size=1, max_size=3))
def test_any_page_gives_exact_line_spans(first, second):
    a, blocks_a = _render(first)
    b, blocks_b = _render(second)
    page = (f'<span id="lblCoverageIndication">{a}</span><p>outside</p>'
            f'<span id="lblAssociatedInformation">{b}</span>').encode()  # fmt: skip
    blocks = [blk for blk in blocks_a + blocks_b if blk]
    if not blocks:
        with pytest.raises(ValueError):  # a Document can't have empty text
            parse.parse_page(page)
        return
    doc, lines = parse.parse_page(page)
    # The whole text, separators included: lines of a block joined by "\n", blocks by "\n\n".
    assert doc.text == "\n\n".join("\n".join(blk) for blk in blocks)
    assert [ln.text for ln in lines] == [line for blk in blocks for line in blk]
    for line in lines:
        assert doc.text[line.start : line.end] == line.text
    assert "outside" not in [ln.text for ln in lines]
    assert parse.parse_page(page)[0].document_id == doc.document_id  # deterministic


@pytest.fixture
def pinned(tmp_path, monkeypatch):
    """A pinned copy of PAGE (with the markers lcd.check_page wants) in tmp_path."""
    page = PAGE.replace("<body>", "<script>documentId = 34220; documentVersion = 40;</script>"
                        "<body>").encode()  # fmt: skip
    monkeypatch.setattr(lcd, "PAGE_PATH", tmp_path / "L34220-v40.html")
    monkeypatch.setattr(lcd, "CANDIDATE_PATH", tmp_path / "L34220-v40.candidate.html")
    monkeypatch.setattr(lcd, "MANIFEST_PATH", tmp_path / "manifest.json")
    monkeypatch.setattr(lcd, "fetch", lambda url=lcd.URL: page)
    assert lcd.main([]) == 0
    return page


def test_only_the_pinned_page_is_parsed(pinned):
    assert parse.load_policy().text == EXPECTED
    lcd.PAGE_PATH.write_bytes(pinned.replace(b"four weeks", b"six weeks"))
    with pytest.raises(ValueError, match="manifest pins"):
        parse.load_policy()


def test_a_restored_page_with_the_pinned_text_is_parsed(pinned):
    # A fresh clone's page: CMS changed the bytes around the policy, not its text (WA3, D-038).
    lcd.PAGE_PATH.write_bytes(pinned.replace(b"Medicare Coverage Database", b"MCD"))
    assert lcd.page_sha256(lcd.PAGE_PATH.read_bytes()) != lcd.load_manifest().sha256
    assert parse.load_policy().text == EXPECTED


def test_write_saves_the_document_and_its_offsets(pinned, tmp_path):
    doc, lines = parse.parse_page(pinned)
    doc_path, map_path = parse.write(doc, lines, out_dir=tmp_path / "out")
    assert Document.model_validate_json(doc_path.read_text(encoding="utf-8")) == doc
    offsets = json.loads(map_path.read_text(encoding="utf-8"))
    assert offsets["document_id"] == doc.document_id
    assert [(r["start"], r["end"]) for r in offsets["lines"]] == [
        (ln.start, ln.end) for ln in lines
    ]
    assert b"\r" not in doc_path.read_bytes()


def test_candidate_comparison(pinned):
    lcd.CANDIDATE_PATH.write_bytes(pinned.replace(b"Medicare Coverage Database", b"MCD"))
    assert parse.main(["--candidate"]) == 0  # only the page around the policy changed
    lcd.CANDIDATE_PATH.write_bytes(pinned.replace(b"four weeks", b"six weeks"))
    assert parse.main(["--candidate"]) == 1  # the policy text changed


# ---- On the real pinned page. It is git-ignored (D-014), so CI has no copy and skips these.

needs_page = pytest.mark.skipif(not lcd.PAGE_PATH.exists(), reason="the pinned page isn't here")


@needs_page
def test_the_real_page():
    doc, lines = parse.parse_page(parse.pinned_page())
    for line in lines:
        assert doc.text[line.start : line.end] == line.text
    assert parse.load_policy().document_id == doc.document_id
    red_flags = doc.text[doc.text.index("Major trauma") : doc.text.index("Eighty (80)")]
    items = red_flags.strip().split("\n")
    assert items[0] == "Major trauma" and items[-1] == "Other nerve root compromise"
    assert len(items) == 17 and not any(i.startswith(("-", "•", " ")) for i in items)
    assert "\nDocumentation Requirements\n" in doc.text and "AMA" not in doc.text
    # Each section ends where it should, so a stray </span> can't have cut one short.
    by_section = {s: [ln for ln in lines if ln.source["section"] == s] for s in parse.SECTIONS}
    assert by_section["lblCoverageIndication"][-1].text.endswith(
        "Bill for one unit of the MRI service."
    )
    assert by_section["lblAssociatedInformation"][-1].text.startswith("Payment will be allowed for")
