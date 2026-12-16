#!/usr/bin/env python3
"""思源闪卡批量制卡：把题目写进题库文档并直接建卡源。

用法:
    python build_cards.py spec.json [--dry-run] [--force]

移植到别的思源实例时指定:
    内核地址: 环境变量 SIYUAN_API（默认 http://127.0.0.1:6806）
    API token: 环境变量 SIYUAN_TOKEN（启用鉴权时设置）
    笔记本: spec 里的 "notebook"，或环境变量 SIYUAN_NOTEBOOK；
            都不给时自动取唯一打开的笔记本

spec.json 结构:
{
  "bank_hpath": "/题库",              // 题库容器文档，可省略
  "section": "GE Dump 图开关",        // 本篇子文档标题（挂在题库下）
  "questions": [
    {"type": "choice", "mode": "single", "stem": "题干…",
     "options": ["选项1", "选项2", "选项3", "选项4"], "correct": [1]},
    {"type": "cloze", "stem": "DUMP_GE_GRAPH 取 ==2== 时为基本版"}
  ]
}

约定:
- choice: correct 是**选项序号**（1 起），与文档里的排列顺序一致；选项正文不写字母。
- cloze: 用 ==答案== 标挖空；脚本会自动给高亮 span 写 data-occlusion-id 并按行内挖空建源（不要只传 blockIDs，否则整块遮挡）。
- 题干**不写题号**：`Q1.` / `1.` / `（1）` 这类前缀会被自动剥掉，编号由答案速查的列表序号承担。
- 所有写入走内核 API，不碰 .sy 文件。
"""

import json
import re
import sys
import time
import uuid
import os
import random
import string
import urllib.request

BASE = os.environ.get("SIYUAN_API", "http://127.0.0.1:6806").rstrip("/")
TOKEN = os.environ.get("SIYUAN_TOKEN")
BANK_Hpath = "/题库"
_NB = None

# 题干不带题号：Q1. / 1. / （1）/ (1) 这类前缀一律剥掉，编号由答案速查的列表序号承担。
# 只有「数字 + 标点」才剥，"2 die 的卡" 这种正文不会被误伤。
_QA_PREFIX = re.compile(
    r"^\s*(?:[Qq]\s*\d+\s*[.、．:：)）]|\(\s*\d+\s*\)|（\s*\d+\s*）|\d+\s*[.、．])\s*")


def clean_stem(text):
    return _QA_PREFIX.sub("", text, count=1).strip()


def api(path, data):
    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = "Token " + TOKEN
    req = urllib.request.Request(
        BASE + "/api/" + path,
        data=json.dumps(data).encode(),
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("code") != 0:
        raise RuntimeError("%s 失败: %s" % (path, out.get("msg")))
    return out.get("data")


def notebook(spec=None):
    """笔记本 ID：spec.notebook > 环境变量 SIYUAN_NOTEBOOK > 唯一打开的笔记本。"""
    global _NB
    if _NB:
        return _NB
    nb = (spec or {}).get("notebook") or os.environ.get("SIYUAN_NOTEBOOK")
    if not nb:
        opened = [n["id"] for n in api("notebook/lsNotebooks", {})["notebooks"] if not n["closed"]]
        if len(opened) != 1:
            raise RuntimeError("打开的笔记本不止一个（%d 个），请在 spec 里写 notebook 或设置 SIYUAN_NOTEBOOK" % len(opened))
        nb = opened[0]
    _NB = nb
    return nb


def find_doc(hpath):
    """按 hpath 找文档。索引可能滞后，重试几次再判定不存在。"""
    stmt = "SELECT id FROM blocks WHERE type='d' AND hpath='%s'" % hpath.replace("'", "''")
    for attempt in range(4):
        rows = api("query/sql", {"stmt": stmt})
        if rows:
            return rows[0]["id"]
        time.sleep(0.7)
    return None


def ensure_bank(hpath, nb):
    """题库容器：一个顶层文档，每个知识点是它下面的子文档。"""
    doc = find_doc(hpath)
    if doc:
        return doc, False
    return api("filetree/createDocWithMd", {
        "notebook": nb, "path": hpath,
        "markdown": "闪卡自测题库。每个知识点一篇子文档，题目与答案速查都在各自文档里，卡源由 `siyuan-quiz-cards` 生成。\n"}), True


def ensure_quiz_doc(bank_path, title, nb):
    """知识点子文档；已存在则返回 None（由调用方决定是否 --force）。"""
    hpath = bank_path.rstrip("/") + "/" + title
    doc = find_doc(hpath)
    if doc:
        return doc, hpath, False
    return api("filetree/createDocWithMd", {"notebook": nb, "path": hpath, "markdown": ""}), hpath, True


def child_ids(doc):
    return [b["id"] for b in api("block/getChildBlocks", {"id": doc})]


def append(parent, md):
    api("block/appendBlock", {"dataType": "markdown", "data": md, "parentID": parent})


def make_choice(qid, opt_ids, correct_idx, mode):
    gid = str(uuid.uuid4())
    payload = {
        "operationID": str(uuid.uuid4()),
        "sourceID": str(uuid.uuid4()),
        "mode": "choiceSingle" if mode == "single" else "choiceMultiple",
        "blockIDs": [qid] + opt_ids,
        "correctOptionIndexes": sorted(i - 1 for i in correct_idx),
        "randomizeOptions": True,
        "createdAt": int(time.time() * 1000),
    }
    return api("flashcard/createAdvancedSource", payload)


def new_lute_id():
    """Lute 风格节点 ID：14 位时间戳 + '-' + 7 位小写字母数字。"""
    now = time.strftime("%Y%m%d%H%M%S")
    return now + "-" + "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(7))


def make_cloze(block_ids):
    """挖空卡：必须走 createAdvancedSource + mode=cloze，且用 inlineOcclusions（行内挖空）只遮住
    ==高亮== 的答案文字；不传 inlineOcclusions 会把整个段落都遮成空白块，卡面没有任何上下文。"""
    out = []
    for bid in block_ids:
        dom = api("block/getBlockDOM", {"id": bid})["dom"]
        found = re.search(r'data-occlusion-id="([^"]+)"', dom)
        if found:
            occ = found.group(1)
        else:
            m = re.search(r'<span data-type="mark"(?![^>]*data-occlusion-id)[^>]*>', dom)
            if not m:
                raise RuntimeError("挖空块缺少 ==答案== 高亮: %s" % bid)
            occ = new_lute_id()
            tag = m.group(0)[:-1] + ' data-occlusion-id="%s">' % occ
            dom = dom[:m.start()] + tag + dom[m.end():]
            api("block/updateBlock", {"id": bid, "dataType": "dom", "data": dom})
        group = str(uuid.uuid4())
        out.append(api("flashcard/createAdvancedSource", {
            "operationID": str(uuid.uuid4()),
            "sourceID": str(uuid.uuid4()),
            "mode": "cloze",
            "blockIDs": [bid],
            "inlineOcclusions": [{"id": occ, "blockID": bid, "displayOrder": 0}],
            "clozeGroups": [{"id": group, "displayOrder": 0, "occlusionIDs": [occ]}],
            "createdAt": int(time.time() * 1000),
        }))
    return out[0]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    dry = "--dry-run" in sys.argv

    bank = spec.get("bank_hpath") or BANK_Hpath
    section = spec["section"]
    questions = spec["questions"]
    nb = notebook(spec)

    doc, created = ensure_bank(bank, nb)
    print("题库容器: %s%s" % (doc, " (新建)" if created else " (已有)"))

    quiz, hpath, q_created = ensure_quiz_doc(bank, section, nb)
    if not q_created and "--force" not in sys.argv:
        print("子文档「%s」已存在（%s / %s），未做任何写入。" % (section, hpath, quiz))
        print("要再写一份请加 --force；要重做请先删除该子文档与其卡源。")
        return 2
    print("题目文档: %s %s%s" % (hpath, quiz, " (新建)" if q_created else " (追加)"))

    doc = quiz
    before = set(child_ids(doc))
    blocks = []
    for q in questions:
        blocks.append(clean_stem(q["stem"]))
        if q["type"] == "choice":
            for o in q["options"]:
                blocks.append(o.strip())
    append(doc, "\n\n".join(blocks))

    after = child_ids(doc)
    new = [i for i in after if i not in before]
    print("新增块: %d" % len(new))
    if dry:
        print("dry-run：不建卡，退出")
        return 0

    cursor = 0
    report = []
    for q in questions:
        if q["type"] == "choice":
            n = 1 + len(q["options"])
            stem_id, opt_ids = new[cursor], new[cursor + 1:cursor + n]
            cursor += n
            r = make_choice(stem_id, opt_ids, q["correct"], q.get("mode", "single"))
            report.append({"kind": "choice", "stem": q["stem"][:20],
                           "source": r["sourceRevision"]["entityID"],
                           "options": len(opt_ids)})
        else:
            stem_id = new[cursor]
            cursor += 1
            r = make_cloze([stem_id])
            report.append({"kind": "cloze", "stem": q["stem"][:20],
                           "source": r["sourceRevision"]["entityID"]})

    # 答案速查
    lines = ["## 答案速查"]
    for i, q in enumerate(questions, 1):
        if q["type"] == "choice":
            label = "、".join(str(x) for x in q["correct"])
            lines.append("%d. 第%s项%s" % (i, label,
                         ("　" + q["explain"]) if q.get("explain") else ""))
        else:
            lines.append("%d. （挖空卡，答案见原文高亮）" % i)
    append(doc, "\n\n".join(lines))

    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("完成：%d 题，%d 个卡源（选择 %d / 挖空 %d）" % (
        len(questions),
        sum(1 for r in report),
        sum(1 for r in report if r["kind"] == "choice"),
        sum(1 for r in report if r["kind"] == "cloze")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
