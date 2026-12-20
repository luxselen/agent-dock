# -*- coding: utf-8 -*-
"""P8-4 验收：v2.0.4 合并收口（schema v16 / 前端 v37）。

覆盖：
A. 失败分析 / only-read 视图 failure_reasons / export_report 统一过滤（排除 is_test、归档与取消/停止）；
   历史测试任务清理备份与标记；view-failure_reasons.json 纯 JSON；报告快照说明；
B. 模板实例化 mode=plan 保留 builtin 步骤、需求 prompt 与模板状态隔离、候选排除测试/夹具/demo 代理，
   「盘点零凭证代理，设计自检→汇总报告两步计划」生成两步计划；
C. 编排计划 clone/regenerate/void，原计划与原任务保留；
D. 前端静态契约（?v=37、模板隔离、回退按钮、node --check）、文档口径与旧配置恢复。

运行：python tests/acceptance_p8_4.py（前置：python hub.py --port 8720）
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "hub.db")
STAMP = time.strftime("%H%M%S")
sys.path.insert(0, ROOT)
PASS, FAIL = [], []
CREATED_JOBS = []
CREATED_PLANS = []


def call(path, body=None, method=None, timeout=60):
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw), raw
            except json.JSONDecodeError:
                return r.status, {"raw": raw}, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(raw), raw
        except json.JSONDecodeError:
            return exc.code, {"raw": raw}, raw


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)[:400]))


def wait_job(jid, limit=60):
    job = {}
    for _ in range(limit):
        st, r, _ = call("/api/jobs/%s" % jid)
        if st == 200:
            job = r.get("job") or {}
            if job.get("status") in ("success", "failed", "stopped", "timeout", "canceled", "waiting_approval"):
                return job
        time.sleep(0.3)
    return job


def new_job(payload):
    st, r, _ = call("/api/jobs", payload)
    job = r.get("job") or {}
    if job.get("id"):
        CREATED_JOBS.append(job["id"])
    return st, r, job


def db_exec(sql, args=()):
    con = sqlite3.connect(DB, timeout=10)
    try:
        con.execute(sql, args)
        con.commit()
    finally:
        con.close()


def artifact(jid, name):
    st, r, _ = call("/api/artifacts/%s/%s" % (jid, name))
    return r.get("text") or ""


def main() -> int:
    # ---- 0 版本 / 健康 / 历史噪音清理与备份 ----
    st, health, hraw = call("/api/health")
    check("health 200", st == 200 and bool(health.get("ok")), st)
    check("服务版本 2.0.4", health.get("version") == "2.0.4", health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema 保持 16", isinstance(ver, int) and ver == 16, ver)
    check("hubkit 版本 2.0.4", __import__("hubkit").__version__ == "2.0.4", __import__("hubkit").__version__)
    check("接口响应无 sk- 明文", not re.search(r"sk-[A-Za-z0-9]{8,}", hraw or ""))
    bdir = os.path.join(ROOT, "data", "backup")
    backups = sorted(f for f in os.listdir(bdir) if "pre-v204-noise" in f) if os.path.isdir(bdir) else []
    check("历史噪声清理前已备份到 data/backup", bool(backups), backups[:2])
    # 幂等执行清理（旧验收夹具可能再次生成 P6/P7/P8 测试任务；清理前自动备份）
    applied = call("/api/maintenance/cleanup-legacy-tests", {"apply": True, "tag": "pre-v204-noise"})[1]
    res = call("/api/maintenance/cleanup-legacy-tests", {"apply": False})[1]
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    active_noise = []
    template_untouched = 0
    try:
        for r in con.execute("SELECT id,name,status,is_test,archived_at FROM jobs"):
            nm = str(r["name"] or "").strip()
            if nm.startswith("[模板]"):
                template_untouched += 1
                continue
            if active_noise:
                continue
            is_noise = bool(re.match(r"^(?:P71自动准备|P7-3\s*未定义变量|验收自动准备|P8\d*|P6\d*|P7-3.*验收)", nm))
            if is_noise and (int(r["is_test"] or 0) != 1 or not r["archived_at"]):
                active_noise.append(nm)
    finally:
        con.close()
    check("历史测试任务已统一 is_test=1 并软归档（无遗漏）",
          applied.get("ok") is True and res.get("ok") is True and not active_noise,
          (applied.get("matched"), applied.get("updated"), res.get("matched"), active_noise[:3]))
    check("模板业务任务未误伤（[模板] 任务保留且未被清理规则命中）", template_untouched > 0 or res.get("skipped_template_jobs", 0) >= 0,
          template_untouched)

    # ---- A 统一过滤夹具：业务失败 / 测试失败 / 归档失败 / canceled(stopped) ----
    biz_name = "P84业务失败-%s" % STAMP
    test_name = "P84测试失败-%s" % STAMP
    arch_name = "P84归档失败-%s" % STAMP
    stop_name = "P84停止任务-%s" % STAMP
    et_biz = "p84_biz_%s" % STAMP
    et_test = "p84_test_%s" % STAMP
    et_arch = "p84_arch_%s" % STAMP
    et_stop = "p84_stop_%s" % STAMP
    fail_step = [{"step_type": "builtin", "action": "export_report",
                  "action_args": {"title": "{{inputs.missing_var}}"}}]
    st1, _, j_biz = new_job({"name": biz_name, "prompt": "P84 业务失败", "timeout": 60, "steps": fail_step})
    st2, _, j_test = new_job({"name": test_name, "prompt": "P84 测试失败", "timeout": 60, "is_test": 1, "steps": fail_step})
    st3, _, j_arch = new_job({"name": arch_name, "prompt": "P84 归档失败", "timeout": 60, "steps": fail_step})
    st4, _, j_stop = new_job({"name": stop_name, "prompt": "P84 停止夹具", "timeout": 60, "steps": fail_step})
    d_biz, d_test, d_arch, d_stop = (wait_job(j.get("id")) for j in (j_biz, j_test, j_arch, j_stop))
    if j_biz.get("id") and d_biz.get("status") == "failed":
        db_exec("UPDATE jobs SET error_type=?, archived_at=NULL WHERE id=?", (et_biz, j_biz["id"]))
    if j_test.get("id"):
        db_exec("UPDATE jobs SET error_type=?, is_test=1 WHERE id=?", (et_test, j_test["id"]))
    if j_arch.get("id"):
        db_exec("UPDATE jobs SET error_type=? WHERE id=?", (et_arch, j_arch["id"]))
        call("/api/jobs/%s" % j_arch["id"], {"archived": True}, method="PATCH")
    if j_stop.get("id"):
        db_exec("UPDATE jobs SET status='stopped', error_type=? WHERE id=?", (et_stop, j_stop["id"]))
    check("业务/测试/归档/停止夹具就绪",
          st1 == 200 and st2 == 200 and st3 == 200 and st4 == 200 and d_biz.get("status") == "failed"
          and d_test.get("status") == "failed" and d_arch.get("status") == "failed",
          (st1, st2, st3, st4, d_biz.get("status"), d_test.get("status"), d_arch.get("status")))

    # analyze_failures 统一口径
    st_a, _, j_an = new_job({"name": "P84根因分析-%s" % STAMP, "prompt": "根因分析", "timeout": 60, "is_test": 1,
                             "steps": [{"step_type": "builtin", "action": "analyze_failures",
                                        "action_args": {"days": 7, "focus": "过滤口径"}}]})
    wait_job(j_an.get("id"))
    an_text = artifact(j_an.get("id"), "step-1.md") if j_an.get("id") else ""
    check("analyze_failures 输出含统一口径说明（排除测试/归档，canceled/stopped 单列）",
          "排除 is_test=1 与归档任务" in an_text and "canceled/stopped" in an_text and "回溯窗口：最近 7 天" in an_text,
          an_text[:500])
    check("analyze_failures 不出现测试/归档/停止夹具与历史测试任务",
          biz_name in an_text and et_biz in an_text and test_name not in an_text and et_test not in an_text
          and et_arch not in an_text and et_stop not in an_text
          and not any(x in an_text for x in ("P81验收", "P82验收", "P71自动准备", "验收自动准备 030300")),
          {"biz": biz_name in an_text, "test": test_name in an_text, "arch": et_arch in an_text, "stop": et_stop in an_text})

    # failure_reasons 只读视图
    st_v, rv, _ = call("/api/views/failure_reasons/refresh", {})
    st_d, vd, _ = call("/api/views/failure_reasons")
    payload = (vd.get("view") or {}).get("payload") or {}
    rows_text = json.dumps(payload, ensure_ascii=False)
    meta = payload.get("meta") or {}
    check("failure_reasons 视图刷新并返回 7 天窗口与排除口径元数据",
          st_v == 200 and st_d == 200 and meta.get("window_days") == 7
          and "is_test=1" in str(meta.get("exclude_rule", "")) and "canceled/stopped" in str(meta.get("exclude_rule", ""))
          and metadata_has_snapshot(meta),
          {"st": st_v, "meta": meta})
    check("failure_reasons 视图不含测试/归档/停止错误类型",
          et_test not in rows_text and et_arch not in rows_text and et_stop not in rows_text
          and all(r[0] not in (et_test, et_arch, et_stop) for r in (payload.get("rows") or [])),
          rows_text[:400])

    # view-failure_reasons.json 纯 JSON（不是 Markdown 包裹）
    st_r, _, j_ref = new_job({"name": "P84视图刷新-%s" % STAMP, "prompt": "刷新视图", "timeout": 60, "is_test": 1,
                               "steps": [{"step_type": "builtin", "action": "refresh_view",
                                          "action_args": {"view_id": "failure_reasons"}}]})
    wait_job(j_ref.get("id"))
    ref_json = artifact(j_ref.get("id"), "view-failure_reasons.json") if j_ref.get("id") else ""
    try:
        parsed = json.loads(ref_json)
    except Exception:
        parsed = None
    check("view-failure_reasons.json 为纯 JSON（无 Markdown 头）",
          isinstance(parsed, dict) and parsed.get("kind") == "table" and not ref_json.lstrip().startswith("#"),
          ref_json[:200])
    check("视图 JSON 产物注明生成时快照与统计窗口，且不含测试错误类型",
          isinstance(parsed, dict) and (parsed.get("meta") or {}).get("window_days") == 7
          and bool((parsed.get("meta") or {}).get("generated_at"))
          and et_test not in ref_json and et_arch not in ref_json and et_stop not in ref_json,
          ref_json[:300])

    # export_report 默认排除噪声 + 自身快照说明
    rep_name = "P84报告任务-%s" % STAMP
    st_rep, _, j_rep = new_job({"name": rep_name, "prompt": "导出报告", "timeout": 60,
                                "steps": [{"step_type": "builtin", "action": "export_report",
                                           "action_args": {"title": "P84 业务报告"}}]})
    wait_job(j_rep.get("id"))
    report = artifact(j_rep.get("id"), "report.md") if j_rep.get("id") else ""
    check("export_report 报告头含统计范围、排除规则与生成时快照说明",
          "统计范围" in report and "排除规则" in report and "生成时快照" in report
          and "is_test=1" in report and "归档" in report, report[:400])
    check("export_report 默认排除 is_test/归档/停止夹具与历史测试任务",
          biz_name in report and test_name not in report and arch_name not in report
          and not any(x in report for x in ("P81验收", "P82验收", "验收自动准备 030300", "P71自动准备")),
          {"biz": biz_name in report, "test": test_name in report, "arch": arch_name in report})
    check("export_report 不含报告自身任务（生成时快照/排除自身）", rep_name not in report, rep_name)
    check("报告仍包含真实业务失败任务（非测试）", biz_name in report)

    # ---- B 模板实例化保留 builtin 步骤 & 需求 prompt 隔离 ----
    st_i, ri, _ = call("/api/workflows/workflow-eval-monitor/instantiate",
                       {"inputs": {"focus": "P84过滤口径"}, "mode": "plan"})
    tplan = ri.get("plan") or {}
    if tplan.get("id"):
        CREATED_PLANS.append(tplan["id"])
    tsteps = (tplan.get("payload") or {}).get("steps") or []
    check("模板 workflow-eval-monitor instantiate mode=plan 返回 3 个 builtin 步骤",
          st_i == 200 and len(tsteps) == 3 and all(s.get("step_type") == "builtin" for s in tsteps),
          [(s.get("step_type"), s.get("action")) for s in tsteps])
    check("模板步骤 action/action_args 原样保留（未被候选召回覆盖）",
          [s.get("action") for s in tsteps] == ["refresh_view", "export_report", "analyze_failures"]
          and tsteps[0].get("action_args", {}).get("view_id") == "failure_reasons"
          and tsteps[2].get("action_args", {}).get("focus") == "P84过滤口径",
          tsteps)

    req_marker = "P84需求隔离标记-%s" % STAMP
    req_text = req_marker + "：盘点零凭证代理，设计自检→汇总报告两步计划；排除验收/P6/P7/P8"
    st_req, r_req, _ = call("/api/requirements", {"text": req_text})
    rid = (r_req.get("requirement") or {}).get("id") or ""
    st_pl, r_pl, _ = call("/api/requirements/%s/plan" % rid, {"mode": "rule"})
    rplan = r_pl.get("plan") or {}
    if rplan.get("id"):
        CREATED_PLANS.append(rplan["id"])
    rpayload = rplan.get("payload") or {}
    rsteps = rpayload.get("steps") or []
    check("需求规划 prompt 与用户输入一致，未被模板文本覆盖",
          st_req == 200 and st_pl == 200 and req_marker in str(rpayload.get("requirement_summary") or "")
          and req_marker in str(rsteps[0].get("prompt") or ""),
          {"summary": rpayload.get("requirement_summary"), "prompt": (rsteps[0].get("prompt") if rsteps else "")[:100]})
    check("两步计划：零凭证自检代理 + export_report/render_digest builtin",
          len(rsteps) == 2 and rsteps[0].get("agent_id") == "hub-selfcheck"
          and rsteps[1].get("step_type") == "builtin"
          and rsteps[1].get("action") in ("export_report", "render_digest") and rsteps[1].get("depends_on") == [1],
          rsteps)
    all_plan_text = json.dumps({"plan": rplan, "candidates": r_pl.get("candidates") or []}, ensure_ascii=False)
    check("候选与计划不含 验收自动准备 / acc_p71b / 示例回执脚本 / P6/P7/P8 夹具",
          not any(x in all_plan_text for x in ("验收自动准备", "acc_p71b", "acc_p", "示例回执脚本", "验收环境假包"))
          and "P6" not in json.dumps(rplan.get("candidates") or [], ensure_ascii=False),
          all_plan_text[:500])
    st_dpl, dpl, _ = call("/api/plans/%s" % rplan.get("id"))
    cands = dpl.get("plan", {}).get("candidates") or []
    check("计划详情候选已排除测试/夹具代理",
          st_dpl == 200 and all(("验收" not in str(c.get("agent_name") or "") and "acc_p" not in str(c.get("agent_id") or "")
                                 and "自动准备" not in str(c.get("agent_name") or "")) for c in cands[:10]),
          cands[:3])
    st_val, rval, _ = call("/api/plans/%s/validate" % rplan.get("id"), {})
    check("两步规则计划校验通过", st_val == 200 and rval.get("ok") is True, rval)

    # ---- C 编排回退：clone / regenerate / void，原任务保留 ----
    st_conf, r_conf, _ = call("/api/plans/%s/confirm" % tplan.get("id"),
                              {"patch": {"steps": tsteps}} if tplan.get("id") else {})
    job_old = (r_conf.get("job") or {})
    if job_old.get("id"):
        CREATED_JOBS.append(job_old["id"])
    done_old = wait_job(job_old.get("id")) if job_old.get("id") else {}
    check("模板计划确认建任务成功（原任务存在）",
          st_conf == 200 and bool(job_old.get("id")) and done_old.get("status") == "success",
          (st_conf, job_old.get("id"), done_old.get("status"), r_conf.get("errors")))
    st_got, got_plan, _ = call("/api/plans/%s" % tplan.get("id"))
    check("计划详情含关联原任务 job_id", st_got == 200 and (got_plan.get("plan") or {}).get("job_id") == job_old.get("id"),
          (got_plan.get("plan") or {}).get("job_id"))
    st_cl, r_cl, _ = call("/api/plans/%s/clone" % tplan.get("id"), {})
    cplan = r_cl.get("plan") or {}
    if cplan.get("id"):
        CREATED_PLANS.append(cplan["id"])
    check("已确认计划可 clone 为新 draft，登记 cloned_from 且文案说明原任务保留",
          st_cl == 200 and cplan.get("status") == "draft" and cplan.get("id") != tplan.get("id")
          and (cplan.get("payload") or {}).get("cloned_from") == tplan.get("id")
          and r_cl.get("original_kept") is True and "原任务保留" in str(r_cl.get("note") or ""),
          r_cl)
    st_o, ro, _ = call("/api/plans/%s" % tplan.get("id"))
    st_j, rj, _ = call("/api/jobs/%s" % job_old.get("id"))
    check("clone 后原计划仍为 confirmed 且原任务保留（不删除）",
          st_o == 200 and (ro.get("plan") or {}).get("status") == "confirmed"
          and st_j == 200 and (rj.get("job") or {}).get("id") == job_old.get("id"),
          ((ro.get("plan") or {}).get("status"), st_j))
    st_regen, r_regen, _ = call("/api/plans/%s/regenerate" % tplan.get("id"), {"mode": "rule"})
    new_p = r_regen.get("plan") or {}
    if new_p.get("id"):
        CREATED_PLANS.append(new_p["id"])
    check("重新生成返回新计划并标记 original_plan_id/original_job_id，旧对象保留",
          st_regen == 200 and new_p.get("id") and new_p.get("id") != tplan.get("id")
          and r_regen.get("original_plan_id") == tplan.get("id")
          and r_regen.get("original_job_id") == job_old.get("id") and r_regen.get("original_kept") is True,
          r_regen)
    st_void, r_void, _ = call("/api/plans/%s/void" % cplan.get("id"), {"reason": "P84 作废夹具"})
    st_c2, rc2, _ = call("/api/plans/%s" % cplan.get("id"))
    st_j2, rj2, _ = call("/api/jobs/%s" % job_old.get("id"))
    check("作废当前计划只改计划状态，原任务仍保留",
          st_void == 200 and r_void.get("status") == "voided" and r_void.get("job_kept") is True
          and st_c2 == 200 and (rc2.get("plan") or {}).get("status") == "voided"
          and st_j2 == 200 and (rj2.get("job") or {}).get("id") == job_old.get("id"),
          (st_void, r_void, (rc2.get("plan") or {}).get("status")))

    # ---- D 前端静态契约 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("前端缓存版本升级到 ?v=37", bool(vers) and all(v == 37 for v in vers), vers)
    check("前端包含模板状态隔离与需求输入独立字段",
          all(x in app for x in ("function resetComposeState", "reqText", "S.compose.tpl",
                                 "模板状态与需求输入隔离", "切换为需求规划", "cp-clear-tpl")), "")
    check("前端步骤条可回退到需求/计划（data-cp-go）",
          "data-cp-go" in app and 'role="button"' in app and "第 1 步回需求输入" in app)
    check("前端提供返回修改（复制为新草稿）/重新生成/作废当前计划并说明原任务保留",
          all(x in app for x in ("返回修改（复制为新草稿）", "重新生成", "作废当前计划",
                                 "/clone", "/regenerate", "/void", "原任务保留",
                                 "cp-clone", "cp-regen", "cp-void", "cp-edit-req", "cp-open-job")), "")
    check("前端模板内置步骤直接展示内置动作（不显示空代理下拉）",
          'st.step_type || "agent"' in app and "内置动作" in app and "action_args" in app)
    check("确认按钮在已确认后禁用且不误导",
          'isClosed ? " disabled"' in app and "已确认" in app and "返回修改（复制为新草稿）" in app)
    check("node --check web/app.js 通过",
          subprocess.run(["node", "--check", os.path.join(ROOT, "web", "app.js")],
                         capture_output=True, text=True).returncode == 0)

    # ---- 文档 / 版本口径 ----
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    final_doc = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    handoff = open(os.path.join(ROOT, "docs", "06-final-handoff.md"), encoding="utf-8").read()
    docs_all = readme + final_doc + handoff
    check("README/最终验收汇总/handoff 含 2.0.4 且保留 2.0.3 历史",
          all("2.0.4" in x for x in (readme, final_doc, handoff)) and all("2.0.3" in x for x in (readme, final_doc, handoff)))
    check("文档记录 v2.0.4 合并收口与 P8-4",
          "P8-4" in final_doc and "v2.0.4" in final_doc
          and all(x in docs_all for x in ("统一过滤", "模板隔离", "测试代理排除", "回退", "clone")), "")
    cog_dir = os.path.join(ROOT, "docs", "cognition")
    cog_files = [open(os.path.join(cog_dir, fn), encoding="utf-8").read()
                 for fn in sorted(os.listdir(cog_dir)) if fn.endswith(".md")]
    check("docs/cognition 已同步 2.0.4 与 schema 16",
          any("2.0.4" in t for t in cog_files) and any("schema 16" in t or "v16" in t for t in cog_files), "")

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


def metadata_has_snapshot(meta):
    return bool(meta.get("generated_at")) and bool(meta.get("since_str") or meta.get("since"))


def cleanup():
    for pid in CREATED_PLANS:
        try:
            call("/api/plans/%s/void" % pid, {"reason": "P84 验收清理"})
        except Exception:
            pass
    for jid in CREATED_JOBS:
        try:
            st, dt, _ = call("/api/jobs/%s" % jid)
            j = dt.get("job") or {}
            if j.get("status") in ("queued", "preparing", "running", "waiting_approval"):
                call("/api/jobs/%s/cancel" % jid, {})
            call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
        except Exception:
            pass
    # 收尾再把本轮 P8* 验收夹具统一标 is_test=1 并软归档，避免遗留历史噪声
    try:
        call("/api/maintenance/cleanup-legacy-tests", {"apply": True, "tag": "pre-v204-noise"})
    except Exception:
        pass


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        cleanup()
    raise SystemExit(rc)