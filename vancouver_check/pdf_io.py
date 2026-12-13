"""PDF: read-only check. A PDF is the final layout, so it is never rewritten."""
from __future__ import annotations

import re
import statistics

from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTChar, LTTextContainer, LTTextLine

from .core import (BRACKET_RE, LIST_RE, PAREN_RE, Citation, Reference, Scan,
                   is_end_title, is_refs_title, parse_numbers, snippet)

ENTRY_RE = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})[.)])\s+(?=\S)")


class Line:
    __slots__ = ("page", "box", "text", "sup")

    def __init__(self, page, box, text, sup):
        self.page, self.box, self.text, self.sup = page, box, text, sup


def _lines(path):
    lines = []
    for page_no, layout in enumerate(extract_pages(str(path), laparams=LAParams()), 1):
        for b, el in enumerate(layout):
            if not isinstance(el, LTTextContainer):
                continue
            for line in el:
                if not isinstance(line, LTTextLine):
                    continue
                chars = [c for c in line if isinstance(c, LTChar)]
                if not chars:
                    continue
                size = statistics.median(c.size for c in chars)
                base = statistics.median(c.y0 for c in chars if c.size >= 0.9 * size)
                text, sup = [], []
                for item in line:
                    t = item.get_text()
                    if t == "\n":
                        continue
                    is_sup = (isinstance(item, LTChar) and item.size <= 0.85 * size
                              and item.y0 > base + 0.2 * size)
                    text.append(t)
                    sup.extend([is_sup] * len(t))
                lines.append(Line(page_no, (page_no, b), "".join(text), sup))
    return lines


def read_pdf(path, custom_heading=None, parens=False, superscript=True):
    scan = Scan()
    lines = _lines(path)
    start = None
    for i, ln in enumerate(lines):
        if is_refs_title(ln.text, custom_heading) and any(x.text.strip() for x in lines[i + 1:]):
            start = i
    end = len(lines)
    if start is not None:
        scan.refs_found = True
        scan.refs_title = lines[start].text.strip()
        for j in range(start + 1, len(lines)):
            if is_end_title(lines[j].text):
                end = j
                break
    else:
        start = end = len(lines)

    # Body: lines outside the reference section, joined per text box.
    boxes, order = {}, []
    for i, ln in enumerate(lines):
        if start <= i < end:
            continue
        if ln.box not in boxes:
            boxes[ln.box] = ([], [])
            order.append(ln.box)
        t, s = boxes[ln.box]
        if t:
            t.append(" ")
            s.append(False)
        t.append(ln.text)
        s.extend(ln.sup)
    for key in order:
        t, s = boxes[key]
        text = "".join(t)
        scan.citations.extend(_citations(text, s, key[0], parens, superscript))

    if scan.refs_found:
        entries = []
        for ln in lines[start + 1:end]:
            m = ENTRY_RE.match(ln.text)
            if m:
                entries.append([int(m[1] or m[2]), ENTRY_RE.sub("", ln.text, count=1), ln.page])
            elif entries and ln.text.strip():
                entries[-1][1] += " " + ln.text.strip()
        if not entries:
            scan.numbered_by = "none"
        for num, text, page in entries:
            scan.references.append(Reference(num, text.strip(), f"page {page}"))
    return scan


def _citations(text, sup, page, parens, superscript):
    spans = []
    rxs = [(BRACKET_RE, "bracket")] + ([(PAREN_RE, "paren")] if parens else [])
    for rx, kind in rxs:
        for m in rx.finditer(text):
            spans.append((m.start(), m.end(), m.start(1), m.end(1), kind))
    if superscript:
        i = 0
        while i < len(text):
            if sup[i]:
                j = i
                while j < len(text) and sup[j]:
                    j += 1
                g = text[i:j]
                core = g.strip().strip("[]()").strip()
                before = text[:i].rstrip()
                exponent = bool(before) and before[-1].isdigit()
                if core and LIST_RE.fullmatch(core) and not exponent and \
                        not any(not (j <= s[0] or i >= s[1]) for s in spans):
                    a = i + g.find(core)
                    spans.append((i, j, a, a + len(core), "sup"))
                i = j
            else:
                i += 1
    spans.sort()
    out = []
    for s0, s1, a, b, kind in spans:
        nums = parse_numbers(text[a:b])
        if nums:
            out.append(Citation(nums, kind, text[a:b], f"page {page}", snippet(text, s0, s1)))
    return out
