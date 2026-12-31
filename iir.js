(() => {
  const chart = document.querySelector(".iir");
  const height = chart.querySelector("#height");
  const budget = chart.querySelector("#budget");
  const buttons = chart.querySelectorAll("button[data-h]");
  const chain = chart.querySelector("#prefix");
  const powers = chart.querySelector("#powers");

  const words = chart.dataset.words.split(";").map(row => row.split(","));

  function update() {
    const h = height.value;
    const b = budget.value;
    const word = words[h - 2][b];
    for (const input of [height, budget]) {
      chart.querySelector(`output[for="${input.id}"]`).value = input.value;
    }
    chart.querySelector("#pair").textContent = h + ", " + b;
    powers.replaceChildren();
    chain.replaceChildren();
    for (const letter of word) {
      const token = document.createElement("b");
      token.className = "domain " + letter;
      token.textContent = letter;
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
