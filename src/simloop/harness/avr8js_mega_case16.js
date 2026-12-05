import { avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";
import { attachShiftChain } from "./avr_shift595.js";

try {
  const [hexPath] = Deno.args;
  if (!hexPath) throw new Error("Expected HEX path");
  const { cpu, portE, portF } = createMega(await Deno.readTextFile(hexPath), [0, 0, 0]);
  const registers = attachShiftChain(portF);
  const events = [
    { time_ms: 200, value: 0 }, { time_ms: 260, value: 1 },
    { time_ms: 450, value: 0 }, { time_ms: 510, value: 1 },
    { time_ms: 700, value: 0 }, { time_ms: 760, value: 1 },
  ];
  const samples = [100, 350, 600, 850];
  const observed = [], applied = [];
  let eventIndex = 0, sampleIndex = 0;
  portE.setPin(4, true);
  while (cpu.cycles < 900 * 16000) {
    while (eventIndex < events.length && cpu.cycles >= events[eventIndex].time_ms * 16000) {
      const event = events[eventIndex++];
      portE.setPin(4, event.value === 1);
      applied.push({ time_us: Math.round(cpu.cycles / 16), value: event.value });
    }
    while (sampleIndex < samples.length && cpu.cycles >= samples[sampleIndex] * 16000) {
      const { sr1, sr2 } = registers();
      observed.push({ time_us: Math.round(cpu.cycles / 16), sr1, sr2 });
      sampleIndex++;
    }
    avrInstruction(cpu);
    cpu.tick();
  }
  console.log(JSON.stringify({
    simulator: "avr8js-mega-case16", applied, observed, invalid_edges: registers().invalid_edges,
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
