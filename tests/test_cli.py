"""Drag-and-drop behaviour: files without a command, several files, and the standalone program."""
import shutil
import sys
from pathlib import Path

import pytest

from vancouver_check import cli
from vancouver_check.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture(autouse=True)
def _no_notepad(monkeypatch):
    monkeypatch.setenv("VANCOUVER_CHECK_NO_OPEN", "1")


def _sample(tmp_path, name="sample_manuscript.md"):
    dst = tmp_path / name
    shutil.copy(EXAMPLES / name, dst)
    return dst


def test_files_without_command_run_auto(tmp_path):
    src = _sample(tmp_path)
    assert main([str(src)]) == 1  # problems found in the original
    assert (tmp_path / "sample_manuscript_vancouver_report.txt").is_file()
    assert (tmp_path / "sample_manuscript_vancouver.md").is_file()


def test_several_files_return_the_worst_code(tmp_path):
    good = _sample(tmp_path)
    main(["fix", str(good)])
    fixed = tmp_path / "sample_manuscript_vancouver.md"
    assert main(["check", str(fixed)]) == 1  # reference 10 is still never cited
    missing = tmp_path / "missing.docx"
    assert main(["auto", str(fixed), str(missing)]) == 2
    assert main(["auto", str(missing), str(fixed)]) == 2
    assert main(["check", str(fixed), str(fixed)]) == 1


def test_frozen_without_files_shows_help_and_waits(monkeypatch, capsys):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt="": asked.append(prompt) or "")
    assert main([]) == 0
    assert "Drag a .docx, .md or .pdf file" in capsys.readouterr().out
    assert asked, "the window must wait for Enter"


def test_frozen_waits_when_a_file_cannot_be_read(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    asked = []
    monkeypatch.setattr("builtins.input", lambda prompt="": asked.append(prompt) or "")
    assert main([str(tmp_path / "nope.docx")]) == 2
    assert asked


def test_frozen_does_not_wait_when_all_went_well(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("must not wait"))
    assert main([str(_sample(tmp_path))]) == 1


def test_not_frozen_without_arguments_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main([])
    assert e.value.code == 2


def test_open_report_is_skipped_when_asked(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(cli.subprocess, "Popen", lambda *a, **k: called.append(a))
    cli._open_report(tmp_path / "r.txt")
    assert not called
