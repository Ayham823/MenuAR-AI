const section = document.querySelector("#generation");
const status = document.querySelector("#generation-status");
const button = document.querySelector("#start-generation");

function base64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",", 2)[1]);
    reader.onerror = () => reject(new Error("Could not read one of the selected photos."));
    reader.readAsDataURL(file);
  });
}

// A finished run also takes more photos: they join its earlier ones in a new run.
async function submit(files, parent, from, message) {
  from.disabled = true;
  message.textContent = "Submitting photos…";
  try {
    const photos = [];
    for (const file of files) photos.push(await base64(file));
    const response = await fetch("/api/v1/workspace/research/generation", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Workspace-Context": document.querySelector('meta[name="workspace-context"]').content
      },
      body: JSON.stringify({level: section.dataset.level, photos, ...parent && {parent}})
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.message || "The request could not be started.");
    window.location.assign(result.url);
  } catch (error) {
    message.textContent = error.message;
    from.disabled = false;
  }
}

const tooLarge = files => files.some(file => file.size > 8 * 1024 ** 2) ||
  files.reduce((total, file) => total + file.size, 0) > 40 * 1024 ** 2;

function add(event) {
  const files = Array.from(document.querySelector("#added-photos").files);
  const message = document.querySelector("#add-status");
  if (!files.length || tooLarge(files)) {
    message.textContent = "Select JPEG photos, up to 8 MiB each and 40 MiB total.";
    return;
  }
  submit(files, event.target.dataset.parent, event.target, message);
}

function generate() {
  const files = Array.from(document.querySelector("#generation-photos").files);
  if (files.length < 4 || files.length > 24 || tooLarge(files)) {
    status.textContent = "Select 4–24 JPEG photos, up to 8 MiB each and 40 MiB total.";
    return;
  }
  submit(files, null, button, status);
}

async function poll(run) {
  try {
    const response = await fetch("/api/v1/workspace/research/generation/" + run, {
      headers: {"X-Workspace-Context": document.querySelector('meta[name="workspace-context"]').content}
    });
    if (!response.ok) throw new Error("Run status is unavailable. Refresh to retry.");
    if ((await response.json()).status !== "processing") {
      window.location.reload();
      return;
    }
    window.setTimeout(() => poll(run), 2000);
  } catch (error) {
    status.textContent = error.message;
  }
}

if (button) button.addEventListener("click", generate);
document.querySelector("#add-photos")?.addEventListener("click", add);
if (section?.dataset.run) window.setTimeout(() => poll(section.dataset.run), 1000);
