"""Compiler harness: builds Arduino AVR firmware or runs an explicit mock check.

When `mock_mode=True`, performs a limited Python-level check rather than a
real compilation. A missing toolchain in real mode is reported as an error.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from simloop.state import BuildResult, BuildStatus, Platform


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def compile_sketch(
    source_code: str,
    platform: Platform = Platform.AVR_ATMEGA328P,
    mock_mode: bool = True,
    work_dir: Path | None = None,
    *,
    board: str = "uno",
) -> BuildResult:
    """Compile `source_code` for `platform` and return a BuildResult.

    Parameters
    ----------
    source_code:
        Arduino / C++ firmware text.
    platform:
        Target microcontroller platform.
    mock_mode:
        When True, run a limited source check; when False, invoke Arduino CLI.
    work_dir:
        Existing directory in which to create a persistent, unique build
        directory. Required for real builds; ignored in mock mode.
    board:
        Arduino AVR board, either ``uno`` (default) or ``mega``. Selecting
        Mega changes compilation only; the local simulator supports Uno.
    """
    if board not in ("uno", "mega"):
        return BuildResult(status=BuildStatus.COMPILE_ERROR, stderr=f"Unsupported Arduino AVR board: {board}")
    if mock_mode:
        return _mock_compile(source_code)
    if platform != Platform.AVR_ATMEGA328P:
        return BuildResult(
            status=BuildStatus.COMPILE_ERROR,
            stderr=f"Real Arduino build is not supported for platform: {platform.value}",
        )
    if work_dir is None or not work_dir.is_dir():
        return BuildResult(
            status=BuildStatus.COMPILE_ERROR,
            stderr="Real builds require an existing work_dir to preserve firmware artifacts",
        )
    if not _toolchain_available(platform):
        return BuildResult(
            status=BuildStatus.COMPILE_ERROR,
            stderr="Compiler not found: arduino-cli (install Arduino AVR core 1.8.6)",
        )
    return _real_compile(source_code, work_dir, board)


# ---------------------------------------------------------------------------
# Mock (syntax-level) compiler
# ---------------------------------------------------------------------------

_REQUIRED_ARDUINO_SYMBOLS = ["void setup()", "void loop()"]

# Patterns that indicate obviously broken code
_ERROR_PATTERNS = [
    (re.compile(r"^\s*#error\b", re.MULTILINE), "#error directive in source"),
    (re.compile(r"[^'\"]\b(syntax error)\b", re.IGNORECASE), "explicit syntax error marker"),
]


def _mock_compile(source_code: str) -> BuildResult:
    start = time.monotonic()
    errors: list[str] = []

    # Check mandatory Arduino entry points
    for sym in _REQUIRED_ARDUINO_SYMBOLS:
        if sym not in source_code:
            errors.append(f"Missing required symbol: {sym}")

    # Check brace balance
    opens = source_code.count("{")
    closes = source_code.count("}")
    if opens != closes:
        errors.append(f"Unbalanced braces: {opens} '{{' vs {closes} '}}'")

    # Check for obvious error patterns
    for pattern, description in _ERROR_PATTERNS:
        if pattern.search(source_code):
            errors.append(f"Suspicious pattern found: {description}")

    duration_ms = (time.monotonic() - start) * 1000

    if errors:
        return BuildResult(
            status=BuildStatus.COMPILE_ERROR,
            stderr="\n".join(errors),
            duration_ms=duration_ms,
        )

    return BuildResult(
        status=BuildStatus.SUCCESS,
        stderr="",
        stdout="[mock] Syntax check passed",
        duration_ms=duration_ms,
    )


# ---------------------------------------------------------------------------
# Real compiler
# ---------------------------------------------------------------------------

def _toolchain_available(platform: Platform) -> bool:
    return platform == Platform.AVR_ATMEGA328P and shutil.which("arduino-cli") is not None


def _real_compile(
    source_code: str,
    work_dir: Path,
    board: str,
) -> BuildResult:
    with tempfile.TemporaryDirectory() as tmp:
        sketch_dir = Path(tmp) / "sketch"
        sketch_dir.mkdir()
        (sketch_dir / "sketch.ino").write_text(source_code, encoding="utf-8")
        artifact_dir = Path(tempfile.mkdtemp(prefix="simloop-build-", dir=work_dir)).resolve()
        cmd = [
            "arduino-cli", "compile", "--fqbn", f"arduino:avr:{board}",
            "--output-dir", str(artifact_dir), str(sketch_dir),
        ]
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
            )
            duration_ms = (time.monotonic() - start) * 1000
            if proc.returncode == 0:
                hex_path = artifact_dir / "sketch.ino.hex"
                elf_path = artifact_dir / "sketch.ino.elf"
                if not hex_path.is_file() or not elf_path.is_file():
                    return BuildResult(
                        status=BuildStatus.COMPILE_ERROR,
                        stdout=proc.stdout,
                        stderr=f"Arduino CLI completed without expected HEX and ELF artifacts in {artifact_dir}",
                        duration_ms=duration_ms,
                    )
                return BuildResult(
                    status=BuildStatus.SUCCESS,
                    hex_path=str(hex_path),
                    elf_path=str(elf_path),
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                    duration_ms=duration_ms,
                )
            return BuildResult(
                status=BuildStatus.COMPILE_ERROR,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_ms=duration_ms,
            )
        except subprocess.TimeoutExpired:
            return BuildResult(status=BuildStatus.TIMEOUT, stderr="Arduino CLI timed out")
        except FileNotFoundError:
            return BuildResult(
                status=BuildStatus.COMPILE_ERROR,
                stderr="Compiler not found: arduino-cli",
            )
