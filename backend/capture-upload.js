// Local HTTP capture only. No background capture or automatic uploads.
let uploading = false;
const allowed = new Set();
document.addEventListener("click", async event => {
  const button = event.target.closest("button.shutter");
  const match = location.pathname.match(/\/capture\/([a-f0-9]{32})\/?$/);
  if (!button || !match || button.disabled) return;
  event.stopPropagation();
  if (uploading) return;
  const video = document.querySelector("video");
  if (!video?.videoWidth || !video.srcObject) return alert("Camera is not ready.");
  const id = match[1];
  if (!allowed.has(id) && !confirm("Save each manual shot in this session on the local reconstruction server?")) return;
  allowed.add(id);
  uploading = true;
  try {
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 1600 / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    const form = new FormData();
    form.set("image", await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", .93)), "shot.jpg");
    const response = await fetch("/product/v1/capture-sessions/" + id + "/frames", {method:"POST",body:form});
    if (!response.ok) throw Error();
  } catch { alert("Shot could not be saved. Check the session and try again."); }
  finally { uploading = false; }
}, true);
