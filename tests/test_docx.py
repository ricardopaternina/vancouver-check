import hashlib

import fixtures
import pytest
from docx import Document

from vancouver_check.cli import main
from vancouver_check.core import analyse
from vancouver_check.docx_io import read_docx


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _paras(path):
    return [p.text for p in Document(path).paragraphs]


@pytest.mark.parametrize("numbered", ["text", "auto"])
def test_basic_fix(tmp_path, numbered):
    src = fixtures.basic(tmp_path / "b.docx", refs_numbered=numbered)
    before = _sha(src)
    assert main(["fix", str(src)]) == 0
    assert _sha(src) == before
    out = tmp_path / "b_vancouver.docx"
    texts = _paras(out)
    assert "Quality varies between endoscopists [1]." in texts
    assert "Several factors were described [2–5] and preparation matters6." in texts
    assert "Results are not uniform [4,7]." in texts
    assert "We followed a guideline [9] and the protocol above [1]." in texts
    assert Document(out).tables[0].cell(0, 1).text == "Reported in [8]"
    refs = texts[texts.index("References") + 1:]
    if numbered == "text":
        assert refs[0].startswith("1. Example C.") and refs[5].startswith("6. Example B.")
        assert refs[9].startswith("10. Example J.")
    else:
        assert refs[0].startswith("Example C.") and refs[5].startswith("Example B.")
    assert analyse(read_docx(out)[0]).problems == ["In the reference list but never cited: 10 "
                                                   "(fix keeps them at the end of the list)"]


def test_run_formatting_kept(tmp_path):
    src = fixtures.basic(tmp_path / "b.docx")
    main(["fix", str(src)])
    doc = Document(tmp_path / "b_vancouver.docx")
    p = next(p for p in doc.paragraphs if p.text.startswith("Several"))
    sup = [r.text for r in p.runs if r.font.superscript]
    assert sup == ["6"]
    p = next(p for p in doc.paragraphs if p.text.startswith("We followed"))
    assert [r.text for r in p.runs if r.bold] == ["1"]


def test_idempotent(tmp_path):
    src = fixtures.basic(tmp_path / "b.docx")
    main(["fix", str(src)])
    out = tmp_path / "b_vancouver.docx"
    assert main(["fix", str(out), "--out", str(tmp_path / "again.docx")]) == 0
    assert not (tmp_path / "again.docx").exists()


def test_continued_list_restarts_at_1(tmp_path):
    src = fixtures.continued_list(tmp_path / "c.docx")
    an = analyse(read_docx(src)[0])
    assert "4-13 instead of 1-10" in an.problems[0]
    assert main(["fix", str(src)]) == 0
    scan, _ = read_docx(tmp_path / "c_vancouver.docx")
    assert [r.number for r in scan.references] == list(range(1, 11)) and not scan.problems
    # The list in Methods keeps its own numbering.
    assert analyse(scan).clean


@pytest.mark.parametrize("manager", sorted(fixtures.MANAGER_FIELDS))
def test_refuses_reference_manager(tmp_path, manager):
    src = fixtures.with_zotero(tmp_path / "z.docx", manager)
    assert read_docx(src)[0].blockers
    assert main(["fix", str(src)]) == 1
    assert not (tmp_path / "z_vancouver.docx").exists()


def test_refuses_mendeley_cite_add_in(tmp_path):
    src = fixtures.with_mendeley_cite(tmp_path / "m.docx")
    assert any("mendeley" in b for b in read_docx(src)[0].blockers)
    assert main(["fix", str(src)]) == 1


def test_footnote_citations_are_reported(tmp_path):
    src = fixtures.with_footnote(tmp_path / "f.docx")
    scan, _ = read_docx(src)
    assert [c.numbers for c in scan.citations] == [[1]]
    assert any("1 citation(s) inside footnotes" in w for w in scan.warnings)


def test_identical_references_noted(tmp_path):
    src = fixtures.duplicate_references(tmp_path / "d.docx")
    an = analyse(read_docx(src)[0])
    assert "References 1 and 2 look identical." in an.warnings


def test_refuses_missing_reference(tmp_path):
    src = fixtures.missing_reference(tmp_path / "m.docx")
    assert main(["check", str(src)]) == 1
    assert main(["fix", str(src)]) == 1
    assert not (tmp_path / "m_vancouver.docx").exists()


def test_exponents_and_textbox(tmp_path):
    src = fixtures.exponents_and_textbox(tmp_path / "e.docx")
    scan, _ = read_docx(src)
    assert [c.numbers for c in scan.citations] == [[1], [2]]
    assert any("text boxes" in w for w in scan.warnings)


def test_clean_exit_codes(tmp_path):
    src = fixtures.clean(tmp_path / "ok.docx")
    assert main(["check", str(src)]) == 0
    assert main(["fix", str(src)]) == 0
    assert not (tmp_path / "ok_vancouver.docx").exists()


def test_no_superscript_option(tmp_path):
    src = fixtures.basic(tmp_path / "b.docx")
    scan, _ = read_docx(src, superscript=False)
    assert all(c.kind != "sup" for c in scan.citations)


def test_unsupported_and_missing(tmp_path):
    (tmp_path / "x.txt").write_text("hi")
    assert main(["check", str(tmp_path / "x.txt")]) == 2
    assert main(["check", str(tmp_path / "nope.docx")]) == 2
