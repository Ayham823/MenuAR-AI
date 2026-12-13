import { WorkspaceError } from "./api.js";
import { inspectPNG } from "./capture-diagnostics.js";

const MAX_DIGESTS = 32;
const percent = (value) => value.toFixed(1) + "%";

function thumbnailURL(encoded) {
  if (typeof encoded !== "string" || encoded.length > 128 || encoded.length % 4 !== 0 ||
      !/^[A-Za-z0-9+/]{32,}={0,2}$/.test(encoded)) return null;
  let bytes;
  try {
    bytes = Uint8Array.from(atob(encoded), (character) => character.charCodeAt(0));
  } catch {
    return null;
  }
  const header = new DataView(bytes.buffer);
  if (header.getUint32(0) !== 0x89504e47 || header.getUint32(4) !== 0x0d0a1a0a ||
      header.getUint32(12) !== 0x49484452 || header.getUint32(16) !== 8 ||
      header.getUint32(20) !== 6) return null;
  return URL.createObjectURL(new Blob([bytes], {type: "image/png"}));
}

export function bindCaptureReview(panel, page, currentFixture) {
  const input = panel.querySelector("input");
  const status = panel.querySelector("[data-capture-result]");
  let active;

  function reset() {
    active?.request?.abort();
    active?.images.forEach(({url, image, row}) => {
      URL.revokeObjectURL(url);
      image.remove();
      row.classList.remove("with-thumbnail");
    });
    active = undefined;
    input.disabled = true;
    input.value = "";
    status.textContent = "";
    panel.hidden = true;
  }

  async function checkAccess(view) {
    const session = await currentFixture();
    if (session !== view.session) throw new WorkspaceError(409);
    page.assertCurrent();
  }

  async function recheck() {
    const view = active;
    if (!view) return;
    try {
      await checkAccess(view);
    } catch {
      if (active === view) reset();
    }
  }

  async function addThumbnail(view, row, sequence, encoded) {
    if (active !== view || !row.isConnected) return;
    const url = thumbnailURL(encoded);
    if (!url) return;
    const image = document.createElement("img");
    image.alt = "Authored fixture image " + sequence;
    image.width = 8;
    image.height = 6;
    image.src = url;
    const asset = {url, image, row};
    view.images.add(asset);
    try {
      await image.decode();
      page.assertCurrent();
      if (active !== view || !row.isConnected) throw new WorkspaceError(409);
      row.classList.add("with-thumbnail");
      row.prepend(image);
    } catch {
      URL.revokeObjectURL(url);
      view.images.delete(asset);
    }
  }

  async function loadThumbnails(view, rows) {
    try {
      const result = await page.fetchCurrent("/integration/thumbnails/" + view.session);
      for (const row of rows) {
        const sequence = Number(row.dataset.captureSequence);
        void addThumbnail(view, row, sequence, result?.[sequence]);
      }
    } catch {
      // A missing thumbnail leaves the record and its capture status visible.
    }
  }

  function activate(session, rows) {
    reset();
    active = {session, images: new Set(), digests: new Set()};
    panel.hidden = false;
    input.disabled = false;
    void loadThumbnails(active, rows);
  }

  input.addEventListener("change", async () => {
    const view = active;
    const file = input.files[0];
    input.value = "";
    if (!view || !file) return;
    view.request?.abort();
    const request = new AbortController();
    view.request = request;
    const current = () => active === view && !request.signal.aborted && panel.isConnected;
    status.textContent = "Checking PNG locally…";
    try {
      await checkAccess(view);
      if (!current()) return;
      const result = await inspectPNG(file, request.signal);
      await checkAccess(view);
      if (!current()) return;
      const duplicate = view.digests.has(result.digest);
      if (!duplicate) {
        if (view.digests.size >= MAX_DIGESTS) view.digests.delete(view.digests.values().next().value);
        view.digests.add(result.digest);
      }
      const exact = duplicate ? "Exact file bytes match a recent image." : "Exact file bytes are new in this tab.";
      const luma = result.mean === null ? "No visible pixels to measure." :
        "Mean luma " + result.mean.toFixed(1) + "/255. Dark " + percent(result.dark) + ", bright " + percent(result.bright) + ".";
      status.textContent = exact + " " + luma + " Non-opaque pixels " + percent(result.nonOpaque) + ".";
    } catch (error) {
      if (!current()) return;
      if (error instanceof WorkspaceError) reset();
      else status.textContent = error.message;
    }
  });
  return {activate, reset, recheck};
}
