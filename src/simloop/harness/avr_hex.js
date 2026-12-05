export function loadHex(text, flashBytes, target) {
  const bytes = new Uint8Array(flashBytes).fill(0xff);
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
      if (base + address + size > bytes.length) throw new Error(`Firmware exceeds ${target} flash`);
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
