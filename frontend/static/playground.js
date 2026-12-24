// Start a comparison and share one model with a phone. The comparison form is missing on the 3D
// page and in the read-only workspace, so every part is bound only where it exists.
const area = document.querySelector("#playground");
const feedback = document.querySelector("#feedback");
const shares = [...document.querySelectorAll("button[data-share]")];
const burger = document.querySelector("#burger");
const compare = document.querySelector("#compare");
const controls = [...shares, burger, compare].filter((button) => button && !button.disabled);
const LIMITS = { least: 4, most: 24, photo: 8 * 1024 ** 2, total: 40 * 1024 ** 2 };

async function send(payload) {
  for (const button of controls) button.disabled = true;
  feedback.textContent = "Saving…";
  try {
    const response = await fetch("/api/v1/workspace/research/playground", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Workspace-Context": document.querySelector('meta[name="workspace-context"]').content,
      },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.message || error.error?.code || "Check the selected files and network.");
    }
    location.reload();
  } catch (error) {
    feedback.textContent = error.message;
    feedback.scrollIntoView({ block: "center" });
    for (const button of controls) button.disabled = false;
  }
}

function encoded(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(new Error("Unable to read JPEG."));
    reader.readAsDataURL(file);
  });
}

function levels() {
  const chosen = [...document.querySelectorAll("[name=engine]:checked")].map((box) => box.value);
  if (!chosen.length) feedback.textContent = "Choose at least one version.";
  return chosen;
}

burger?.addEventListener("click", () => {
  const chosen = levels();
  if (chosen.length) void send({ levels: chosen });
});
compare?.addEventListener("click", async () => {
  const chosen = levels();
  if (!chosen.length) return;
  const files = [...document.querySelector("#photos").files];
  const total = files.reduce((sum, file) => sum + file.size, 0);
  if (files.length < LIMITS.least || files.length > LIMITS.most || total > LIMITS.total ||
      files.some((file) => file.size > LIMITS.photo)) {
    feedback.textContent = "Choose 4–24 JPEG files, up to 8 MiB each and 40 MiB total.";
    return;
  }
  try {
    await send({ levels: chosen, photos: await Promise.all(files.map(encoded)) });
  } catch (error) {
    feedback.textContent = error.message;
  }
});
for (const button of shares) {
  button.addEventListener("click", () => {
    const ident = button.dataset.share;
    if (!ident || confirm("Share this model on your trusted Wi-Fi for 15 minutes?")) void send({ share: ident });
  });
}
if (area?.dataset.busy === "1") {
  for (const button of [burger, compare]) button.disabled = true;
  setTimeout(() => location.reload(), 8000);
}

// An earlier link to one trial (#trial-<run>-<version>) names its run, which may be on another page.
const trial = /^#trial-([a-f0-9]{32})-/.exec(location.hash);
if (trial && !document.getElementById(location.hash.slice(1)) && !new URLSearchParams(location.search).has("run")) {
  location.replace(`?run=${trial[1]}${location.hash}`);
}
