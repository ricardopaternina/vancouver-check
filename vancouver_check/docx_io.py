"""Word (.docx): read citations and the reference list, and write a renumbered copy.

Word may split "[12]" across several runs (pieces of text with their own formatting).
Each paragraph is read as one string with a map back to its <w:t> elements, so a
citation is found whatever the split, and rewritten by touching as few runs as possible.
"""
from __future__ import annotations

import re

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

from .core import (BRACKET_RE, LIST_RE, PAREN_RE, Citation, Reference, Scan,
                   is_end_title, is_refs_title, new_inner, parse_numbers, snippet)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
W_P, W_R, W_T, W_TBL, W_TR, W_TC = W + "p", W + "r", W + "t", W + "tbl", W + "tr", W + "tc"
W_SDT, W_SDTCONTENT, W_TXBX = W + "sdt", W + "sdtContent", W + "txbxContent"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
ENTRY_RE = re.compile(r"^(\s*)(?:\[(\d{1,3})\]|(\d{1,3})[.)]?)(\s+)(?=\S)")
UNITS = {"m", "cm", "mm", "km", "dm", "um", "µm", "nm", "in", "ft", "s", "kg", "g", "l", "dl", "ml"}
MANAGER_TOKENS = (
    "addin zotero", "addin en.cite", "addin en.reflist", "addin csl_citation", "addin mendeley",
    "mendeley_citation", "mendeley citation", "addin citavi", "citavi_placeholder", "addin papers2",
    "addin refworks", "addin rw.cite",
)


class CannotEdit(Exception):
    pass


class Seg:
    __slots__ = ("el", "text", "sup")

    def __init__(self, el, text, sup):
        self.el, self.text, self.sup = el, text, sup


class Para:
    """One paragraph as a string plus the segments it is made of."""

    def __init__(self, p, segs, index, in_table):
        self.p, self.segs, self.index, self.in_table = p, segs, index, in_table

    @property
    def text(self):
        return "".join(s.text for s in self.segs)

    def where(self):
        return f"paragraph {self.index}" + (" (in a table)" if self.in_table else "")


# ---------------------------------------------------------------- reading

def _walk(container, in_table=False):
    for child in container.iterchildren():
        if child.tag == W_P:
            yield child, in_table
        elif child.tag == W_TBL:
            for tr in child.iterchildren(W_TR):
                for tc in tr.iterchildren(W_TC):
                    yield from _walk(tc, True)
        elif child.tag == W_SDT:
            content = child.find(W_SDTCONTENT)
            if content is not None:
                yield from _walk(content, in_table)
        elif child.tag.startswith(W) and child.tag not in (W + "sectPr",):
            yield from _walk(child, in_table)


def _in_textbox(r, p):
    el = r.getparent()
    while el is not None and el is not p:
        if el.tag == W_TXBX:
            return True
        el = el.getparent()
    return False


def _char_styles(doc):
    """style id -> is superscript (following basedOn)."""
    raw = {}
    for st in doc.styles.element.iterchildren(W + "style"):
        sid = st.get(W + "styleId")
        va = st.find(f"{W}rPr/{W}vertAlign")
        based = st.find(W + "basedOn")
        raw[sid] = (va.get(W + "val") if va is not None else None,
                    based.get(W + "val") if based is not None else None)
    res = {}
    for sid in raw:
        seen, cur, val = set(), sid, None
        while cur in raw and cur not in seen:
            seen.add(cur)
            if raw[cur][0] is not None:
                val = raw[cur][0]
                break
            cur = raw[cur][1]
        res[sid] = val == "superscript"
    return res


def _run_sup(r, styles):
    rpr = r.find(W + "rPr")
    if rpr is not None:
        va = rpr.find(W + "vertAlign")
        if va is not None:
            return va.get(W + "val") == "superscript"
        rs = rpr.find(W + "rStyle")
        if rs is not None:
            return styles.get(rs.get(W + "val"), False)
    return False


def _segments(p, styles):
    segs = []
    for r in p.iter(W_R):
        if _in_textbox(r, p):
            continue
        sup = _run_sup(r, styles)
        for ch in r.iterchildren():
            if ch.tag == W_T:
                segs.append(Seg(ch, ch.text or "", sup))
            elif ch.tag == W + "tab":
                segs.append(Seg(None, "\t", False))
            elif ch.tag in (W + "br", W + "cr"):
                segs.append(Seg(None, "\n", False))
            elif ch.tag == W + "noBreakHyphen":
                segs.append(Seg(None, "-", False))
    return segs


def _style_info(doc):
    """paragraph style id -> (heading level or None, (numId, ilvl) or None), following basedOn."""
    raw = {}
    for st in doc.styles.element.iterchildren(W + "style"):
        if st.get(W + "type") != "paragraph":
            continue
        sid = st.get(W + "styleId")
        name_el = st.find(W + "name")
        name = (name_el.get(W + "val") if name_el is not None else sid or "").lower()
        lvl = None
        m = re.fullmatch(r"heading (\d)", name)
        if m:
            lvl = int(m[1])
        elif name == "title":
            lvl = 0
        ol = st.find(f"{W}pPr/{W}outlineLvl")
        if lvl is None and ol is not None and ol.get(W + "val") not in (None, "9"):
            lvl = int(ol.get(W + "val")) + 1
        num = None
        numpr = st.find(f"{W}pPr/{W}numPr")
        if numpr is not None:
            nid = numpr.find(W + "numId")
            il = numpr.find(W + "ilvl")
            num = (nid.get(W + "val") if nid is not None else None,
                   int(il.get(W + "val")) if il is not None else 0)
        based = st.find(W + "basedOn")
        raw[sid] = (lvl, num, based.get(W + "val") if based is not None else None, name)
    res = {}
    for sid in raw:
        lvl, num, cur, seen = raw[sid][0], raw[sid][1], raw[sid][2], {sid}
        while (lvl is None or num is None) and cur in raw and cur not in seen:
            seen.add(cur)
            lvl = lvl if lvl is not None else raw[cur][0]
            num = num if num is not None else raw[cur][1]
            cur = raw[cur][2]
        res[sid] = (lvl, num, raw[sid][3])
    return res


def _pstyle(p):
    ps = p.find(f"{W}pPr/{W}pStyle")
    return ps.get(W + "val") if ps is not None else None


def _heading_level(p, sinfo):
    ol = p.find(f"{W}pPr/{W}outlineLvl")
    if ol is not None and ol.get(W + "val") not in (None, "9"):
        return int(ol.get(W + "val")) + 1
    sid = _pstyle(p)
    return sinfo.get(sid, (None, None, ""))[0] if sid else None


def _effective_numpr(p, sinfo):
    numpr = p.find(f"{W}pPr/{W}numPr")
    sid = _pstyle(p)
    st = sinfo.get(sid, (None, None, ""))[1] if sid else None
    nid, ilvl = (st if st else (None, 0))
    if numpr is not None:
        n = numpr.find(W + "numId")
        il = numpr.find(W + "ilvl")
        if n is not None:
            nid = n.get(W + "val")
        if il is not None:
            ilvl = int(il.get(W + "val"))
    if nid in (None, "0"):
        return None
    return nid, ilvl


class Numbering:
    """Minimal simulation of Word list numbering, enough to know what number a reader sees."""

    def __init__(self, doc):
        self.num_abs, self.overrides, self.levels = {}, {}, {}
        try:
            root = doc.part.numbering_part.element
        except (NotImplementedError, KeyError, AttributeError):
            root = None
        self.root = root
        if root is None:
            return
        for an in root.iterchildren(W + "abstractNum"):
            aid = an.get(W + "abstractNumId")
            lv = {}
            for l in an.iterchildren(W + "lvl"):
                il = int(l.get(W + "ilvl"))
                st = l.find(W + "start")
                fmt = l.find(W + "numFmt")
                lv[il] = (int(st.get(W + "val")) if st is not None else 1,
                          fmt.get(W + "val") if fmt is not None else "decimal")
            self.levels[aid] = lv
        for n in root.iterchildren(W + "num"):
            nid = n.get(W + "numId")
            a = n.find(W + "abstractNumId")
            self.num_abs[nid] = a.get(W + "val") if a is not None else None
            ov = {}
            for lo in n.iterchildren(W + "lvlOverride"):
                so = lo.find(W + "startOverride")
                if so is not None:
                    ov[int(lo.get(W + "ilvl"))] = int(so.get(W + "val"))
            self.overrides[nid] = ov

    def simulate(self, paragraphs, sinfo):
        """paragraph element -> visible number (decimal lists only)."""
        counters, used, res = {}, set(), {}
        for p in paragraphs:
            np_ = _effective_numpr(p, sinfo)
            if not np_:
                continue
            nid, ilvl = np_
            aid = self.num_abs.get(nid)
            if aid is None:
                continue
            start, fmt = self.levels.get(aid, {}).get(ilvl, (1, "decimal"))
            c = counters.setdefault(aid, {})
            if nid not in used:
                used.add(nid)
                for lvl, s in self.overrides.get(nid, {}).items():
                    c[lvl] = s - 1
            c[ilvl] = c.get(ilvl, start - 1) + 1
            for deeper in [k for k in c if k > ilvl]:
                del c[deeper]
            if fmt == "decimal":
                res[p] = c[ilvl]
        return res


def _manager_fields(doc):
    texts = []
    for part in doc.part.package.parts:
        name = str(part.partname)
        if not name.startswith("/word/") or not name.endswith(".xml"):
            continue
        blob = part.blob if not hasattr(part, "element") else etree.tostring(part.element)
        try:
            root = etree.fromstring(blob)
        except etree.XMLSyntaxError:
            continue
        for it in root.iter(W + "instrText"):
            texts.append(it.text or "")
        for fs in root.iter(W + "fldSimple"):
            texts.append(fs.get(W + "instr") or "")
        for tag in root.iter(W + "tag"):
            texts.append(tag.get(W + "val") or "")
    joined = " ".join(texts).lower()
    found = [t for t in MANAGER_TOKENS if t in joined]
    native = any(t.strip().upper().startswith(("CITATION", "BIBLIOGRAPHY")) for t in texts)
    return found, native


def _hidden_citations(doc, styles):
    """Count bracket citations in footnotes, endnotes and text boxes (reported, never changed)."""
    count = 0
    for part in doc.part.package.parts:
        name = str(part.partname)
        if name in ("/word/footnotes.xml", "/word/endnotes.xml"):
            blob = part.blob if not hasattr(part, "element") else etree.tostring(part.element)
            root = etree.fromstring(blob)
            for p in root.iter(W_P):
                t = "".join(x.text or "" for x in p.iter(W_T))
                count += sum(1 for m in BRACKET_RE.finditer(t) if parse_numbers(m[1]))
    for tb in doc.element.body.iter(W_TXBX):
        for p in tb.iter(W_P):
            t = "".join(x.text or "" for x in p.iter(W_T))
            count += sum(1 for m in BRACKET_RE.finditer(t) if parse_numbers(m[1]))
    return count


def _is_toc(p, sinfo):
    sid = _pstyle(p)
    name = sinfo.get(sid, (None, None, ""))[2] if sid else ""
    return name.startswith("toc") or name.startswith("tdc") or name.startswith("table of")


def read_docx(path, custom_heading=None, parens=False, superscript=True):
    doc = Document(path)
    styles = _char_styles(doc)
    sinfo = _style_info(doc)
    scan = Scan()

    paras = []
    for k, (p, in_table) in enumerate(_walk(doc.element.body), 1):
        paras.append(Para(p, _segments(p, styles), k, in_table))

    # The reference section: the last heading-like paragraph with a reference title.
    start = None
    for i, pa in enumerate(paras):
        if not pa.in_table and is_refs_title(pa.text, custom_heading) and not _is_toc(pa.p, sinfo):
            if any(q.text.strip() for q in paras[i + 1:]):
                start = i
    end = len(paras)
    if start is not None:
        scan.refs_found = True
        scan.refs_title = paras[start].text.strip()
        lvl0 = _heading_level(paras[start].p, sinfo)
        for j in range(start + 1, len(paras)):
            q = paras[j]
            if q.in_table:
                continue
            lvl = _heading_level(q.p, sinfo)
            if (lvl is not None and (lvl0 is None or lvl <= lvl0)) or (
                    q.text.strip() and is_end_title(q.text)):
                end = j
                break
    else:
        start = len(paras)

    for i, pa in enumerate(paras):
        if start <= i < end and not pa.in_table:
            continue
        scan.citations.extend(_citations_in_para(pa, parens, superscript))

    if scan.refs_found:
        numbering = Numbering(doc)
        visible = numbering.simulate([pa.p for pa in paras], sinfo)
        _read_entries(paras[start + 1:end], visible, sinfo, scan)

    found, native = _manager_fields(doc)
    if found:
        scan.blockers.append("the document uses a reference manager (" + ", ".join(found)
                             + "): renumber it with that program instead")
    if native:
        scan.blockers.append("the document uses Word's own citation fields: renumber them in Word")
    hidden = _hidden_citations(doc, styles)
    if hidden:
        scan.warnings.append(f"{hidden} citation(s) inside footnotes, endnotes or text boxes "
                             "were not checked and are never changed.")
    return scan, doc


def _exponent(text, start, group):
    """True if a superscript number is really an exponent (10^9, m^2...)."""
    before = text[:start].rstrip()
    if not before:
        return False
    if before[-1].isdigit() or before.endswith(("×10", "x10", "X10")):
        return True
    word = re.findall(r"[A-Za-zµ]+$", before)
    return bool(word) and word[0].lower() in UNITS and group.strip() in {"2", "3", "-1", "-2", "-3"}


def _citations_in_para(pa: Para, parens, superscript):
    text = pa.text
    spans = []
    rxs = [(BRACKET_RE, "bracket")] + ([(PAREN_RE, "paren")] if parens else [])
    for rx, kind in rxs:
        for m in rx.finditer(text):
            spans.append((m.start(), m.end(), m.start(1), m.end(1), kind))
    if superscript:
        pos = 0
        groups = []
        for s in pa.segs:
            if s.sup and s.text:
                if groups and groups[-1][1] == pos:
                    groups[-1][1] = pos + len(s.text)
                else:
                    groups.append([pos, pos + len(s.text)])
            pos += len(s.text)
        for g0, g1 in groups:
            g = text[g0:g1]
            core = g.strip().strip("[]()").strip()
            if not core or not LIST_RE.fullmatch(core) or _exponent(text, g0, core):
                continue
            a = g0 + g.find(core)
            if any(not (g1 <= s[0] or g0 >= s[1]) for s in spans):
                continue
            spans.append((g0, g1, a, a + len(core), "sup"))
    spans.sort()
    out = []
    for s0, s1, a, b, kind in spans:
        raw = text[a:b]
        nums = parse_numbers(raw)
        if nums:
            out.append(Citation(nums, kind, raw, pa.where(), snippet(text, s0, s1), handle=(pa, a, b)))
    return out


def _read_entries(paras, visible, sinfo, scan: Scan):
    entries = []
    auto_seen = text_seen = False
    for pa in paras:
        if pa.in_table:
            continue
        t = pa.text
        np_ = _effective_numpr(pa.p, sinfo)
        if np_ and pa.p in visible and t.strip():
            auto_seen = True
            entries.append({"p": pa, "number": visible[pa.p], "auto": True, "span": None, "extra": []})
            continue
        m = ENTRY_RE.match(t)
        if m:
            text_seen = True
            g = 2 if m[2] else 3
            entries.append({"p": pa, "number": int(m[g]), "auto": False,
                            "span": (m.start(g), m.end(g)), "extra": []})
            continue
        if t.strip():
            if entries and (auto_seen or text_seen):
                entries[-1]["extra"].append(pa)
            else:
                entries.append({"p": pa, "number": None, "auto": False, "span": None, "extra": []})
    if not (auto_seen or text_seen):
        scan.numbered_by = "none"
        for k, e in enumerate(entries, 1):
            e["number"] = k
    else:
        scan.numbered_by = "auto" if auto_seen and not text_seen else "text"
        entries = [e for e in entries if e["number"] is not None]
    if scan.numbered_by == "auto" and entries:
        shown = [e["number"] for e in entries]
        if shown[0] != 1 and shown == list(range(shown[0], shown[0] + len(shown))):
            scan.problems.append(
                f"Word numbers the reference list {shown[0]}-{shown[-1]} instead of 1-{len(shown)}: "
                "it continues an earlier numbered list (fix restarts it at 1).")
            for k, e in enumerate(entries, 1):
                e["number"] = k
    for e in entries:
        text = " ".join([e["p"].text.strip()] + [x.text.strip() for x in e["extra"]])
        if e["span"]:
            text = ENTRY_RE.sub("", text, count=1)
        scan.references.append(Reference(e["number"], text, e["p"].where(), handle=e))


# ---------------------------------------------------------------- writing

def _replace(segs, start, end, new_text, dry=False):
    pos, first = 0, True
    for s in segs:
        s0, s1 = pos, pos + len(s.text)
        pos = s1
        if s1 <= start or s0 >= end:
            continue
        if s.el is None:
            raise CannotEdit
        if dry:
            continue
        a, b = max(start, s0) - s0, min(end, s1) - s0
        s.text = s.text[:a] + (new_text if first else "") + s.text[b:]
        first = False
        s.el.text = s.text
        s.el.set(XML_SPACE, "preserve")


def write_docx(doc, scan: Scan, mapping, dash, out_path):
    """Apply the renumbering to the open document and save it to out_path. Returns warnings."""
    warnings = []
    by_para = {}
    for c in scan.citations:
        by_para.setdefault(id(c.handle[0]), []).append(c)
    for cits in by_para.values():
        segs = cits[0].handle[0].segs
        for c in sorted(cits, key=lambda c: c.handle[1], reverse=True):
            _, a, b = c.handle
            new = new_inner(c, mapping, dash)
            if new == c.raw:
                continue
            try:
                _replace(segs, a, b, new, dry=True)
                _replace(segs, a, b, new)
            except CannotEdit:
                warnings.append(f"Could not rewrite the citation at {c.where}; please change it by hand.")

    entries = [r.handle for r in scan.references]
    if entries:
        for e in entries:
            if e["span"] and not e["auto"]:
                a, b = e["span"]
                new = str(mapping.get(e["number"], e["number"]))
                _replace(e["p"].segs, a, b, new)
        if not _reorder(doc, entries, mapping):
            warnings.append("The reference list is inside a table or content control and was not "
                            "reordered; please reorder it by hand.")
        if any(e["auto"] for e in entries):
            _restart_numbering(doc, entries, mapping)
    doc.save(out_path)
    return warnings


def _reorder(doc, entries, mapping):
    body = doc.element.body
    first = entries[0]["p"].p
    if any(e["p"].p.getparent() is not body for e in entries):
        return False
    children = list(body.iterchildren())
    idx = {id(el): k for k, el in enumerate(children)}
    starts = [idx[id(e["p"].p)] for e in entries]
    last_el = entries[-1]["extra"][-1].p if entries[-1]["extra"] else entries[-1]["p"].p
    stop = idx[id(last_el)] + 1
    blocks = []
    for k, e in enumerate(entries):
        end = starts[k + 1] if k + 1 < len(entries) else stop
        blocks.append((mapping.get(e["number"], e["number"]), children[starts[k]:end]))
    if [n for n, _ in blocks] == sorted(n for n, _ in blocks):
        return True
    for _, els in blocks:
        for el in els:
            body.remove(el)
    pos = starts[0]
    for _, els in sorted(blocks, key=lambda b: b[0]):
        for el in els:
            body.insert(pos, el)
            pos += 1
    return True


# Order of the first children of <w:pPr> in the Word schema (numPr must follow these).
_PPR_BEFORE_NUMPR = ("pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl")


def _restart_numbering(doc, entries, mapping):
    """Make Word's automatic list start at 1 for the reference list."""
    sinfo = _style_info(doc)
    numbering = Numbering(doc)
    order = sorted(entries, key=lambda e: mapping.get(e["number"], e["number"]))
    first_np = _effective_numpr(order[0]["p"].p, sinfo)
    if not first_np or numbering.root is None:
        return
    nid, _ = first_np
    aid = numbering.num_abs.get(nid)
    paras = [pa.p for pa in (e["p"] for e in entries)]
    all_p = [p for p, _ in _walk(doc.element.body)]
    vis = numbering.simulate(all_p, sinfo)
    if [vis.get(p) for p in sorted(paras, key=all_p.index)] == list(range(1, len(paras) + 1)):
        return
    new_id = str(max(int(n) for n in numbering.num_abs) + 1)
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), new_id)
    an = OxmlElement("w:abstractNumId")
    an.set(qn("w:val"), aid)
    num.append(an)
    lo = OxmlElement("w:lvlOverride")
    lo.set(qn("w:ilvl"), "0")
    so = OxmlElement("w:startOverride")
    so.set(qn("w:val"), "1")
    lo.append(so)
    num.append(lo)
    existing = list(numbering.root.iterchildren(W + "num"))
    if existing:
        existing[-1].addnext(num)
    else:
        numbering.root.append(num)
    for p in paras:
        ppr = p.find(W + "pPr")
        if ppr is None:
            ppr = OxmlElement("w:pPr")
            p.insert(0, ppr)
        numpr = ppr.find(W + "numPr")
        if numpr is None:
            numpr = OxmlElement("w:numPr")
            before = [ch for ch in ppr.iterchildren()
                      if ch.tag in {W + t for t in _PPR_BEFORE_NUMPR}]
            if before:
                before[-1].addnext(numpr)
            else:
                ppr.insert(0, numpr)
        il = numpr.find(W + "ilvl")
        if il is None:
            il = OxmlElement("w:ilvl")
            il.set(qn("w:val"), "0")
            numpr.insert(0, il)
        n = numpr.find(W + "numId")
        if n is None:
            n = OxmlElement("w:numId")
            numpr.append(n)
        n.set(qn("w:val"), new_id)
