"""PDFs in tests/data were exported with Word from the documents in fixtures.py
(make_pdf_fixtures.ps1)."""
from pathlib import Path

from vancouver_check.cli import main
from vancouver_check.core import analyse
from vancouver_check.pdf_io import read_pdf

DATA = Path(__file__).resolve().parent / "data"


def test_basic_pdf():
    scan = read_pdf(DATA / "basic.pdf")
    an = analyse(scan)
    assert an.n_refs == 10 and an.n_places == 7
    assert an.order == [3, 1, 4, 5, 6, 2, 8, 7, 9]
    assert any(c.kind == "sup" and c.numbers == [2] for c in scan.citations)
    assert all(c.where.startswith("page ") for c in scan.citations)
    assert any("Not in order" in p and "page 1" in p for p in an.problems)


def test_missing_reference_pdf():
    an = analyse(read_pdf(DATA / "missing_reference.pdf"))
    assert any("missing from the reference list: 12 (page 1)" in p for p in an.problems)


def test_continued_list_pdf_shows_visible_numbers():
    an = analyse(read_pdf(DATA / "continued_list.pdf"))
    assert any("Cited but missing from the reference list: 1 (page 1), 2 (page 1), 3 (page 1)" in p
               for p in an.problems)


def test_clean_pdf_and_no_fix(capsys):
    assert main(["check", str(DATA / "clean.pdf")]) == 0
    assert main(["fix", str(DATA / "clean.pdf")]) == 1
    assert "never rewritten" in capsys.readouterr().out
