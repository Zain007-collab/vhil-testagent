"""Compiler harness: wraps avr-gcc / arm-none-eabi-gcc with a mock fallback.

When `mock_mode=True` (default when toolchain is absent), performs a
Python-level syntax check rather than a real compilation, which is sufficient
for end-to-end testing without a cross-compiler installed.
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
) -> BuildResult:
    """Compile `source_code` for `platform` and return a BuildResult.

    Parameters
    ----------
    source_code:
        Arduino / C++ firmware text.
    platform:
        Target microcontroller platform.
    mock_mode:
        When True, run syntax-only validation; when False, invoke real gcc.
    work_dir:
        Optional directory for intermediate files.  A temp dir is used if None.
    """
    if mock_mode or not _toolchain_available(platform):
        return _mock_compile(source_code)
    return _real_compile(source_code, platform, work_dir)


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

_TOOLCHAIN_MAP: dict[Platform, str] = {
    Platform.AVR_ATMEGA328P: "avr-gcc",
    Platform.ARM_CORTEX_M4: "arm-none-eabi-gcc",
    Platform.ESP32: "xtensa-esp32-elf-gcc",
    Platform.RP2040: "arm-none-eabi-gcc",
}

_FLAGS_MAP: dict[Platform, list[str]] = {
    Platform.AVR_ATMEGA328P: [
        "-mmcu=atmega328p", "-DF_CPU=16000000UL", "-Os",
        "-std=gnu++17", "-x", "c++",
    ],
    Platform.ARM_CORTEX_M4: [
        "-mcpu=cortex-m4", "-mthumb", "-Os",
        "-std=gnu++17", "-x", "c++",
    ],
    Platform.ESP32: [
        "-mlongcalls", "-Os", "-std=gnu++17", "-x", "c++",
    ],
    Platform.RP2040: [
        "-mcpu=cortex-m0plus", "-mthumb", "-Os",
        "-std=gnu++17", "-x", "c++",
    ],
}


def _toolchain_available(platform: Platform) -> bool:
    compiler = _TOOLCHAIN_MAP.get(platform, "avr-gcc")
    return shutil.which(compiler) is not None


def _real_compile(
    source_code: str,
    platform: Platform,
    work_dir: Path | None,
) -> BuildResult:
    compiler = _TOOLCHAIN_MAP[platform]
    flags = _FLAGS_MAP[platform]

    with tempfile.TemporaryDirectory(dir=work_dir) as tmp:
        src_path = Path(tmp) / "sketch.cpp"
        obj_path = Path(tmp) / "sketch.o"
        src_path.write_text(source_code, encoding="utf-8")

        cmd = [compiler, *flags, "-c", str(src_path), "-o", str(obj_path)]
        start = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
            duration_ms = (time.monotonic() - start) * 1000
            if proc.returncode == 0:
                return BuildResult(
                    status=BuildStatus.SUCCESS,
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
            return BuildResult(status=BuildStatus.TIMEOUT, stderr="Compiler timed out")
        except FileNotFoundError:
            return BuildResult(
                status=BuildStatus.COMPILE_ERROR,
                stderr=f"Compiler not found: {compiler}",
            )
