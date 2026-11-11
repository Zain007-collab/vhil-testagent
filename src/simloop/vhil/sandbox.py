"""Containment for natively executed firmware built from untrusted (e.g. LLM) source.

vHIL compiles sketches to host executables, so generated code is not isolated
the way an instruction-set emulator would isolate it. Three layers apply:

1. A source policy rejects includes outside the Arduino subset and host
   interfaces (processes, files, sockets, inline assembly, token pasting).
2. On macOS, the process runs under `sandbox-exec` with a deny-by-default
   profile that permits only reading system libraries and the binary.
3. Resource limits cap CPU time and memory and forbid file writes and
   new processes.

Without `sandbox-exec`, running requires VHIL_ALLOW_UNSANDBOXED=1, so the
weaker rlimit-only mode is an explicit choice.
"""

from __future__ import annotations

import os
import re
import resource
import shutil
import sys
from pathlib import Path

ALLOWED_INCLUDES = {
    "Arduino.h", "Servo.h", "avr/pgmspace.h", "avr/io.h", "avr/interrupt.h", "util/delay.h",
    "stdint.h", "stdbool.h", "math.h", "string.h", "ctype.h", "limits.h",
}
# Host interfaces forbidden wherever they appear as an identifier.
_FORBIDDEN_ANYWHERE = re.compile(
    r"(?<![\w.>])(system|popen|pclose|fork|vfork|execl|execlp|execle|execv|execvp|execve|posix_spawn\w*|"
    r"socket|dlopen|dlsym|syscall|ptrace|mmap|mprotect|getenv|setenv|putenv|chroot|setuid|setgid|"
    r"_exit|_Exit|atexit|asm|__asm__|__asm|__builtin_\w+|FILE|stdin|stdout|stderr|fopen|freopen|fdopen|"
    r"unlink|unlinkat|rmdir|chmod|chown|symlink|sigaction|environ|"
    r"std\s*::\s*(?:thread|system|filesystem|ifstream|ofstream|fstream))\b"
)
# Common words forbidden only as free-function calls (member calls such as
# Serial.write() or servo.read() are fine).
_FORBIDDEN_CALLS = re.compile(
    r"(?<![\w.>:])(open|openat|creat|read|write|pipe|dup|dup2|ioctl|fcntl|kill|raise|signal|rename|"
    r"remove|link|truncate|ftruncate|mkdir|chdir|connect|bind|listen|accept|sendto|recvfrom)\s*\("
)
_INCLUDE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.M)


class SourcePolicyError(ValueError):
    """The sketch uses an interface outside the simulated Arduino subset."""


def _strip_comments_and_strings(source: str) -> str:
    source = re.sub(r"/\*.*?\*/", " ", source, flags=re.S)
    source = re.sub(r"//[^\n]*", " ", source)
    return re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', '""', source)


def check_source_policy(source: str) -> None:
    for header in _INCLUDE.findall(source):
        if header.strip() not in ALLOWED_INCLUDES:
            raise SourcePolicyError(f"#include <{header}> is not available on the simulated Arduino Mega")
    code = _strip_comments_and_strings(source)
    if "##" in code:
        raise SourcePolicyError("token pasting (##) is not allowed in sketches")
    if re.search(r"^\s*#\s*(?:pragma|line|error)\b", code, re.M):
        raise SourcePolicyError("#pragma, #line and #error directives are not allowed in sketches")
    match = _FORBIDDEN_ANYWHERE.search(code) or _FORBIDDEN_CALLS.search(code)
    if match:
        raise SourcePolicyError(f"'{match.group(1)}' is a host interface, not part of the Arduino API")


def _profile(binary: Path) -> str:
    binary = binary.resolve()
    return f"""(version 1)
(deny default)
(allow process-exec (literal "{binary}"))
(allow file-read* (literal "/") (literal "{binary}") (subpath "/usr/lib") (subpath "/System") (subpath "/Library/Apple")
       (subpath "/private/var/db/dyld") (subpath "/private/var/db/timezone") (literal "/dev/null")
       (literal "/dev/urandom") (literal "/private/etc/localtime"))
(allow file-read-metadata)
(allow sysctl-read)
(allow signal (target self))
"""


def sandbox_available() -> bool:
    return sys.platform == "darwin" and shutil.which("sandbox-exec") is not None


def sandboxed_command(binary: Path) -> list[str]:
    if sandbox_available():
        return ["sandbox-exec", "-p", _profile(binary), str(binary.resolve())]
    if os.environ.get("VHIL_ALLOW_UNSANDBOXED") == "1":
        return [str(binary.resolve())]
    raise RuntimeError(
        "No process sandbox is available for native firmware execution; "
        "set VHIL_ALLOW_UNSANDBOXED=1 to accept rlimit-only containment"
    )


def limit_resources(cpu_seconds: int = 120, memory_bytes: int = 512 * 1024 * 1024) -> None:
    """preexec_fn for firmware processes."""
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    except (ValueError, OSError):
        pass
    try:
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    except (ValueError, OSError):
        pass  # not enforceable on macOS; the sandbox and CPU limit still apply
