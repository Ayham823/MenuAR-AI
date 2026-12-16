// Interactive engine pipeline: selecting a node shows its recorded state and evidence.
const data = JSON.parse(document.getElementById("engine-data")?.textContent ?? "{}");
const detail = document.getElementById("pipe-detail");
const nodes = document.querySelectorAll(".pipe-node[data-engine]");

function show(ident) {
  const engine = data[ident];
  if (!engine || !detail) return;
  for (const node of nodes) node.setAttribute("aria-pressed", String(node.dataset.engine === ident));
  const title = document.createElement("h3");
  title.textContent = `${ident} · ${engine.name} (${engine.status})`;
  const summary = document.createElement("p");
  summary.textContent = engine.summary;
  const stages = document.createElement("p");
  stages.textContent = `Stages: ${engine.stages.join(", ")}`;
  const evidence = document.createElement("p");
  evidence.textContent = engine.levels.length ? "Saved levels: " : "No saved level yet.";
  for (const [index, [label, level]] of engine.levels.entries()) {
    const link = document.createElement("a");
    link.href = `/ai/evolution#level-${level}`;
    link.textContent = label;
    evidence.append(index ? ", " : "", link);
  }
  const more = document.createElement("a");
  more.href = `#engine-${ident}`;
  more.textContent = "Engine card";
  const footer = document.createElement("p");
  footer.append(more);
  detail.replaceChildren(title, summary, stages, evidence, footer);
}

for (const node of nodes) {
  node.setAttribute("role", "button");
  node.setAttribute("aria-pressed", "false");
  node.setAttribute("aria-controls", "pipe-detail");
  node.addEventListener("click", (event) => {
    event.preventDefault();
    show(node.dataset.engine);
  });
  node.addEventListener("keydown", (event) => {
    if (event.key === " ") {
      event.preventDefault();
      show(node.dataset.engine);
    }
  });
}
