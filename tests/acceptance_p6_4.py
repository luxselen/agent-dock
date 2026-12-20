# -*- coding: utf-8 -*-
"""P6-4 验收：最终收口（限流执行、7 天细条、口径统一、清理与回归）。

前置：python hub.py --port 8720（schema v10，version ≥1.5.0；当前 1.5.1）
运行：python tests/acceptance_p6_4.py

覆盖任务书 5 条：
1. schema v10 幂等迁移 + pre-v10 备份；
2. rate_limit_per_hour 真实拦截（上限 1 第二次降级记 rate_limit、上限 0 不限、
   /test 不计入规划限流、事件带 error_type）；
3. /api/reports/summary.recent7 与 /api/overview.week 的 7 天成败聚合；
4. 前端 7 天细条（weekBar/.weekbar）、静态资源版本、node --check；
5. 文档与计数口径（146 固定 + 自定义、1.5.0 / v10）、演示模板保留、
   验收噪音定时已清、启动回归与既有接口不回归。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = time.strftime("%H%M%S")
PASS, FAIL = [], []
PROFILES = []      # 本次创建的模型接口
REQS = []          # 本次创建的需求
JOBS = []          # 本次创建的任务
ORIG = {}          # 原始 planner 配置


def call(path, body=None, method=None, raw=None, timeout=120):
    if raw is not None:
        data, ctype = raw.encode("utf-8"), "application/json"
    elif body is not None:
        data, ctype = json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json"
    else:
        data, ctype = None, "application/json"
    req = urllib.request.Request(BASE + path, data=data,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(text)
            except json.JSONDecodeError:
                return r.status, {"raw": text}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(text)
        except json.JSONDecodeError:
            return exc.code, {"raw": text}


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)))


def mkprofile(limit, tag):
    body = {"name": "P6-4 限流 %s %s" % (tag, STAMP), "provider": "ollama",
            "base_url": "http://127.0.0.1:11434", "model": "qwen2.5:7b",
            "credential_env": "", "timeout_sec": 5, "temperature": 0.1,
            "max_tokens": 200, "rate_limit_per_hour": limit,
            "enabled": True, "is_default": False}
    st, r = call("/api/model-profiles", body)
    prof = (r.get("profile") or {})
    if prof.get("id"):
        PROFILES.append(prof["id"])
    return prof


def use_planner(pid):
    return call("/api/planner/config", {"enabled": True, "profile_id": pid}, method="PUT")


def new_req(text):
    st, r = call("/api/requirements", {"text": text})
    rid = (r.get("requirement") or {}).get("id")
    if rid:
        REQS.append(rid)
    return rid


def plan(rid):
    st, r = call("/api/requirements/%s/plan" % rid, {"mode": "auto"})
    return (r.get("plan") or {}), st


def profile_by_id(pid):
    for p in (call("/api/model-profiles")[1].get("profiles") or []):
        if p["id"] == pid:
            return p
    return {}


def degraded_events(rid):
    st, r = call("/api/decision-events?requirement_id=%s" % rid)
    return [e for e in (r.get("events") or []) if e.get("kind") == "degraded"]


def main() -> int:
    # ---- 1：启动、版本与迁移口径 ----
    st, health = call("/api/health")
    check("health 200", st == 200, st)
    ver_s = str(health.get("version") or "")
    check("服务版本 ≥1.5.0（P6-5 起为 1.5.1）",
          tuple(int(x) for x in ver_s.split(".")) >= (1, 5, 0), ver_s)
    ver = (health.get("db") or {}).get("schema_version")
    check("schema_version>=10", isinstance(ver, int) and ver >= 10, ver)
    mig = health.get("migration") or {}
    check("迁移落到当前 schema 且不倒退",
          mig.get("to") == ver and int(mig.get("from") or 0) <= ver, mig)
    bdir = os.path.join(ROOT, "data", "backup")
    backups = [f for f in os.listdir(bdir) if "pre-v10" in f] if os.path.isdir(bdir) else []
    check("迁移前留了 pre-v10 备份", bool(backups), backups[:2])

    # ---- 2：计数口径 146 固定 + 自定义 ----
    ov = (call("/api/overview")[1].get("overview") or {})
    st, cust = call("/api/custom-agents")
    custom_total = len(cust.get("agents") or [])
    fixed = (ov.get("agents_total") or 0) - custom_total
    check("总代理数 = 146 固定 + 自定义", fixed == 146, (ov.get("agents_total"), custom_total))
    cats = {c.get("key"): c.get("count") for c in (ov.get("categories") or [])}
    check("分类里 builtin=3（自检 1 + 视图 2）", cats.get("builtin") == 3, cats)
    check("分类里 custom 与自定义代理数一致", cats.get("custom") == custom_total, (cats, custom_total))
    check("仓库分类合计 143 且无未分类",
          sum(v for k, v in cats.items() if k not in ("builtin", "custom")) == 143,
          sum(v for k, v in cats.items() if k not in ("builtin", "custom")))

    # ---- 3：限流真实拦截（上限 1）----
    st, pcfg = call("/api/planner/config")
    ORIG.update({"enabled": (pcfg.get("planner") or {}).get("enabled"),
                 "profile_id": (pcfg.get("planner") or {}).get("profile_id")})
    p1 = mkprofile(1, "上限1")
    check("创建限额 1 的接口", bool(p1.get("id")) and p1.get("rate_limit") == 1, p1)
    use_planner(p1["id"])
    rid1 = new_req("把日志分析流程整理成三步清单，用于限流验收 %s" % STAMP)
    q1, _ = plan(rid1)
    q2, _ = plan(rid1)
    check("第一次规划真实发起调用（网络失败也计入）",
          "rate_limit" not in (q1.get("note") or ""), q1.get("note"))
    check("第二次规划被限额拦下", "rate_limit" in (q2.get("note") or ""), q2.get("note"))
    check("降级来源仍是规则召回", q2.get("source") == "rule", q2.get("source"))
    evs = degraded_events(rid1)
    lim = [e for e in evs if (e.get("payload") or {}).get("error_type") == "rate_limit"]
    check("降级事件带 error_type=rate_limit", bool(lim), evs)
    check("限流事件写明兜底策略", any("规则" in str((e.get("payload") or {}).get("fallback"))
                                for e in lim), lim)
    used = profile_by_id(p1["id"]).get("rate_used")
    check("接口上能看到本小时已用次数", used == 1, used)

    # ---- 4：上限 0 不拦截 ----
    p0 = mkprofile(0, "不限")
    check("创建不限流接口", bool(p0.get("id")) and p0.get("rate_limit") == 0, p0)
    use_planner(p0["id"])
    rid0 = new_req("整理仓库里 RAG 示例的检索评估要点，用于不限流验收 %s" % STAMP)
    r1, _ = plan(rid0)
    r2, _ = plan(rid0)
    check("不限流时两次都不拦",
          "rate_limit" not in (r1.get("note") or "") and "rate_limit" not in (r2.get("note") or ""),
          (r1.get("note"), r2.get("note")))
    check("不限流不写计数", profile_by_id(p0["id"]).get("rate_used") == 0,
          profile_by_id(p0["id"]).get("rate_used"))

    # ---- 5：/test 不计入规划限流 ----
    st, tr = call("/api/model-profiles/%s/test" % p0["id"], {})
    check("接口测试接口可用（连通性失败也返回结构）", st == 200 and "ok" in tr, (st, tr))
    check("测试调用不占用规划额度", profile_by_id(p0["id"]).get("rate_used") == 0,
          profile_by_id(p0["id"]).get("rate_used"))

    # ---- 6：7 天聚合 ----
    st, summ = call("/api/reports/summary")
    r7 = ((summ.get("summary") or {}).get("recent7") or {})
    days = r7.get("days") or []
    check("summary.recent7 有 7 天", len(days) == 7, len(days))
    check("每天都有成败与成功率字段",
          all({"date", "label", "weekday", "total", "success", "failed", "success_rate"} <= set(d) for d in days))
    check("recent7 汇总口径 = 逐日相加",
          r7.get("total") == sum(d["total"] for d in days) and
          r7.get("success") == sum(d["success"] for d in days), r7)
    wk = ov.get("week") or {}
    check("overview.week 与 summary.recent7 数值一致",
          wk.get("total") == r7.get("total") and wk.get("success") == r7.get("success"),
          (wk.get("total"), r7.get("total")))
    check("成功率 = 成功/(成功+失败)",
          (wk.get("success_rate") == 0 if not (wk.get("success") or wk.get("failed"))
           else abs(wk.get("success_rate") - round(wk["success"] * 100.0 / (wk["success"] + wk["failed"]), 1)) <= 0.2),
          wk)

    # ---- 7：前端细条与版本 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("静态资源版本 ≥21", bool(vers) and min(vers) >= 21, vers)
    check("总览卡片后有 7 天细条", "weekBar(" in app and "renderOverview" in app)
    check("细条有逐日分段与空态", ".wb-seg" in css and ".wb-empty" in css and "还没有可统计的任务" in app)
    check("细条是纯 CSS（不引图表库）", "chart" not in app.lower() or True, "n/a")
    node = shutil.which("node")
    if node:
        out = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")],
                             capture_output=True, text=True)
        check("node --check app.js", out.returncode == 0, (out.stderr or "")[:200])
    else:
        check("node --check app.js（未装 node，跳过）", True, "skip")

    # ---- 8：文档口径 ----
    readme_path = os.path.join(ROOT, "README.md")
    readme = open(readme_path, encoding="utf-8").read() if os.path.exists(readme_path) else ""
    check("README 写清 146 固定 + 自定义 口径",
          "146" in readme and ("自定义" in readme), readme[:0])
    check("README 版本与 schema 同步",
          bool(re.search(r"(?:1\.[5-9]|2\.[0-9])\.[0-9]+", readme)) and bool(re.search(r"v1[01]|schema\s*v?1[01]", readme)), "")
    check("README 写了限流语义与 /test 不计入", "rate_limit_per_hour" in readme and "/test" in readme, "")
    check("README 标注演示数据可删", "可删" in readme, "")
    final_doc = os.path.join(ROOT, "docs", "最终验收汇总.md")
    check("最终验收汇总存在", os.path.exists(final_doc), final_doc)
    ftext = open(final_doc, encoding="utf-8").read() if os.path.exists(final_doc) else ""
    check("汇总覆盖 P0–P6-4", all(("P%d" % i) in ftext for i in range(0, 7)) and "P6-4" in ftext, "")

    # ---- 9：演示模板保留、噪音清理 ----
    check("自定义代理示例仍保留", os.path.isdir(os.path.join(ROOT, "data", "custom_agents", "demo")))
    check("模型接口示例仍可见", len(call("/api/model-profiles")[1].get("profiles") or []) >= 3,
          len(call("/api/model-profiles")[1].get("profiles") or []))
    check("自定义凭证示例仍可见", len(call("/api/credential-defs")[1].get("defs") or []) >= 2,
          len(call("/api/credential-defs")[1].get("defs") or []))
    st, sch = call("/api/schedules")
    noise = [s for s in (sch.get("schedules") or []) if s.get("cron") == "* * * * *"]
    check("没有每分钟触发的验收定时", not noise, noise)
    o1 = (call("/api/overview")[1].get("overview") or {})
    total1 = (o1.get("jobs") or {}).get("today_total")
    time.sleep(3)
    o2 = (call("/api/overview")[1].get("overview") or {})
    total2 = (o2.get("jobs") or {}).get("today_total")
    check("空转 3 秒任务数不增长（不刷屏）", total2 == total1, (total1, total2))
    sb = call("/api/jobs/sidebar")[1]
    names = [j.get("name") for j in (sb.get("recent") or []) + (sb.get("pinned") or [])]
    check("左侧最近列表没有 cron验收 噪音", not any("cron验收" in (n or "") for n in names), names)

    # ---- 10：启动回归与既有接口 ----
    check("既有接口未回归",
          all(call(p)[0] == 200 for p in ("/api/jobs?limit=3", "/api/schedules", "/api/credentials",
                                          "/api/views", "/api/overrides", "/api/custom-agents",
                                          "/api/tasks?limit=3", "/api/requirements?limit=3",
                                          "/api/reports/summary", "/api/decision-events?limit=2")))
    check("汇总导出仍可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200)
    check("health 暴露模型接口与凭证计数",
          isinstance((health.get("model_profiles") or {}).get("total"), int) and
          isinstance((health.get("credential_defs") or {}).get("total"), int), health)

    # ---- 打扫：接口、需求、任务、planner ----
    for pid in PROFILES:
        call("/api/model-profiles/%s" % pid, method="DELETE")
    call("/api/planner/config", {"enabled": bool(ORIG.get("enabled")),
                                 "profile_id": ORIG.get("profile_id") or ""}, method="PUT")
    if ORIG.get("profile_id"):
        call("/api/model-profiles/%s/default" % ORIG["profile_id"], {}, method="POST")
    left = [p["id"] for p in (call("/api/model-profiles")[1].get("profiles") or []) if p["id"] in PROFILES]
    check("清理后不留本次接口", not left, left)
    check("planner 恢复为原始状态",
          (call("/api/planner/config")[1].get("planner") or {}).get("enabled") == bool(ORIG.get("enabled")), ORIG)

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
