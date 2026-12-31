# Papers

**English** · 中文见下

The source of <https://papers.bedrock.institute>, the site where Bedrock Institute publishes
its papers. Each paper lives in its own public repository, with its PDFs, TeX sources and
formalizations; this repository includes those repositories as git submodules under `repos/`
and builds a bilingual (English and Chinese) site that links the PDFs, the code, and the
aiXiv and Palomar entries.

The site uses no web fonts, cookies or analytics. Local scripts power the IIR chart and, above 12 selections, title and author search with year filtering and batches of 20. Search stays in the browser. The example and table remain readable without JavaScript.

## Editorial style

中文与英文、阿拉伯数字相邻时留一个半角空格，例如「AI 辅助复审」「2026 年」「Lean 4 形式化」。英文与独立数字之间也留空格。保留原题、专名、公式、标识符、日期及网址的内部写法。

## Layout

Research Selections is the home page in English and Chinese. The institute's papers
are under `/our-works/` and `/zh/our-works/`. Existing paper and PDF addresses stay the same.
The home pages link to their respective RSS feeds and to Blogtrottr for optional email
delivery. Readers select their own delivery schedule there.

| Path | Contents |
|---|---|
| `selections.toml` | bilingual copy and selected external results. Keep each `id` and timezone-aware `added` timestamp stable. The directory uses `date` (undated entries last), RSS uses `added`. |
| `papers.toml` | the manifest: site settings and one `[[paper]]` entry per paper |
| `build.py` | the generator (Python 3.11+, standard library only) |
| `check_links.py` | the link checker for the built site |
| `static/` | stylesheet, icon, `CNAME`, Cloudflare `_headers`; copied verbatim into the site |
| `repos/` | the paper repositories, as submodules |
| `.github/workflows/site.yml` | CI: manifest check, build, link check, GitHub Pages, Cloudflare Pages |

## Build locally

```
git submodule update --init
python3 -m unittest
python3 build.py --check         # manifest, PDFs, .gitmodules
python3 build.py                 # writes _site/
python3 check_links.py _site --base-url https://papers.bedrock.institute
python3 -m http.server 8000 --bind 127.0.0.1 --directory _site
```

## Add a paper

1. Make the paper repository public, with its PDFs committed under `pdf/`.
2. `git submodule add -b main https://github.com/BedrockInstitute/<Repo>.git repos/<Repo>`
3. Append a `[[paper]]` entry to `papers.toml` (the fields are described at the top of the
   file), with its `[[paper.history]]` entries.
4. `python3 build.py --check`, then commit and push.

## Update a paper

When a paper repository gets new commits, Dependabot opens a pull request that moves the
submodule. By hand: `git submodule update --remote repos/<Repo>`, check, commit. The site
always shows the PDFs of the recorded submodule commit, and each paper page names it.

## Deployment

On every push to `main`, CI builds the site and deploys it to GitHub Pages
(<https://bedrockinstitute.github.io/Papers/>, a mirror) and, when the repository variable
`CLOUDFLARE_DEPLOY` is `true`, to the Cloudflare Pages project `papers`, which serves
<https://papers.bedrock.institute>. All internal links are relative, so one build serves both.
Every page names the canonical URL.

## Licence

The site's code (`build.py`, `check_links.py`, `static/style.css`, the workflow) is licensed
under the Apache License 2.0, in [`LICENSE`](LICENSE). The site's text (`papers.toml`,
this README) and the icon are licensed under CC BY-NC-SA 4.0, in
[`LICENSE-CC-BY-NC-SA`](LICENSE-CC-BY-NC-SA). The papers and their code keep the licences
stated in their own repositories. © 2026 Bedrock Institute.

---

## 中文

首页为「研究选荐」。在 `selections.toml` 维护第三方成果，按首发日期 `date` 倒序展示，待核日期的条目排在末尾。RSS 按首次收录时间 `added` 排序，修订时保留原有的 `id` 和 `added`。读者可在 Blogtrottr 选择邮件频率。本所原论文目录移至「我们的研究」，已有论文和 PDF 地址不变。

本仓库是 <https://papers.bedrock.institute> 的源码．Bedrock Institute 在这里发布论文．每篇论文有自己的公开仓库，含 PDF、TeX 源与形式化代码；本仓库把这些仓库作为 git 子模块放在 `repos/` 下，生成一个中英双语的静态站点，链接到 PDF、代码以及 aiXiv、Palomar 条目．站点不使用网络字体、Cookie 或统计工具。IIR 详情页使用本地脚本联动图表。选荐超过 12 项时启用本地搜索，跨年时可按年份筛选，每批展示 20 项。关闭脚本仍可阅读完整目录和图表示例。

**本地构建：** 见上文「Build locally」的命令．

**添加论文：** 论文仓库公开并提交 `pdf/` 后，运行 `git submodule add -b main https://github.com/BedrockInstitute/<仓库>.git repos/<仓库>`，再在 `papers.toml` 末尾加一个 `[[paper]]` 条目（字段说明在文件开头），然后 `python3 build.py --check`，提交并推送．

**更新论文：** 论文仓库有新提交时，Dependabot 会开一个移动子模块的拉取请求．站点总是使用记录下的子模块提交里的 PDF，每篇论文的页面都写明这个提交．

**部署：** 推送到 `main` 后，CI 构建站点并部署到 GitHub Pages（镜像）；仓库变量 `CLOUDFLARE_DEPLOY` 为 `true` 时，也部署到 Cloudflare Pages 项目 `papers`，即 <https://papers.bedrock.institute>．

**许可：** 站点代码采用 Apache-2.0（`LICENSE`）；站点文字与图标采用 CC BY-NC-SA 4.0（`LICENSE-CC-BY-NC-SA`）；论文及其代码的许可以各自仓库为准．© 2026 Bedrock Institute．
