import { operationalEvidence } from "./api.js";

const archiveLimit = 65 * 1024 ** 2;
const digestPattern = /^[a-f0-9]{64}$/;

async function digest(bytes) {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(hash, (value) => value.toString(16).padStart(2, "0")).join("");
}

export function bindDriveReview(panel, page) {
  const form = panel.querySelector("[data-drive-form]");
  const status = panel.querySelector("[data-drive-status]");
  const storage = panel.querySelector("[data-drive-space]");
  const submit = form.querySelector("button");
  let revision = 0;

  operationalEvidence(page).then(({ resources }) => {
    const bytes = resources.free_storage_bytes;
    storage.textContent = Number.isSafeInteger(bytes) && bytes >= 0
      ? `Local workspace free storage ${(bytes / 1024 ** 3).toLocaleString(undefined, { maximumFractionDigits: 1 })} GiB.`
      : "Local workspace free storage is unknown.";
  }).catch(() => { storage.textContent = "Local storage information is unavailable."; });

  form.addEventListener("input", () => {
    revision += 1;
    status.textContent = "";
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const attempt = ++revision;
    const catalogFile = form.querySelector("#drive-catalog").files[0];
    const archive = form.querySelector("#drive-archive").files[0];
    const expected = form.querySelector("#drive-trust").value.toLowerCase();
    const show = (message) => {
      if (revision === attempt) status.textContent = message;
    };
    if (!catalogFile?.size || catalogFile.size > 32 * 1024 || !archive?.size ||
        archive.size > archiveLimit || !digestPattern.test(expected)) {
      show("Choose a catalog, a bounded archive and its independently received catalog hash.");
      return;
    }
    submit.disabled = true;
    show("Checking local file hashes…");
    try {
      const catalogBytes = await catalogFile.arrayBuffer();
      if (await digest(catalogBytes) !== expected) {
        show("Catalog SHA-256 does not match.");
        return;
      }
      const catalog = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(catalogBytes));
      if (catalog?.profile !== "menuar.drive-authored.v1" ||
          typeof catalog.archive_sha256 !== "string" || !digestPattern.test(catalog.archive_sha256) ||
          catalog.archive !== `menuar-authored-${catalog.archive_sha256}.zip` ||
          catalog.archive !== archive.name || catalog.archive_bytes !== archive.size) {
        show("The archive name or size does not match the authored catalog.");
        return;
      }
      if (attempt !== revision) return;
      const archiveHash = await digest(await archive.arrayBuffer());
      await page.verify();
      show(archiveHash === catalog.archive_sha256
        ? "Catalog and archive hashes verified. Run the recovery command to check the snapshot contents."
        : "Archive SHA-256 does not match.");
    } catch {
      show("The selected files could not be verified.");
    } finally {
      submit.disabled = false;
    }
  });
  const reset = () => {
    revision += 1;
    form.reset();
    status.textContent = "";
  };
  addEventListener("pagehide", reset);
  return reset;
}
