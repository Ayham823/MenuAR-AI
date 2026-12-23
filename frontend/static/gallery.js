// AI Evolution: filter the results gallery by evidence class and switch between gallery and
// timeline. Without JavaScript both layouts stay visible and every card is shown.

const gallery = document.getElementById("gallery");
const timeline = document.getElementById("timeline");
const status = document.querySelector("[data-filter-status]");
const cards = [...gallery.querySelectorAll(".result-card")];
const layouts = [...document.querySelectorAll("[data-layout]")];
const chips = [...document.querySelectorAll("[data-filter]")];

function layout(name) {
  gallery.hidden = name !== "gallery";
  timeline.hidden = name !== "timeline";
  for (const button of layouts) button.setAttribute("aria-pressed", String(button.dataset.layout === name));
}

function filter(key) {
  let shown = 0;
  for (const card of cards) {
    const match = key === "all" || card.dataset.group === key || (key === "3d" && card.dataset["3d"] === "yes");
    card.hidden = !match;
    shown += match;
  }
  for (const chip of chips) chip.setAttribute("aria-pressed", String(chip.dataset.filter === key));
  status.textContent = `${shown} of ${cards.length} saved levels`;
}

function follow() {
  const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
  const development = document.getElementById("development");
  const experiments = document.getElementById("experiments");
  const research = target === experiments || timeline.contains(target) || (!target && !development.querySelector(".bread-grid"));
  development.hidden = research;
  experiments.hidden = !research;
  for (const link of document.querySelectorAll('nav[aria-label="Evolution sections"] a')) {
    const active = link.hash === (research ? "#experiments" : "#development");
    link.classList.toggle("button--secondary", !active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (target && timeline.contains(target)) {
    layout("timeline");
    target.open = true;
    target.scrollIntoView({ block: "start" });
  }
}

layouts.forEach((button) => button.addEventListener("click", () => layout(button.dataset.layout)));
chips.forEach((chip) => chip.addEventListener("click", () => filter(chip.dataset.filter)));
addEventListener("hashchange", follow);
filter("all");
layout("gallery");
follow();
