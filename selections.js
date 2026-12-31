(() => {
  const catalog = document.querySelector("#catalog");
  const controls = catalog.querySelector(".filters");
  const search = controls.querySelector("input");
  const year = controls.querySelector("select");
  const more = catalog.querySelector("#more");
  const status = catalog.querySelector('[role="status"]');
  const normalize = s => s.normalize("NFKC").toLowerCase().trim();
  const items = Array.from(catalog.querySelectorAll("li"), row => ({
    row,
    text: normalize(row.querySelector("h2").textContent + " " +
                    row.querySelector(".selection-meta span").textContent)
  }));
  const batch = 20;
  let limit = batch;

  function render() {
    const terms = normalize(search.value).split(/\s+/);
    let matches = 0;
    for (const { row, text } of items) {
      const match = (!year?.value || row.dataset.year === year.value) &&
                    terms.every(term => text.includes(term));
      row.hidden = !match || ++matches > limit;
    }
    status.textContent = matches ? status.dataset.count.replace("{n}", matches) : status.dataset.empty;
    more.hidden = matches <= limit;
  }

  function filter() {
    limit = batch;
    render();
  }

  function reset() {
    search.value = "";
    if (year) year.value = "";
    filter();
  }

  function revealTarget() {
    const index = items.findIndex(item => item.row.id === location.hash.slice(1));
    if (index < 0) return;
    reset();
    limit = Math.ceil((index + 1) / batch) * batch;
    render();
    items[index].row.scrollIntoView({ block: "center" });
  }

  controls.hidden = false;
  search.addEventListener("input", filter);
  year?.addEventListener("change", filter);
  controls.querySelector("button").addEventListener("click", () => {
    reset();
    search.focus();
  });
  more.addEventListener("click", () => {
    const firstNew = limit;
    limit += batch;
    render();
    catalog.querySelectorAll("li:not([hidden]) h2 a")[firstNew]?.focus({ preventScroll: true });
  });
  window.addEventListener("hashchange", revealTarget);
  render();
  revealTarget();
})();
