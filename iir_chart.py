"""Bilingual finite IIR classification, including a static example without JS."""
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

    heading = tr("Proof-theoretic strength of finite IIR fragments", "有限 IIR 的证明论强度谱")
    height = tr("Universe height", "宇宙高度")
    budget = tr("Effective level budget", "有效层预算")
    legend = [("M", tr("recursively Mahlo", "递归 Mahlo")),
              ("I", tr("recursively inaccessible", "递归不可达")),
              ("A", tr("admissible", "可容许"))]
    key = "".join(f'<li><b class="domain {x}">{x}</b> {label}</li>' for x, label in legend)
    rows = []
    for h in range(2, 9):
        cells = []
        for b in range(8):
            word = prefix(h, b)
            label = (word or "—") if len(word) <= 4 else powers(word)
            selected = ' aria-pressed="true"' if (h, b) == (4, 2) else ' aria-pressed="false"'
            cells.append(
                f'<td><button type="button" disabled data-h="{h}" data-b="{b}" data-word="{word}" data-count="{min(b, h - 1)}" '
                f'aria-label="h = {h}, b = {b}, {word or "Aⁿ"}"{selected}>{label}</button></td>'
            )
        rows.append(f'<tr><th scope="row">{h}</th>{"".join(cells)}</tr>')
    headers = "".join(f'<th scope="col">{b}</th>' for b in range(8))
    example = prefix(4, 2)
    chain = "".join(f'<b class="domain {x}">{x}</b> ∈ ' for x in example)
    return f"""
<section class="iir" aria-labelledby="spectrum">
<h2 id="spectrum">{heading}</h2>
<div class="explorer">
<div class="sliders" hidden>
<p>{tr("Move either slider or choose a matrix cell to explore the corresponding theory.", "拖动滑块或选择下方矩阵中的格子，查看对应的集合论。")}</p>
<div><label for="height">{height} <i>h</i></label> <output for="height">4</output>
<span class="bounds"><span>2</span><span>8</span></span>
<input id="height" type="range" min="2" max="8" value="4"></div>
<div><label for="budget">{budget} <i>b</i></label> <output for="budget">2</output>
<span class="bounds"><span>0</span><span>7</span></span>
<input id="budget" type="range" min="0" max="7" value="2"></div>
</div>
<div class="result" aria-live="polite" aria-atomic="true">
<p>{tr("Membership chain, from inner to outer", "集合论成员链（由内向外）")}</p>
<div class="chain"><span id="prefix">{chain}</span><span class="tail"><b class="domain A">A</b> ∈ ⋯ ∈ <b class="domain A">A</b></span></div>
<div class="equation"><i>R</i>(<span id="pair">4, 2</span>) =
<span class="union">⋃<small><i>n</i> &lt; ω</small></span>
𝒯(<i id="powers">{powers(example)}</i><i>A</i><sup><i>n</i></sup>)</div>
</div>
<ul class="legend">{key}</ul>
<p>{tr("𝒯(w) extends KP with Infinity by asserting a chain of type w. The A tail can have any externally specified finite length n, including zero.", "𝒯(w) 在带无穷公理的 KP 上断言存在类型为 w 的成员链。A 尾链的长度 n 可以是任意外给的有限自然数，包括 0。")}</p>
</div>
<h3>{tr("Strength classification", "强度分类矩阵")}</h3>
<p>{tr("Rows give height h and columns give budget b. Each cell omits the A tail. The dash at (2, 0) means only the A tail remains.", "行表示宇宙高度 h，列表示有效层预算 b。每格省略 A 尾链。(2, 0) 处的横线表示只剩 A 尾链。")}</p>
<div class="matrix" tabindex="0" role="region" aria-labelledby="matrix-label">
<table><caption id="matrix-label">{budget} <i>b</i></caption>
<thead><tr><th scope="col"><i>h</i> ＼ <i>b</i></th>{headers}</tr></thead>
<tbody>{"".join(rows)}</tbody></table></div>
<p>{tr("Set a = min(b, h − 1). Compare a first, then h for equal a. Increasing b beyond h − 1 leaves the strength unchanged.", "令 a = min(b, h − 1)。先比较 a，其值相同时再比较 h。预算 b 达到 h − 1 后，继续增加预算不会提高强度。")}</p>
</section>"""
