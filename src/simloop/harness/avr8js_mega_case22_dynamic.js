import { PinState, avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";

try {
  const [hexPath] = Deno.args;
  if (!hexPath) throw new Error("Expected HEX path");
  const { cpu, portE, portG, adc } = createMega(await Deno.readTextFile(hexPath), [0, 0, 0]);
  const steps = [
    { time_ms: 50, values: [1, 0, 0] },
    { time_ms: 150, values: [1, 1, 0] },
    { time_ms: 250, values: [1, 1, 1] },
  ];
  const windows = [[100, 150], [200, 250], [300, 350]];
  const channels = [[portE, 4], [portE, 5], [portG, 5]].map(([port, pin]) => ({
    port, pin, state: port.pinState(pin), previous: 0,
    counts: windows.map(() => ({ high_cycles: 0, low_cycles: 0, undefined_cycles: 0 })),
  }));
  function accumulate(channel, until) {
    windows.forEach(([start, end], index) => {
      const cycles = Math.max(0, Math.min(until, end * 16000) - Math.max(channel.previous, start * 16000));
      const name = channel.state === PinState.High ? "high_cycles" :
        channel.state === PinState.Low ? "low_cycles" : "undefined_cycles";
      channel.counts[index][name] += cycles;
    });
    channel.previous = until;
  }
  for (const channel of channels) {
    channel.port.addListener(() => {
      const state = channel.port.pinState(channel.pin);
      if (state !== channel.state) {
        accumulate(channel, cpu.cycles);
        channel.state = state;
      }
    });
  }
  let step = 0;
  const applied = [];
  const end = 350 * 16000;
  while (cpu.cycles < end) {
    while (step < steps.length && cpu.cycles >= steps[step].time_ms * 16000) {
      const event = steps[step++];
      event.values.forEach((value, index) => { adc.channelValues[index + 3] = value * 5; });
      applied.push({ time_us: Math.round(cpu.cycles / 16), values: event.values });
    }
    avrInstruction(cpu);
    cpu.tick();
  }
  channels.forEach((channel) => accumulate(channel, end));
  console.log(JSON.stringify({
    simulator: "avr8js-mega-case22-dynamic", pins: [2, 3, 4], applied,
    windows: windows.map(([start_ms, end_ms], index) => ({
      start_ms, end_ms, channels: channels.map((channel) => channel.counts[index]),
    })),
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
