"""Markdown: read citations and the reference list, and write a renumbered copy."""
from __future__ import annotations

import re

from .core import (BRACKET_RE, LIST_RE, PAREN_RE, Citation, Reference, Scan,
                   is_end_title, is_refs_title, new_inner, parse_numbers, snippet)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
SUP_HTML_RE = re.compile(r"<sup>([^<]{1,40})</sup>", re.I)
SUP_CARET_RE = re.compile(r"\^([^\^\s][^\^]{0,39})\^")
ENTRY_RE = re.compile(r"^(\s*)(?:\[(\d{1,3})\]|(\d{1,3})([.)]))(\s+)(?=\S)")
BULLET_RE = re.compile(r"^\s*[-*+]\s+(?=\S)")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def _lines(text: str) -> list[str]:
    return text.splitlines(keepends=True)


def _find_section(lines: list[str], custom: str | None):
    """Return (start, end, title) of the reference section (line indices, start = heading)."""
    in_fence = False
    headings = []
    for i, line in enumerate(lines):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line.rstrip("\r\n"))
        if m:
            headings.append((i, len(m[1]), m[2]))
    cands = [h for h in headings if is_refs_title(h[2], custom)]
    if not cands:
        # A bold line on its own ("**References**") also counts as a heading.
        for i, line in enumerate(lines):
            s = line.strip()
            if s.startswith("**") and s.endswith("**") and is_refs_title(s, custom):
                cands.append((i, 7, s.strip("*")))
    if not cands:
        return None
    start, level, title = cands[-1]
    end = len(lines)
    for i, lvl, t in headings:
        if i > start and (lvl <= level or is_end_title(t)):
            end = i
            break
    return start, end, title


def read_md(text: str, custom_heading: str | None = None, parens: bool = False,
            superscript: bool = True) -> tuple[Scan, list[str]]:
    lines = _lines(text)
    scan = Scan()
    sec = _find_section(lines, custom_heading)
    if sec:
        start, end, title = sec
        scan.refs_found = True
        scan.refs_title = title
    else:
        start = end = len(lines)

    in_fence = False
    for i, line in enumerate(lines):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence or start <= i < end:
            continue
        for c in _citations_in_line(line, i, parens, superscript):
            scan.citations.append(c)

    if sec:
        _read_entries(lines, start, end, scan)
    return scan, lines


def _citations_in_line(line: str, i: int, parens: bool, superscript: bool):
    spans = []   # (start, end, inner_start, inner_end, kind)
    if superscript:
        for rx in (SUP_HTML_RE, SUP_CARET_RE):
            for m in rx.finditer(line):
                inner = m[1]
                core = inner.strip().strip("[]()")
                if LIST_RE.fullmatch(core):
                    off = m.start(1) + inner.find(core)
                    spans.append((m.start(), m.end(), off, off + len(core), "sup"))
    rxs = [(BRACKET_RE, "bracket")] + ([(PAREN_RE, "paren")] if parens else [])
    for rx, kind in rxs:
        for m in rx.finditer(line):
            after = line[m.end():m.end() + 1]
            if kind == "bracket" and after in ("(", ":"):     # markdown link or link definition
                continue
            spans.append((m.start(), m.end(), m.start(1), m.end(1), kind))
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    kept, last_end = [], -1
    for s in spans:
        if s[0] >= last_end:
            kept.append(s)
            last_end = s[1]
    for s0, s1, a, b, kind in kept:
        raw = line[a:b]
        nums = parse_numbers(raw)
        if nums:
            yield Citation(nums, kind, raw, f"line {i + 1}", snippet(line, s0, s1), handle=(i, a, b))


def _read_entries(lines, start, end, scan: Scan):
    entries = []      # dicts: first line index, lines, number, num span
    has_numbers = False
    for i in range(start + 1, end):
        line = lines[i]
        m = ENTRY_RE.match(line)
        if m:
            has_numbers = True
            num = int(m[2] or m[3])
            g = 2 if m[2] else 3
            entries.append({"first": i, "lines": [i], "number": num, "span": (m.start(g), m.end(g))})
            continue
        if BULLET_RE.match(line):
            entries.append({"first": i, "lines": [i], "number": None, "span": None})
            continue
        if line.strip() and entries:
            entries[-1]["lines"].append(i)
        elif line.strip() and not entries and has_numbers is False and not line.lstrip().startswith("#"):
            pass   # text before the first entry is left alone
    if not has_numbers:
        scan.numbered_by = "none"
        for k, e in enumerate(entries, 1):
            e["number"] = k
    for e in entries:
        text = " ".join(lines[j].strip() for j in e["lines"])
        text = ENTRY_RE.sub("", text, count=1) if e["span"] else re.sub(r"^[-*+]\s+", "", text)
        scan.references.append(Reference(e["number"], text, f"line {e['first'] + 1}", handle=e))


def write_md(lines: list[str], scan: Scan, mapping: dict[int, int], dash: str) -> str:
    """Return the renumbered document as text."""
    out = list(lines)
    by_line: dict[int, list[Citation]] = {}
    for c in scan.citations:
        by_line.setdefault(c.handle[0], []).append(c)
    for i, cits in by_line.items():
        line = out[i]
        for c in sorted(cits, key=lambda c: c.handle[1], reverse=True):
            _, a, b = c.handle
            line = line[:a] + new_inner(c, mapping, dash) + line[b:]
        out[i] = line

    if scan.references:
        entries = [r.handle for r in scan.references]
        first = entries[0]["first"]
        last_line = max(entries[-1]["lines"])
        # Blocks: each entry with the blank lines that follow it.
        blocks = []
        for k, e in enumerate(entries):
            stop = entries[k + 1]["first"] if k + 1 < len(entries) else last_line + 1
            block = [out[j] for j in range(e["first"], stop)]
            if e["span"] is not None and scan.numbered_by == "text":
                a, b = e["span"]
                new = str(mapping.get(e["number"], e["number"]))
                block[0] = block[0][:a] + new + block[0][b:]
            blocks.append((mapping.get(e["number"], e["number"]), block))
        # Trailing blank lines belong between entries, not to a particular one.
        sep = _trailing_blanks(blocks[0][1]) if len(blocks) > 1 else []
        cleaned = [(n, _strip_trailing_blanks(b)) for n, b in blocks]
        cleaned.sort(key=lambda x: x[0])
        new_section = []
        for k, (_, b) in enumerate(cleaned):
            if b and not b[-1].endswith("\n"):
                b[-1] += "\n"
            new_section.extend(b)
            if k + 1 < len(cleaned):
                new_section.extend(sep)
        out[first:last_line + 1] = new_section
    return "".join(out)


def _trailing_blanks(block):
    res = []
    for line in reversed(block):
        if line.strip():
            break
        res.append(line)
    return res


def _strip_trailing_blanks(block):
    b = list(block)
    while b and not b[-1].strip():
        b.pop()
    return b
