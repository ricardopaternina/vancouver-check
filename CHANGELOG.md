# Changelog

## 1.1.0 — 2026-12-14

Easier to install and to trust.

- **Standalone Windows program.** `vancouver-check.exe` in each release: no Python, no installation, drag a file onto it. It is built and tested by GitHub Actions from the public code, with its SHA-256 and a build provenance attestation (`gh attestation verify`).
- **pip / pipx install** on any system with Python 3.11+: `pipx install git+https://github.com/ricardopaternina/vancouver-check` gives a `vancouver-check` command.
- **Files without a command** (`vancouver-check thesis.docx`) run the drag-and-drop mode, so the command and the program behave like the icon.
- The report opens in the default text editor on macOS and Linux too (Notepad on Windows).
- `install.ps1` looks for a real Python 3.11+ (the `py` launcher first, so the Microsoft Store shortcut is never taken for Python), says what to do when there is none, and waits before closing its window.
- `vancouver-check.bat` checks all the dropped files in one run, so its exit code is the worst of them, not only the last one's.
- Tests run on every change on Windows, macOS and Linux, with Python 3.11 and 3.14.
- **Python 3.11 or newer is required.** 1.0.0 said 3.10, but one of its pinned dependencies (pycparser, through cryptography) already needed 3.11; and 3.10 reached end of life in October 2026.
- README: before-and-after picture, three ways to install, and how to check the `.exe` before running it.

## 1.0.0 — 2026-12-13

First public release.

- `check`: report of citations with no reference, references never cited, the first citation out of order of first appearance (with its context), gaps and repeated numbers in the reference list, and references that look identical. Works on `.docx`, `.md` and `.pdf`.
- `fix`: renumbered copy of a `.docx` or `.md` file, in order of first appearance. It compacts ranges (`[3–5]`, or `3-5` with `--dash hyphen`), reorders the reference list, keeps uncited references at the end and checks the new file. The original is never changed.
- `auto` and `vancouver-check.bat`: drag-and-drop mode that saves a report next to each file and opens it in Notepad.
- Citation forms: `[1]`, `[1,2]`, `[1-3]`, `[1–3]`, `[1,3–5]`, `[2; 4]`, superscripts, and `(1)` with `--parens`.
- Word: citations split across runs, tables, run formatting kept, Word's automatic list numbering (including a reference list that continues an earlier list, which is restarted at 1).
- Refuses to fix documents managed by Zotero, Mendeley, EndNote, Citavi or Word's citation fields, and documents with citations that have no reference.
- `install.ps1`: isolated venv with python-docx and pdfminer.six.
