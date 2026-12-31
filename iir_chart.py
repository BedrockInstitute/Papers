"""The IIR spectrum and the first four rows of its classification."""
from itertools import groupby


def prefix(h, b):
    if (h, b) == (2, 0):
        return ""
    a = min(b, h - 1)
    return "M" * a + "I" * (h - 1 - a)


def powers(word):
    parts = []
    for letter, group in groupby(word):
        n = len(list(group))
        parts.append(letter + (f"<sup>{n}</sup>" if n > 1 else ""))
    return "".join(parts)


def render(lang):
    def tr(en, zh):
        return zh if lang == "zh" else en

    height = tr("Universe height h", "宇宙高度 h")
    budget = tr("Effective level budget b", "有效层预算 b")
    labels = {"M": tr("recursively Mahlo", "递归 Mahlo"),
              "I": tr("recursively inaccessible", "递归不可达"),
              "A": tr("admissible", "可容许")}
    legend = "".join(f'<li class="{x}">{x} {label}</li>' for x, label in labels.items())

    # All budgets >= 4 coincide for the four displayed heights. The sliders
    # still use all 56 cases, including heights above the illustrated range.
    words = ";".join(",".join(prefix(h, b) for b in range(8)) for h in range(2, 9))
    rows = []
    for h in range(2, 6):
        cells = []
        for b in range(5):
            word = prefix(h, b)
            cells.append(
                f'<td><button type="button" disabled data-h="{h}" data-b="{b}" '
                f'data-count="{word.count("M")}" aria-label="h = {h}, b = {b}, {word or "Aⁿ"}">'
                f'{word or "—"}</button></td>'
            )
        axis = f'<th scope="rowgroup" rowspan="4"><span>{height}</span></th>' if h == 2 else ""
        rows.append(f'<tr>{axis}<th scope="row">{h}</th>{"".join(cells)}</tr>')
    headers = "".join(f'<th scope="col">{b}</th>' for b in ("0", "1", "2", "3", "≥4"))
    example = prefix(4, 2)
    chain = "".join(f'<b class="domain {x}">{x}</b> ∈ ' for x in example)
    return f"""
<div class="iir" data-words="{words}">
<section class="explorer" aria-labelledby="spectrum">
<h2 id="spectrum">{tr("Proof-theoretic strength of finite IIR", "有限 IIR 的证明论强度谱")}</h2>
<div class="sliders" hidden>
<div><label for="height">{height}</label> <output for="height">4</output></div>
<input id="height" type="range" min="2" max="8" step="1" value="4">
<div class="ticks" aria-hidden="true"><span>2</span> <span>5</span> <span>8</span></div>
<div><label for="budget">{budget}</label> <output for="budget">2</output></div>
<input id="budget" type="range" min="0" max="7" step="1" value="2">
</div>
<div class="result" aria-live="polite" aria-atomic="true">
<p>{tr("Corresponding membership chain (inner to outer)", "对应的集合论成员链（由内向外）")}</p>
<div class="chain"><span id="prefix">{chain}</span><span class="tail"><b class="domain A">A</b> ∈ ⋯ ∈ <b class="domain A">A</b></span></div>
<div class="equation"><i>R</i>(<span id="pair">4, 2</span>) =
<span class="union">⋃<small><i>n</i> &lt; ω</small></span>
Th(<i id="powers">{powers(example)}</i><i>A</i><sup><i>n</i></sup>)</div>
</div>
<ul class="legend">{legend}</ul>
<p>{tr("The A tail has arbitrary externally specified finite length. The diagram shows its general form, not a fixed length.", "A 的尾链长度为任意外部有限数。上图展示其一般形式，不代表固定长度的链。")}</p>
</section>
<section class="matrix" aria-labelledby="matrix-label">
<h2 id="matrix-label">{tr("Strength classification matrix", "强度分类矩阵")}</h2>
<table aria-labelledby="matrix-label">
<colgroup><col class="axis"><col class="row-number"></colgroup><colgroup span="5"></colgroup>
<thead><tr><td colspan="2"></td><th colspan="5" scope="colgroup">{budget}</th></tr>
<tr><td colspan="2"></td>{headers}</tr></thead>
<tbody>{''.join(rows)}</tbody>
<tfoot><tr><td colspan="2"></td><td colspan="5">{tr("Each cell omits the arbitrary finite A tail", "各格均省略任意有限长的 A 尾链")}</td></tr></tfoot>
</table>
<p>{tr("Strength increases first with the number of effective levels, then with universe height for equal counts.", "有效层数量优先决定强度；有效层数量相同时，宇宙高度决定强度。")}</p>
</section>
</div>"""
