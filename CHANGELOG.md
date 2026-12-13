# Changelog

## 1.0.0 — 2026-12-13

First public release.

- `check`: report of citations with no reference, references never cited, the first citation out of order of first appearance (with its context), gaps and repeated numbers in the reference list, and references that look identical. Works on `.docx`, `.md` and `.pdf`.
- `fix`: renumbered copy of a `.docx` or `.md` file, in order of first appearance. It compacts ranges (`[3–5]`, or `3-5` with `--dash hyphen`), reorders the reference list, keeps uncited references at the end and checks the new file. The original is never changed.
- `auto` and `vancouver-check.bat`: drag-and-drop mode that saves a report next to each file and opens it in Notepad.
- Citation forms: `[1]`, `[1,2]`, `[1-3]`, `[1–3]`, `[1,3–5]`, `[2; 4]`, superscripts, and `(1)` with `--parens`.
- Word: citations split across runs, tables, run formatting kept, Word's automatic list numbering (including a reference list that continues an earlier list, which is restarted at 1).
- Refuses to fix documents managed by Zotero, Mendeley, EndNote, Citavi or Word's citation fields, and documents with citations that have no reference.
- `install.ps1`: isolated venv with python-docx and pdfminer.six.
