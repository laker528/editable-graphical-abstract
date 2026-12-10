# editable-graphical-abstract

把科研材料编译成一页图形摘要：**可编辑的分层 SVG 源文件 + 300 dpi PNG + 印刷 PDF + 逐图元来源账本**。

这个 Skill 解决的不是"画得像不像"，而是三个可检验的不变量：

1. **可追溯**：图中每个实体、每条箭头、每个数值都能回到材料里的某一句话或某个数据单元格；
2. **可复现**：同一份 spec 重新构建得到逐字节相同的 SVG（构建时实测 SHA-256 并写入结果）；
3. **可编辑**：交付的是带命名分组、真实 `<text>` 的 SVG 与嵌入字体的 PDF，不是一张位图。

分工是刻意的：**语义由 Agent 负责**（读材料、定实体、定关系、定数值和出处），**几何由代码负责**（版式、换行、配色、导出、自检）。因此同一份材料不会因为两次生成而得到两套版式，错误也不会被"画得好看"掩盖。

---

## 1. 快速开始

```bash
# 0) 找到脚本并体检
SKILL_DIR=/skills/weekly-skill
for d in /skills/weekly-skill /app/submission "$PWD" "$HOME/skills/weekly-skill"; do
  [ -f "$d/scripts/ga.py" ] && SKILL_DIR="$d" && break
done
python "$SKILL_DIR/scripts/ga.py" doctor

# 1) 读材料
python "$SKILL_DIR/scripts/ga.py" digest --input /input --case /input/case.json \
       --out /app/work/digest.json --markdown /app/work/digest.md

# 2) 起草 spec
python "$SKILL_DIR/scripts/ga.py" init-spec --digest /app/work/digest.json \
       --case /input/case.json --input /input --out /app/work/figure_spec.json

# 3) 改 spec（质量在这一步决定）

# 4) 渲染 + 导出 + 自检 + 出报告
python "$SKILL_DIR/scripts/ga.py" build --spec /app/work/figure_spec.json \
       --digest /app/work/digest.json --case /input/case.json --out /app/output
```

`build` 打印一段 JSON 摘要，含 `status`、`checks`、阻塞项与 SVG 哈希。改 spec 后重跑即可，单次构建约 1 秒。

只需要先出一版时：

```bash
python "$SKILL_DIR/scripts/ga.py" auto --input /input --case /input/case.json \
       --work /app/work --out /app/output
```

`auto` 会把 spec 标记为自动草稿，结果状态为 `partial`——这是如实反映，不是失败。

## 2. 输入约定

| 输入 | 说明 |
|---|---|
| `/input/case.json` | 任意字段结构。脚本不假设 schema，只扫描：任务文本、`output_contract`、材料路径、表格 |
| 材料文件 | PDF、CSV/TSV/XLSX、Markdown/TXT、DOCX、PNG/JPG。PDF 按页取文本并抓 `Fig./Figure/Table` 图注；表格给出列型、单位、缺失数、范围 |
| 无材料时 | `digest` 如实报告空目录，`build` 仍写出完整 `result.json`（`status` 为 `partial`/`failed`），不伪造图面 |

`digest.md` 是给人读的：文件清单、逐表列画像、图注、数值语句、实体候选。实体候选只是候选，必须回到正文确认拼写。

## 3. 交付物

| 文件 | 内容 |
|---|---|
| `<stem>.svg` | 可编辑源文件：按面板分组、按图层分组、真实 `<text>`、每个图元带 `data-ga-source`，数值标签另带 `data-ga-value` / `data-ga-evidence` |
| `<stem>_preview.png` | 按 `figure.dpi`（默认 300）与物理尺寸导出，`pHYs` 可回读 |
| `<stem>.pdf` | 单页、Type 42 嵌入字体、文本可提取 |
| `mapping.csv` | 一行一个图元：id、面板、类型、标签、数值、单位、来源文件/页/行/列/引文 |
| `checks.json` / `preflight.json` | 每项检查的 `required` / `measured` / `pass`，以及文件哈希与 `all_pass` |
| `provenance.json` | 图元记录、版式事件、源文件哈希、抽取到的文本块 |
| `caption.txt` | 图注；若由标题/结论生成会在 `limitations` 中注明 |
| `README_FIGURE.md` | 面板、来源、检查结果的人读版 |
| `result.json` | `case_id`、`status`、`outputs`、`contract` 字段映射、`sources`、`evidence`、`uncertainty`、`changes`、`limitations`、哈希与环境 |

`output_contract` 里点名的字段会按扩展名/关键字映射到实际产物；映射不到时写 `null` 并列入 `contract_unresolved`，不会拿别的文件顶替。

## 4. 自检

30 项检查，全部实测，不是声明：最小字号、文字溢出、图元越界、CJK 字形覆盖、四要素覆盖、空面板、标题、图元来源率、打印数值是否有证据、色觉障碍可分性（deuteranopia ΔE）、灰度可分性、文字对比度、SVG 文本可编辑/无位图/无 foreignObject/id 唯一/面板分组数、PNG dpi 与像素尺寸、PDF 页数/页面尺寸/字体嵌入/文本可提取、画布上限、重建哈希一致。

阈值与测法见 `reference/checks.md`；失败时的修法见 `SKILL.md` §8；各类异常输入的实测行为见 `reference/failure-modes.md`。

状态语义：

* `ok`：所有阻断检查通过、无降级、spec 非自动草稿；
* `partial`：文件齐但存在降级（检查失败、缺来源、丢边、自动草稿）；
* `failed`：没有产出图。

`status` 由构建过程写入，spec 里改不动。

## 5. 实测记录（合成样例，非平台正式案例）

`tests/selftest.py` 会现场生成 8 组刻意刁难的 spec 并逐一构建，当前结果：

| 用例 | 结果 |
|---|---|
| 中文机制图（CJK 标签 + 柱图） | 通过；自动发现中文字体并用其度量宽度 |
| 结果表缺失 | `partial`，图表位置留占位说明，错误写入 `limitations` |
| 空面板 | `partial`，占位框 + 事件记录 |
| 55×45 mm 小画布 | `partial`，溢出被如实记录而不是静默裁掉 |
| 超长标签 | `partial`，缩号→换行→省略号，全部留痕 |
| 负值柱状图 | 通过（零基线、标签在柱下方） |
| 热图 | 通过（矢量单元格 + 色标） |
| 指向不存在节点的箭头 | `partial`，该边被丢弃并记入 `uncertainty` |

`examples/demo/` 是一次完整的端到端调用（合成材料），产物在 `examples/demo/output/`，标题与副标题都标注 EXAMPLE。

## 6. 限制

* 不把位图曲线数字化：材料里没有写出的数值，不会从柱高反推；
* 不计算统计量：误差线只取你指定的误差列，显著性标记必须显式给出；
* 不判断科学真假：箭头方向由 spec 决定，检查只覆盖完整性与出处；
* 一个面板一种内容类型（图 / 图 / 文），复杂版式用多面板或 `box` 自定位置；
* 热图为线性色标；大于六个节点的交叉图建议显式给 `pos`；
* SVG 依赖本机字体，跨机打开字形宽度可能变化；印刷请用 PDF（字体已嵌入）。

## 7. 维护

| 项 | 值 |
|---|---|
| 版本 | 1.0.0 |
| 依赖 | Python ≥ 3.8；Matplotlib（PNG/PDF 与文字度量）；可选 PyMuPDF、openpyxl、fontTools、Pillow、pandas |
| 无 Matplotlib 时 | 构建停止并报告缺依赖，不产出未经测量的位图 |
| 扩展点 | 新图型 → `chart.py`；新版式 → `layout.py` 的 `CANVAS_PRESETS`/`_panels`；新检查 → `checks.py` 的 `run_checks` |
| 兼容性 | 无网络请求；不写用户目录；输出只落在 `--out` |
