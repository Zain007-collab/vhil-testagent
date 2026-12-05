import {
  CPU, AVRIOPort, AVRTimer, PinState, avrInstruction,
  portBConfig, portCConfig, portDConfig, timer0Config, timer1Config, timer2Config,
} from "avr8js";
import { loadHex } from "./avr_hex.js";

try {
  const [hexPath, durationArg, stimuliArg = "[]"] = Deno.args;
  const durationMs = Number(durationArg);
  if (!hexPath || !Number.isInteger(durationMs) || durationMs < 1 || durationMs > 10000) {
    throw new Error("Expected HEX path and duration between 1 and 10000 ms");
  }
  const cpu = new CPU(loadHex(await Deno.readTextFile(hexPath), 32768, "ATmega328P"));
  new AVRTimer(cpu, timer0Config);
  new AVRTimer(cpu, timer1Config);
  new AVRTimer(cpu, timer2Config);
  const portB = new AVRIOPort(cpu, portBConfig);
  new AVRIOPort(cpu, portCConfig);
  const portD = new AVRIOPort(cpu, portDConfig);
  const stimuli = JSON.parse(stimuliArg);
  if (!Array.isArray(stimuli)) throw new Error("Stimuli must be an array");
  let lastTime = -1;
  for (const event of stimuli) {
    if (event.pin !== 2 || ![0, 1].includes(event.value) ||
        !Number.isInteger(event.time_us) || event.time_us <= lastTime ||
        event.time_us < 0 || event.time_us >= durationMs * 1000) {
      throw new Error("Invalid pin 2 stimulus");
    }
    lastTime = event.time_us;
  }
  const applied = [];
  let stimulusIndex = 0;
  const events = [];
  let previousState;
  portB.addListener(() => {
    const state = portB.pinState(5);
    if ((state === PinState.Low || state === PinState.High) && state !== previousState) {
      events.push({ time_us: Math.round(cpu.cycles / 16), pin: 13, value: state === PinState.High ? 1 : 0 });
      previousState = state;
    } else if (state !== PinState.Low && state !== PinState.High) {
      if (previousState !== undefined) {
        events.push({ time_us: Math.round(cpu.cycles / 16), pin: 13, value: 2 });
      }
      previousState = undefined;
    }
  });
  const limit = durationMs * 16000;
  while (cpu.cycles < limit) {
    while (stimulusIndex < stimuli.length && cpu.cycles >= stimuli[stimulusIndex].time_us * 16) {
      const event = stimuli[stimulusIndex++];
      portD.setPin(2, event.value === 1);
      applied.push({ time_us: Math.round(cpu.cycles / 16), pin: 2, value: event.value });
    }
    avrInstruction(cpu);
    cpu.tick();
  }
  console.log(JSON.stringify({ simulator: "avr8js", duration_ms: durationMs, clock_hz: 16000000, events, stimuli: applied }));
} catch (error) {
  console.error(error instanceof Error ? error.message : String(error));
  Deno.exit(1);
}
