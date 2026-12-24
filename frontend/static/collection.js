// One behaviour for every list: search, filters, order, layout and pages. The entries are already
// in the page; this only hides, orders and counts them. A card and its full record share one
// data-item, so they always appear together. The first list of a page keeps its state in the
// address, which makes a filtered list a link and brings it back after "Back".

const normalize = (text) => text.toLowerCase().normalize("NFKD");
const natural = new Intl.Collator("en", { numeric: true, sensitivity: "base" });

class Collection {
  constructor(root, linked) {
    this.root = root;
    this.linked = linked;
    this.size = Number(root.dataset.pageSize) || Infinity;
    this.page = 1;
    this.search = root.querySelector("[data-collection-search]");
    this.order = root.querySelector("[data-order]");
    this.status = root.querySelector("[data-filter-status]");
    this.none = root.querySelector("[data-collection-none]");
    this.pager = root.querySelector("[data-collection-pager]");
    this.layouts = [...root.querySelectorAll("[data-layout]")];
    this.views = [...root.querySelectorAll("[data-layout-view]")];
    this.layout = this.layouts[0]?.dataset.layout ?? "";
    this.entries = this.collect();
    this.sorted = [...this.entries.values()];
    this.filters = new Map();
    this.bindFilters();
    this.bind();
    if (linked) this.restore();
    this.arrange();
    this.show(this.layout);
    this.update(this.page);
    root.dataset.ready = "";
    this.follow();
  }

  collect() {
    const entries = new Map();
    for (const node of this.root.querySelectorAll("[data-item]")) {
      const id = node.dataset.item;
      if (!entries.has(id)) entries.set(id, { nodes: [], data: {}, place: entries.size });
      const entry = entries.get(id);
      entry.nodes.push(node);
      Object.assign(entry.data, node.dataset);
    }
    return entries;
  }

  bindFilters() {
    for (const group of this.root.querySelectorAll("[data-filter-chips]")) {
      const chips = [...group.querySelectorAll("[data-filter-value]")];
      const name = group.dataset.filterChips;
      this.filters.set(name, {
        value: "",
        options: chips.map((chip) => chip.dataset.filterValue),
        mark: (value) => {
          for (const chip of chips) {
            chip.setAttribute("aria-pressed", String(chip.dataset.filterValue === value));
          }
        },
      });
      for (const chip of chips) {
        // A pressed chip releases its filter, so a single chip works as a switch.
        chip.addEventListener("click", () => this.choose(
          name, chip.getAttribute("aria-pressed") === "true" ? "" : chip.dataset.filterValue));
      }
    }
    for (const menu of this.root.querySelectorAll("[data-filter-menu]")) {
      const name = menu.dataset.filterMenu;
      this.filters.set(name, {
        value: "",
        options: [...menu.options].map((option) => option.value),
        mark: (value) => { menu.value = value; },
      });
      menu.addEventListener("change", () => this.choose(name, menu.value));
    }
  }

  bind() {
    this.search.addEventListener("input", () => this.changed());
    this.order?.addEventListener("change", () => {
      this.arrange();
      this.changed();
    });
    for (const button of this.layouts) {
      button.addEventListener("click", () => {
        this.show(button.dataset.layout);
        this.remember();
      });
    }
    this.none.querySelector("[data-collection-clear]").addEventListener("click", () => {
      this.clear();
      this.changed();
      this.search.focus();
    });
    for (const button of this.pager.querySelectorAll("[data-page]")) {
      button.addEventListener("click", () => {
        this.update(this.page + (button.dataset.page === "next" ? 1 : -1));
        this.remember();
        if (this.root.getBoundingClientRect().top < 0) this.root.scrollIntoView({ block: "start" });
      });
    }
    // A link back to this same page, such as "Open in 3D", keeps the list as it is now.
    this.root.addEventListener("click", (event) => {
      const link = event.target instanceof Element && event.target.closest("a[href]");
      if (!this.linked || !link || link.pathname !== location.pathname || !link.search) return;
      const address = new URL(link.href);
      for (const [key, value] of this.state()) if (value) address.searchParams.set(key, value);
      link.href = address;
    });
    addEventListener("hashchange", () => this.follow());
  }

  choose(name, value) {
    const filter = this.filters.get(name);
    filter.value = value;
    filter.mark(value);
    this.changed();
  }

  changed() {
    this.update(1);
    this.remember();
  }

  clear() {
    this.search.value = "";
    for (const filter of this.filters.values()) {
      filter.value = "";
      filter.mark("");
    }
  }

  matches(entry, terms) {
    for (const [name, { value }] of this.filters) {
      if (value && !(entry.data[name] ?? "").split(" ").includes(value)) return false;
    }
    if (!terms.length) return true;
    entry.text ??= normalize(entry.nodes.map((node) => node.textContent).join(" "));
    return terms.every((term) => entry.text.includes(term));
  }

  // Put the entries of every view in the chosen order; equal ones keep their place.
  arrange() {
    const value = this.order?.value;
    if (!value || (value === this.order.options[0].value && !this.moved)) return;
    this.moved = true;
    const descending = value.startsWith("-");
    const field = descending ? value.slice(1) : value;
    const compare = (a, b) => natural.compare(a.data[field] ?? "", b.data[field] ?? "");
    this.sorted.sort((a, b) => (descending ? compare(b, a) : compare(a, b)) || a.place - b.place);
    for (const entry of this.sorted) for (const node of entry.nodes) node.parentElement.append(node);
  }

  update(page) {
    const terms = normalize(this.search.value).split(/\s+/).filter(Boolean);
    const found = this.sorted.filter((entry) => this.matches(entry, terms));
    const last = Math.max(1, Math.ceil(found.length / this.size));
    this.page = Math.min(Math.max(1, page), last);
    const end = this.page * this.size;
    const shown = new Set(found.slice(end === Infinity ? 0 : end - this.size, end));
    for (const entry of this.sorted) {
      for (const node of entry.nodes) {
        node.hidden = !shown.has(entry);
        delete node.dataset.later;
      }
    }
    this.found = found;
    this.status.textContent = `${found.length} of ${this.entries.size} ${this.root.dataset.noun}`;
    this.none.hidden = found.length > 0;
    this.pager.hidden = last < 2;
    this.pager.querySelector("[data-page-label]").textContent = `Page ${this.page} of ${last}`;
    this.pager.querySelector("[data-page=previous]").disabled = this.page === 1;
    this.pager.querySelector("[data-page=next]").disabled = this.page === last;
  }

  show(layout) {
    this.layout = layout;
    for (const view of this.views) view.hidden = view.dataset.layoutView !== layout;
    for (const button of this.layouts) {
      button.setAttribute("aria-pressed", String(button.dataset.layout === layout));
    }
  }

  // Address parameters. A default is empty, so the plain address is the plain list.
  state() {
    return [
      ["q", this.search.value.trim()],
      ...[...this.filters].map(([name, filter]) => [name, filter.value]),
      ["order", this.order && this.order.selectedIndex > 0 ? this.order.value : ""],
      ["view", this.layout === this.layouts[0]?.dataset.layout ? "" : this.layout],
      ["page", this.page > 1 ? String(this.page) : ""],
    ];
  }

  remember() {
    if (!this.linked) return;
    const address = new URL(location.href);
    for (const [key, value] of this.state()) {
      if (value) address.searchParams.set(key, value);
      else address.searchParams.delete(key);
    }
    history.replaceState(history.state, "", address);
  }

  restore() {
    const asked = new URLSearchParams(location.search);
    this.search.value = asked.get("q") ?? "";
    for (const [name, filter] of this.filters) {
      const value = asked.get(name) ?? "";
      if (!filter.options.includes(value)) continue;
      filter.value = value;
      filter.mark(value);
    }
    const order = asked.get("order");
    if (this.order && [...this.order.options].some((option) => option.value === order)) {
      this.order.value = order;
    }
    const view = asked.get("view");
    if (this.layouts.some((button) => button.dataset.layout === view)) this.layout = view;
    this.page = Number.parseInt(asked.get("page") ?? "1", 10) || 1;
  }

  // Bring the target of a #link into view, wherever the list keeps it now.
  follow() {
    let target = null;
    try {
      target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    } catch {
      return;
    }
    const node = target && this.root.contains(target) ? target.closest("[data-item]") : null;
    if (!node) return;
    const entry = this.entries.get(node.dataset.item);
    if (!this.found.includes(entry)) {
      this.clear();
      this.update(1);
    }
    this.update(Math.floor(this.found.indexOf(entry) / this.size) + 1);
    const view = node.closest("[data-layout-view]");
    if (view) this.show(view.dataset.layoutView);
    if (target instanceof HTMLDetailsElement) target.open = true;
    target.scrollIntoView({ block: "start" });
  }
}

[...document.querySelectorAll("[data-collection]")].forEach(
  (root, index) => new Collection(root, index === 0));
