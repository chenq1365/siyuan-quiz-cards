#!/usr/bin/env python3
"""思源闪卡体检：只读检查卡源与卡片的状态一致性，给出修复建议，不做任何写入。

用法:
    python check_health.py [--db PATH] [--json] [--limit N]

退出码:
    0  没有发现问题
    1  发现问题（可用于脚本 gate）
    2  库文件不存在或内核不可达（只读检查本身失败）

检查四类问题:
    [1] 空壳源      卡源 active 但名下没有 active 卡片 —— 界面上没有清理入口
    [2] 源已删残卡  卡片 active 但卡源不是 active —— 占行数、不进复习队列
    [3] 块缺失死卡  卡片所有引用块都已从文档删除 —— 无法通过 API 删除
    [4] 重复题干    同一题干块被多张有效卡引用 —— 同一题复习两遍、排期各自独立

库路径默认取工作区下的 temp/flashcards.db（工作区取 SIYUAN_WORKSPACE，缺省为当前工作目录），
可用 --db 或环境变量 SIYUAN_DB 覆盖。
内核地址默认 http://127.0.0.1:6806，可用 SIYUAN_API 覆盖；启用鉴权时用 SIYUAN_TOKEN。
"""

import json
import os
import sqlite3
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BASE = os.environ.get("SIYUAN_API", "http://127.0.0.1:6806").rstrip("/")
TOKEN = os.environ.get("SIYUAN_TOKEN")


def default_db_path():
    """工作区下的 temp/flashcards.db；工作区优先取 SIYUAN_WORKSPACE，否则取当前目录。"""
    workspace = os.environ.get("SIYUAN_WORKSPACE")
    root = Path(workspace).expanduser() if workspace else Path.cwd()
    return root / "temp" / "flashcards.db"


DEFAULT_DB = default_db_path()

ISS = []  # 收集问题，供退出码与 JSON 输出


def api(path, data=None):
    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = "Token " + TOKEN
    req = urllib.request.Request(
        BASE + "/api/" + path,
        data=json.dumps(data or {}).encode(),
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def live_blocks(block_ids):
    """返回仍存在于文档库中的块 ID 集合；内核不可达时返回 None。"""
    alive = set()
    ids = sorted(set(b for b in block_ids if b))
    try:
        for i in range(0, len(ids), 50):
            chunk = ids[i:i + 50]
            stmt = "SELECT id FROM blocks WHERE id IN (%s)" % ",".join("'%s'" % b for b in chunk)
            resp = api("query/sql", {"stmt": stmt})
            alive |= {x["id"] for x in (resp.get("data") or [])}
    except Exception as e:
        print("  ! 内核查询失败，块存活检查跳过：%s" % e)
        return None
    return alive


def load(db_path):
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def collect(conn):
    sources = {r["id"]: dict(r) for r in conn.execute(
        "SELECT id, source_type, status, primary_ref_id FROM card_sources")}
    cards = [dict(r) for r in conn.execute(
        "SELECT id, source_id, variant_key, generation_status FROM cards")]
    refs = defaultdict(list)
    for r in conn.execute(
            "SELECT id, source_id, entity_type, entity_id, role, sort FROM card_source_refs ORDER BY sort"):
        refs[r["source_id"]].append(dict(r))
    states = {r["card_id"]: r["reps"] for r in conn.execute(
        "SELECT card_id, reps FROM review_states")}
    return sources, cards, refs, states


def block_refs(refs, source_id):
    return [r["entity_id"] for r in refs.get(source_id, []) if r["entity_type"] == "block"]


def question_block(refs, source):
    """题干块：role=question 优先，其次主引用。"""
    for r in refs.get(source["id"], []):
        if r["role"] == "question":
            return r["entity_id"]
    for r in refs.get(source["id"], []):
        if r["id"] == source["primary_ref_id"]:
            return r["entity_id"]
    rows = refs.get(source["id"], [])
    return rows[0]["entity_id"] if rows else None


def main():
    argv = sys.argv[1:]
    db = os.environ.get("SIYUAN_DB")
    as_json = "--json" in argv
    limit = 8
    if "--db" in argv:
        db = argv[argv.index("--db") + 1]
    if "--limit" in argv:
        limit = int(argv[argv.index("--limit") + 1])
    db = db or str(DEFAULT_DB)

    if not os.path.exists(db):
        print("找不到 flashcards.db：%s" % db)
        print("用 --db 指定，或设环境变量 SIYUAN_DB。")
        return 2

    version = "?"
    try:
        version = api("system/version").get("data") or "?"
    except Exception:
        pass

    conn = load(db)
    sources, cards, refs, states = collect(conn)

    all_bids = set()
    for s in sources.values():
        all_bids |= set(block_refs(refs, s["id"]))
    alive = live_blocks(all_bids)

    def active_cards(source_id):
        return [c for c in cards
                if c["source_id"] == source_id and c["generation_status"] == "active"]

    # [1] 空壳源
    shell = [s for s in sources.values()
             if s["status"] == "active" and not active_cards(s["id"])]

    # [2] 源已删残卡 + [3] 块缺失死卡
    orphan_cards, dead_cards = [], []
    for c in cards:
        if c["generation_status"] != "active":
            continue
        s = sources.get(c["source_id"])
        if s is None:
            continue
        if s["status"] != "active":
            orphan_cards.append((c, s))
        if alive is not None:
            bids = block_refs(refs, s["id"])
            if not any(b in alive for b in bids):
                dead_cards.append((c, s))

    # [4] 重复题干：只看有效卡
    groups = defaultdict(list)
    for c in cards:
        s = sources.get(c["source_id"])
        if not s or c["generation_status"] != "active" or s["status"] != "active":
            continue
        qb = question_block(refs, s)
        if qb:
            groups[qb].append(c)
    dups = {k: v for k, v in groups.items() if len(v) > 1}

    issue_count = len(shell) + len(orphan_cards) + len(dead_cards) + len(dups)

    if as_json:
        print(json.dumps({
            "db": db, "version": version,
            "sources": {"active": sum(1 for s in sources.values() if s["status"] == "active"),
                        "total": len(sources)},
            "cards": {"active": sum(1 for c in cards if c["generation_status"] == "active"),
                      "valid": sum(1 for c in cards if c["generation_status"] == "active"
                                   and sources.get(c["source_id"], {}).get("status") == "active")},
            "emptySources": [{"sourceID": s["id"], "sourceType": s["source_type"],
                              "questionBlock": question_block(refs, s)} for s in shell],
            "staleCards": [{"cardID": c["id"], "sourceID": c["source_id"],
                            "sourceStatus": s["status"]} for c, s in orphan_cards],
            "deadCards": [{"cardID": c["id"], "sourceID": c["source_id"]} for c, s in dead_cards],
            "duplicateStems": [{"blockID": k, "cards": [c["id"] for c in v],
                                "reps": [states.get(c["id"], 0) for c in v]} for k, v in dups.items()],
            "issues": issue_count,
        }, ensure_ascii=False, indent=1))
        return 0 if issue_count == 0 else 1

    print("闪卡体检  %s" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    print("  库     %s" % db)
    print("  内核   %s  (%s)" % (BASE, version))
    valid = sum(1 for c in cards if c["generation_status"] == "active"
                and sources.get(c["source_id"], {}).get("status") == "active")
    print("  总览   卡源 %d（active %d） | 卡片 %d 行，其中有效 %d"
          % (len(sources), sum(1 for s in sources.values() if s["status"] == "active"),
             len(cards), valid))
    print("-" * 66)

    def title(n, name, cnt, hint):
        mark = "OK" if cnt == 0 else "!!"
        print("[%s] %-22s %4d  %s" % (n, name, cnt, mark))
        if cnt and hint:
            print("     %s" % hint)

    title(1, "空壳源", len(shell),
          "源还在、卡片已没。界面清不掉，只能用 manageSourceLifecycle action=delete 删源，"
          "或在原块上重新制卡。")
    for s in shell[:limit]:
        qb = question_block(refs, s)
        print("      %-8s source=%s block=%s" % (s["source_type"], s["id"][:8], qb))
    if len(shell) > limit:
        print("      … 另有 %d 个" % (len(shell) - limit))

    title(2, "源已删残卡", len(orphan_cards),
          "卡还在但源已删/孤立。内核按 deleted 处理，不进复习队列，也不影响统计以外的使用；"
          "块还在的可试着 manageCards action=remove，块已删的无解。")
    for c, s in orphan_cards[:limit]:
        print("      card=%s source=%s(%s)" % (c["id"][:8], s["id"][:8], s["status"]))
    if len(orphan_cards) > limit:
        print("      … 另有 %d 张" % (len(orphan_cards) - limit))

    if alive is None:
        print("[3] 块缺失死卡             未检查（内核不可达）")
    else:
        title(3, "块缺失死卡", len(dead_cards),
              "题目引用的段落已从文档删除。这类卡无法通过 API 删除，只能留在库里；"
              "若源还 active，删源可让它不再被统计。")
        for c, s in dead_cards[:limit]:
            print("      card=%s source=%s(%s)" % (c["id"][:8], s["id"][:8], s["status"]))
        if len(dead_cards) > limit:
            print("      … 另有 %d 张" % (len(dead_cards) - limit))

    title(4, "重复题干", len(dups),
          "同一题干块有多张有效卡，会各排各的期。保留 reps 高的那张，删掉其余卡源。")
    for k, v in list(dups.items())[:limit]:
        reps = [states.get(c["id"], 0) for c in v]
        keep = v[reps.index(max(reps))]
        print("      block=%s  卡 %d 张 reps=%s → 建议保留 %s"
              % (k, len(v), reps, keep["source_id"][:8]))
    if len(dups) > limit:
        print("      … 另有 %d 组" % (len(dups) - limit))

    print("-" * 66)
    if issue_count == 0:
        print("结论：四类问题均为 0，闪卡状态一致。")
        return 0
    dead_ids = {c["id"] for c, _ in dead_cards}
    overlap = sum(1 for c, _ in orphan_cards if c["id"] in dead_ids)
    print("结论：发现 %d 项待处理（空壳源 %d / 残卡 %d / 死卡 %d / 重复题干 %d）。"
          % (issue_count, len(shell), len(orphan_cards), len(dead_cards), len(dups)))
    if overlap:
        print("      其中 %d 张卡同时属于「残卡」与「死卡」，两类计数有重叠。" % overlap)
    print("本脚本只读，未做任何修改；需要清理由操作人确认后执行。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
