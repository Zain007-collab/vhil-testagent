import { PinState } from "avr8js";

export function attachShiftChain(portF) {
  let shift1 = 0, shift2 = 0, known1 = 0, known2 = 0, latched1 = null, latched2 = null;
  let clock = portF.pinState(2), latch = portF.pinState(1), invalidEdges = 0;
  portF.addListener(() => {
    const newClock = portF.pinState(2), newLatch = portF.pinState(1);
    if (newClock === PinState.High && clock === PinState.Low) {
      const data = portF.pinState(0);
      if (data !== PinState.Low && data !== PinState.High) {
        invalidEdges++;
      } else {
        shift2 = ((shift2 << 1) | ((shift1 >> 7) & 1)) & 255;
        shift1 = ((shift1 << 1) | (data === PinState.High ? 1 : 0)) & 255;
        known2 = ((known2 << 1) | ((known1 >> 7) & 1)) & 255;
        known1 = ((known1 << 1) | 1) & 255;
      }
    }
    if (newLatch === PinState.High && latch === PinState.Low) {
      latched1 = known1 === 0xff ? shift1 : null;
      latched2 = known2 === 0xff ? shift2 : null;
    }
    clock = newClock;
    latch = newLatch;
  });
  return () => ({ sr1: latched1, sr2: latched2, invalid_edges: invalidEdges });
}
