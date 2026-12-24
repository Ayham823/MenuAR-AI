// Shared shell: theme switch and the global search / quick action palette.
const THEMES = ["system", "light", "dark"];
const root = document.documentElement;

function currentTheme() {
  return root.dataset.theme ?? "system";
}

function applyTheme(theme) {
  if (theme === "system") delete root.dataset.theme;
  else root.dataset.theme = theme;
  try {
    if (theme === "system") localStorage.removeItem("menuar-theme");
    else localStorage.setItem("menuar-theme", theme);
  } catch {
    // Keep the choice for this page only.
  }
  for (const button of document.querySelectorAll("[data-theme-toggle]")) {
    button.dataset.choice = theme;
    button.setAttribute("aria-label", `Theme: ${theme}`);
    button.title = `Theme: ${theme} (click to change)`;
  }
}

function cycleTheme() {
  applyTheme(THEMES[(THEMES.indexOf(currentTheme()) + 1) % THEMES.length]);
}

applyTheme(currentTheme());
for (const button of document.querySelectorAll("[data-theme-toggle]")) {
  button.addEventListener("click", cycleTheme);
}

const dialog = document.getElementById("palette");
if (dialog) {
  let index = null;
  let request = null;
  const input = dialog.querySelector("#palette-input");
  const list = dialog.querySelector("#palette-results");
  const status = dialog.querySelector("#palette-status");
  let results = [];
  let active = 0;

  const normalize = (text) => text.toLowerCase().normalize("NFKD");
  const score = (entry, terms) => {
    const title = normalize(entry.title);
    const rest = [entry.detail, entry.group, entry.words].map((text) => normalize(text ?? ""));
    const haystack = [title, ...rest].join(" ");
    let total = 0;
    for (const term of terms) {
      if (!haystack.includes(term)) return 0;
      total += title.startsWith(term) ? 6 : title.includes(term) ? 3 : 1;
    }
    return total;
  };

  const icon = (name) => {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", `#i-${name}`);
    svg.append(use);
    return svg;
  };

  // The index is fetched once, when search is first used, so pages stay small.
  function load() {
    request ??= fetch(dialog.dataset.index, { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error("unavailable");
        return response.json();
      })
      .then((value) => { index = value; })
      .catch(() => { request = null; });
    return request;
  }

  function render() {
    if (!index) {
      results = [];
      list.replaceChildren();
      status.textContent = request ? "Loading…" : "Search is unavailable. Close it and try again.";
      return;
    }
    const terms = normalize(input.value).split(/\s+/).filter(Boolean);
    if (terms.length === 0) {
      results = [...index.actions, ...index.pages];
    } else {
      results = [...index.actions, ...index.pages, ...index.records]
        .map((entry) => [score(entry, terms), entry])
        .filter(([value]) => value > 0)
        .sort((a, b) => b[0] - a[0])
        .slice(0, 30)
        .map(([, entry]) => entry);
    }
    active = 0;
    const nodes = [];
    let group = null;
    results.forEach((entry, position) => {
      if (entry.group !== group) {
        group = entry.group;
        const heading = document.createElement("li");
        heading.className = "palette-group";
        heading.setAttribute("role", "presentation");
        heading.textContent = group;
        nodes.push(heading);
      }
      const item = document.createElement("li");
      item.id = `palette-option-${position}`;
      item.setAttribute("role", "option");
      item.dataset.position = String(position);
      const text = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = entry.title;
      const detail = document.createElement("small");
      detail.textContent = entry.detail ?? "";
      text.append(title, detail);
      item.append(icon(entry.icon ?? "arrow"), text);
      item.addEventListener("click", () => choose(position));
      item.addEventListener("mousemove", () => highlight(position));
      nodes.push(item);
    });
    list.replaceChildren(...nodes);
    status.textContent = results.length
      ? `${results.length} result${results.length === 1 ? "" : "s"} · ↑ ↓ to move, Enter to open`
      : "No match. Try a page, level ID such as L12, stage S14 or engine E03.";
    highlight(0);
  }

  function highlight(position) {
    active = position;
    for (const option of list.querySelectorAll("[role=option]")) {
      const selected = option.dataset.position === String(position);
      option.setAttribute("aria-selected", String(selected));
      if (selected) {
        input.setAttribute("aria-activedescendant", option.id);
        option.scrollIntoView({ block: "nearest" });
      }
    }
    if (!results.length) input.removeAttribute("aria-activedescendant");
  }

  function choose(position) {
    const entry = results[position];
    if (!entry) return;
    dialog.close();
    if (entry.action === "theme") cycleTheme();
    else if (entry.url) location.assign(entry.url);
  }

  function open() {
    if (dialog.open) return;
    input.value = "";
    const ready = load();
    render();
    dialog.showModal();
    input.focus();
    if (!index) void ready.then(render);
  }

  input.addEventListener("input", render);
  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!results.length) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      highlight((active + step + results.length) % results.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (index) choose(active);
      else void load().then(render).then(() => choose(active));
    }
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  for (const button of document.querySelectorAll("[data-palette-open]")) {
    button.addEventListener("click", open);
  }
  document.addEventListener("keydown", (event) => {
    const typing = event.target instanceof HTMLElement && event.target.matches("input, textarea, select, [contenteditable]");
    if ((event.key === "k" || event.key === "K") && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      open();
    } else if (event.key === "/" && !typing && !dialog.open) {
      event.preventDefault();
      open();
    }
  });
}

// Open the expandable sections around the target of a link, such as /ai/evolution#level-L12-…
function openTarget() {
  let target = null;
  try {
    target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
  } catch {
    return;
  }
  let opened = false;
  for (let node = target; node; node = node.parentElement) {
    if (node instanceof HTMLDetailsElement && !node.open) {
      node.open = true;
      opened = true;
    }
  }
  if (opened) target.scrollIntoView({ block: "start" });
}
addEventListener("hashchange", openTarget);
openTarget();

// Bring the current tab into view when a narrow screen cannot show the whole strip.
const tab = document.querySelector(".tabs [aria-current]");
if (tab) {
  const strip = tab.parentElement;
  const before = tab.getBoundingClientRect().left - strip.getBoundingClientRect().left;
  strip.scrollLeft += before - (strip.clientWidth - tab.offsetWidth) / 2;
}
