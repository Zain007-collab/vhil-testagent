import {
  CPU, AVRIOPort, AVRTimer, AVRADC, portBConfig, portEConfig, portFConfig, portGConfig, portHConfig, portLConfig,
  adcConfig, timer0Config, timer1Config,
} from "avr8js";
import { loadHex } from "./avr_hex.js";

// ATmega2560 vectors occupy two instruction words; register values match avr-libc iomxx0_1.h.
const megaTimer0 = {
  ...timer0Config, compAInterrupt: 42, compBInterrupt: 44, ovfInterrupt: 46,
  compPortA: 0x2e, compPinA: 3, compPortB: 0x34, compPinB: 5,
};
const megaTimer3 = {
  ...timer1Config, captureInterrupt: 62, compAInterrupt: 64, compBInterrupt: 66,
  compCInterrupt: 68, ovfInterrupt: 70, TIFR: 0x38, TIMSK: 0x71,
  TCCRA: 0x90, TCCRB: 0x91, TCCRC: 0x92, TCNT: 0x94, ICR: 0x96,
  OCRA: 0x98, OCRB: 0x9a, OCRC: 0x9c,
  compPortA: 0x2e, compPinA: 3, compPortB: 0x2e, compPinB: 4,
  compPortC: 0x2e, compPinC: 5, OCFC: 8, OCIEC: 8,
};
const megaTimer5 = {
  ...megaTimer3, captureInterrupt: 92, compAInterrupt: 94, compBInterrupt: 96,
  compCInterrupt: 98, ovfInterrupt: 100, TIFR: 0x3a, TIMSK: 0x73,
  TCCRA: 0x120, TCCRB: 0x121, TCCRC: 0x122, TCNT: 0x124, ICR: 0x126,
  OCRA: 0x128, OCRB: 0x12a, OCRC: 0x12c,
  compPortA: 0x10b, compPinA: 3, compPortB: 0x10b, compPinB: 4,
  compPortC: 0x10b, compPinC: 5,
};

export function createMega(hex, inputs) {
  const cpu = new CPU(loadHex(hex, 262144, "ATmega2560"), 0x2100);
  const portE = new AVRIOPort(cpu, portEConfig);
  const portG = new AVRIOPort(cpu, portGConfig);
  const portB = new AVRIOPort(cpu, { ...portBConfig, pinChange: undefined });
  const portH = new AVRIOPort(cpu, portHConfig);
  const portF = new AVRIOPort(cpu, portFConfig);
  new AVRIOPort(cpu, portLConfig);
  new AVRTimer(cpu, megaTimer0);
  new AVRTimer(cpu, megaTimer3);
  new AVRTimer(cpu, megaTimer5);
  const adc = new AVRADC(cpu, { ...adcConfig, adcInterrupt: 58 });
  inputs.forEach((value, index) => { adc.channelValues[index + 3] = value * 5; });
  // Arduino initializes timers 1, 2 and 4, but their output/interrupt behavior is not modeled.
  for (const [address, mask, name] of [
    [0x80, 0xfc, "timer 1 output"], [0xb0, 0xf0, "timer 2 output"], [0xa0, 0xfc, "timer 4 output"],
    [0x6f, 0x2f, "timer 1 interrupt"], [0x70, 0x07, "timer 2 interrupt"], [0x72, 0x2f, "timer 4 interrupt"],
  ]) {
    cpu.writeHooks[address] = (value) => {
      if (value & mask) throw new Error(`Unsupported Mega peripheral: ${name}`);
    };
  }
  return { cpu, portB, portE, portF, portG, portH, adc };
}
