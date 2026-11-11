"""Turn an Arduino sketch into native C++ and build it against the vHIL runtime."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from simloop.vhil.sandbox import SourcePolicyError, check_source_policy

RUNTIME = Path(__file__).resolve().parent / "runtime"
ARDUINO = RUNTIME / "arduino"
CXX_FLAGS = [
    "-std=gnu++17", "-O1", "-w", "-Wno-c++11-narrowing", "-fno-exceptions",
    "-I", str(ARDUINO), "-I", str(RUNTIME),
]
_RUNTIME_SOURCES = [RUNTIME / "vhil_core.cpp", ARDUINO / "Arduino.cpp"]
_RUNTIME_HEADERS = [RUNTIME / "vhil_core.h", ARDUINO / "Arduino.h", ARDUINO / "Servo.h", ARDUINO / "binary.h"]
_KEYWORDS = {"if", "for", "while", "switch", "return", "else", "do", "sizeof", "catch"}
_SIGNATURE = re.compile(
    r"^(?P<ret>(?:[A-Za-z_][\w:<>,*&\s]*?[\s*&]))(?P<name>[A-Za-z_]\w*)\s*\((?P<args>[^()]*)\)\s*(?:const\s*)?$",
    re.S,
)


class SketchBuildError(RuntimeError):
    """The sketch did not compile; `diagnostics` holds compiler output."""

    def __init__(self, diagnostics: str) -> None:
        super().__init__(diagnostics)
        self.diagnostics = diagnostics


def _mask(source: str) -> str:
    """Blank comments, string/char literals and preprocessor lines, preserving offsets."""
    out = list(source)
    i, n = 0, len(source)
    line_start = True
    while i < n:
        c = source[i]
        if line_start and c == "#":
            while i < n and source[i] != "\n":
                if source[i] == "\\" and i + 1 < n and source[i + 1] == "\n":
                    out[i] = " "
                    i += 2
                    continue
                out[i] = " "
                i += 1
            continue
        if c == "/" and source.startswith("//", i):
            while i < n and source[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if c == "/" and source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = n if end < 0 else end + 2
            for k in range(i, end):
                if out[k] != "\n":
                    out[k] = " "
            i = end
            continue
        if c in "\"'":
            quote = c
            out[i] = " "
            i += 1
            while i < n and source[i] != quote and source[i] != "\n":
                if source[i] == "\\":
                    out[i] = " "
                    i += 1
                if i < n:
                    out[i] = " "
                    i += 1
            if i < n and source[i] == quote:
                out[i] = " "
                i += 1
            continue
        if c == "\n":
            line_start = True
        elif not c.isspace():
            line_start = False
        i += 1
    return "".join(out)


def generate_prototypes(source: str) -> tuple[list[str], int]:
    """Return prototypes for top-level functions and the offset of the first definition.

    Mirrors the Arduino builder: prototypes are inserted before the first
    function definition. Functions with default arguments are skipped because
    a repeated default would be an error.
    """
    masked = _mask(source)
    prototypes: list[str] = []
    first_definition = -1
    depth = 0
    paren = 0
    segment_start = 0
    for i, c in enumerate(masked):
        if c == "(":
            paren += 1
        elif c == ")":
            paren = max(0, paren - 1)
        elif c == "{":
            if depth == 0 and paren == 0:
                text = masked[segment_start:i].strip()
                match = _SIGNATURE.match(text)
                if match and match.group("name") not in _KEYWORDS:
                    ret = " ".join(match.group("ret").split())
                    head = ret.split()[0] if ret.split() else ""
                    if head not in {"struct", "class", "union", "enum", "namespace", "typedef"} and "=" not in text:
                        start = segment_start + (len(masked[segment_start:i]) - len(masked[segment_start:i].lstrip()))
                        original = re.sub(r"/\*.*?\*/|//[^\n]*", " ", source[start:i], flags=re.S)
                        prototypes.append(" ".join(original.split()) + ";")
                        if first_definition < 0:
                            first_definition = start
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
            if depth == 0:
                segment_start = i + 1
        elif c == ";" and depth == 0 and paren == 0:
            segment_start = i + 1
    return prototypes, first_definition


_CONST_ARRAY = re.compile(r"^([ \t]*(?:static[ \t]+)?)const[ \t]+(?=[\w \t]+?\b\w+[ \t]*\[)", re.M)


def relax_const_arrays(source: str) -> str:
    """Drop `const` from top-level array declarations.

    The Arduino AVR core compiles with GCC's -fpermissive, under which passing
    a const array to a non-const pointer parameter is only a warning; clang has
    no such mode. Removing the qualifier from global arrays reproduces that
    acceptance without changing behaviour (it only lifts write protection).
    """
    masked = _mask(source)
    depth_at = []
    depth = 0
    for c in masked:
        depth_at.append(depth)
        if c == "{":
            depth += 1
        elif c == "}":
            depth = max(0, depth - 1)
    out, last = [], 0
    for match in _CONST_ARRAY.finditer(source):
        if depth_at[match.start()] == 0 and masked[match.end(1):match.end(1) + 5] == "const":
            out.append(source[last:match.end(1)])
            last = match.end()
    out.append(source[last:])
    return "".join(out)


def to_cpp(source: str) -> str:
    """Arduino-style preprocessing with #line directives for sketch diagnostics."""
    source = relax_const_arrays(source)
    prototypes, offset = generate_prototypes(source)
    header = '#include <Arduino.h>\n#line 1 "sketch.ino"\n'
    if not prototypes or offset < 0:
        return header + source
    line = source.count("\n", 0, offset) + 1
    return (
        header + source[:offset] + "\n" + "\n".join(prototypes) + "\n"
        + f'#line {line} "sketch.ino"\n' + source[offset:]
    )


def _compiler() -> str:
    compiler = os.environ.get("VHIL_CXX") or shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
    if not compiler:
        raise FileNotFoundError("No C++ compiler found (set VHIL_CXX)")
    return compiler


def runtime_library(cache_dir: Path | None = None) -> Path:
    """Build (once) the static runtime library, keyed by source content."""
    digest = hashlib.sha256()
    for path in _RUNTIME_SOURCES + _RUNTIME_HEADERS:
        digest.update(path.read_bytes())
    digest.update(" ".join(CXX_FLAGS).encode())
    cache = cache_dir or Path(tempfile.gettempdir()) / "simloop-vhil-cache"
    cache.mkdir(parents=True, exist_ok=True)
    library = cache / f"libvhil-{digest.hexdigest()[:16]}.a"
    if library.exists():
        return library
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        objects = []
        for source in _RUNTIME_SOURCES:
            obj = Path(tmp) / (source.stem + ".o")
            proc = subprocess.run([_compiler(), *CXX_FLAGS, "-c", str(source), "-o", str(obj)],
                                  capture_output=True, text=True, timeout=300)
            if proc.returncode:
                raise RuntimeError(f"vHIL runtime failed to compile:\n{proc.stderr}")
            objects.append(str(obj))
        staged = Path(tmp) / library.name
        subprocess.run(["ar", "rcs", str(staged), *objects], check=True, capture_output=True, timeout=60)
        os.replace(staged, library)
    return library


@dataclass(frozen=True)
class Firmware:
    binary: Path
    cpp: Path


def build_sketch(source: str, work_dir: Path, *, timeout: int = 180) -> Firmware:
    """Compile a sketch to a native executable inside an existing directory."""
    if not work_dir.is_dir():
        raise ValueError("work_dir must be an existing directory")
    try:
        check_source_policy(source)
    except SourcePolicyError as exc:
        raise SketchBuildError(f"sketch.ino: error: {exc}") from exc
    build = Path(tempfile.mkdtemp(prefix="vhil-build-", dir=work_dir))
    (build / "sketch.ino").write_text(source, encoding="utf-8")
    cpp = build / "sketch.cpp"
    cpp.write_text(to_cpp(source), encoding="utf-8")
    binary = build / "firmware"
    proc = subprocess.run(
        [_compiler(), *CXX_FLAGS, str(cpp), str(runtime_library()), "-o", str(binary)],
        capture_output=True, text=True, timeout=timeout, cwd=build,
    )
    if proc.returncode or not binary.exists():
        diagnostics = re.sub(r"(?m)^.*?sketch\.ino:", "sketch.ino:", proc.stderr)
        raise SketchBuildError(diagnostics.strip() or "compiler failed without diagnostics")
    return Firmware(binary=binary, cpp=cpp)
