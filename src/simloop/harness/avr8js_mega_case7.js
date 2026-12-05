import { PinState, avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";

try {
  const [hexPath, inputArg] = Deno.args;
  const inputs = JSON.parse(inputArg);
  if (!hexPath || !Array.isArray(inputs) || inputs.length !== 3 ||
      inputs.some((value) => typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1)) {
    throw new Error("Expected HEX and three normalized potentiometer values");
  }
  const { cpu, portE } = createMega(await Deno.readTextFile(hexPath), inputs);

  const start = 50 * 16000;
  const end = 100 * 16000;
  let previousState = portE.pinState(4);
  let previousCycle = 0;
  let highCycles = 0;
  let lowCycles = 0;
  let undefinedCycles = 0;
  let transitions = 0;
  function accumulate(until) {
    const cycles = Math.max(0, Math.min(until, end) - Math.max(previousCycle, start));
    if (previousState === PinState.High) highCycles += cycles;
    else if (previousState === PinState.Low) lowCycles += cycles;
    else undefinedCycles += cycles;
    previousCycle = until;
  }
  portE.addListener(() => {
    const state = portE.pinState(4);
    if (state !== previousState) {
      accumulate(cpu.cycles);
      previousState = state;
      transitions++;
    }
  });
  while (cpu.cycles < end) {
    avrInstruction(cpu);
    cpu.tick();
  }
  accumulate(end);
  console.log(JSON.stringify({
    simulator: "avr8js-mega-case7", inputs, pin: 2, start_ms: 50, end_ms: 100,
    high_cycles: highCycles, low_cycles: lowCycles, undefined_cycles: undefinedCycles, transitions,
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
