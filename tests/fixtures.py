"""Synthetic test manuscripts (no real text, no real references)."""
from __future__ import annotations

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

REFS = [f"Example {chr(65 + i)}. Example article number {i + 1}. Example J Med. 20{10 + i};{i + 1}:1-9."
        for i in range(10)]


def _runs(p, *pieces):
    """pieces: str or (str, 'sup'|'bold')."""
    for piece in pieces:
        if isinstance(piece, tuple):
            text, fmt = piece
            r = p.add_run(text)
            if fmt == "sup":
                r.font.superscript = True
            elif fmt == "bold":
                r.bold = True
        else:
            p.add_run(piece)
    return p


def basic(path, refs_numbered="text", n_refs=10):
    """Out-of-order citations, one split across runs, a superscript one, one in a table."""
    d = Document()
    d.add_heading("Example manuscript", 0)
    d.add_heading("Introduction", 1)
    _runs(d.add_paragraph(), "Quality varies between endoscopists ", "[", "3", "]", ".")
    _runs(d.add_paragraph(), "Several factors were described [1, 4", "–", "6] and preparation matters",
          ("2", "sup"), ".")
    _runs(d.add_paragraph(), "Results are not uniform [5,8].")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "Detection rate"
    t.cell(0, 1).text = "Reported in [7]"
    _runs(d.add_paragraph(), "We followed a guideline [9] and the protocol above [", ("3", "bold"), "].")
    d.add_heading("References", 1)
    for i, ref in enumerate(REFS[:n_refs], 1):
        if refs_numbered == "text":
            d.add_paragraph(f"{i}. {ref}")
        else:
            d.add_paragraph(ref, style="List Number")
    d.save(path)
    return path


def continued_list(path):
    """Reference list in Word's automatic numbering that continues an earlier list (shows 4-13)."""
    d = Document()
    d.add_heading("Methods", 1)
    for step in ("First step", "Second step", "Third step"):
        d.add_paragraph(step, style="List Number")
    _runs(d.add_paragraph(), "Text citing [1] and then [2-4] and later [5,6,7,8,9,10].")
    d.add_heading("References", 1)
    for ref in REFS:
        d.add_paragraph(ref, style="List Number")
    d.save(path)
    return path


MANAGER_FIELDS = {
    "zotero": ' ADDIN ZOTERO_ITEM CSL_CITATION {"citationID":"x"} ',
    "mendeley": ' ADDIN CSL_CITATION {"citationItems":[]} ',
    "endnote": " ADDIN EN.CITE &lt;EndNote&gt;&lt;Cite&gt;&lt;/Cite&gt;&lt;/EndNote&gt; ",
    "citavi": " ADDIN CITAVI.PLACEHOLDER 1a2b ",
    "word": " CITATION Exa20 \\l 1033 ",
}


def with_zotero(path, manager="zotero"):
    d = Document()
    p = d.add_paragraph("A sentence with a managed citation ")
    p._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:fldChar w:fldCharType="begin"/></w:r>'))
    p._p.append(parse_xml(
        f'<w:r {nsdecls("w")}><w:instrText xml:space="preserve">{MANAGER_FIELDS[manager]}'
        '</w:instrText></w:r>'))
    p._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:fldChar w:fldCharType="separate"/></w:r>'))
    p._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:t>[2]</w:t></w:r>'))
    p._p.append(parse_xml(f'<w:r {nsdecls("w")}><w:fldChar w:fldCharType="end"/></w:r>'))
    d.add_paragraph("and another one [1].")
    d.add_heading("References", 1)
    for i, ref in enumerate(REFS[:2], 1):
        d.add_paragraph(f"{i}. {ref}")
    d.save(path)
    return path


def exponents_and_textbox(path):
    """Superscripts that are exponents, plus a citation inside a text box."""
    d = Document()
    _runs(d.add_paragraph(), "Platelets 150 x 10", ("9", "sup"), "/L and an area of 2 m", ("2", "sup"),
          " were reported", ("1", "sup"), ".")
    p = d.add_paragraph("Figure note ")
    p._p.append(parse_xml(
        '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:v="urn:schemas-microsoft-com:vml"><w:pict><v:shape><v:textbox><w:txbxContent>'
        '<w:p><w:r><w:t>Box citing [2]</w:t></w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>'))
    d.add_paragraph("Second citation [2].")
    d.add_heading("References", 1)
    for i, ref in enumerate(REFS[:2], 1):
        d.add_paragraph(f"{i}. {ref}")
    d.save(path)
    return path


def with_mendeley_cite(path):
    """Mendeley Cite (the Word add-in) wraps each citation in a content control with this tag."""
    d = Document()
    p = d.add_paragraph("Managed by the add-in ")
    p._p.append(parse_xml(
        f'<w:sdt {nsdecls("w")}><w:sdtPr><w:tag w:val="MENDELEY_CITATION_v3_abc"/></w:sdtPr>'
        '<w:sdtContent><w:r><w:t>[1]</w:t></w:r></w:sdtContent></w:sdt>'))
    d.add_heading("References", 1)
    d.add_paragraph(f"1. {REFS[0]}")
    d.save(path)
    return path


def with_footnote(path):
    """A citation inside a footnote (python-docx cannot write footnotes, so the part is added by hand)."""
    import shutil
    import zipfile
    tmp = str(path) + ".tmp"
    d = Document()
    d.add_paragraph("Body citation [1].")
    d.add_heading("References", 1)
    d.add_paragraph(f"1. {REFS[0]}")
    d.add_paragraph(f"2. {REFS[1]}")
    d.save(tmp)
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    foot = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:footnotes xmlns:w="{w}">'
            '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
            '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/>'
            '</w:r></w:p></w:footnote><w:footnote w:id="1"><w:p><w:r><w:t>See also [2].</w:t></w:r></w:p>'
            '</w:footnote></w:footnotes>')
    with zipfile.ZipFile(tmp) as src, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(b"</Types>", b'<Override PartName="/word/footnotes.xml" ContentType='
                                    b'"application/vnd.openxmlformats-officedocument.wordprocessingml.'
                                    b'footnotes+xml"/></Types>')
            elif item.filename == "word/_rels/document.xml.rels":
                data = data.replace(b"</Relationships>", b'<Relationship Id="rIdFoot1" Type="http://'
                                    b'schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"'
                                    b' Target="footnotes.xml"/></Relationships>')
            dst.writestr(item, data)
        dst.writestr("word/footnotes.xml", foot)
    shutil.os.remove(tmp)
    return path


def duplicate_references(path):
    d = Document()
    d.add_paragraph("First [1] and second [2].")
    d.add_heading("References", 1)
    d.add_paragraph(f"1. {REFS[0]}")
    d.add_paragraph(f"2. {REFS[0]}")
    d.save(path)
    return path


def missing_reference(path):
    d = Document()
    d.add_paragraph("Cites [1] and [12].")
    d.add_heading("References", 1)
    d.add_paragraph(f"1. {REFS[0]}")
    d.save(path)
    return path


def clean(path):
    d = Document()
    d.add_paragraph("First [1], then [2,3] and finally [4].")
    d.add_heading("References", 1)
    for i, ref in enumerate(REFS[:4], 1):
        d.add_paragraph(f"{i}. {ref}")
    d.save(path)
    return path


ALL = {
    "basic": basic,
    "continued_list": continued_list,
    "with_zotero": with_zotero,
    "exponents_and_textbox": exponents_and_textbox,
    "missing_reference": missing_reference,
    "clean": clean,
}
