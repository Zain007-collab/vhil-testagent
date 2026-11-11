"""Protocol-level tests of the native vHIL runtime core with a small driver program."""

import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import threading

import pytest

RUNTIME = Path(__file__).resolve().parents[1] / "src/simloop/vhil/runtime"
COMPILER = shutil.which("c++")

DRIVER = r"""
#include "vhil_core.h"
#include <string.h>

static void on_edge(void *) { vhil_serial_write("I", 1); }

static int recurse(int n) {
    volatile char pad[1024];
    pad[0] = (char)n;
    return recurse(n + 1) + pad[0];
}

static void idle() { for (;;) vhil_advance_us(1000); }

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "";
    if (!strcmp(mode, "busywait")) {
        vhil_pin_mode(2, VHIL_MODE_INPUT_PULLUP);
        vhil_pin_mode(13, VHIL_MODE_OUTPUT);
        while (vhil_read(2)) {}
        vhil_write(13, 1);
        idle();
    } else if (!strcmp(mode, "pollclock")) {
        vhil_pin_mode(13, VHIL_MODE_OUTPUT);
        uint64_t start = vhil_poll_time_us();
        while (vhil_poll_time_us() - start < 5000) {}
        vhil_write(13, 1);
        idle();
    } else if (!strcmp(mode, "crash")) {
        vhil_advance_us(1000);
        int *volatile target = nullptr;
        *target = 1;
    } else if (!strcmp(mode, "overflow")) {
        vhil_advance_us(1000);
        return recurse(0);
    } else if (!strcmp(mode, "pwm_sr")) {
        vhil_write(11, 1);           /* DS */
        vhil_pwm(12, 1.0, 1000.0);   /* SHCP rising edge via PWM */
        vhil_pwm(12, 0.0, 1000.0);
        vhil_write(8, 1);            /* STCP latches */
        idle();
    } else if (!strcmp(mode, "isr")) {
        vhil_pin_mode(2, VHIL_MODE_INPUT_PULLUP);
        vhil_attach_isr(2, on_edge, nullptr, VHIL_EDGE_CHANGE);
        vhil_interrupts(0);
        vhil_advance_us(1500);       /* inputs toggle at 1000 us while masked */
        vhil_interrupts(1);
        idle();
    }
    return 0;
}
"""

pytestmark = pytest.mark.skipif(COMPILER is None, reason="requires a C++ compiler")


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    build = tmp_path_factory.mktemp("vhil")
    (build / "driver.cpp").write_text(DRIVER)
    binary = build / "driver"
    subprocess.run(
        [COMPILER, "-std=c++17", "-O0", "-Wall", "-Wextra", "-I", str(RUNTIME),
         str(build / "driver.cpp"), str(RUNTIME / "vhil_core.cpp"), "-o", str(binary)],
        check=True, capture_output=True, text=True, timeout=120,
    )
    return binary


class Firmware:
    def __init__(self, binary, mode, **env):
        self.proc = subprocess.Popen(
            [str(binary), mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, env={**os.environ, **env},
        )
        self.lines = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        for line in self.proc.stdout:
            self.lines.put(line.rstrip("\n"))
        self.lines.put(None)

    def read(self, timeout=5.0):
        return self.lines.get(timeout=timeout)

    def read_block(self):
        block = [self.read()]
        while block[-1] not in ("END", None):
            block.append(self.read())
        return block

    def send(self, *commands):
        self.proc.stdin.write("".join(f"{c}\n" for c in commands))
        self.proc.stdin.flush()

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=5)


@pytest.fixture
def run_firmware(driver):
    started = []

    def start(mode, **env):
        firmware = Firmware(driver, mode, **env)
        started.append(firmware)
        return firmware

    yield start
    for firmware in started:
        firmware.close()


def test_input_busy_wait_advances_virtual_time(run_firmware):
    fw = run_firmware("busywait")
    assert fw.read() == "AT 0"
    fw.send("RUN 1000")
    assert fw.read() == "AT 1000"
    fw.send("IN 2 0", "RUN 2000")
    assert fw.read() == "AT 2000"
    fw.send("SNAP")
    assert "P 13 2 1 -1.00000 0.0" in fw.read_block()


def test_clock_polling_loop_advances_virtual_time(run_firmware):
    fw = run_firmware("pollclock")
    assert fw.read() == "AT 0"
    fw.send("RUN 10000")
    assert fw.read() == "AT 10000"
    fw.send("SNAP")
    assert "P 13 2 1 -1.00000 0.0" in fw.read_block()


def test_zero_poll_cost_hangs_and_watchdog_reports_it(run_firmware):
    fw = run_firmware("busywait", VHIL_POLL_COST_US="0")
    assert fw.read() == "AT 0"
    fw.send("RUN 1000")
    with pytest.raises(queue.Empty):
        fw.read(timeout=0.5)
    fw.proc.send_signal(signal.SIGUSR1)
    block = fw.read_block()
    assert block[0] == "FROZEN hang 0"
    assert block[-1] == "END"
    assert fw.proc.wait(timeout=5) == 0


def test_invalid_poll_cost_is_rejected(run_firmware):
    fw = run_firmware("busywait", VHIL_POLL_COST_US="fast")
    assert fw.proc.wait(timeout=5) == 2
    assert "VHIL_POLL_COST_US" in fw.proc.stderr.read()


@pytest.mark.parametrize("mode", ["crash", "overflow"])
def test_faults_produce_a_crash_snapshot(run_firmware, mode):
    fw = run_firmware(mode)
    assert fw.read() == "AT 0"
    fw.send("RUN 1000000")
    block = fw.read_block()
    assert block[0] == "FROZEN crash 1000"
    assert block[-1] == "END"
    assert fw.proc.wait(timeout=5) == 4


def test_pwm_level_changes_clock_shift_registers(run_firmware):
    fw = run_firmware("pwm_sr", VHIL_SR="p11,p12,p8,c1,c0")
    assert fw.read() == "AT 0"
    fw.send("RUN 1000")
    assert fw.read() == "AT 1000"
    fw.send("SNAP")
    block = fw.read_block()
    assert "R 0 1 1" in block
    assert "P 12 0 0 0.00000 1000.0" in block


def test_masked_edges_coalesce_and_run_once_when_enabled(run_firmware):
    fw = run_firmware("isr")
    assert fw.read() == "AT 0"
    fw.send("RUN 1000")
    assert fw.read() == "AT 1000"
    fw.send("IN 2 0", "IN 2 1", "RUN 2000")
    assert fw.read() == "AT 2000"
    fw.send("SNAP")
    assert "T 49" in fw.read_block()  # one "I" from the ISR
