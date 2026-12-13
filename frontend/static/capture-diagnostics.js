// Bounded local PNG inspection. The file never becomes a URL, request or stored record.
export const MAX_PNG_BYTES = 2 * 1024 * 1024;
export const MAX_PNG_AXIS = 1024;
const signature = [137, 80, 78, 71, 13, 10, 26, 10];
const channelsByType = {0: 1, 2: 3, 4: 2, 6: 4};
const crcTable = Uint32Array.from({length: 256}, (_, value) => {
  for (let bit = 0; bit < 8; bit++) {
    value = (value >>> 1) ^ (value & 1 ? 0xedb88320 : 0);
  }
  return value;
});

function requirePNG(ok) {
  if (!ok) throw new Error("Choose a valid, non-animated 8-bit PNG.");
}

function readPNG(bytes) {
  requirePNG(signature.every((value, i) => value === bytes[i]));
  const view = new DataView(bytes.buffer);
  const chunks = [];
  let width, height, channels, count = 0, ended = false, dataEnded = false;
  for (let offset = 8; offset < bytes.length;) {
    requirePNG(++count <= 128 && bytes.length - offset >= 12);
    const size = view.getUint32(offset);
    const end = offset + 8 + size;
    requirePNG(end + 4 <= bytes.length);
    const type = String.fromCharCode(...bytes.subarray(offset + 4, offset + 8));
    requirePNG(/^[A-Za-z]{2}[A-Z][A-Za-z]$/.test(type));
    let crc = 0xffffffff;
    for (let i = offset + 4; i < end; i++) crc = (crc >>> 8) ^ crcTable[(crc ^ bytes[i]) & 255];
    requirePNG(((crc ^ 0xffffffff) >>> 0) === view.getUint32(end));
    const data = bytes.subarray(offset + 8, end);
    if (type === "IHDR") {
      requirePNG(count === 1 && size === 13);
      width = view.getUint32(offset + 8);
      height = view.getUint32(offset + 12);
      channels = channelsByType[data[9]];
      requirePNG(data[8] === 8 && channels && data[10] === 0 && data[11] === 0 && data[12] === 0);
      if (width < 1 || height < 1 || width > MAX_PNG_AXIS || height > MAX_PNG_AXIS) {
        throw new Error("Image dimensions exceed the 1024 × 1024 pixel limit.");
      }
    } else if (type === "IDAT") {
      requirePNG(width && !dataEnded);
      chunks.push(data);
    } else if (type === "IEND") {
      requirePNG(size === 0 && end + 4 === bytes.length);
      ended = true;
    } else {
      requirePNG(width && type[0] === type[0].toLowerCase() && !["acTL", "fcTL", "fdAT", "tRNS"].includes(type));
      dataEnded ||= chunks.length > 0;
    }
    offset = end + 4;
  }
  requirePNG(ended && chunks.some((chunk) => chunk.length > 0));
  return {width, height, channels, chunks};
}

async function inflate(chunks, size, signal) {
  const pixels = new Uint8Array(size);
  const reader = new Blob(chunks).stream().pipeThrough(new DecompressionStream("deflate")).getReader();
  let offset = 0;
  try {
    while (true) {
      signal.throwIfAborted();
      const {value, done} = await reader.read();
      if (done) break;
      requirePNG(offset + value.length <= size);
      pixels.set(value, offset);
      offset += value.length;
    }
    requirePNG(offset === size);
    return pixels;
  } catch {
    signal.throwIfAborted();
    requirePNG(false);
  } finally {
    await reader.cancel().catch(() => {});
  }
}

function paeth(left, above, upperLeft) {
  const target = left + above - upperLeft;
  const a = Math.abs(target - left), b = Math.abs(target - above), c = Math.abs(target - upperLeft);
  return a <= b && a <= c ? left : b <= c ? above : upperLeft;
}

function measure(bytes, width, height, channels) {
  const rowSize = width * channels + 1;
  let opacity = 0, luma = 0, dark = 0, bright = 0, nonOpaque = 0;
  for (let y = 0; y < height; y++) {
    const start = y * rowSize;
    const filter = bytes[start];
    requirePNG(filter <= 4);
    for (let offset = 1; filter && offset < rowSize; offset++) {
      const i = start + offset;
      const l = offset > channels ? bytes[i - channels] : 0;
      const u = y ? bytes[i - rowSize] : 0;
      const ul = y && offset > channels ? bytes[i - rowSize - channels] : 0;
      if (filter === 1) bytes[i] += l;
      if (filter === 2) bytes[i] += u;
      if (filter === 3) bytes[i] += (l + u) >>> 1;
      if (filter === 4) bytes[i] += paeth(l, u, ul);
    }
    for (let i = start + 1; i < start + rowSize; i += channels) {
      const alpha = channels % 2 === 0 ? bytes[i + channels - 1] : 255;
      const value = channels >= 3 ? 0.2126 * bytes[i] + 0.7152 * bytes[i + 1] + 0.0722 * bytes[i + 2] : bytes[i];
      opacity += alpha;
      luma += value * alpha;
      if (value < 35) dark += alpha;
      if (value > 225) bright += alpha;
      if (alpha < 255) nonOpaque++;
    }
  }
  return {
    mean: opacity ? luma / opacity : null,
    dark: opacity ? 100 * dark / opacity : null,
    bright: opacity ? 100 * bright / opacity : null,
    nonOpaque: 100 * nonOpaque / (width * height),
  };
}

export async function inspectPNG(file, signal) {
  if (!file.size || file.size > MAX_PNG_BYTES) throw new Error("PNG files must be at most 2 MiB.");
  if (file.type && file.type !== "image/png") requirePNG(false);
  const bytes = new Uint8Array(await file.arrayBuffer());
  signal.throwIfAborted();
  const {width, height, channels, chunks} = readPNG(bytes);
  const pixels = await inflate(chunks, height * (width * channels + 1), signal);
  const measures = measure(pixels, width, height, channels);
  const buffer = await crypto.subtle.digest("SHA-256", bytes);
  signal.throwIfAborted();
  const digest = Array.from(new Uint8Array(buffer), (value) => value.toString(16).padStart(2, "0")).join("");
  return {width, height, digest, ...measures};
}
