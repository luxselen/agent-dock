# -*- coding: utf-8 -*-
"""P6-1 验收：任务工作区（命名 / 保留 / 归档 / 聚合）与动态侧栏。

前置：python hub.py --port 8720（schema 已是 v7）
运行：python tests/acceptance_p6_1.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL = [], []
CREATED = []          # 本次验收建的任务，最后统一收拾


def call(path, body=None, method=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else {"raw": raw})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, detail if not cond else detail))


def new_job(name=None, prompt="p6 验收"):
    body = {"steps": [{"agent_id": "hub-selfcheck"}], "prompt": prompt}
    if name is not None:
        body["name"] = name
    st, r = call("/api/jobs", body)
    if st != 200:
        raise RuntimeError("建任务失败：%s %s" % (st, r))
    CREATED.append(r["job"]["id"])
    return r["job"]


def sidebar():
    return call("/api/jobs/sidebar")[1]


def main() -> int:
    # ---- 1：迁移到 v7+（v8 起仍成立），幂等，备份存在 ----
    health = call("/api/health")[1]
    ver = health["db"]["schema_version"]
    check("schema_version>=7", ver >= 7, str(ver))
    check("迁移幂等（from==to）", health["migration"]["to"] == ver, str(health["migration"]))
    backups = [f for f in os.listdir(os.path.join(ROOT, "data", "backup"))
               if "pre-v" in f] if os.path.isdir(os.path.join(ROOT, "data", "backup")) else []
    check("迁移前有 pre-vN 备份", bool(backups), str(backups[:2]))
    check("保留/归档列已补", health.get("jobs", {}).get("pinned") is not None, str(health.get("jobs")))

    # ---- 2：命名任务 + 默认名 ----
    named = new_job("P6 验收·命名任务")
    check("传入 name 生效", named["name"] == "P6 验收·命名任务", named["name"])
    dflt = new_job(None)
    check("不传 name 时自动命名可读",
          "·" in dflt["name"] and "中台自检代理" in dflt["name"], dflt["name"])
    check("默认名长度 ≤120", len(dflt["name"]) <= 120, str(len(dflt["name"])))

    # ---- 3：重命名全链路一致 + 事件 ----
    jid = named["id"]
    st, r = call("/api/jobs/%s" % jid, {"name": "P6 验收·改名后"}, method="PATCH")
    check("PATCH 改名 200", st == 200 and r["job"]["name"] == "P6 验收·改名后", str(r)[:160])
    names = {j["id"]: j["name"] for j in call("/api/jobs?limit=80")[1]["jobs"]}
    check("任务列表名字同步", names.get(jid) == "P6 验收·改名后", str(names.get(jid)))
    side_names = {j["id"]: j["name"] for j in sidebar()["recent"] + sidebar()["pinned"]}
    check("左侧名字同步", side_names.get(jid) == "P6 验收·改名后", str(side_names.get(jid)))
    ws = call("/api/jobs/%s/workspace" % jid)[1]["workspace"]
    check("工作区名字同步", ws["job"]["name"] == "P6 验收·改名后", ws["job"]["name"])
    md = call("/api/jobs/%s/result" % jid)[1]["markdown"]
    check("导出名字同步", md.startswith("# P6 验收·改名后"), md.splitlines()[0])
    kinds = [e["kind"] for e in call("/api/jobs/%s/events" % jid)[1]["events"]]
    check("写入 renamed 事件", "renamed" in kinds, str(kinds[-5:]))

    # ---- 4：保留 / 取消保留 + 上限 5 ----
    st, r = call("/api/jobs/%s" % jid, {"pinned": True}, method="PATCH")
    check("固定成功 pinned=1", st == 200 and r["job"]["pinned"] == 1, str(r)[:160])
    sb = sidebar()
    check("固定后出现在左侧保留区", jid in [j["id"] for j in sb["pinned"]], str(len(sb["pinned"])))
    check("侧栏保留上限 ≤5", len(sb["pinned"]) <= 5, str(len(sb["pinned"])))
    extra = [new_job("P6 验收·固定压力 %d" % i) for i in range(5)]
    for j in extra:
        call("/api/jobs/%s" % j["id"], {"pinned": True}, method="PATCH")
    sb = sidebar()
    check("固定 6 条后侧栏仍只给 5 条", len(sb["pinned"]) == 5, str(len(sb["pinned"])))
    st, r = call("/api/jobs/%s" % jid, {"pinned": False}, method="PATCH")
    check("取消固定 pinned=0", st == 200 and r["job"]["pinned"] == 0, str(r)[:160])
    kinds = [e["kind"] for e in call("/api/jobs/%s/events" % jid)[1]["events"]]
    check("写入 pinned/unpinned 事件", "pinned" in kinds and "unpinned" in kinds, str(kinds[-6:]))

    # ---- 5：归档（软隐藏、互斥、可恢复） ----
    st, r = call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
    check("归档成功", st == 200 and bool(r["job"]["archived_at"]), str(r)[:160])
    check("归档清掉固定（互斥）", r["job"]["pinned"] == 0, str(r["job"]["pinned"]))
    sb = sidebar()
    check("归档后从左侧消失", jid not in [j["id"] for j in sb["recent"] + sb["pinned"]])
    ids = [j["id"] for j in call("/api/jobs?limit=80")[1]["jobs"]]
    check("任务页默认不含归档", jid not in ids)
    only = [j["id"] for j in call("/api/jobs?archived=only&limit=80")[1]["jobs"]]
    check("archived=only 能查到", jid in only, str(len(only)))
    inc = [j["id"] for j in call("/api/jobs?archived=include&limit=80")[1]["jobs"]]
    check("archived=include 能查到", jid in inc)
    st, r = call("/api/jobs/%s" % jid, {"pinned": True}, method="PATCH")
    check("固定会清掉归档（互斥反向）", st == 200 and r["job"]["archived_at"] is None, str(r)[:160])
    st, r = call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
    st, r = call("/api/jobs/%s" % jid, {"archived": False}, method="PATCH")
    check("恢复归档后回到默认列表",
          jid in [j["id"] for j in call("/api/jobs?limit=80")[1]["jobs"]], str(r)[:120])
    st, r = call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
    st2, r2 = call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
    check("重复归档幂等（200 且无变更）", st2 == 200 and r2["changed"] == [], str(r2)[:120])
    call("/api/jobs/%s" % jid, {"archived": False}, method="PATCH")

    # ---- 6：保留保护（cleanup 不动 pinned 的运行目录） ----
    keep = new_job("P6 验收·保护任务")
    call("/api/jobs/%s" % keep["id"], {"pinned": True}, method="PATCH")
    run_dir = os.path.join(ROOT, "data", "runs", keep["id"])
    check("运行目录已创建", os.path.isdir(run_dir), run_dir)
    st, r = call("/api/maintenance/cleanup", {"max_age_days": 1})
    check("cleanup 保护列表包含保留任务", keep["id"] in (r.get("protected") or []), str(r.get("protected"))[:160])
    check("cleanup 后运行目录仍在", os.path.isdir(run_dir), run_dir)
    pruned = [c["job"] for c in (r.get("prune") or {}).get("candidates", [])]
    check("prune 候选不含保留任务", keep["id"] not in pruned)
    check("prune 默认 dry-run", (r.get("prune") or {}).get("dry_run") is True)

    # ---- 7：侧栏限流 ----
    sb = call("/api/jobs/sidebar?pinned_limit=3&recent_limit=4")[1]
    check("pinned_limit 生效", len(sb["pinned"]) <= 3, str(len(sb["pinned"])))
    check("recent_limit 生效", len(sb["recent"]) <= 4, str(len(sb["recent"])))
    check("recent 不含保留任务",
          not ({j["id"] for j in sb["recent"]} & {j["id"] for j in sb["pinned"]}))
    check("recent 不含归档任务", all(not j["archived_at"] for j in sb["recent"]))
    check("接口不返回全量", len(sb["pinned"]) + len(sb["recent"]) < sb["total"], "%d/%d" % (
        len(sb["pinned"]) + len(sb["recent"]), sb["total"]))

    # ---- 8：工作区聚合 ----
    ws = call("/api/jobs/%s/workspace" % jid)[1]["workspace"]
    check("工作区六段齐全",
          all(k in ws for k in ("job", "steps", "plan", "artifacts", "events_tail", "log_meta")),
          str(sorted(ws)))
    step = ws["steps"][0]
    check("步骤含日志元信息",
          all(k in step for k in ("status", "agent_name", "role_id", "timeout_sec", "exit_code",
                                  "error_type", "artifact_path", "log")), str(sorted(step)))
    check("日志只给大小与更新时间",
          set(step["log"]) == {"path", "bytes", "updated_at"}, str(sorted(step["log"])))
    blob = json.dumps(ws, ensure_ascii=False)
    check("工作区不含完整日志正文", "SELFCHECK_OK" not in blob and len(blob) < 40000, str(len(blob)))
    check("事件尾巴 ≤20 条", len(ws["events_tail"]) <= 20, str(len(ws["events_tail"])))
    st, lg = call("/api/jobs/%s/log?step=0&offset=0" % jid)
    check("完整日志仍可增量拉取", st == 200 and isinstance(lg.get("text"), str), str(st))

    # ---- 9：错误语义 ----
    check("空名字 400", call("/api/jobs/%s" % jid, {"name": "   "}, method="PATCH")[0] == 400)
    check("超长名字 400",
          call("/api/jobs/%s" % jid, {"name": "长" * 200}, method="PATCH")[0] == 400)
    check("非法布尔 400", call("/api/jobs/%s" % jid, {"pinned": "yes"}, method="PATCH")[0] == 400)
    check("未知字段 400", call("/api/jobs/%s" % jid, {"state": "x"}, method="PATCH")[0] == 400)
    check("空 body 400", call("/api/jobs/%s" % jid, {}, method="PATCH")[0] == 400)
    check("未知任务 404", call("/api/jobs/nosuchjob", {"name": "x"}, method="PATCH")[0] == 404)
    check("未知任务工作区 404", call("/api/jobs/nosuchjob/workspace")[0] == 404)
    check("PATCH 子路径 404", call("/api/jobs/%s/cancel" % jid, {"x": 1}, method="PATCH")[0] == 404)

    # ---- 10：兼容性 ----
    check("/api/tasks 别名可用", call("/api/tasks?limit=3")[0] == 200)
    check("/api/tasks/<id> PATCH 别名可用",
          call("/api/tasks/%s" % jid, {"name": "P6 验收·别名改名"}, method="PATCH")[0] == 200)
    check("任务列表旧参数可用", call("/api/jobs?limit=5&status=success")[0] == 200)
    check("定时/凭证/视图接口未受影响",
          all(call(p)[0] == 200 for p in ("/api/schedules", "/api/credentials", "/api/views")))
    check("旧详情接口可用", call("/api/jobs/%s" % jid)[1]["job"]["id"] == jid)
    check("汇总导出仍可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200)

    # ---- 11：前端静态检查（版本号、路由、去噪、P5 收尾） ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    import re
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("静态资源版本已升级（≥16）", bool(vers) and min(vers) >= 16, str(vers))
    check("存在 #/tasks/<id> 路由", '"tasks"' in app and 'go("tasks/' in app)
    check("左侧调用 sidebar 接口", "/api/jobs/sidebar" in app)
    check("任务页有归档开关", "显示归档" in app)
    check("去噪开关存在", "隐藏验收类" in app and "NOISE_RE" in app)
    check("P5 收尾：自检入口", "运行链路自检" in app and "hub-selfcheck" in app)
    check("P5 收尾：调度台行式步骤", 'plan-step' in app and "step-card" not in app)
    check("P5 收尾：任务概览横排", "#views-wrap .v-metrics" in css)

    # ---- 打扫：本次任务全部归档，不留噪音 ----
    for j in CREATED:
        call("/api/jobs/%s" % j, {"archived": True}, method="PATCH")
    sb = sidebar()
    check("清理后侧栏不含本次验收任务",
          not ({j["id"] for j in sb["recent"]} & set(CREATED)))

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
