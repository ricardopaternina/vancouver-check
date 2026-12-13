# vancouver-check

**Check and renumber numeric (Vancouver) citations in a manuscript, without a reference manager.** Drop a Word, Markdown or PDF file on an icon. You get a report of citations with no reference, references never cited and citations out of order. For Word and Markdown you also get a renumbered copy, with the reference list reordered to match.

**Your manuscript never leaves your computer.** There's no upload, no account and no telemetry, and the original file is never changed.

It started as a small script to put the citations of a master's thesis back in order of first appearance, without a reference manager.

## ⚡ Install

You need Windows 10/11 and Python 3.10+.

```powershell
git clone https://github.com/ricardopaternina/vancouver-check.git
cd vancouver-check
powershell -ExecutionPolicy Bypass -File install.ps1
```

The installer creates an isolated `venv` and installs two libraries (python-docx and pdfminer.six) with their dependencies. Everything stays inside the folder: delete the folder and it's uninstalled.

Then drag a `.docx`, `.md` or `.pdf` file onto **`vancouver-check.bat`**. You can drop several files at once.

## 🚀 What you get

- **A report next to your file** (`<name>_vancouver_report.txt`), opened in Notepad. It lists:
  - citations with no entry in the reference list;
  - references that are never cited;
  - the first citation that breaks the order of first appearance, with a few words around it so you can find it;
  - numbers missing or repeated in the reference list;
  - references that look identical.
- **A renumbered copy** (`<name>_vancouver.docx` or `.md`) when it is safe to make one. Citations are renumbered in order of first appearance, runs of three or more become ranges (`[3–5]`), and the reference list is reordered to match. References that are never cited are kept, at the end of the list, so you decide what to do with them.
- **It reads the usual forms:** `[1]`, `[1,2]`, `[1, 2]`, `[1-3]`, `[1–3]`, `[1,3–5]`, `[2; 4]` and superscript numbers. `(1)` style is read too if you ask for it (`--parens`), because round brackets also hold doses, years and list items.
- **Word documents keep their look.** Word often splits a citation like `[12]` into several pieces with different formatting. The citation is found anyway, and only the digits change, so superscript, bold and fonts stay as they were. Tables are included.
- **Word's automatic numbering is understood.** If the reference list uses Word's numbered list, the numbers are the ones Word shows. A common trap is caught: a reference list that silently continues an earlier numbered list and shows 18–40 instead of 1–23. The fix restarts it at 1.
- **PDF check.** A PDF is checked like the others, and citations are located by page. It is never rewritten (see below).

## 🎯 How it works (and what it won't do)

1. It finds the reference list by its title: *References*, *Bibliography*, *Referencias (bibliográficas)*, *Bibliografía*, *Referències*… If yours is unusual, give it with `--refs-heading`.
2. It reads every citation outside that list, in reading order, and records the order in which each reference number first appears.
3. It compares that order with the reference list and reports every mismatch.
4. When fixing, it maps old numbers to new ones (first cited = 1, and so on), rewrites each citation and moves each reference to its new place. Then it checks the new file with the same rules and tells you the result.

It won't:

- **touch your original file:** the renumbered copy always has a new name;
- **fix a document that uses a reference manager.** If it finds Zotero, Mendeley, EndNote, Citavi or Word's own citation fields, it only reports. Renumber with that program instead, or the manager would undo the changes;
- **fix when a citation has no reference:** it can't guess which reference you meant, so it reports and stops;
- **rewrite a PDF.** A PDF is the final layout and moving numbers inside it breaks the lines. Fix the Word or Markdown file it came from, and export the PDF again;
- **change citations inside footnotes, endnotes or text boxes:** it tells you how many there are, so you can check them by hand;
- handle author-year styles (APA, Harvard). It is only for numbered citations.

## 📂 Three ways to use it

| How | Command | What it does |
|---|---|---|
| Drag and drop | `vancouver-check.bat` | Report next to the file, renumbered copy if possible, report opened in Notepad |
| Check only | `venv\Scripts\python.exe -m vancouver_check check file.docx` | Report in the console; changes nothing |
| Fix | `venv\Scripts\python.exe -m vancouver_check fix file.docx [--out new.docx]` | Writes the renumbered copy and checks it |

Exit codes: `0` clean (or fixed), `1` problems found (or fix refused), `2` the file could not be read.

## 🔧 Options

| Option | Use |
|---|---|
| `--refs-heading "Sources"` | Exact title of the reference list, if it is not one of the usual ones |
| `--parens` | Also read `(1)`-style citations |
| `--no-superscript` | Ignore superscript numbers (for example, if your text is full of exponents) |
| `--dash hyphen` | Write ranges as `3-5` instead of `3–5` (en dash, the default) |
| `--out file` | Name of the renumbered copy (`fix` only) |

## 📊 Example output

`examples/sample_manuscript.md` is a short synthetic manuscript with citations out of order and one reference never cited:

```
vancouver-check 1.0.0
File: sample_manuscript.md

Citations: 7 place(s), 9 different reference number(s)
Reference list: 10 entries (under "References")

[PROBLEM] In the reference list but never cited: 10 (fix keeps them at the end of the list)
[PROBLEM] Not in order of first appearance: 6 reference(s). First at line 5: cites 3 where 1 was expected -> "...uality varies between endoscopists [3]. Several facto..."

Result: 2 problem(s).

--- Fix ---
Written: sample_manuscript_vancouver.md (the original file was not changed)
Renumbered (old -> new): 1->2, 2->6, 3->1, 4->3, 5->4, 6->5
Check of the new file: clean.
```

In the copy, `[1, 4-6]` became `[2–5]`, and the reference list was reordered to match. `examples/sample_manuscript.docx` is the same kind of test in Word, with a citation split across runs, a superscript citation and one inside a table.

## 🏗 Architecture

```
vancouver-check/
├── vancouver_check/
│   ├── core.py        # citation forms, order of first appearance, analysis, ranges
│   ├── docx_io.py     # Word: runs, tables, superscripts, automatic numbering, safe rewrite
│   ├── md_io.py       # Markdown
│   ├── pdf_io.py      # PDF (read only): text and superscripts by size and height
│   └── cli.py         # check / fix / auto and the report
├── vancouver-check.bat  # drag-and-drop launcher
├── install.ps1          # venv + libraries
├── requirements.txt     # exact versions
├── examples/            # synthetic manuscripts to try it
└── tests/               # pytest suite; PDFs in tests/data were exported with Word
```

## 🔒 Privacy

Everything runs on your machine with two open-source libraries. Nothing is uploaded, there are no network calls and no telemetry. Reports and renumbered copies are written next to your file and nowhere else.

## 🧪 Tests

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\venv\Scripts\python.exe -m pytest tests
```

The test documents are synthetic (no real text or references). `tests/make_pdf_fixtures.ps1` rebuilds the PDF test files with Microsoft Word.

## ⚠️ Known limitations

- Tested on Windows only. The Python code is cross-platform, but the launcher and installer are for Windows, and it hasn't been tried on macOS or Linux.
- Superscript numbers right after a digit or a unit (`10⁹`, `m²`) are taken as exponents, not citations. A superscript citation written right after a number would be missed: use `[ ]` there or check it by hand.
- In a PDF, the reading order is rebuilt from the layout. Two-column journals and floating boxes can put a citation slightly out of place in the report.
- The reference list must be one entry per paragraph (or per line in Markdown and PDF), in normal text: a reference list laid out inside a table is not read.
- `(1)`-style citations can collide with numbered items in the text; that is why `--parens` is off by default.

## 🙏 Credits

- [python-docx](https://github.com/python-openxml/python-docx) (MIT) to read and write Word files.
- [pdfminer.six](https://github.com/pdfminer/pdfminer.six) (MIT) to read text, size and position in PDFs.
- [lxml](https://lxml.de/) (BSD) underneath both.

## 📄 License

MIT License. See [LICENSE](LICENSE).
