import { avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";
import { attachShiftChain } from "./avr_shift595.js";

try {
  const [hexPath, caseId, mode = "default"] = Deno.args;
  if (!hexPath || !["35", "36"].includes(caseId) || !["default", "extra"].includes(mode)) {
    throw new Error("Expected HEX, case 35 or 36, and valid mode");
  }
  const { cpu, portF, adc } = createMega(await Deno.readTextFile(hexPath), [0, 0, 0]);
  const registers = attachShiftChain(portF);
  const events = caseId === "35" ?
    [{ time_ms: 500, values: [1, 0] }, { time_ms: 1000, values: [0, 0] }] :
    [{ time_ms: 500, values: [1, 0] }, { time_ms: 1000, values: [1, 1] },
      { time_ms: 1500, values: [0, 1] }];
  const sampleTimes = caseId === "35" ? [500, 1000, 1500] : [500, 1000, 1500, 2000];
  if (mode === "extra") {
    const time = sampleTimes[sampleTimes.length - 1];
    events.push({ time_ms: time, values: caseId === "35" ? [0.35, 0] : [0.5, 0] });
    sampleTimes.push(time + 500);
  }
  const applied = [], observed = [];
  let eventIndex = 0, sampleIndex = 0;
  while (cpu.cycles < (sampleTimes[sampleTimes.length - 1] + 1) * 16000) {
    while (sampleIndex < sampleTimes.length && cpu.cycles >= sampleTimes[sampleIndex] * 16000) {
      const { sr1, sr2 } = registers();
      observed.push({ time_us: Math.round(cpu.cycles / 16), sr1, sr2 });
      sampleIndex++;
    }
    while (eventIndex < events.length && cpu.cycles >= events[eventIndex].time_ms * 16000) {
      const event = events[eventIndex++];
      adc.channelValues[3] = event.values[0] * 5;
      adc.channelValues[4] = event.values[1] * 5;
      applied.push({ time_us: Math.round(cpu.cycles / 16), values: event.values });
    }
    avrInstruction(cpu);
    cpu.tick();
  }
  console.log(JSON.stringify({
    simulator: `avr8js-mega-case${caseId}`, applied, observed, invalid_edges: registers().invalid_edges,
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
