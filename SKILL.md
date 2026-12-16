---
name: siyuan-quiz-cards
description: "当用户要求对某段知识点、某篇文档或某个主题出题或制作闪卡（选择/填空/挖空）时使用。固定流程：先定位知识点原文，先问出多少题并给出基于内容密度的建议数量，再出题并直接在思源里生成卡源。用户未特指题型时，按知识点类型自行设计合适题型（术语定义优先挖空、易混辨析用单选、有并列结构才用多选），可混用；只有用户明确指定单选/多选/填空时才限定该题型。建卡前先问用户放哪个卡包并给出推荐方案。选择题默认开启选项漂移且选项正文不带字母，填空题固定用挖空 ==答案==。触发词：做选择题、做多选题、做填空题、出题、出一些题目、自测题、闪卡、制卡、帮我把这段做成卡片。"
description_en: "Use when the user asks to create questions or spaced-repetition flashcards (single-choice / multiple-choice / fill-in-the-blank) from a piece of knowledge, a document or a topic in SiYuan. Fixed flow: locate the source passage, ask how many questions while proposing a count based on content density, then author the questions and create the card sources directly. If the user does not specify a question type, choose suitable types by the knowledge type (term/definition → cloze, confusable concepts → single choice, multiple choice only when the source has parallel structure) and mix them; restrict to one type only when explicitly requested. Before creating cards, ask the user which deck (review set) to put them in and give a recommended option. Choice cards keep option shuffling on and never print A/B/C/D in option text; blanks are always cloze ==answer==. Triggers: quiz, make cards, flashcards, self-test."
license: Internal
allowed-tools:
disable: false
---

# 思源知识点闪卡制作

把一段知识点变成可以在思源里直接复习的选择题 / 填空题闪卡。核心不是写题，是**先问数量、再出题、出完直接建卡源**，不留手工步骤。

接口字段、卡包（ReviewSet）与清理边界见 `references/flashcard-api.md`。

## 何时触发

用户表达出「把某段内容做成题」的意图时：

- 「对 XX 知识点做选择题，单选多选都要」
- 「这段帮我出几道填空题的闪卡」
- 「把这个文档做成自测题」

不触发：只是问知识点内容、只想整理笔记、只想改已有题目文字。只改文字时直接改块内容，不要重建卡源。

## 流程（严格按顺序）

### 第一步：定位知识点

按用户给的线索取原文，不要凭记忆出题：

| 线索 | 取法 |
|---|---|
| hpath（`/07.业务知识/xxx`） | `query/sql` 按 `hpath` 精确匹配 |
| 文档标题 | `hpath LIKE '%标题%'`，多条命中就列出来让用户选 |
| docId | 直接 `export/exportMdContent` |
| 「这段」「选中」 | 问清楚是哪个文档、哪一节；不要猜 |

取不到就反问，不要自己编知识点。

### 第二步：先问数量，并给建议数量

**必须先问「出多少题」，不能先出题。** 问的时候带上你的建议，让人直接确认或改数字。

建议算法（按内容密度）：

- 正文每 **300～400 字** 出 1 题
- 表格 **每 5 行** 约 1 题（一行一题会变成抄表）
- 每个二级小节**至少 1 题**
- 出现「取值 / 默认值 / 优先级 / 例外」这类硬事实，每类至少 1 题
- 结果夹在 **3～30 题**之间；内容不足 3 题时说清楚「这段只够 2 题」

**题型判定（除非用户特指，否则题型都可以）**：用户只说「基于 xx 知识点出一些题目 / 做点题」而没有指定单选、多选或填空时，**不要反问题型、不要默认只出选择题**，由你按知识点类型自行设计最合适的题型，可以混用。只有用户明确说「单选」「多选」「填空」时才限定为该类型。

按知识点类型选题型：

- **术语、定义、字段对照（术语 ↔ 释义）**：优先填空（行内挖空），只挖术语或核心定义，保留句子上下文；术语表可每词 1 张挖空卡。
- **易混概念、适用条件、优先级、例外、错误做法辨析**：优先单选，用同一章节的相邻概念做干扰项。
- **原文本身有并列结构（「包括 A、B、C」「以下正确的有」）**：才出多选；没有并列结构不要硬凑多选。
- **流程、步骤顺序、常量、默认值、配置项**：填空（挖关键值/顺序）或单选均可，内容带明确硬事实时至少 1 题考它。
- 混合出题时按内容密度分配，不必机械套固定单选多选比例。

原默认配比（单选 : 多选 = 7 : 3，多选只在原文有并列结构时出；填空题只在有明确术语、常量、默认值可挖时出）仅在用户要求按默认配比出选择题时适用。

### 第三步：出题

**选择题**：1 个题干段落 + **3～4 个独立选项段落**。硬规则：

- 选项正文**绝不写 A. / B. / C. / D.**，卡面顺序会随机打乱，字母会跟着乱飘
- 题干正文**绝不写题号**（`Q1.` / `1.` / `（1）`），卡面会原样显示，编号只由答案速查的列表序号承担；脚本会自动剥掉这类前缀
- 选项互斥、长度接近、干扰项要像真的（用同一章节的相邻概念当干扰项）
- 题干只考能判定对错的事实，不出「下列理解正确的是」这类主观题
- 一题只考一个点，不要把三件事塞进一道题

**填空题**：一个段落，用 `==答案==` 标出要挖的部分，其余文字保留上下文。一句话最多挖 2 处，挖空要落在术语、常量、默认值、顺序上，不要挖「的」「是」。

### 第四步：写进题库并建卡

**建卡前先问卡包（必问）**：写 spec / 建卡之前先问用户「这批卡放哪个卡包」，并给出你的推荐方案，不要静默不放入任何卡包：

- 推荐依据：同主题已有卡包 → 建议并入该卡包（写明卡包名及当前收录哪些文档）；新主题或想分开复习 → 建议新建独立卡包；不想进卡包 → 只建文档和卡源。
- 用户确认并入后：卡包是 ReviewSet，按 `queryAST.root.value`（`field: rootID` 的 `in` 列表）生效；用 `flashcard/mutateEntities` 带 `expectedRevisionID` 把本次文档 ID 追加进去，别按卡 ID 逐张处理。
- 用户明确说先不放卡包，就只建文档和卡源，并在汇报里写明未入包。

产物结构固定为「题库容器 + 一篇知识点子文档」，不散落在知识点原文里：

- 题库容器：`/题库`（顶层文档，不存在会自动建）
- 本次产物：`/题库/<知识点名>` 子文档，题目在上、`## 答案速查` 在下
- 答案行格式：`1. 第2项　解析文字`；挖空题写 `1. （挖空卡，答案见原文高亮）`
- 同一知识点重复制作时，**新建带日期后缀的子文档**（如 `GE Dump 图开关（2026-12-14）`），不覆盖旧文档

用脚本一次完成建子文档 + 写题 + 建卡源：

```bash
python "<skill目录>/scripts/build_cards.py" spec.json
python "<skill目录>/scripts/build_cards.py" spec.json --dry-run   # 只写文档不建卡
```

`<skill目录>` 指包含本 SKILL.md 的目录；DSH 加载 skill 时会返回 Base directory。如果 `python` 不在 PATH（例如 Windows 商店占位符），改用实际 Python 解释器；在 DSH 里可用 `load_workspace_dependencies` 返回的 bundled Python（后续命令里的 `python` 同理）。

spec 格式：

```json
{
  "bank_hpath": "/题库",
  "section": "GE Dump 图开关（2026-12-14）",
  "questions": [
    {"type": "choice", "mode": "single", "stem": "题干…",
     "options": ["选项1", "选项2", "选项3"], "correct": [1], "explain": "解析"},
    {"type": "cloze", "stem": "DUMP_GE_GRAPH 取 ==2== 时为基本版"}
  ]
}
```

- `section` 是子文档标题，脚本会在题库下建这篇文档
- `correct` 是**选项序号（1 起）**，与 spec 里 options 的排列一致
- `mode` 取 `single` / `multiple`
- 脚本自带幂等：同名子文档已存在就停下不写；确实要再写一份加 `--force`

### 第五步：验收并如实汇报

建完必须验，不要只看接口返回 `code: 0`：

```bash
# 卡源数量与题型分布
python -c "import sqlite3,json;c=sqlite3.connect(r'temp/flashcards.db');print(c.execute(\"SELECT json_extract(generation_config,'$.mode'),COUNT(*) FROM card_sources WHERE source_type='choice' AND status='active' GROUP BY 1\").fetchall())"
```

`temp/flashcards.db` 指当前工作区下的卡库；不在工作区根目录执行时，用 `--db` 或 `SIYUAN_DB` 指定。

逐项核对：

- `card_sources.status='active'` 数量 = 题目数
- 选择题每题 1 条 `question` + N 条 `option:<UUID>` 引用；挖空题 1 条 `content` 引用，且段落高亮 span 带 `data-occlusion-id`
- `randomize` 全为 `true`
- 每题 `correctOptionIDs` 数量与 spec 的 `correct` 一致；单选必须恰好 1 个
- `cards.generation_status='active'` 数量 = 卡源数

报告给用户的必含项：题数、单选/多选/填空各几道、建了几个卡源、题库文档位置、放入了哪个卡包（或未入包）。

### 第六步：体检（动过文档结构后必做）

```bash
python "<skill目录>/scripts/check_health.py"          # 人读报告
python "<skill目录>/scripts/check_health.py" --json   # 机器读
```

只读，不改任何数据。查四类问题并给修复建议：

| 编号 | 问题 | 含义与建议 |
|---|---|---|
| 1 | 空壳源 | 源 active 但名下无卡；界面上清不掉，只能删源或重新制卡 |
| 2 | 源已删残卡 | 卡还在但源已删/孤立；不进复习队列，仅占行数 |
| 3 | 块缺失死卡 | 引用的段落已从文档删除；API 删不掉，只能容忍或删源 |
| 4 | 重复题干 | 同一题干块多张有效卡，各排各的期；保留 reps 高的那张 |

退出码：`0` 无问题，`1` 有问题，`2` 找不到库或内核不可达。

**什么时候必须跑**：移动过题库文档、整篇覆盖过正文、删过题目段落之后——这三类操作都会让卡片静默失效，接口不报错，只有体检或复习时才发现。

## 硬规则（违反会留脏数据）

- 选择题必须用 `POST /api/flashcard/createAdvancedSource`，**`sourceID` 自己生成 UUID 传入**；漏了只会报 `requires an operation, source, blocks and time`，不指名缺哪个字段
- `blockIDs[0]` 是题干，其余是选项；**至少 3 个块**（题干 + 2 选项）
- `correctOptionIndexes` 是**选项下标（0 起）**，不是选项 UUID；单选必须恰好 1 个
- 挖空必须用 `mode: "cloze"`，并传 `inlineOcclusions` + `clozeGroups`、段落高亮 span 写 `data-occlusion-id`；只传 `blockIDs` 会整块遮挡，卡面只剩空白蓝框。`createQuickSources` 只会得到 `legacy-quick` 块卡，不是挖空卡
- 选项随机固定开启（`randomizeOptions: true`），且选项正文不写字母
- 题干正文不写题号，`build_cards.py` 的 `clean_stem()` 会自动剥掉 `Q1.` / `1.` / `（1）` 前缀，写 spec 时多带也不会进库
- 改文字只能单块 `block/updateBlock`；**不要**对整篇文档用 `dataType=markdown` 覆盖，否则块 ID 重建、已建卡源全部失效
- 选择题卡面**没有解析展示位**，解析只能写进答案速查，复习时跳原文看
- 清理临时卡源时**只按本次创建返回的 sourceID 删**（`manageSourceLifecycle` + `action: delete`），绝不按「最新 N 条」或 rowid 取，会误删正式卡源

## 移植到别的思源实例

脚本里没有硬编码实例信息或绝对路径，换机器只需要指定下面这些：

| 配置 | 方式 | 缺省 |
|---|---|---|
| 内核地址 | 环境变量 `SIYUAN_API` | `http://127.0.0.1:6806` |
| API token | 环境变量 `SIYUAN_TOKEN` | 未设置（不发送鉴权头）；启用后请求自动带 `Authorization: Token ...` |
| 笔记本 | spec 里的 `"notebook"`，或环境变量 `SIYUAN_NOTEBOOK` | 自动取唯一打开的笔记本；有多个且未指定时直接报错 |
| 卡库路径 | `--db`、环境变量 `SIYUAN_DB`，或环境变量 `SIYUAN_WORKSPACE` 指定工作区 | 当前工作目录下的 `temp/flashcards.db` |

题库存放位置同样走 spec 的 `bank_hpath`，默认 `/题库`。

```bash
SIYUAN_API=http://127.0.0.1:6806 SIYUAN_TOKEN=<API token 或留空不设> SIYUAN_NOTEBOOK=<笔记本ID> python "<skill目录>/scripts/build_cards.py" spec.json
```

移植时必须一并带走的坑（换实例后仍然成立）：`sourceID` 必填、`blockIDs[0]` 是题干、至少 3 个块、挖空用 `mode:"cloze"` 且传 `inlineOcclusions`+`clozeGroups` 并给高亮 span 写 `data-occlusion-id`（只传 `blockIDs` 会整块遮挡成空白框）、选项正文不写字母、清理只按本次返回的 sourceID 删。

## 出错时

| 现象 | 处理 |
|---|---|
| 建源返回参数错误 | 对照上面硬规则逐条核，不要盲改字段名 |
| 新增块数与预期不符 | 先 `block/getChildBlocks` 看实际结构，再决定是否补建；不要直接重跑（会重复） |
| 同名小节已存在 | 脚本会停下；问用户是要追加、覆盖还是先删旧节 |
| 题干里有高亮但要走选择题 | 去掉 `==`，选择题不该有挖空标记 |
