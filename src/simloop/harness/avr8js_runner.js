import {
  CPU, AVRIOPort, AVRTimer, PinState, avrInstruction,
  portBConfig, portCConfig, portDConfig, timer0Config, timer1Config, timer2Config,
} from "avr8js";

function loadHex(text) {
  const bytes = new Uint8Array(32768).fill(0xff);
  let base = 0;
  let finished = false;
  let loaded = false;
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    if (finished || !/^:(?:[0-9a-fA-F]{2})+$/.test(line)) {
      throw new Error("Invalid Intel HEX record");
    }
    const record = line.slice(1).match(/../g).map((part) => parseInt(part, 16));
    const size = record[0];
    if (record.length !== size + 5 || (record.reduce((a, b) => a + b, 0) & 255) !== 0) {
      throw new Error("Invalid Intel HEX length or checksum");
    }
    const address = record[1] * 256 + record[2];
    const type = record[3];
    const data = record.slice(4, -1);
    if (type === 0) {
      if (base + address + size > bytes.length) throw new Error("Firmware exceeds ATmega328P flash");
      bytes.set(data, base + address);
      loaded ||= size > 0;
    } else if (type === 1 && size === 0 && address === 0) {
      finished = true;
    } else if (type === 4 && size === 2 && address === 0) {
      base = (data[0] * 256 + data[1]) * 65536;
    } else {
      throw new Error(`Unsupported Intel HEX record type ${type}`);
    }
  }
  if (!finished || !loaded) throw new Error("Firmware missing data or EOF record");
  return new Uint16Array(bytes.buffer);
}

try {
  const [hexPath, durationArg, stimuliArg = "[]"] = Deno.args;
  const durationMs = Number(durationArg);
  if (!hexPath || !Number.isInteger(durationMs) || durationMs < 1 || durationMs > 10000) {
    throw new Error("Expected HEX path and duration between 1 and 10000 ms");
  }
  const cpu = new CPU(loadHex(await Deno.readTextFile(hexPath)));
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
