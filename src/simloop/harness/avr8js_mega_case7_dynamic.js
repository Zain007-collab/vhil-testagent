import { PinState, avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";

try {
  const [hexPath] = Deno.args;
  if (!hexPath) throw new Error("Expected HEX path");
  const { cpu, portE, adc } = createMega(await Deno.readTextFile(hexPath), [0, 0, 0]);
  const events = [
    { time_ms: 50, values: [1, 0, 0.25] }, { time_ms: 150, values: [1, 0, 0.5] },
    { time_ms: 250, values: [0.25, 0.75, 0.5] }, { time_ms: 350, values: [1, 1, 0] },
  ];
  const windows = [[100, 150], [200, 250], [300, 350], [400, 450]];
  const counts = windows.map(() => ({ high_cycles: 0, low_cycles: 0, undefined_cycles: 0 }));
  let state = portE.pinState(4), previous = 0;
  function accumulate(until) {
    windows.forEach(([start, end], index) => {
      const cycles = Math.max(0, Math.min(until, end * 16000) - Math.max(previous, start * 16000));
      const key = state === PinState.High ? "high_cycles" : state === PinState.Low ? "low_cycles" : "undefined_cycles";
      counts[index][key] += cycles;
    });
    previous = until;
  }
  portE.addListener(() => {
    const next = portE.pinState(4);
    if (next !== state) {
      accumulate(cpu.cycles);
      state = next;
    }
  });
  let index = 0;
  const applied = [], end = 450 * 16000;
  while (cpu.cycles < end) {
    while (index < events.length && cpu.cycles >= events[index].time_ms * 16000) {
      const event = events[index++];
      event.values.forEach((value, i) => { adc.channelValues[i + 3] = value * 5; });
      applied.push({ time_us: Math.round(cpu.cycles / 16), values: event.values });
    }
    avrInstruction(cpu);
    cpu.tick();
  }
  accumulate(end);
  console.log(JSON.stringify({
    simulator: "avr8js-mega-case7-dynamic", pin: 2, applied,
    windows: windows.map(([start_ms, end_ms], i) => ({ start_ms, end_ms, ...counts[i] })),
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
