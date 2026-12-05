import { PinState, avrInstruction } from "avr8js";
import { createMega } from "./avr8js_mega_peripherals.js";

try {
  const [hexPath, inputArg] = Deno.args;
  const inputs = JSON.parse(inputArg);
  if (!hexPath || !Array.isArray(inputs) || inputs.length !== 3 ||
      inputs.some((value) => typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1)) {
    throw new Error("Expected HEX and three normalized potentiometer values");
  }
  const { cpu, portB, portE, portG, portH } = createMega(await Deno.readTextFile(hexPath), inputs);
  const start = 50 * 16000, end = 100 * 16000;
  const pins = [[portE, 4], [portE, 5], [portG, 5], [portE, 3], [portH, 3],
    [portH, 4], [portH, 5], [portH, 6], [portB, 4], [portB, 5]];
  const channels = pins.map(([port, pin]) => ({
    port, pin, state: port.pinState(pin), previous: 0, high: 0, low: 0, undefined: 0,
  }));
  function accumulate(channel, until) {
    const cycles = Math.max(0, Math.min(until, end) - Math.max(channel.previous, start));
    if (channel.state === PinState.High) channel.high += cycles;
    else if (channel.state === PinState.Low) channel.low += cycles;
    else channel.undefined += cycles;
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
  while (cpu.cycles < end) {
    avrInstruction(cpu);
    cpu.tick();
  }
  channels.forEach((channel) => accumulate(channel, end));
  console.log(JSON.stringify({
    simulator: "avr8js-mega-case29", inputs, pins: [2,3,4,5,6,7,8,9,10,11], start_ms: 50, end_ms: 100,
    channels: channels.map(({ high, low, undefined: unconfigured }) => ({
      high_cycles: high, low_cycles: low, undefined_cycles: unconfigured,
    })),
  }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
