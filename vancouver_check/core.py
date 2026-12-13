"""Format-independent logic: find numeric citations, analyse them and plan the renumbering.

The readers (md_io, docx_io, pdf_io) turn a file into a Scan: the citations found in the
body, in reading order, and the entries of the reference list. Everything else lives here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_REF = 999          # bigger numbers are years, doses, etc., never reference numbers
MAX_RANGE = 60         # "[1-2000]" is not a citation range

_ITEM = r"\d{1,3}(?:\s*[-–—]\s*\d{1,3})?"
_LIST = rf"{_ITEM}(?:\s*[,;]\s*{_ITEM})*"
BRACKET_RE = re.compile(rf"\[(\s*{_LIST}\s*)\]")
PAREN_RE = re.compile(rf"\((\s*{_LIST}\s*)\)")
LIST_RE = re.compile(rf"\s*{_LIST}\s*")

EN_DASH = "–"

REF_TITLES = {
    "references", "reference list", "bibliography", "literature cited", "works cited",
    "cited literature", "literature", "referencias", "referencias bibliograficas",
    "bibliografia", "referencies", "referencies bibliografiques", "references bibliographiques",
    "literatur", "literaturverzeichnis", "referencias bibliograficas citadas",
}
END_TITLES = (
    "appendix", "appendices", "annex", "annexes", "anexo", "anexos", "annexos", "annexe",
    "tables", "table legends", "figure legends", "figures", "legends", "supplementary",
    "supplemental", "tablas", "figuras", "pies de figura", "material suplementario",
)

_ACCENTS = str.maketrans("áàäâéèëêíìïîóòöôúùüûçñ", "aaaaeeeeiiiioooouuuucn")


def normalise_title(text: str) -> str:
    """'12. Referencias bibliográficas:' -> 'referencias bibliograficas'."""
    t = text.strip().strip("*_#").strip()
    t = re.sub(r"^(?:(?:\d+|[IVXivx]+)(?:[.)]\s*|\s+))+", "", t)
    t = t.rstrip(":.").strip().strip("*_").strip().lower().translate(_ACCENTS)
    return re.sub(r"\s+", " ", t)


def is_refs_title(text: str, custom: str | None = None) -> bool:
    if len(text.strip()) > 80:
        return False
    t = normalise_title(text)
    if custom:
        return t == normalise_title(custom)
    return t in REF_TITLES


def is_end_title(text: str) -> bool:
    if len(text.strip()) > 80:
        return False
    t = normalise_title(text)
    return any(t == e or t.startswith(e + " ") for e in END_TITLES)


def parse_numbers(inner: str) -> list[int] | None:
    """'1, 3-5' -> [1, 3, 4, 5]. None if it cannot be a citation."""
    nums: list[int] = []
    for part in re.split(r"[,;]", inner):
        part = part.strip()
        if not part:
            return None
        m = re.fullmatch(r"(\d+)\s*[-–—]\s*(\d+)", part)
        if m:
            a, b = int(m[1]), int(m[2])
            if a < 1 or b <= a or b - a > MAX_RANGE or b > MAX_REF:
                return None
            nums.extend(range(a, b + 1))
        else:
            n = int(part)
            if n < 1 or n > MAX_REF:
                return None
            nums.append(n)
    return nums


def separator_of(inner: str) -> str:
    """Keep the author's separator style: ',' / ', ' / ';' / '; '."""
    m = re.search(r"\s*([,;])(\s?)", inner)
    if not m:
        return ","
    return m[1] + m[2]


def format_numbers(nums, sep: str = ",", dash: str = EN_DASH) -> str:
    """[1, 3, 4, 5] -> '1,3–5'. Runs of 3 or more become a range."""
    nums = sorted(set(nums))
    out: list[str] = []
    i = 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            out.append(f"{nums[i]}{dash}{nums[j]}")
        else:
            out.extend(str(n) for n in nums[i:j + 1])
        i = j + 1
    return sep.join(out)


def snippet(text: str, start: int, end: int, before: int = 35, after: int = 15) -> str:
    s = text[max(0, start - before):end + after]
    s = re.sub(r"\s+", " ", s).strip()
    return ("..." if start > before else "") + s + ("..." if end + after < len(text) else "")


@dataclass
class Citation:
    numbers: list[int]
    kind: str            # 'bracket', 'paren' or 'sup'
    raw: str             # the text between the brackets (or the superscript text)
    where: str           # 'paragraph 12', 'line 40', 'page 3'
    context: str         # a few words around it
    handle: object = None


@dataclass
class Reference:
    number: int | None
    text: str
    where: str
    handle: object = None


@dataclass
class Scan:
    citations: list[Citation] = field(default_factory=list)
    references: list[Reference] = field(default_factory=list)
    refs_found: bool = False
    refs_title: str = ""
    numbered_by: str = "text"        # 'text', 'auto' (Word list numbering) or 'none'
    warnings: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)   # reasons why 'fix' must refuse
    problems: list[str] = field(default_factory=list)   # format-specific problems found by a reader


@dataclass
class Analysis:
    n_places: int
    n_cited: int
    n_refs: int
    order: list[int]                  # numbers in order of first appearance
    mapping: dict[int, int]           # old -> new
    problems: list[str]
    warnings: list[str]
    fix_blockers: list[str]

    @property
    def clean(self) -> bool:
        return not self.problems


def analyse(scan: Scan) -> Analysis:
    problems: list[str] = list(scan.problems)
    warnings = list(scan.warnings)
    blockers = list(scan.blockers)

    order: list[int] = []
    seen: set[int] = set()
    first_cite: dict[int, Citation] = {}
    for c in scan.citations:
        for n in sorted(set(c.numbers)):
            if n not in seen:
                seen.add(n)
                order.append(n)
                first_cite[n] = c

    if not scan.refs_found:
        problems.append("Reference list not found. Use --refs-heading \"Your heading\" "
                        "if it has an unusual title.")
        blockers.append("the reference list was not found")

    ref_numbers = [r.number for r in scan.references if r.number is not None]
    listed = set(ref_numbers)

    if scan.refs_found and not scan.references:
        problems.append("The reference list is empty.")
        blockers.append("the reference list is empty")

    dupes = sorted({n for n in ref_numbers if ref_numbers.count(n) > 1})
    if dupes:
        problems.append("Duplicate numbers in the reference list: " + _join(dupes))
        blockers.append("the reference list repeats numbers")

    if ref_numbers:
        gaps = [n for n in range(1, max(ref_numbers) + 1) if n not in listed]
        if gaps:
            problems.append("Numbers missing from the reference list: " + _join(gaps))
        if ref_numbers != sorted(ref_numbers):
            problems.append("The reference list is not in numerical order.")

    if scan.refs_found:
        missing = [n for n in order if n not in listed]
        if missing:
            problems.append("Cited but missing from the reference list: "
                            + _join([f"{n} ({first_cite[n].where})" for n in missing]))
            blockers.append("some citations have no entry in the reference list")
        uncited = [n for n in ref_numbers if n not in seen]
        if uncited:
            problems.append("In the reference list but never cited: " + _join(uncited)
                            + " (fix keeps them at the end of the list)")

    wrong = [i for i, n in enumerate(order) if n != i + 1]
    if wrong:
        i = wrong[0]
        c = first_cite[order[i]]
        problems.append(
            f"Not in order of first appearance: {len(wrong)} reference(s). First at {c.where}: "
            f"cites {order[i]} where {i + 1} was expected -> \"{c.context}\"")

    texts: dict[str, int] = {}
    for r in scan.references:
        key = re.sub(r"[^a-z0-9]", "", r.text.lower())
        if len(key) < 20:
            continue
        if key in texts and r.number is not None:
            warnings.append(f"References {texts[key]} and {r.number} look identical.")
        elif r.number is not None:
            texts[key] = r.number

    if scan.numbered_by == "none" and scan.references:
        warnings.append("The reference list has no visible numbers; its order was taken as the numbering.")

    mapping = {old: i + 1 for i, old in enumerate(order) if old in listed}
    nxt = len(mapping) + 1
    for n in ref_numbers:
        if n not in mapping:
            mapping[n] = nxt
            nxt += 1

    return Analysis(
        n_places=len(scan.citations),
        n_cited=len(order),
        n_refs=len(scan.references),
        order=order,
        mapping=mapping,
        problems=problems,
        warnings=warnings,
        fix_blockers=blockers,
    )


def new_inner(c: Citation, mapping: dict[int, int], dash: str = EN_DASH) -> str:
    """Renumbered text for one citation, in the author's separator style."""
    nums = [mapping.get(n, n) for n in c.numbers]
    return format_numbers(nums, separator_of(c.raw), dash)


def _join(nums, limit: int = 25) -> str:
    s = ", ".join(str(n) for n in nums[:limit])
    return s + (f" (+{len(nums) - limit} more)" if len(nums) > limit else "")
