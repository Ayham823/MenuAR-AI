// Compare two saved levels from the ledger embedded in the page. Nothing is recomputed: values,
// units and classifications come from evaluation/levels.json. Only metrics recorded in both levels
// with the same unit are shown by default; the rest appear on request, marked "not comparable".
// The address keeps the chosen pair, so a comparison can be linked: ?first=L12&second=L13.

const data = document.getElementById("levels-data");
const labels = JSON.parse(document.getElementById("level-labels").textContent);
const first = document.getElementById("level-first");
const second = document.getElementById("level-second");
const table = document.getElementById("level-compare-table");
const status = document.getElementById("level-compare-status");
const toggle = document.getElementById("compare-all");
const toggleLabel = document.getElementById("compare-all-label");
const short = (id) => id.split("-")[0];
const pretty = (name) => name.replaceAll("_", " ");

function cell(tag, content, scope) {
  const node = document.createElement(tag);
  if (scope) node.scope = scope;
  if (content instanceof Node) node.append(content);
  else node.textContent = content;
  return node;
}

function badge(text, tone) {
  const node = document.createElement("span");
  node.className = "badge badge--" + tone;
  node.textContent = text;
  return node;
}

function card(target, id, level) {
  const [label, tone] = labels.classes[level.classification] || [level.classification, "neutral"];
  const head = document.createElement("p");
  const tag = document.createElement("span");
  tag.className = "result-id";
  tag.textContent = short(id);
  const outcome = level.outcome[0].toUpperCase() + level.outcome.slice(1);
  head.append(tag, " ", badge(label, tone), " ", badge(outcome, labels.outcomes[level.outcome] || "neutral"));
  const title = document.createElement("a");
  title.href = "/ai/evolution#level-" + id;
  title.textContent = level.title;
  const meta = document.createElement("p");
  meta.className = "hint";
  meta.textContent = `${level.stage} · ${level.engines.join(", ") || "no engine"}`;
  target.replaceChildren(head, title, meta);
}

function meter(value, max, label) {
  const bar = document.createElement("meter");
  bar.min = 0;
  bar.max = max;
  bar.value = value;
  bar.setAttribute("aria-label", label);
  return bar;
}

const shown = (metric) => metric ? String(metric.value) : "—";
const comparable = (x, y) => Boolean(x && y) && (x.unit ?? null) === (y.unit ?? null);

function sharedCount(a, b) {
  return Object.keys(a.metrics).filter((name) => comparable(a.metrics[name], b.metrics[name])).length;
}

function draw(levels) {
  const a = levels[first.value], b = levels[second.value];
  if (!a || !b) return;
  card(document.getElementById("compare-card-first"), first.value, a);
  card(document.getElementById("compare-card-second"), second.value, b);
  const names = [...new Set([...Object.keys(a.metrics), ...Object.keys(b.metrics)])];
  const matched = names.filter((name) => comparable(a.metrics[name], b.metrics[name]));
  const others = names.length - matched.length;
  const header = document.createElement("tr");
  header.append(...["Metric", short(first.value), short(second.value), "Unit", "Saved values"].map(
    (text) => cell("th", text, "col")));
  const rows = (toggle.checked ? names : matched).map((name) => {
    const x = a.metrics[name], y = b.metrics[name];
    const same = comparable(x, y);
    const numeric = same && typeof x.value === "number" && typeof y.value === "number";
    const row = document.createElement("tr");
    if (!same) row.className = "not-comparable";
    row.append(cell("th", pretty(name), "row"), cell("td", shown(x)), cell("td", shown(y)),
      cell("td", (x || y).unit ?? ""));
    if (numeric && Math.min(x.value, y.value) >= 0) {
      const max = Math.max(x.value, y.value) || 1;
      const bars = document.createElement("div");
      bars.className = "compare-bars";
      bars.append(meter(x.value, max, pretty(name) + " " + short(first.value)),
        meter(y.value, max, pretty(name) + " " + short(second.value)));
      row.append(cell("td", bars));
    } else {
      row.append(cell("td", same ? "same unit, not numeric" : "not comparable"));
    }
    return row;
  });
  const caption = document.createElement("caption");
  caption.className = "visually-hidden";
  caption.textContent = `${a.title} and ${b.title}`;
  table.replaceChildren(caption, header, ...rows);
  table.hidden = rows.length === 0;
  toggle.closest("p").hidden = others === 0;
  toggleLabel.textContent = `Show ${others} metric${others === 1 ? "" : "s"} recorded in only one level or with another unit`;
  status.textContent = (a.classification !== b.classification ?
    "Warning: different evidence classifications; values are not interchangeable. " : "") +
    (matched.length ? `${matched.length} of ${names.length} metrics are comparable.` :
      "These two levels share no comparable metric.") + " Saved values only.";
}

try {
  const levels = JSON.parse(data.textContent);
  const ids = Object.keys(levels);
  const asked = new URLSearchParams(location.search);
  const named = (key) => ids.find((id) => id === asked.get(key) || short(id) === asked.get(key));
  // Start with the newest adjacent pair that shares a comparable metric.
  for (let i = ids.length - 1; i > 0; i--) {
    if (sharedCount(levels[ids[i - 1]], levels[ids[i]]) > 0) {
      first.value = ids[i - 1];
      second.value = ids[i];
      break;
    }
  }
  first.value = named("first") ?? first.value;
  second.value = named("second") ?? second.value;
  for (const control of [first, second]) {
    control.addEventListener("change", () => {
      const address = new URL(location.href);
      address.searchParams.set("first", short(first.value));
      address.searchParams.set("second", short(second.value));
      history.replaceState(history.state, "", address);
    });
  }
  for (const control of [first, second, toggle]) control.addEventListener("change", () => draw(levels));
  draw(levels);
} catch {
  status.textContent = "The saved levels could not be read.";
}
