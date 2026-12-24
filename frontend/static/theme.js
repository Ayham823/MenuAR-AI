// Runs before first paint: apply the saved theme ("system" follows the operating system), and mark
// that scripts run, so a long list can start on its first page. Without scripts all of it shows.
(() => {
  document.documentElement.dataset.js = "";
  try {
    const saved = localStorage.getItem("menuar-theme");
    if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
  } catch {
    // Storage may be unavailable; the system theme still applies.
  }
})();
