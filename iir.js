(() => {
  const chart = document.querySelector(".iir");
  const height = chart.querySelector("#height");
  const budget = chart.querySelector("#budget");
  const buttons = chart.querySelectorAll("button[data-word]");
  const chain = chart.querySelector("#prefix");
  const powers = chart.querySelector("#powers");

  function update() {
    const h = height.value;
    const b = budget.value;
    const current = chart.querySelector(`button[data-h="${h}"][data-b="${b}"]`);
    chart.querySelector('[aria-pressed="true"]').setAttribute("aria-pressed", "false");
    current.setAttribute("aria-pressed", "true");
    const matrix = chart.querySelector(".matrix");
    if (matrix.scrollWidth > matrix.clientWidth) {
      const column = current.parentElement;
      const rowHeader = column.parentElement.firstElementChild;
      const left = column.getBoundingClientRect().left - rowHeader.getBoundingClientRect().right;
      const right = column.getBoundingClientRect().right - matrix.getBoundingClientRect().right;
      if (left < 0) matrix.scrollLeft += left - 4;
      else if (right > 0) matrix.scrollLeft += right + 4;
    }
    for (const input of [height, budget]) {
      chart.querySelector(`output[for="${input.id}"]`).value = input.value;
    }
    chart.querySelector("#pair").textContent = h + ", " + b;
    powers.replaceChildren();
    chain.replaceChildren();
    const word = current.dataset.word;
    for (const letter of word) {
      const token = chart.querySelector(".legend ." + letter).cloneNode(true);
      chain.append(token, " ∈ ");
    }
    for (const run of word.match(/M+|I+/g) || []) {
      powers.append(run[0]);
      if (run.length > 1) {
        const exponent = document.createElement("sup");
        exponent.textContent = run.length;
        powers.append(exponent);
      }
    }
  }
  for (const button of buttons) {
    button.disabled = false;
    button.addEventListener("click", () => {
      height.value = button.dataset.h;
      budget.value = button.dataset.b;
      update();
    });
  }
  chart.querySelector(".sliders").hidden = false;
  chart.addEventListener("input", update);
  update();
})();
