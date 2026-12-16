# siyuan-quiz-cards

仓库地址：<https://github.com/chenq1365/siyuan-quiz-cards>

在思源笔记（SiYuan）中把知识点、文档或主题做成选择题 / 填空题（挖空）闪卡的 agent skill。

## 安装

本仓库的根目录就是 skill 目录，直接 clone 到 `skills` 根下即可，不需要再移动一层。

### 项目级（推荐，随思源工作区 A 一起使用）

在思源工作区 A 的根目录执行：

```powershell
New-Item -ItemType Directory -Force .agents\skills | Out-Null
git clone https://github.com/chenq1365/siyuan-quiz-cards.git .agents\skills\siyuan-quiz-cards
```

安装后的结构：

```text
A\                                  ← 思源工作区，也是 agent 的项目根
├── conf\
├── data\
├── AGENTS.md
└── .agents\
    └── skills\
        └── siyuan-quiz-cards\      ← GitHub 仓库根 = skill 目录
            ├── SKILL.md
            ├── scripts\
            └── references\
```

DSH 会自动扫描 `A\.agents\skills` 并发现该 skill。

### 用户级（所有工作区共用）

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills" | Out-Null
git clone https://github.com/chenq1365/siyuan-quiz-cards.git "$env:USERPROFILE\.agents\skills\siyuan-quiz-cards"
```

如果工作区 A 本身是 Git 仓库，把 skill clone 进去会形成嵌套仓库；可以改用用户级安装，或在 A 的仓库里用 Git submodule 管理。

## 仓库内容

- `SKILL.md` — 触发条件、固定流程与硬规则
- `scripts/build_cards.py` — 建题库文档、写题并创建卡源
- `scripts/check_health.py` — 只读体检卡源与卡片状态
- `references/flashcard-api.md` — 闪卡接口、卡包与清理边界

## 前置要求

- SiYuan 3.x，内核 HTTP API 可访问（开发与测试于 3.9.0）
- Python 3，脚本仅使用标准库

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `SIYUAN_API` | `http://127.0.0.1:6806` | 思源内核地址 |
| `SIYUAN_TOKEN` | 未设置 | 启用 API 鉴权时设置，请求带 `Authorization: Token ...` |
| `SIYUAN_NOTEBOOK` | 自动取唯一打开的笔记本 | 目标笔记本 ID |
| `SIYUAN_DB` | 当前工作区 `temp/flashcards.db` | 体检读取的卡库 |
| `SIYUAN_WORKSPACE` | 当前工作目录 | 用于定位 `temp/flashcards.db` |

## 使用

在思源工作区 A 中启动 agent，按 `SKILL.md` 的流程执行：

定位知识点原文 → 确认题量、题型与卡包 → 出题 → 用脚本建文档和卡源 → 验收 → 体检。

常用脚本（在 A 根目录执行）：

```bash
python .agents/skills/siyuan-quiz-cards/scripts/build_cards.py spec.json
python .agents/skills/siyuan-quiz-cards/scripts/build_cards.py spec.json --dry-run
python .agents/skills/siyuan-quiz-cards/scripts/check_health.py
```

`spec.json` 的格式见 `SKILL.md`。

## 更新

```bash
git -C .agents/skills/siyuan-quiz-cards pull
```

## 注意

- 不要把这个仓库当作思源工作区仓库使用；`conf/`、`data/`、`history/`、`repo/`、`temp/` 等原生数据不属于本仓库
- 不同思源实例的笔记本 ID、卡库路径、鉴权方式都可能不同，使用环境变量配置，不要写死在脚本或文档里
