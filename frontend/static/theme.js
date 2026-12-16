// Apply the saved theme before first paint. "system" follows the operating system.
(() => {
  try {
    const saved = localStorage.getItem("menuar-theme");
    if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
  } catch {
    // Storage may be unavailable; the system theme still applies.
  }
})();
