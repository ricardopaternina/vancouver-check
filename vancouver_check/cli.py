"""Command line: check, fix and auto (the drag-and-drop mode)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from . import __version__
from .core import EN_DASH, analyse, new_inner

SUPPORTED = (".docx", ".md", ".markdown", ".pdf")
COMMANDS = ("check", "fix", "auto")

WELCOME = f"""vancouver-check {__version__}

Drag a .docx, .md or .pdf file onto this program's icon (you can drop several).
A report is saved next to each file and opened, and for Word and Markdown a
renumbered copy is written when it is safe to make one. Your original file is
never changed, and nothing leaves your computer.

Command line: vancouver-check check|fix|auto FILE...  (vancouver-check -h for help)
"""


def _frozen() -> bool:
    """True when running as the standalone program (vancouver-check.exe)."""
    return bool(getattr(sys, "frozen", False))


def _pause() -> None:
    try:
        input("Press Enter to close this window.")
    except EOFError:
        pass


def _open_report(path: Path) -> None:
    if os.environ.get("VANCOUVER_CHECK_NO_OPEN") == "1":
        return
    if sys.platform == "win32":
        subprocess.Popen(["notepad.exe", str(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-t", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _read(path: Path, args):
    ext = path.suffix.lower()
    kw = dict(custom_heading=args.refs_heading, parens=args.parens, superscript=not args.no_superscript)
    if ext == ".docx":
        from .docx_io import read_docx
        scan, doc = read_docx(path, **kw)
        return scan, doc
    if ext in (".md", ".markdown"):
        from .md_io import read_md
        scan, lines = read_md(path.read_text(encoding="utf-8"), **kw)
        return scan, lines
    if ext == ".pdf":
        from .pdf_io import read_pdf
        return read_pdf(path, **kw), None
    raise ValueError(f"Unsupported file type '{ext}'. Use .docx, .md or .pdf.")


def _report_check(path: Path, scan, an) -> list[str]:
    out = [f"vancouver-check {__version__}", f"File: {path.name}", ""]
    out.append(f"Citations: {an.n_places} place(s), {an.n_cited} different reference number(s)")
    title = f" (under \"{scan.refs_title}\")" if scan.refs_found else ""
    out.append(f"Reference list: {an.n_refs} entr{'y' if an.n_refs == 1 else 'ies'}{title}")
    out.append("")
    if an.problems:
        for p in an.problems:
            out.append(f"[PROBLEM] {p}")
    else:
        out.append("[OK] Every citation has a reference, every reference is cited, and they are "
                   "numbered in order of first appearance.")
    for w in an.warnings:
        out.append(f"[NOTE] {w}")
    out.append("")
    out.append(f"Result: {len(an.problems)} problem(s)." if an.problems else "Result: clean.")
    return out


def _changes_needed(scan, an, dash) -> bool:
    """False when a fix would give back the same document (so 'fix' is idempotent)."""
    if any(old != new for old, new in an.mapping.items()) or scan.problems:
        return True
    nums = [r.number for r in scan.references]
    if nums != sorted(nums):
        return True
    return any(new_inner(c, an.mapping, dash) != c.raw for c in scan.citations)


def _out_path(path: Path, args) -> Path:
    if getattr(args, "out", None):
        return Path(args.out)
    return path.with_name(f"{path.stem}_vancouver{path.suffix}")


def do_fix(path: Path, args, scan, payload, an) -> tuple[int, list[str]]:
    """Returns (exit code, report lines)."""
    lines = ["", "--- Fix ---"]
    ext = path.suffix.lower()
    if ext == ".pdf":
        lines.append("A PDF is the final layout and is never rewritten: renumber the Word or "
                     "Markdown file it came from, then export the PDF again.")
        return 1, lines
    if an.fix_blockers:
        lines.append("Not fixed, because " + "; ".join(an.fix_blockers) + ".")
        return 1, lines
    dash = "-" if args.dash == "hyphen" else EN_DASH
    if not _changes_needed(scan, an, dash):
        lines.append("Nothing to change: the citations are already in order.")
        return 0, lines
    out = _out_path(path, args)
    if out.resolve() == path.resolve():
        lines.append("The output file must be different from the input file.")
        return 2, lines
    if ext == ".docx":
        from .docx_io import write_docx
        warns = write_docx(payload, scan, an.mapping, dash, out)
    else:
        from .md_io import write_md
        out.write_text(write_md(payload, scan, an.mapping, dash), encoding="utf-8", newline="")
        warns = []
    changed = sorted((o, n) for o, n in an.mapping.items() if o != n)
    lines.append(f"Written: {out.name} (the original file was not changed)")
    if changed:
        lines.append("Renumbered (old -> new): " + ", ".join(f"{o}->{n}" for o, n in changed))
    for w in warns:
        lines.append(f"[NOTE] {w}")
    # Check the new file with the same rules.
    scan2, _ = _read(out, args)
    an2 = analyse(scan2)
    rest = [p for p in an2.problems if "never cited" not in p]
    lines.append("Check of the new file: " + ("clean." if not rest else f"{len(rest)} problem(s) left:"))
    lines.extend(f"  [PROBLEM] {p}" for p in rest)
    return (0 if not rest else 1), lines


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv and _frozen():
        # Double-clicked instead of having a file dropped on it.
        print(WELCOME)
        _pause()
        return 0
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        # Files dropped straight onto the program (or given without a command): drag-and-drop mode.
        argv = ["auto", *argv]
    ap = argparse.ArgumentParser(
        prog="vancouver-check",
        description="Check and renumber numeric (Vancouver) citations in .docx, .md and .pdf files.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, hlp in (("check", "report problems, change nothing"),
                      ("fix", "write a renumbered copy (.docx and .md)"),
                      ("auto", "check, fix if possible, save a report next to the file and open it")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("files", nargs="+", type=Path)
        p.add_argument("--refs-heading", help="exact title of the reference list, if unusual")
        p.add_argument("--parens", action="store_true", help="also read (1) style citations")
        p.add_argument("--no-superscript", action="store_true", help="ignore superscript numbers")
        p.add_argument("--dash", choices=("en", "hyphen"), default="en",
                       help="dash used in ranges such as 3-5 (default: en dash)")
        if name == "fix":
            p.add_argument("--out", help="output file (default: <name>_vancouver.<ext>)")
    args = ap.parse_args(argv)

    worst = 0
    for path in args.files:
        code = _run_one(path, args)
        worst = max(worst, code)
    if _frozen() and args.cmd == "auto" and worst == 2:
        # A file could not be read: keep the window open so the message can be seen.
        _pause()
    return worst


def _run_one(path: Path, args) -> int:
    report: list[str]
    try:
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        if path.suffix.lower() not in SUPPORTED:
            raise ValueError(f"Unsupported file type '{path.suffix}'. Use .docx, .md or .pdf.")
        scan, payload = _read(path, args)
        an = analyse(scan)
        report = _report_check(path, scan, an)
        code = 0 if an.clean else 1
        if args.cmd == "fix" or (args.cmd == "auto" and path.suffix.lower() != ".pdf"):
            fcode, flines = do_fix(path, args, scan, payload, an)
            report += flines
            code = fcode if args.cmd == "fix" else code
    except Exception as e:  # noqa: BLE001 - every failure must reach the user as a message
        report = [f"vancouver-check {__version__}", f"File: {path.name}", "",
                  f"[ERROR] Could not read the file: {e}"]
        code = 2
    text = "\n".join(report) + "\n"
    print(text)
    if args.cmd == "auto":
        rep = path.with_name(f"{path.stem}_vancouver_report.txt")
        try:
            rep.write_text(text, encoding="utf-8")
            _open_report(rep)
        except OSError as e:
            print(f"[ERROR] Could not write the report: {e}")
            code = 2
    return code
