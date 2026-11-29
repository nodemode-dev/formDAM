import subprocess

import pytest

from app.services import native_picker

ODD_NAMES = ["Trip ’;Write-Output x;’", "Trip 'one' \"two\"", "Trip $(x) `y`"]


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_run(cmd, capture_output, text, env=None):
        calls.append({"cmd": cmd, "env": env})
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(native_picker.subprocess, "run", fake_run)
    return calls


@pytest.mark.parametrize("name", ODD_NAMES)
def test_the_windows_seed_folder_reaches_the_dialog_only_as_data(captured, tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    native_picker._windows(str(folder))
    call = captured[0]
    assert all(str(folder) not in part for part in call["cmd"])
    assert call["env"][native_picker.SEED_ENV] == str(folder)
    assert native_picker.SEED_ENV in call["cmd"][-1]


@pytest.mark.parametrize("name", ODD_NAMES)
def test_the_macos_seed_folder_reaches_the_dialog_only_as_an_argument(captured, tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    native_picker._mac(str(folder))
    cmd = captured[0]["cmd"]
    assert cmd[-1] == str(folder)
    assert all(str(folder) not in part for part in cmd[:-1])
    assert "argv" in " ".join(cmd[:-1])
