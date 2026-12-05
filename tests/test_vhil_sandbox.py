"""Containment of natively executed firmware."""

import shutil
import subprocess
from pathlib import Path

import pytest

from simloop.vhil.netlist import build_circuit
from simloop.vhil.sandbox import (
    SourcePolicyError, check_source_policy, limit_resources, sandbox_available, sandboxed_command,
)
from simloop.vhil.simulator import Simulation
from simloop.vhil.sketch import SketchBuildError, build_sketch

COMPILER = shutil.which("c++")
BLINK = """
const int LED = 2;
void setup() { pinMode(LED, OUTPUT); Serial.begin(9600); Serial.write('k'); }
void loop() { digitalWrite(LED, HIGH); delay(500); digitalWrite(LED, LOW); delay(500); }
"""
DIAGRAM = {
    "parts": [
        {"type": "wokwi-arduino-mega", "id": "mega", "attrs": {}},
        {"type": "wokwi-led", "id": "led1", "attrs": {"color": "red"}},
    ],
    "connections": [["mega:2", "led1:A", "", []], ["led1:C", "mega:GND.1", "", []]],
}


@pytest.mark.parametrize("source", [
    '#include <fstream>\nvoid setup(){} void loop(){}',
    'void setup(){ system("ls"); } void loop(){}',
    'void setup(){ int fd = open("/tmp/x", 1); } void loop(){}',
    'void setup(){ FILE *f; } void loop(){}',
    '#define CAT(a,b) a##b\nvoid setup(){} void loop(){}',
    'void setup(){ asm("nop"); } void loop(){}',
    'void setup(){ __builtin_trap(); } void loop(){}',
])
def test_policy_rejects_host_interfaces(source):
    with pytest.raises(SourcePolicyError):
        check_source_policy(source)


def test_policy_allows_arduino_member_calls_and_comments():
    check_source_policy(
        '#include <Servo.h>\n// system("x") in a comment\nServo s;\n'
        'void setup(){ Serial.write(1); s.write(90); s.read(); String t = "open(";}\nvoid loop(){}'
    )


def test_policy_violation_is_reported_as_build_error(tmp_path):
    with pytest.raises(SketchBuildError, match="host interface"):
        build_sketch('void setup(){ system("ls"); } void loop(){}', tmp_path)


@pytest.mark.skipif(COMPILER is None or not sandbox_available(), reason="requires a C++ compiler and sandbox-exec")
def test_sandboxed_firmware_runs(tmp_path):
    firmware = build_sketch(BLINK, tmp_path)
    with Simulation(firmware.binary, build_circuit(DIAGRAM)) as sim:
        sim.run_until(0.25)
        assert sim.led("led1") == 1.0
        sim.run_until(0.75)
        assert sim.led("led1") == 0.0
        assert sim.serial() == "k"
        assert sim.frozen is None


@pytest.mark.skipif(COMPILER is None or not sandbox_available(), reason="requires a C++ compiler and sandbox-exec")
def test_sandbox_blocks_file_writes_and_process_creation(tmp_path):
    escape = tmp_path / "escape.cpp"
    target = tmp_path / "written.txt"
    escape.write_text(
        "#include <stdio.h>\n#include <stdlib.h>\n#include <unistd.h>\n"
        f'int main() {{ FILE *f = fopen("{target}", "w"); if (f) {{ fputs("x", f); fclose(f); }}\n'
        "  int pid = fork(); if (pid == 0) _exit(0);\n"
        '  printf("%s %s\\n", f ? "file" : "nofile", pid >= 0 ? "fork" : "nofork"); return 0; }\n'
    )
    binary = tmp_path / "escape"
    subprocess.run([COMPILER, str(escape), "-o", str(binary)], check=True, capture_output=True, timeout=120)
    proc = subprocess.run(sandboxed_command(binary), capture_output=True, text=True, timeout=30,
                          preexec_fn=limit_resources)
    assert not target.exists()
    assert "nofile" in proc.stdout
    assert "nofork" in proc.stdout


@pytest.mark.skipif(COMPILER is None or not sandbox_available(), reason="requires a C++ compiler and sandbox-exec")
def test_firmware_hanging_before_setup_is_recorded_as_frozen(tmp_path):
    source = "struct Spin { Spin() { volatile int x = 0; for (;;) { x++; } } } spin;\nvoid setup(){}\nvoid loop(){}\n"
    firmware = build_sketch(source, tmp_path)
    with Simulation(firmware.binary, build_circuit(DIAGRAM), wall_timeout_s=2) as sim:
        assert sim.frozen is not None
        sim.run_until(1.0)
        assert sim.led("led1") == 0.0
