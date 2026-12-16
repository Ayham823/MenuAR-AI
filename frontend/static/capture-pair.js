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
const sessionProfile = "menuar.capture-session.v1";
const sessionPanel = document.getElementById("session-panel");
const sessionCoverage = document.getElementById("session-coverage");
const sessionMatrix = document.getElementById("session-matrix");
const sessionViews = document.getElementById("session-views");
const sessionRequest = document.getElementById("session-request");
const rows = ["1", "2"].map((n) => ({
  canvas: document.getElementById("pair-view-" + n),
  title: document.getElementById("pair-label-" + n),
  metrics: document.getElementById("pair-metrics-" + n),
}));
let latest, count = 0, reports = [];
let views = [], links = [];
let active = true;
const seen = new Set();
function clear() {
  active = false;
  latest = undefined;
  reports = [];
  views = [];
  links = [];
  sessionPanel.hidden = true;
  sessionMatrix.replaceChildren();
  sessionViews.replaceChildren();
  sessionCoverage.textContent = sessionRequest.textContent = "";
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
const MAX_TOTAL = 16;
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

function render(images, result, numbers) {
  for (const [index, row] of rows.entries()) {
    const source = images[index].canvas;
    const {corners, mean_luma, dark_fraction, bright_fraction} = result.views[index];
    row.title.textContent = "Photo " + numbers[index];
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
  row.textContent = `Photos ${numbers[0]} and ${numbers[1]} · ${result.supported_matches} supported correspondences`;
  history.append(row);
  evidence.hidden = save.hidden = false;
}


const keptViews = () => views.filter((view) => !view.removed);
const linked = (link) => link.supported > 0 && link.status !== "more_overlap_required";

function groups() {
  const members = keptViews().map((view) => view.number);
  const parent = new Map(members.map((n) => [n, n]));
  const find = (n) => parent.get(n) === n ? n : find(parent.get(n));
  for (const link of links) {
    if (linked(link) && parent.has(link.a) && parent.has(link.b)) parent.set(find(link.a), find(link.b));
  }
  const found = new Map();
  for (const n of members) found.set(find(n), [...(found.get(find(n)) || []), n]);
  return [...found.values()];
}

function neighbours(number) {
  return links.filter((link) => linked(link) && (link.a === number || link.b === number))
    .map((link) => link.a === number ? link.b : link.a)
    .filter((n) => keptViews().some((view) => view.number === n));
}

function request() {
  const kept = keptViews();
  if (kept.length < 2) return "Add views until two remain in the session.";
  const newest = kept[kept.length - 1];
  const previous = kept[kept.length - 2];
  if (!neighbours(newest.number).length) {
    return `Photo ${newest.number} links to no earlier photo. Remove it and retake about 15° back ` +
      `toward photo ${previous.number}, keeping the same seeds or edges in frame.`;
  }
  const parts = groups();
  if (parts.length > 1) {
    const [main, other] = [...parts].sort((x, y) => y.length - x.length);
    return `Photos ${other.join(", ")} are not linked to photos ${main.join(", ")}. Take a bridge view ` +
      `between photo ${other[other.length - 1]} and photo ${main[main.length - 1]}.`;
  }
  if (kept.length >= MAX_FILES) {
    return "Capture budget reached with all photos linked. Coverage of unseen sides and scale stay unknown " +
      "until calibrated reconstruction.";
  }
  return `All ${kept.length} photos are linked. Next: move about 15° further around the food from photo ` +
    `${newest.number}, keeping its landmarks in frame. Angular coverage is a capture heuristic; the ` +
    "cameras are not calibrated.";
}

function cell(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (tag === "th") node.scope = "col";
  return node;
}

function thumbnail(view) {
  // A small copy of the photo already decoded in this tab; nothing is uploaded.
  const small = document.createElement("canvas");
  const scale = 112 / Math.max(view.canvas.width, view.canvas.height);
  small.width = Math.round(view.canvas.width * scale);
  small.height = Math.round(view.canvas.height * scale);
  small.className = "session-thumb";
  small.setAttribute("aria-hidden", "true");
  small.getContext("2d").drawImage(view.canvas, 0, 0, small.width, small.height);
  return small;
}

function showSession() {
  const kept = keptViews();
  const parts = groups();
  sessionPanel.hidden = !views.length;
  sessionCoverage.textContent = parts.length === 1 && kept.length > 1 ?
    `${kept.length} photos linked in one group by supported correspondences.` :
    `${kept.length} photos in ${parts.length} unlinked groups: ` +
      parts.map((part) => "photos " + part.join(", ")).join(" | ") + ".";
  const header = document.createElement("tr");
  header.append(cell("th", "Photo"), ...kept.map((view) => cell("th", String(view.number))));
  const body = kept.map((row) => {
    const line = document.createElement("tr");
    const name = cell("th", "Photo " + row.number);
    name.scope = "row";
    line.append(name, ...kept.map((column) => {
      if (column.number === row.number) return cell("td", "—");
      const link = links.find((l) => (l.a === row.number && l.b === column.number) ||
        (l.b === row.number && l.a === column.number));
      return cell("td", link ? (linked(link) ? String(link.supported) : "0 · weak") : "not checked");
    }));
    return line;
  });
  const caption = document.createElement("caption");
  caption.textContent = "Supported correspondences between kept photos";
  sessionMatrix.replaceChildren(caption, header, ...body);
  sessionViews.replaceChildren(...views.map((view) => {
    const item = document.createElement("li");
    item.append(thumbnail(view));
    if (view.removed) {
      item.classList.add("removed");
      item.append(`Photo ${view.number} · removed from the session`);
      return item;
    }
    const near = neighbours(view.number);
    item.append(`Photo ${view.number} · ` + (near.length ? "linked to " + near.join(", ") : "not linked") + " ");
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "button button--secondary";
    remove.textContent = "Remove photo " + view.number;
    remove.addEventListener("click", () => {
      if (!active) return;
      view.removed = true;
      const kept = views.filter((v) => !v.removed);
      latest = kept[kept.length - 1];
      input.multiple = !latest;
      panel.querySelector("label[for='food-photo']").textContent = latest ?
        "Choose one additional JPEG" : "Choose the first two JPEGs in capture order";
      run.disabled = input.disabled = kept.length >= MAX_FILES;
      status.textContent = `Photo ${view.number} removed. Its checks no longer count toward coverage.`;
      showSession();
    });
    item.append(remove);
    return item;
  }));
  sessionRequest.textContent = request();
}

async function compare(first, second) {
  return page.fetchCurrent("/capture-pair", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({views: [first.input, second.input]}),
  });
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
    const result = await compare(images[0], images[1]);
    page.assertCurrent();
    if (!active) return;
    const fresh = incoming.map((image) => ({...image, number: ++count, removed: false}));
    views.push(...fresh);
    const numbers = [images[0].number ?? fresh[0].number, fresh[fresh.length - 1].number];
    const newest = fresh[fresh.length - 1];
    latest = newest;
    fingerprints.forEach((hash) => seen.add(hash));
    const {pairs: _measurements, ...summary} = result;
    reports.push({...summary, photo_numbers: numbers});
    links.push({a: numbers[0], b: numbers[1], tentative: result.tentative_matches,
      supported: result.supported_matches, status: result.status});
    render(images, result, numbers);
    const earlier = keptViews().filter((view) => view.number < numbers[0]);
    for (const [index, view] of earlier.entries()) {
      status.textContent = `Linking photo ${newest.number} with earlier photo ${view.number} ` +
        `(${index + 1} of ${earlier.length})…`;
      const extra = await compare(view, newest);
      page.assertCurrent();
      if (!active) return;
      links.push({a: view.number, b: newest.number, tentative: extra.tentative_matches,
        supported: extra.supported_matches, status: extra.status});
    }
    showSession();
    input.value = "";
    input.multiple = false;
    panel.querySelector("label[for='food-photo']").textContent = "Choose one additional JPEG";
    status.textContent = keptViews().length >= MAX_FILES ?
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
      run.disabled = input.disabled = !active || keptViews().length >= MAX_FILES || count >= MAX_TOTAL;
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
  const session = {
    profile: sessionProfile,
    views: views.map(({number, fingerprint, input: {width, height}, removed}) =>
      ({number, fingerprint, width, height, removed})),
    reports,
    links,
    groups: groups(),
  };
  const bytes = new TextEncoder().encode(JSON.stringify(session, null, 2));
  const digest = await byteHash(bytes);
  if (!active) return;
  summaryStatus.textContent = "Saved summary SHA-256 " + digest;
  const file = new Blob([bytes], {type: "application/json"});
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = "menuar-capture-session.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

function checkedSummary(value) {
  const countOK = (n) => Number.isInteger(n) && n >= 0 && n <= 256;
  const session = value?.profile === sessionProfile;
  if ((!session && value?.profile !== summaryProfile) || !Array.isArray(value.reports) ||
      value.reports.length < 1 || value.reports.length >= MAX_TOTAL) throw new Error("Unknown report");
  let numbers = new Set();
  if (session) {
    if (!Array.isArray(value.views) || value.views.length < 2 || value.views.length > MAX_TOTAL ||
        !Array.isArray(value.links) || value.links.length > MAX_TOTAL * MAX_TOTAL) throw new Error("Invalid session");
    value.views.forEach((view, i) => {
      if (view?.number !== i + 1 || typeof view.removed !== "boolean" ||
          !/^\d+×\d+:[a-f0-9]{64}$/.test(view.fingerprint)) throw new Error("Invalid view");
    });
    numbers = new Set(value.views.map((view) => view.number));
    for (const link of value.links) {
      if (!numbers.has(link?.a) || !numbers.has(link.b) || link.a === link.b ||
          !countOK(link.supported) || !countOK(link.tentative)) throw new Error("Invalid link");
    }
  }
  const rows = value.reports.map((row, i) => {
    const [first, second] = row?.photo_numbers ?? [];
    const ordered = session ? numbers.has(first) && numbers.has(second) && first < second :
      first === i + 1 && second === i + 2;
    if (row?.calibration !== "unverified" || !countOK(row.tentative_matches) ||
        !countOK(row.supported_matches) || row.supported_matches > row.tentative_matches ||
        row.photo_numbers.length !== 2 || !ordered) throw new Error("Invalid report");
    return "Photos " + first + " and " + second + " · " + row.tentative_matches +
      " tentative matches · " + row.supported_matches + " supported · calibration unverified";
  });
  if (session) {
    const removed = value.views.filter((view) => view.removed).map((view) => view.number);
    rows.push(`Session: ${value.views.length} photos, ${removed.length ? "removed " + removed.join(", ") :
      "none removed"}, ${value.links.filter((l) => l.supported > 0).length} of ${value.links.length} checks linked`);
  }
  return rows;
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
