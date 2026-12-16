// Draw a side-by-side comparison of two saved levels from the ledger embedded in the page.
// Nothing is recomputed: values, units and classifications come from evaluation/levels.json.

const data = document.getElementById("levels-data");
const first = document.getElementById("level-first");
const second = document.getElementById("level-second");
const table = document.getElementById("level-compare-table");
const status = document.getElementById("level-compare-status");

function cell(tag, content, scope) {
  const node = document.createElement(tag);
  if (scope) node.scope = scope;
  if (content instanceof Node) node.append(content);
  else node.textContent = content;
  return node;
}

function meter(value, max, label) {
  const bar = document.createElement("meter");
  bar.min = 0;
  bar.max = max;
  bar.value = value;
  bar.setAttribute("aria-label", label);
  return bar;
}

function shown(metric) {
  return metric ? String(metric.value) : "—";
}

function draw(levels) {
  const a = levels[first.value], b = levels[second.value];
  if (!a || !b) return;
  const names = [...new Set([...Object.keys(a.metrics), ...Object.keys(b.metrics)])];
  const header = document.createElement("tr");
  header.append(...["Metric", first.value, second.value, "Unit", "Saved values"].map(
    (text) => cell("th", text, "col")));
  const rows = names.map((name) => {
    const x = a.metrics[name], y = b.metrics[name];
    const comparable = Boolean(x && y) && (x.unit ?? null) === (y.unit ?? null);
    const numeric = comparable && typeof x.value === "number" && typeof y.value === "number";
    const row = document.createElement("tr");
    row.append(cell("th", name, "row"), cell("td", shown(x)), cell("td", shown(y)),
      cell("td", (x || y).unit ?? ""));
    if (numeric && Math.min(x.value, y.value) >= 0) {
      const max = Math.max(x.value, y.value) || 1;
      const bars = document.createElement("div");
      bars.className = "compare-bars";
      bars.append(meter(x.value, max, name + " " + first.value), meter(y.value, max, name + " " + second.value));
      row.append(cell("td", bars));
    } else {
      row.append(cell("td", comparable ? "same unit, not numeric" : "not comparable"));
    }
    return row;
  });
  const caption = document.createElement("caption");
  caption.textContent = `${a.title} (${a.classification}, ${a.outcome}) and ${b.title} ` +
    `(${b.classification}, ${b.outcome})`;
  table.replaceChildren(caption, header, ...rows);
  table.hidden = false;
  const shared = names.filter((name) => a.metrics[name] && b.metrics[name]).length;
  status.textContent = (a.classification !== b.classification ?
    "Warning: different evidence classifications; values are not interchangeable. " : "") +
    `${shared} of ${names.length} metrics are recorded in both levels. Saved values only.`;
}

try {
  const levels = JSON.parse(data.textContent);
  const ids = Object.keys(levels);
  if (ids.length >= 2) {
    first.value = ids[ids.length - 2];
    second.value = ids[ids.length - 1];
  }
  first.addEventListener("change", () => draw(levels));
  second.addEventListener("change", () => draw(levels));
  draw(levels);
} catch {
  status.textContent = "The saved levels could not be read.";
}
