// Minimal ZIP reader: returns the bytes of the n-th entry (central-directory order).
// Supports "stored" and "deflate", which is all the legacy FTA disk archives use.
// Uses the browser's native DecompressionStream, so there are no dependencies.
export async function readZipEntry(buf, index) {
  const v = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65557); i--) {
    if (v.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error("Not a zip file");
  const count = v.getUint16(eocd + 10, true);
  let p = v.getUint32(eocd + 16, true);
  for (let k = 0; k < count; k++) {
    if (v.getUint32(p, true) !== 0x02014b50) throw new Error("Corrupt zip directory");
    const method = v.getUint16(p + 10, true);
    const compSize = v.getUint32(p + 20, true);
    const nameLen = v.getUint16(p + 28, true), extraLen = v.getUint16(p + 30, true), commentLen = v.getUint16(p + 32, true);
    const local = v.getUint32(p + 42, true);
    if (k === index) {
      const start = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
      const data = buf.subarray(start, start + compSize);
      if (method === 0) return data.slice();
      if (method !== 8) throw new Error("Unsupported zip compression method " + method);
      const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
      return new Uint8Array(await new Response(stream).arrayBuffer());
    }
    p += 46 + nameLen + extraLen + commentLen;
  }
  throw new Error("Zip entry " + index + " not found");
}

// All file entries of a zip as [{ name, data }] (directories skipped).
export async function readZipAll(buf) {
  const v = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65557); i--) {
    if (v.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
  }
  if (eocd < 0) throw new Error("Not a zip file");
  const count = v.getUint16(eocd + 10, true);
  const names = [];
  let p = v.getUint32(eocd + 16, true);
  for (let k = 0; k < count; k++) {
    const nameLen = v.getUint16(p + 28, true), extraLen = v.getUint16(p + 30, true), commentLen = v.getUint16(p + 32, true);
    names.push(String.fromCharCode(...buf.subarray(p + 46, p + 46 + nameLen)));
    p += 46 + nameLen + extraLen + commentLen;
  }
  const out = [];
  for (let k = 0; k < count; k++) {
    if (names[k].endsWith("/")) continue;
    out.push({ name: names[k], data: await readZipEntry(buf, k) });
  }
  return out;
}
