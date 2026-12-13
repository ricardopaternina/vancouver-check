import pytest

from vancouver_check.core import (BRACKET_RE, Citation, Reference, Scan, analyse, format_numbers,
                                  is_refs_title, new_inner, parse_numbers)


@pytest.mark.parametrize("text,expected", [
    ("[1]", [1]), ("[1,2]", [1, 2]), ("[1, 2]", [1, 2]), ("[1-3]", [1, 2, 3]),
    ("[1–3]", [1, 2, 3]), ("[1,3–5]", [1, 3, 4, 5]), ("[2; 4]", [2, 4]),
])
def test_citation_forms(text, expected):
    m = BRACKET_RE.search(text)
    assert m and parse_numbers(m[1]) == expected


@pytest.mark.parametrize("text", ["[2019]", "[0]", "[5-2]", "[1-200]", "[a]", "[1,]", "[ ]"])
def test_not_citations(text):
    m = BRACKET_RE.search(text)
    assert m is None or parse_numbers(m[1]) is None


def test_format_numbers():
    assert format_numbers([5, 3, 4, 1]) == "1,3–5"
    assert format_numbers([1, 2]) == "1,2"
    assert format_numbers([2, 2, 3, 4], ", ", "-") == "2-4"


@pytest.mark.parametrize("title", ["References", "12. Referencias bibliográficas", "BIBLIOGRAPHY",
                                   "Referències", "Bibliografía:", "**References**", "IV. References"])
def test_titles(title):
    assert is_refs_title(title)


def test_custom_title():
    assert is_refs_title("Sources used", "Sources used")
    assert not is_refs_title("Introduction")


def _scan(cites, refs):
    s = Scan(refs_found=True)
    s.citations = [Citation(c, "bracket", ",".join(map(str, c)), f"line {i}", "") for i, c in enumerate(cites)]
    s.references = [Reference(n, f"Reference text number {n} long enough", "") for n in refs]
    return s


def test_analysis_order_and_mapping():
    an = analyse(_scan([[3], [1, 2], [3]], [1, 2, 3]))
    assert an.order == [3, 1, 2]
    assert an.mapping == {3: 1, 1: 2, 2: 3}
    assert any("Not in order" in p for p in an.problems)


def test_analysis_missing_uncited_gaps_dupes():
    an = analyse(_scan([[1], [5]], [1, 2, 2, 4]))
    text = " ".join(an.problems)
    assert "missing from the reference list: 5" in text
    assert "never cited: 2, 2, 4" in text
    assert "Duplicate numbers" in text and "Numbers missing from the reference list: 3" in text
    assert an.fix_blockers


def test_clean():
    an = analyse(_scan([[1], [2, 3]], [1, 2, 3]))
    assert an.clean and not an.fix_blockers


def test_new_inner_keeps_separator():
    c = Citation([4, 1], "bracket", "4, 1", "", "")
    assert new_inner(c, {4: 2, 1: 1}) == "1, 2"
