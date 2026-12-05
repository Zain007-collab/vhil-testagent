import { PinState, avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";
import { attachShiftChain } from "./avr_shift595.js";

try {
  const [hexPath, mode = "default"] = Deno.args;
  if (!hexPath || !["default", "extra"].includes(mode)) throw new Error("Expected HEX path and valid mode");
  const { cpu, portB, portE, portF, portG, portH, adc } = createMega(await Deno.readTextFile(hexPath), [0, 0, 0]);
  const registers = attachShiftChain(portF);
  const pins = [[portE, 4], [portE, 5], [portG, 5], [portE, 3], [portH, 3],
    [portH, 4], [portH, 5], [portH, 6], [portB, 4], [portB, 5]];
  const events = [{ time_ms: 500, value: 1 }, { time_ms: 1000, value: 0 }];
  const samples = [500, 1000, 1500], observed = [], applied = [];
  if (mode === "extra") {
    events.push({ time_ms: 1500, value: 0.35 });
    samples.push(2000);
  }
  let eventIndex = 0, sampleIndex = 0;
  while (cpu.cycles < (samples[samples.length - 1] + 1) * 16000) {
    while (sampleIndex < samples.length && cpu.cycles >= samples[sampleIndex] * 16000) {
      const { sr1, sr2 } = registers();
      const bar = pins.map(([port, pin]) => {
        const state = port.pinState(pin);
        return state === PinState.Low ? 0 : state === PinState.High ? 1 : 2;
      });
      observed.push({ time_us: Math.round(cpu.cycles / 16), sr1, sr2, bar });
      sampleIndex++;
    }
    while (eventIndex < events.length && cpu.cycles >= events[eventIndex].time_ms * 16000) {
      const event = events[eventIndex++];
      adc.channelValues[3] = event.value * 5;
      applied.push({ time_us: Math.round(cpu.cycles / 16), value: event.value });
    }
    avrInstruction(cpu);
    cpu.tick();
  }
  console.log(JSON.stringify({
    simulator: "avr8js-mega-case44", applied, observed, invalid_edges: registers().invalid_edges,
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
