import { bindPage } from "./api.js";

const panel = document.getElementById("food-pair");
const input = document.getElementById("food-photo");
const run = document.getElementById("pair-run");
const save = document.getElementById("pair-export");
const status = document.getElementById("pair-status");
const evidence = document.getElementById("pair-evidence");
const history = document.getElementById("pair-history");
const summaryFile = document.getElementById("pair-summary-file");
const summaryDigest = document.getElementById("pair-summary-digest");
const summaryStatus = document.getElementById("pair-summary-status");
const summaryRows = document.getElementById("pair-summary-rows");
const summaryOpen = document.getElementById("pair-import");
const summaryProfile = "menuar.capture-pair-review.v1";
const rows = ["1", "2"].map((n) => ({
  canvas: document.getElementById("pair-view-" + n),
  title: document.getElementById("pair-label-" + n),
  metrics: document.getElementById("pair-metrics-" + n),
}));
let latest, count = 0, reports = [];
let active = true;
const seen = new Set();
function clear() {
  active = false;
  latest = undefined;
  reports = [];
  seen.clear();
  evidence.hidden = save.hidden = true;
  history.replaceChildren();
  summaryRows.replaceChildren();
  summaryFile.value = summaryDigest.value = summaryStatus.textContent = "";
  summaryFile.disabled = summaryDigest.disabled = summaryOpen.disabled = true;
  input.disabled = run.disabled = true;
  input.value = "";
  rows.forEach(({canvas, metrics}) => { canvas.width = 0; metrics.replaceChildren(); });
  status.textContent = "Workspace access changed. Reload this page.";
}
const page = bindPage("research", panel.dataset.context, clear);
window.addEventListener("pagehide", clear, {once: true});

const MAX_FILES = 8;
const SOF = [0xc0, 0xc1, 0xc2];

async function byteHash(bytes) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function checkHeader(buffer) {
  const view = new DataView(buffer);
  if (view.byteLength < 4 || view.getUint16(0) !== 0xffd8) throw new Error("Choose a valid JPEG.");
  for (let pos = 2; pos + 4 <= view.byteLength;) {
    if (view.getUint8(pos++) !== 0xff) break;
    while (pos < view.byteLength && view.getUint8(pos) === 0xff) pos++;
    if (pos + 3 > view.byteLength) break;
    const marker = view.getUint8(pos++);
    const length = view.getUint16(pos);
    if (marker === 0xda || marker === 0xd9 || length < 2 || pos + length > view.byteLength) break;
    if (SOF.includes(marker) && length >= 8) {
      const height = view.getUint16(pos + 3), width = view.getUint16(pos + 5);
      if (width < 24 || height < 24 || width * height > 16_000_000 || Math.max(width, height) > 8192) {
        throw new Error("JPEG dimensions exceed the capture check limits.");
      }
      return;
    }
    pos += length;
  }
  throw new Error("The JPEG frame header could not be read.");
}

async function photo(file) {
  if (file.size > 8 * 1024 * 1024) throw new Error("Each JPEG must be at most 8 MiB.");
  checkHeader(await file.arrayBuffer());
  const bitmap = await createImageBitmap(file, {imageOrientation: "from-image", colorSpaceConversion: "default"});
  try {
    const scale = Math.min(1, 512 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    if (Math.min(canvas.width, canvas.height) < 24) throw new Error("The photo is too narrow for comparison.");
    const context = canvas.getContext("2d", {willReadFrequently: true});
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const rgba = context.getImageData(0, 0, canvas.width, canvas.height).data;
    const gray = new Uint8Array(canvas.width * canvas.height);
    for (let i = 0; i < gray.length; ++i) {
      const j = i * 4;
      gray[i] = Math.round(0.2126 * rgba[j] + 0.7152 * rgba[j + 1] + 0.0722 * rgba[j + 2]);
    }
    let text = "";
    for (let offset = 0; offset < gray.length; offset += 8192) {
      text += String.fromCharCode(...gray.subarray(offset, offset + 8192));
    }
    const fingerprint = canvas.width + "×" + canvas.height + ":" + await byteHash(gray);
    return {canvas, fingerprint, input: {width: canvas.width, height: canvas.height, pixels: btoa(text)}};
  } finally {
    bitmap.close();
  }
}

function render(images, result) {
  for (const [index, row] of rows.entries()) {
    const source = images[index].canvas;
    const {corners, mean_luma, dark_fraction, bright_fraction} = result.views[index];
    row.title.textContent = "Photo " + (count - 1 + index);
    row.canvas.width = source.width;
    row.canvas.height = source.height;
    const ctx = row.canvas.getContext("2d");
    ctx.drawImage(source, 0, 0);
    for (const pair of result.pairs) {
      const [x, y] = pair.pixels[index];
      ctx.beginPath();
      ctx.arc(x, y, 4, 0, 2 * Math.PI);
      ctx.strokeStyle = pair.supported ? "#00efc6" : "#ffce68";
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    row.metrics.textContent = `${corners} corners · mean luma ${mean_luma}/255 · ` +
      `${(dark_fraction * 100).toFixed(1)}% dark · ${(bright_fraction * 100).toFixed(1)}% bright`;
  }
  const pending = result.status === "more_overlap_required";
  document.getElementById("pair-result").textContent =
    result.tentative_matches + " tentative matches · " + result.supported_matches +
    " passed the spatial overlap screen · camera calibration unverified.";
  document.getElementById("pair-action").textContent = pending ?
    "Take a bridge view between the two camera heights. Move about 15° toward the first position, " +
      "keep the food stationary and retain the same visible seeds or edges. The current pair lacks reliable overlap." :
    "Provide lens calibration for this camera and image grid before reconstructing. " +
      "For additional coverage, move about 15° around one visible side and keep landmarks from the latest photo in frame.";
  const row = document.createElement("li");
  row.textContent = `Photos ${count - 1} and ${count} · ${result.supported_matches} supported correspondences`;
  history.append(row);
  evidence.hidden = save.hidden = false;
}

run.addEventListener("click", async () => {
  const chosen = [...input.files];
  if (chosen.length !== (latest ? 1 : 2)) {
    status.textContent = latest ? "Choose one additional view." : "Choose exactly two views.";
    return;
  }
  run.disabled = input.disabled = true;
  status.textContent = "Checking reduced views…";
  try {
    await page.verify();
    const incoming = [];
    for (const file of chosen) incoming.push(await photo(file));
    if (!active) return;
    const fingerprints = incoming.map((image) => image.fingerprint);
    if (new Set(fingerprints).size !== incoming.length || fingerprints.some((hash) => seen.has(hash))) {
      status.textContent = "The decoded pixels match an earlier photo. Choose a different viewpoint.";
      return;
    }
    const images = latest ? [latest, ...incoming] : incoming;
    const result = await page.fetchCurrent("/capture-pair", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({views: images.map((image) => image.input)}),
    });
    page.assertCurrent();
    if (!active) return;
    count += chosen.length;
    latest = images[1];
    fingerprints.forEach((hash) => seen.add(hash));
    const {pairs: _measurements, ...summary} = result;
    reports.push({...summary, photo_numbers: [count - 1, count]});
    render(images, result);
    input.value = "";
    input.multiple = false;
    panel.querySelector("label[for='food-photo']").textContent = "Choose one additional JPEG";
    status.textContent = count === MAX_FILES ?
      "Capture budget reached. Study remains incomplete until calibrated reconstruction can be verified." :
      "Pair checked. Use the capture guidance or add another view.";
  } catch (error) {
    if (error.status === 409 || error.code === "workspace_access_unavailable") return;
    status.textContent = error.code === "capture_pair_duplicate_pixels" ?
      "The decoded pixels match. Choose a different viewpoint." :
      error.code === "capture_pair_busy" ? "A local overlap check is already running." :
      "The photo pair could not be checked. " + (error.status ? "" : error.message);
  } finally {
    try {
      page.assertCurrent();
      run.disabled = input.disabled = !active || count >= MAX_FILES;
    } catch {
      run.disabled = input.disabled = true;
    }
  }
});

save.addEventListener("click", async () => {
  try {
    await page.verify();
    page.assertCurrent();
  } catch {
    return;
  }
  if (!active) return;
  const bytes = new TextEncoder().encode(JSON.stringify({profile: summaryProfile, reports}, null, 2));
  const digest = await byteHash(bytes);
  if (!active) return;
  summaryStatus.textContent = "Saved summary SHA-256 " + digest;
  const file = new Blob([bytes], {type: "application/json"});
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = "menuar-capture-summary.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function checkedSummary(value) {
  if (value?.profile !== summaryProfile || !Array.isArray(value.reports) ||
      value.reports.length < 1 || value.reports.length >= MAX_FILES) throw new Error("Unknown report");
  return value.reports.map((row, i) => {
    const countOK = (n) => Number.isInteger(n) && n >= 0 && n <= 256;
    if (row?.calibration !== "unverified" || !countOK(row.tentative_matches) ||
        !countOK(row.supported_matches) || row.supported_matches > row.tentative_matches ||
        row.photo_numbers?.length !== 2 || row.photo_numbers[0] !== i + 1 ||
        row.photo_numbers[1] !== i + 2) throw new Error("Invalid report");
    return "Photos " + (i + 1) + " and " + (i + 2) + " · " + row.tentative_matches +
      " tentative matches · " + row.supported_matches + " supported · calibration unverified";
  });
}

summaryOpen.addEventListener("click", async () => {
  const file = summaryFile.files[0], expected = summaryDigest.value.trim().toLowerCase();
  summaryRows.replaceChildren();
  if (!file || file.size > 64 * 1024 || !/^[a-f0-9]{64}$/.test(expected)) {
    summaryStatus.textContent = "Choose a bounded summary and enter its separately supplied SHA-256.";
    return;
  }
  summaryOpen.disabled = true;
  try {
    await page.verify();
    const bytes = await file.arrayBuffer();
    if (await byteHash(bytes) !== expected) {
      if (active) summaryStatus.textContent = "SHA-256 mismatch. Summary was not opened.";
      return;
    }
    const rows = checkedSummary(JSON.parse(new TextDecoder("utf-8", {fatal: true}).decode(bytes)));
    await page.verify();
    if (!active) return;
    summaryRows.replaceChildren(...rows.map((line) => {
      const item = document.createElement("li");
      item.textContent = line;
      return item;
    }));
    summaryStatus.textContent = "Saved summary verified. No new matching was run.";
  } catch {
    if (active) summaryStatus.textContent = "The saved summary could not be opened.";
  } finally {
    summaryOpen.disabled = !active;
  }
});
