# 闪卡接口与卡源规则

适用场景：制卡、建卡源、改题型、删卡源、核对卡片状态。仅在这些场景读本文件。

## 数据存放
- 卡源/卡片/模板/schema 全在 `temp/flashcards.db`：`card_sources`、`card_source_refs`、`cards`、`card_templates`、`card_schemas`。
- 内置 schema（`card_schemas.builtin_type`）：`block-flashcard`、`advanced-text`、`image-occlusion`、`choice`、`multi-line`、`typed-answer`。
- Choice 的固定 ID：schemaID `1c85e50c-3a46-56d6-9a16-e8501379207d`，字段 ID `897b9649-cd99-55f8-beb1-4ecca02175e8`（只有一个字段 Content，type=block），模板 ID `6743b206-71d5-537d-9f13-2a8ac671be54`（answer_mode=choice）。

## 块闪卡（问答/挖空）
```json
POST /api/flashcard/createQuickSources
{"operationID":"<uuid>","blockIDs":["<blockId>"],"createdAt":<ms>,"toggle":true}
```
- 返回 `sourceIDs`、`cardIDs`、`action`、`markedBlockIDs`。
- 块级制卡规则：`==高亮==` 为答案；超级块/引述块 首个子块=问题、其余=答案；列表块 非子列表=问题、子列表=答案；提示块 标题=问题；标题块 标题=问题、下方=答案。

## 选择题卡源（实测可用）
```json
POST /api/flashcard/createAdvancedSource
{
  "operationID": "<uuid>",
  "sourceID": "<uuid>",
  "mode": "choiceSingle" | "choiceMultiple",
  "blockIDs": ["<题目>", "<选项1>", "<选项2>", "..."],
  "correctOptionIndexes": [0],
  "randomizeOptions": true,
  "createdAt": 1700000000000
}
```
- `sourceID` 必须自己生成 UUID 传入；缺了只会报 `requires an operation, source, blocks and time`，不会指出缺哪个字段。
- `blockIDs[0]` 是题目，其余全是选项；**至少 3 个块**（题目 + 2 选项）。
- `correctOptionIndexes` 是**选项下标**（0 起，对应 `blockIDs[1+index]`），不是选项 UUID。
- `choiceSingle` 必须恰好 1 个正确下标；`choiceMultiple` 至少 1 个，且不得重复、不得越界。
- 成功后返回 `sourceRevision.payload`，含生成的 `generationConfig.options[].id` 与 `correctOptionIDs`，以及 `sourceType: "choice"`、`status: "active"`。

## 卡面渲染与判分（源码已核实）
- 选项 HTML 为 `label.card__v2-choice-option > input[radio|checkbox] + span(选项块 HTML)`，顺序按 `displayOrder`，`randomize` 为真则打乱。
- **不会自动加 A/B/C/D**：CSS 无 `::before`、无 counter。本项目默认 `randomizeOptions: true`，选项正文不写字母；答案速查改用「第N项」表述。
- 判分：选中集合与 `correctOptionIDs` 全等才算对；正确项标绿、错选项标红，逐项给反馈文案；建议评分答对 `good`、答错 `again`。

## 其它相关接口
```json
POST /api/flashcard/manageSourceLifecycle
{"operationID":"<uuid>","sourceID":"<sourceId>","action":"delete","changedAt":<ms>}

POST /api/flashcard/getRenderModel
{"cardID":"<cardId>"}
```
- `getRenderModel` 返回 `card`、`reviewState`、`source`、`references`、`template`、`schema`；卡面文字不在模型里，前端再用 `/api/block/getBlockDOMs` 拼。
- `/api/flashcard/getSourceBlockIDs`、`getEntity`、`listEntities` 在本机实测对异常请求返回空或 `found:false`，不要依赖它们排查问题，直接查 `flashcards.db`。

## 用 API 建选择题的完整流程
1. 文档正文排成「1 个题目段落 + N 个独立选项段落」（N ≥ 2），选项正文不带 `A.` / `B.` 等字母。
2. `block/getChildBlocks` 取文档顶层块，按「1 个题干 + N 个选项」的分组切分，避免误抓答案速查行；正文里的题号前缀由 `build_cards.py` 的 `clean_stem()` 剥掉。
3. 逐题调 `createAdvancedSource`，`correctOptionIndexes` 用正确选项序号换算（第 1 项→0、第 2 项→1…）。
4. 校验：`flashcards.db` 中 `card_sources.status='active'` 数量 = 题数；`card_source_refs` 每题应为 1 个 `question` + N 个 `option:<UUID>`。
5. 改选项文字用 `block/updateBlock`（单块），块 ID 不变；**不要**对整篇文档用 `dataType=markdown` 覆盖，否则卡源引用全部失效。

## 卡包（ReviewSet）没有专用新建接口
建包走通用实体写入，`payload` 里**必须带 `id` 且等于 `entityID`**，否则报 `entity payload ID is required`：
```json
POST /api/flashcard/mutateEntities
{"operationID":"<uuid>","mutations":[{"entityType":"reviewSet","entityID":"<uuid>",
 "requireAbsent":true,"updatedAt":<ms>,"deleted":false,
 "payload":{"id":"<同 entityID>","name":"<名称>",
  "queryAST":{"version":1,"root":{"operator":"predicate","field":"rootID","comparator":"in","value":["<docId>"]}},
  "order":{"mode":"due"},"newLimit":20,"reviewLimit":200,"defaultReviewMode":"normal"}}]}
```
校验/预览/删除：
```json
POST /api/flashcard/previewReviewSet   {"reviewSetID":"<id>","options":{"offset":0,"limit":100}}
POST /api/flashcard/deleteReviewSet    {"operationID":"<uuid>","reviewSetID":"<id>","expectedRevisionID":"<rev>","deletedAt":<ms>}
```
- 定位文档用 `rootID`。`path` 字段匹配的是**物理路径**（如 `/<docID>/xxx.sy`），不是 `/题库/…` 这种 hpath，用 hpath 前缀查会得到 0 张。
- 卡包只存查询条件与限额，不存卡片 ID；卡片和排期不受影响，改查询即时生效。
- 查询字段白名单见 `kernel/flashcard/query.go` 的 `queryFieldComparators`，支持 `blockID` / `rootID` / `notebookID` / `sourceType` / `due` / `reps` / `lapses` 等，可用 `in` 精确圈定任意题号子集。

## 卡片清理的边界
- `manageCards` 的 `action:"remove"` 要求卡片的内容块仍存在，块已删除的孤儿卡会整批失败（`不存在符合条件的内容块`），无解，只能容忍。
- 源状态为 `deleted` 的卡，`query_sql.go` 的 `effectiveGenerationStatusSQL` 会把它算作 `deleted`，**不进复习队列**，所以孤儿卡不影响复习，只是占行数。
- 判断一张卡是否真的有效：`cards.generation_status='active'` **且** `card_sources.status='active'`，两者缺一即无效。

## 删卡片与删卡源是两件事（界面也是两个入口）
| 界面文案 | 实际接口 | 结果 |
|---|---|---|
| 「移除闪卡」`removeCard` | `manageCards` `action:"remove"` | 只把卡片标 `deleted`，**卡源保留** → 源变空壳（源 active 但无卡），不会再有卡生成 |
| 「移除卡源」`flashcardRemoveSource` | `manageSourceLifecycle` `action:"delete"` | 源标 `deleted`，名下所有卡片一起退出复习；可用 `action:"restore"` 恢复，排期与历史沿用 |
| 删除正文块 | —— | 源变 `orphaned`，卡片失效，源与卡片行都还在 |
- 想让某题彻底消失 → 删卡源；只想暂时不复习 → `manageCards` `action:"suspend"`（排期与历史完全保留）或 `setDue`。
- 用「移除闪卡」清题会留空壳源，事后只能靠 API 清（界面上看不到入口）。
