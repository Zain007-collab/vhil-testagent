"""Gap 3: version-pinned component knowledge for EmbedBench circuits.

Curated notes on how each Wokwi part behaves with the Arduino AVR core 1.8.6
and Servo library on an Arduino Mega. Only parts present in the task's
circuit are retrieved. The notes describe procedures (e.g. derive a segment
map from the listed connections) rather than task solutions.
"""

from __future__ import annotations

PINNED = "Arduino AVR core 1.8.6, Servo library 1.2, Wokwi parts (Arduino Mega 2560)"

NOTES = {
    "led": (
        "LED: lit when its anode `A` is HIGH and cathode `C` is LOW. With `C` on GND, drive `A` with "
        "digitalWrite(pin, HIGH) for on. analogWrite(pin, 0..255) on a PWM pin sets brightness."
    ),
    "pushbutton": (
        "Pushbutton: one contact to the MCU pin, the other to GND; use pinMode(pin, INPUT_PULLUP). "
        "digitalRead returns LOW while pressed. Test presses last 0.15 s, so detect the HIGH->LOW edge "
        "with a short debounce (about 20-50 ms) using millis(); never wait for release with a blocking "
        "loop that freezes other outputs, and never use delay() longer than the debounce."
    ),
    "rgb-led": (
        "RGB LED (common cathode, COM on GND): each channel is lit when its pin is HIGH. Use "
        "analogWrite(pin, value) with 0 = off and 255 = full; named colours are combinations of full "
        "channels (yellow = R+G, cyan = G+B, magenta/purple = R+B, white = R+G+B)."
    ),
    "7segment": (
        "7-segment display (common anode, COM to 5V): a segment is lit when its pin is LOW. Segments: "
        "A top, B top-right, C bottom-right, D bottom, E bottom-left, F top-left, G middle, DP dot. "
        "Digits (lit segments): 0=ABCDEF, 1=BC, 2=ABDEG, 3=ABCDG, 4=BCFG, 5=ACDFG, 6=ACDEFG, 7=ABC, "
        "8=ABCDEFG, 9=ABCDFG. Derive the bit for each segment from the Connections (which shift-register "
        "output Q0..Q7 or MCU pin drives A..G), then invert because lit means LOW."
    ),
    "74hc595": (
        "74HC595: write a byte with digitalWrite(latch, LOW); shiftOut(data, clock, MSBFIRST, b); "
        "digitalWrite(latch, HIGH). With MSBFIRST, bit 7 ends at Q7 and bit 0 at Q0. MR must be HIGH "
        "and OE LOW (usually wired). When registers are chained (Q7S -> next DS), shift the byte for the "
        "LAST register in the chain first, then pulse the latch once after all bytes."
    ),
    "led-bar-graph": (
        "LED bar graph: ten LEDs, segment i has anode `Ai` and cathode `Ci`. With cathodes on GND, "
        "digitalWrite(anode pin, HIGH) lights segment i. Check the Connections for which pin drives A1..A10."
    ),
    "slide-potentiometer": (
        "Slide potentiometer: SIG to an analog pin; analogRead returns 0..1023 linearly with position "
        "(0 at one end, 1023 at the other). Use map() or integer arithmetic; the extremes 0 and 1023 must "
        "produce the specified end behaviour exactly."
    ),
    "servo": (
        "Servo: #include <Servo.h>; Servo s; s.attach(pin) in setup(); s.write(angle) with 0..180 degrees. "
        "attach() alone moves the horn to 90 degrees, so write the initial angle immediately after attach. "
        "Keep the Servo object global."
    ),
}

GENERAL = (
    "Timing: the simulation checks states at specific times from reset; use millis() for schedules so "
    "that buttons and potentiometers are read continuously, and keep each displayed state stable as "
    "specified. Only the Arduino core and Servo.h are available."
)


def retrieve(task_components: list[dict]) -> str:
    kinds = []
    for comp in task_components:
        kind = comp["type"]
        if kind in NOTES and kind not in kinds:
            kinds.append(kind)
    lines = [f"### Component Knowledge ({PINNED})"]
    lines += [f"- {NOTES[k]}" for k in kinds]
    lines.append(f"- {GENERAL}")
    return "\n".join(lines)
