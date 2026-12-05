import os
from pathlib import Path
import subprocess

import pytest

from simloop.harness.compiler import compile_sketch
from simloop.state import BuildStatus, Platform


SOURCE = "void setup() {} void loop() {}"


def test_real_build_requires_artifact_directory():
    result = compile_sketch(SOURCE, mock_mode=False)
    assert result.status == BuildStatus.COMPILE_ERROR
    assert "work_dir" in result.stderr


def test_real_build_rejects_unsupported_platform(tmp_path):
    result = compile_sketch(SOURCE, Platform.ESP32, mock_mode=False, work_dir=tmp_path)
    assert result.status == BuildStatus.COMPILE_ERROR
    assert "not supported" in result.stderr


def test_unsupported_board_is_not_silently_substituted(tmp_path):
    result = compile_sketch(SOURCE, mock_mode=False, work_dir=tmp_path, board="other")
    assert result.status == BuildStatus.COMPILE_ERROR
    assert "Unsupported Arduino AVR board" in result.stderr


def test_selects_mega_board(monkeypatch, tmp_path):
    monkeypatch.setattr("simloop.harness.compiler._toolchain_available", lambda _: True)
    def fake_run(cmd, **kwargs):
        assert cmd[:4] == ["arduino-cli", "compile", "--fqbn", "arduino:avr:mega"]
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="compilation failed")
    monkeypatch.setattr("simloop.harness.compiler.subprocess.run", fake_run)
    assert compile_sketch(SOURCE, mock_mode=False, work_dir=tmp_path, board="mega").status == BuildStatus.COMPILE_ERROR


def test_real_build_returns_persistent_artifact_paths(monkeypatch, tmp_path):
    monkeypatch.setattr("simloop.harness.compiler._toolchain_available", lambda _: True)

    def fake_run(cmd, **kwargs):
        assert cmd[:4] == ["arduino-cli", "compile", "--fqbn", "arduino:avr:uno"]
        sketch = Path(cmd[-1]) / "sketch.ino"
        assert sketch.read_text() == SOURCE
        out = Path(cmd[cmd.index("--output-dir") + 1])
        (out / "sketch.ino.hex").write_text(":00000001FF\n")
        (out / "sketch.ino.elf").write_bytes(b"\x7fELF")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr("simloop.harness.compiler.subprocess.run", fake_run)
    first = compile_sketch(SOURCE, mock_mode=False, work_dir=tmp_path)
    second = compile_sketch(SOURCE, mock_mode=False, work_dir=tmp_path)

    assert first.status == second.status == BuildStatus.SUCCESS
    assert Path(first.hex_path).read_text() == ":00000001FF\n"
    assert Path(first.elf_path).read_bytes() == b"\x7fELF"
    assert first.hex_path != second.hex_path


def test_real_build_rejects_missing_artifacts(monkeypatch, tmp_path):
    monkeypatch.setattr("simloop.harness.compiler._toolchain_available", lambda _: True)
    monkeypatch.setattr(
        "simloop.harness.compiler.subprocess.run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
    )
    result = compile_sketch(SOURCE, mock_mode=False, work_dir=tmp_path)
    assert result.status == BuildStatus.COMPILE_ERROR
    assert "without expected HEX and ELF" in result.stderr


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1",
    reason="set SIMLOOP_TEST_ARDUINO=1 with Arduino CLI and AVR core installed",
)
@pytest.mark.parametrize(
    "case",
    ["case_001_led_blink", "case_002_button_debounce"],
)
def test_arduino_cli_compiles_golden_sketches(case, tmp_path):
    root = Path(__file__).resolve().parents[1]
    source = (root / "data" / "embedbench_samples" / case / "golden_sketch.ino").read_text()
    result = compile_sketch(source, mock_mode=False, work_dir=tmp_path)
    assert result.status == BuildStatus.SUCCESS, result.stderr
    assert Path(result.hex_path).read_text().startswith(":")
    assert Path(result.elf_path).read_bytes().startswith(b"\x7fELF")


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1",
    reason="set SIMLOOP_TEST_ARDUINO=1 with Arduino CLI and AVR core installed",
)
def test_arduino_cli_compiles_mega_sketch(tmp_path):
    result = compile_sketch(SOURCE, mock_mode=False, work_dir=tmp_path, board="mega")
    assert result.status == BuildStatus.SUCCESS, result.stderr
    assert Path(result.hex_path).read_text().startswith(":")
    assert Path(result.elf_path).read_bytes().startswith(b"\x7fELF")


@pytest.mark.skipif(
    os.environ.get("SIMLOOP_TEST_ARDUINO") != "1",
    reason="set SIMLOOP_TEST_ARDUINO=1 with Arduino CLI and AVR core installed",
)
def test_arduino_cli_rejects_invalid_firmware(tmp_path):
    result = compile_sketch("void setup() { invalid syntax; } void loop() {}", mock_mode=False, work_dir=tmp_path)
    assert result.status == BuildStatus.COMPILE_ERROR
    assert result.stderr
    assert result.hex_path is None
