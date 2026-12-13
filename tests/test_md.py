from pathlib import Path

from vancouver_check.cli import main
from vancouver_check.core import analyse
from vancouver_check.md_io import read_md

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sample_manuscript.md"


def test_read_example():
    scan, _ = read_md(EXAMPLE.read_text(encoding="utf-8"))
    an = analyse(scan)
    assert scan.refs_found and an.n_refs == 10
    assert an.order == [3, 1, 4, 5, 6, 2, 7, 8, 9]
    assert any(c.kind == "sup" for c in scan.citations)


def test_superscript_forms():
    scan, _ = read_md("A<sup>2</sup> b^1^ c [3]\n\n# References\n\n1. a\n2. b\n3. c\n")
    assert [c.numbers for c in scan.citations] == [[2], [1], [3]]


def test_links_and_code_are_ignored():
    text = ("See [1](http://x) and [2]: def\n```\n[3]\n```\nReal [1].\n\n## References\n\n1. a\n")
    scan, _ = read_md(text)
    assert [c.numbers for c in scan.citations] == [[1]]


def test_parens_only_on_request():
    text = "Cited (1).\n\n# References\n\n1. a\n"
    assert not read_md(text)[0].citations
    assert read_md(text, parens=True)[0].citations[0].numbers == [1]


def test_fix_example(tmp_path):
    src = tmp_path / "m.md"
    src.write_bytes(EXAMPLE.read_bytes())
    before = src.read_bytes()
    assert main(["fix", str(src)]) == 0
    assert src.read_bytes() == before
    out = (tmp_path / "m_vancouver.md").read_text(encoding="utf-8")
    assert "endoscopists [1]" in out and "described [2–5]" in out
    assert "help<sup>7</sup>" in out and "uniform [4,8]" in out
    refs = out.split("## References")[1].split("\n")
    assert refs[2].startswith("1. Example D") and refs[11].startswith("10. Example L")
    # Idempotent: a second fix finds nothing to change.
    assert main(["fix", str(tmp_path / "m_vancouver.md"), "--out", str(tmp_path / "again.md")]) == 0
    assert not (tmp_path / "again.md").exists()


def test_hyphen_option(tmp_path):
    src = tmp_path / "h.md"
    src.write_text("A [2,3,4] b [1].\n\n# References\n\n1. a\n2. b\n3. c\n4. d\n", encoding="utf-8")
    main(["fix", str(src), "--dash", "hyphen"])
    assert "A [1-3] b [4]." in (tmp_path / "h_vancouver.md").read_text(encoding="utf-8")


def test_bracket_numbered_list(tmp_path):
    src = tmp_path / "b.md"
    src.write_text("A [2] b [1].\n\n# References\n\n[1] first\n[2] second\n", encoding="utf-8")
    main(["fix", str(src)])
    out = (tmp_path / "b_vancouver.md").read_text(encoding="utf-8")
    assert "[1] second\n[2] first" in out and "A [1] b [2]." in out
