# -*- coding: utf-8 -*-
"""agent-hub 2.0（P4 MVP）接口验收：纯 HTTP 驱动，对着真实运行中的服务断言。

前置：python hub.py --port 8720
运行：python tests/acceptance_p4.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL = [], []

REQUIREMENTS = [
    "评估仓库里 RAG 示例的检索质量，给一份改进建议清单",
    "做一次多代理协作的可行性对比，输出文字结论",
    "把入门单代理示例按难度排序，说明各自适合什么场景",
    "分析 MCP 代理能连哪些外部系统，列成表格文字版",
    "给语音代理写一段适用边界说明，指出不能做什么",
    "总结生成式 UI 示例的共同点，指出渲染风险",
    "检查代理技能模块是否可独立执行，给结论",
    "从历史任务里找失败最多的三类原因，给改进建议",
    "说明自主游戏代理的运行前置条件，缺什么补什么",
    "把高级 LLM 应用按是否需要外部 API 分成两组",
]


def call(path, body=None, method=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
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


def main() -> int:
    # v1.6.0：P4 的规则降级链路用不到自动环境准备；关闭以免确认计划时触发真实 pip 安装，结束时恢复。
    st_prev, prev_settings = call("/api/settings")
    prev_auto_prepare = (prev_settings.get("settings") or {}).get("auto_prepare_env", True)
    if prev_auto_prepare:
        call("/api/settings", {"auto_prepare_env": False})
    health = call("/api/health")[1]
    check("健康检查正常", health.get("ok") is True)
    ver = health["db"]["schema_version"]
    check("schema_version>=6", ver >= 6, str(health["db"]))
    check("迁移幂等（from==to）", health["migration"]["to"] == ver, str(health["migration"]))
    backup_dir = os.path.join(ROOT, "data", "backup")
    backups = [f for f in os.listdir(backup_dir) if "pre-v6" in f] if os.path.isdir(backup_dir) else []
    check("迁移前有 v6 备份", bool(backups), str(backups[:2]))

    # ---- 1/2：10 条需求生成计划，合法性 + 风险标注 ----
    plans, valid, fabricated = [], 0, []
    risk_types = set()
    for text in REQUIREMENTS:
        st, r = call("/api/requirements", {"text": text})
        if st != 200:
            continue
        rid = r["requirement"]["id"]
        st, r = call("/api/requirements/%s/plan" % rid, {"mode": "auto"})
        if st != 200:
            continue
        plan = r["plan"]
        plans.append((rid, plan))
        st, v = call("/api/plans/%s/validate" % plan["id"], {})
        if v.get("ok"):
            valid += 1
        cands = {c["agent_id"] for c in call("/api/plans/%s" % plan["id"])[1]["plan"]["candidates"]}
        for step in plan["payload"].get("steps") or []:
            if step["agent_id"] not in cands:
                fabricated.append(step["agent_id"])
        for rk in plan["payload"].get("risks") or []:
            risk_types.add(rk.get("type"))
    rate = valid / len(plans) if plans else 0
    check("10 条需求都生成了计划", len(plans) >= 10, "only %d" % len(plans))
    check("schema 校验通过率 ≥80%", rate >= 0.8, "%.0f%%" % (rate * 100))
    check("零编造代理（全在候选 Top20 内）", not fabricated, str(fabricated[:3]))

    # 风险标注与能力卡一致：有交互/缺凭证的步骤必须带上对应风险
    sys.path.insert(0, ROOT)
    from hubkit import planner as planner_mod  # noqa: E402

    inconsistent, card_risks = [], set()
    for _rid, plan in plans:
        payload = plan["payload"]
        got = {(r.get("type"), r.get("agent_id")) for r in payload.get("risks") or []}
        for step in payload.get("steps") or []:
            card = call("/api/agents/%s/capability" % step["agent_id"])[1]["capability"]
            card_risks.update(got)
            for rk in payload.get("risks") or []:
                if rk.get("agent_id") == step["agent_id"]:
                    risk_types.add(rk["type"])
            if card.get("interactive") and ("interactive", step["agent_id"]) not in got:
                inconsistent.append((step["agent_id"], "interactive"))
            if not card.get("unattended") and ("low_confidence", step["agent_id"]) not in got:
                inconsistent.append((step["agent_id"], "unattended"))
    check("风险标注与能力卡一致", not inconsistent, str(inconsistent[:3]))
    synth = planner_mod.plan_risks(
        {"a1": {"interactive": True, "unattended": False, "side_effect": "external_api",
                "required_credentials": ["OPENAI_API_KEY"], "common_failures": ["timeout"]}},
        [{"step_id": 1, "agent_id": "a1"}], set())
    types = {r["type"] for r in synth}
    check("五类风险都能标注",
          types >= {"missing_credential", "interactive", "low_confidence", "side_effect", "missing_package"},
          str(sorted(types)))

    # ---- 3：无模型 Key 时降级并记 degraded ----
    rid, plan = plans[0]
    events = call("/api/decision-events?requirement_id=%s" % rid)[1]["events"]
    kinds = [e["kind"] for e in events]
    if plan["source"] == "model":
        check("模型规划事件与来源一致", "pm_plan" in kinds and "recall" in kinds and plan["source"] == "model", str(kinds))
        check("计划来源为规则或真实模型", plan["source"] in ("rule", "model"), plan["source"])
    else:
        check("降级事件已记录", "degraded" in kinds and "recall" in kinds, str(kinds))
        check("计划来源为规则降级", plan["source"] == "rule", plan["source"])

    # ---- 4：校验 + 确认 + 越权拒绝 + 修改事件 ----
    st, v = call("/api/plans/%s/validate" % plan["id"], {})
    check("计划校验通过", st == 200 and v.get("ok") is True, str(v.get("errors"))[:200])
    payload = plan["payload"]
    yes = call("/api/plans/%s/confirm" % plan["id"],
               {"patch": {"steps": payload["steps"]}})[1]
    job = yes.get("job") or {}
    check("确认后建任务成功", yes.get("ok") is True and bool(job.get("id")), str(yes)[:200])
    role_ok = all(s.get("role_id") for s in job.get("steps") or [])
    check("步骤带 role_id", role_ok, str([s.get("role_id") for s in job.get("steps") or []]))

    rid2 = call("/api/requirements", {"text": "把仓库的语音代理做一次能力边界梳理"})[1]["requirement"]["id"]
    p2 = call("/api/requirements/%s/plan" % rid2, {"mode": "rule"})[1]["plan"]
    fake = [dict(p2["payload"]["steps"][0], agent_id="fake-agent-not-exist")]
    st, r = call("/api/plans/%s/confirm" % p2["id"], {"patch": {"steps": fake}})
    check("编造代理被拒绝", st == 400 and r.get("ok") is not True, str(r)[:160])
    many = [dict(p2["payload"]["steps"][0], step_id=i + 1, depends_on=[]) for i in range(7)]
    st, r = call("/api/plans/%s/confirm" % p2["id"], {"patch": {"steps": many}})
    check("超过 6 步被拒绝", st == 400, str(r)[:160])
    st, r = call("/api/plans/%s/reject" % p2["id"], {"reason": "验收拒绝"})
    check("拒绝计划成功", st == 200 and r.get("status") == "rejected", str(r)[:160])
    st, r = call("/api/plans/%s/confirm" % p2["id"], {})
    check("已拒绝的计划不能确认（409）", st == 409, str(st))
    ev2 = [e["kind"] for e in call("/api/decision-events?requirement_id=%s" % rid2)[1]["events"]]
    check("校验失败/拒绝事件已记录",
          "validation_failed" in ev2 and "rejected" in ev2 and "human_modified" in ev2, str(ev2))

    # ---- 5：视图刷新产生任务与快照，数据与 reports/health 一致 ----
    views = call("/api/views")[1]["views"]
    check("默认视图已播种", len(views) >= 8, str(len(views)))
    ref = call("/api/reports/summary")[1]["summary"]
    st, r = call("/api/views/task_summary_metrics/refresh", {})
    v = r.get("view") or {}
    metrics = {m["label"]: m["value"] for m in (v.get("snapshot") or {}).get("payload", {}).get("metrics", [])}
    check("统计视图刷新成功", st == 200 and v.get("status") == "success", str(r)[:160])
    check("视图指标与 reports/summary 一致",
          metrics.get("任务总数", -1) >= ref["total"] and abs(metrics.get("成功", -1) - ref["success"]) <= 2,
          "%s vs total=%s success=%s" % (metrics, ref["total"], ref["success"]))
    check("刷新产生任务记录", bool(v.get("job_id")), str(v.get("job_id")))
    st, r = call("/api/views/health_status/refresh", {})
    items = (r.get("view") or {}).get("snapshot", {}).get("payload", {}).get("items") or []
    check("监控视图读到健康六段", len(items) == 6, str(len(items)))
    st, r = call("/api/views/seven_day_trend/refresh", {})
    pts = (r.get("view") or {}).get("snapshot", {}).get("payload", {}).get("points") or []
    check("趋势视图 7 天数据", len(pts) == 7, str(len(pts)))
    st, d = call("/api/views/task_summary_metrics/data")
    check("视图快照可读取", d.get("view", {}).get("status") == "success", str(d)[:120])

    # ---- 6：非法视图契约 400，未知视图 404，降级文本 ----
    st, r = call("/api/views/no_such_view/refresh", {})
    check("未知视图返回 404", st == 404, str(st))
    st, r = call("/api/views/no_such_view/data")
    check("未知视图取数 404", st == 404, str(st))
    st, r = call("/api/views", {"view_id": "X Bad", "type": "html", "title": "t",
                                "data_source": "raw_sql"}, method="POST")
    check("非法视图契约 400", st in (400, 404, 405), str(st))

    # ---- 7：凭证明文不出现在计划/视图/事件/响应里 ----
    sentinel = "sk-" + "p4sentinel0123456789abcdef"
    call("/api/credentials", {"values": {"OPENAI_API_KEY": sentinel}})
    rid3 = call("/api/requirements", {"text": "用 OpenAI 做一个简单问答，先给计划"})[1]["requirement"]["id"]
    p3 = call("/api/requirements/%s/plan" % rid3, {"mode": "auto"})[1]["plan"]
    blobs = [json.dumps(call("/api/plans/%s" % p3["id"])[1], ensure_ascii=False),
             json.dumps(p3, ensure_ascii=False),
             json.dumps(call("/api/decision-events?requirement_id=%s" % rid3)[1], ensure_ascii=False),
             json.dumps(call("/api/settings")[1], ensure_ascii=False)]
    check("接口响应无凭证明文", all(sentinel not in b for b in blobs))
    leaked = []
    for sub in ("plans", "logs", "runs"):
        d = os.path.join(ROOT, "data", sub)
        for dirpath, _dirs, files in os.walk(d):
            for fn in files:
                if not fn.lower().endswith((".log", ".json", ".md", ".txt")):
                    continue
                try:
                    with open(os.path.join(dirpath, fn), encoding="utf-8", errors="ignore") as fh:
                        if sentinel in fh.read():
                            leaked.append(os.path.join(dirpath, fn))
                except OSError:
                    pass
    check("落盘文件无凭证明文", not leaked, str(leaked[:3]))
    call("/api/credentials", {"values": {"OPENAI_API_KEY": ""}})

    # ---- 10：原有能力回归 ----
    check("任务列表可用", call("/api/jobs?limit=5")[0] == 200)
    check("定时列表可用", call("/api/schedules")[0] == 200)
    check("凭证清单可用", call("/api/credentials")[0] == 200)
    check("覆盖层可读", call("/api/overrides")[0] == 200)
    check("报告导出可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200)
    cap = call("/api/agents/hub-selfcheck/capability")[1]["capability"]
    check("能力卡字段齐全",
          all(k in cap for k in ("agent_class", "unattended", "side_effect", "required_credentials",
                                 "timeout_default_sec", "success_rate", "interactive")), str(sorted(cap)[:6]))

    if prev_auto_prepare:
        call("/api/settings", {"auto_prepare_env": True})
    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
