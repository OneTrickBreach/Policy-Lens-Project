"""An EditMap carries a span exactly, or refuses it (PLAN.md §7.1, D-016)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from policylens.text.edits import EditMap, Insert, Keep, Unmappable

OLD = "Alpha one.\n\nBeta two.\n\nGamma three.\n"


def test_kept_text_maps_to_the_same_quote_and_inserts_map_to_nothing():
    m = EditMap.build(OLD, [Keep(12, 21), Insert("\n\n"), Keep(0, 10), Keep(21, len(OLD))])
    assert m.new == "Beta two.\n\nAlpha one.\n\nGamma three.\n"
    for quote in ("Alpha one.", "Beta two.", "Gamma three."):
        s = OLD.index(quote)
        a, b = m.span(s, s + len(quote))
        assert m.new[a:b] == quote
    assert m.old_of_new[9:11] == (-1, -1) and m.changed


def test_an_edit_inside_a_span_keeps_it_whole():
    s = OLD.index("Beta two.")
    m = EditMap.build(OLD, [Keep(0, s + 2), Insert("et"), Keep(s + 4, len(OLD))])  # Beta -> Beet
    a, b = m.span(s, s + len("Beta two."))
    assert m.new[a:b] == "Beet two."
    m = EditMap.build(OLD, [Keep(0, s + 2), Keep(s + 3, len(OLD))])  # a letter dropped
    a, b = m.span(s, s + len("Beta two."))
    assert m.new[a:b] == "Bea two."


def test_a_span_is_refused_when_an_end_is_edited_or_its_text_is_split():
    s = OLD.index("Beta")
    first_edited = EditMap.build(OLD, [Keep(0, s), Insert("b"), Keep(s + 1, len(OLD))])
    with pytest.raises(Unmappable, match="first or last"):
        first_edited.span(s, s + 4)
    swapped = EditMap.build(OLD, [Keep(12, len(OLD)), Keep(0, 12)])
    with pytest.raises(Unmappable, match="moved apart"):
        swapped.span(0, 21)  # "Alpha one.\n\nBeta two." with its halves swapped
    wedged = EditMap.build(OLD, [Keep(0, 5), Keep(12, 21), Keep(5, 12), Keep(21, len(OLD))])
    with pytest.raises(Unmappable, match="isn't its own"):
        wedged.span(0, 10)  # "Alpha one." with "Beta two." moved inside it


def test_pieces_must_fit_and_never_keep_a_character_twice():
    with pytest.raises(ValueError, match="outside"):
        EditMap.build(OLD, [Keep(0, len(OLD) + 1)])
    with pytest.raises(ValueError, match="kept twice"):
        EditMap.build(OLD, [Keep(0, 5), Keep(3, 8)])
    with pytest.raises(ValueError, match="outside"):
        EditMap.identity(OLD).span(0, len(OLD) + 1)
    assert not EditMap.identity(OLD).changed


@st.composite
def _edits(draw):
    """A text cut into pieces, shuffled, with insertions between them."""
    text = draw(st.text(alphabet="ab \n.", min_size=1, max_size=60))
    cuts = sorted(set(draw(st.lists(st.integers(0, len(text)), max_size=6))) | {0, len(text)})
    keeps = [Keep(a, b) for a, b in zip(cuts, cuts[1:], strict=False) if b > a]
    keeps = draw(st.permutations(keeps))
    pieces = []
    for k in keeps:
        pieces += [Insert(draw(st.text(alphabet="xy", max_size=3))), k]
    return text, pieces


@given(_edits(), st.data())
def test_every_kept_character_and_every_span_inside_one_piece_maps_exactly(edits, data):
    text, pieces = edits
    m = EditMap.build(text, pieces)
    for i, j in enumerate(m.new_of_old):
        assert j >= 0 and m.new[j] == text[i]  # every piece above is kept somewhere
    keep = data.draw(st.sampled_from([p for p in pieces if isinstance(p, Keep)]))
    s = data.draw(st.integers(keep.start, keep.end - 1))
    e = data.draw(st.integers(s + 1, keep.end))
    a, b = m.span(s, e)
    assert m.new[a:b] == text[s:e]
