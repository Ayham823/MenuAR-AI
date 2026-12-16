// Download a level's QR code as SVG and copy its phone link. Nothing leaves this browser.
for (const button of document.querySelectorAll("[data-qr-download]")) {
  button.addEventListener("click", () => {
    const svg = button.closest("[data-qr-card]")?.querySelector(".qr-code svg");
    if (!svg) return;
    const url = URL.createObjectURL(new Blob([svg.outerHTML], { type: "image/svg+xml" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `menuar-${button.dataset.qrDownload}-qr.svg`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
}
for (const button of document.querySelectorAll("[data-qr-share]")) {
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.qrShare);
      button.textContent = "Link copied";
    } catch {
      button.textContent = "Copy failed";
    }
  });
}
