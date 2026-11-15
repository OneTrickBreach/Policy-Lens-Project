"""TF-IDF (classical rows, shared): small cases checkable by hand."""

import math

import pytest

from policylens.classical import tfidf


def test_ngrams_and_tokens():
    assert tfidf.tokens("Back-pain, 6 WEEKS.") == ["back", "pain", "6", "weeks"]
    assert tfidf.ngrams("a b c", 2) == ["a", "b", "c", "a b", "b c"]


def test_idf_is_smoothed_and_rows_are_unit_length():
    t = tfidf.TfIdf.fit(["back pain", "leg pain", "back stiffness"], 1, min_df=1)
    # "pain" is in 2 of 3 documents: ln(4/3) + 1; "leg" in 1: ln(4/2) + 1
    assert t.idf[t.vocab["pain"]] == pytest.approx(math.log(4 / 3) + 1)
    assert t.idf[t.vocab["leg"]] == pytest.approx(math.log(2) + 1)
    m = t.transform(["leg pain", "zzz"])
    assert m[0] @ m[0] == pytest.approx(1.0) and not m[1].any()
    ratio = m[0, t.vocab["leg"]] / m[0, t.vocab["pain"]]
    assert ratio == pytest.approx((math.log(2) + 1) / (math.log(4 / 3) + 1))


def test_min_df_and_max_features_keep_the_most_frequent():
    t = tfidf.TfIdf.fit(["a b", "a c", "a b d"], 1, min_df=2)
    assert set(t.vocab) == {"a", "b"}
    assert set(tfidf.TfIdf.fit(["a b", "a c", "a b d"], 1, max_features=1, min_df=1).vocab) == {"a"}


def test_round_trip():
    t = tfidf.TfIdf.fit(["back pain", "leg pain"], 2, min_df=1)
    back = tfidf.TfIdf.from_json(t.to_json())
    assert (
        back.vocab == t.vocab
        and (back.transform(["back pain"]) == t.transform(["back pain"])).all()
    )
