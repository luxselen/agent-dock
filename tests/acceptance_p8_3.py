# -*- coding: utf-8 -*-
"""P8-3 验收：v2.0.3 真实使用问题修复（schema v16 / 前端 v36）。

覆盖：
A. 外部服务不可达诊断（Qdrant/Ollama/7777 → missing_service，不误判缺包/缺凭证），RAG 能力卡前置说明；
B. 环境任务详情接口字段（venv/解释器/命令/阶段/进度/日志去重脱敏）与前端详情抽屉静态契约；
C. export_report 默认排除 is_test/归档、范围头、include_test=true 可包含测试；失败任务 task.md 完整内容；
D. 任务页开关/筛选统一样式、局部刷新保留滚动、默认隐藏测试、计数/标签与前端静态契约；
以及版本/文档/node 语法与凭证不泄露。
运行：python tests/acceptance_p8_3.py（前置：python hub.py --port 8720）
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = time.strftime("%H%M%S")
sys.path.insert(0, ROOT)
PASS, FAIL = [], []
CREATED_JOBS = []


def call(path, body=None, method=None, timeout=60):
    data = None
    ctype = "application/json"
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": ctype})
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


def wait_job(jid, limit=50):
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
    st, r, raw = call("/api/jobs", payload)
    job = r.get("job") or {}
    if job.get("id"):
        CREATED_JOBS.append(job["id"])
    return st, r, job


def main() -> int:
    # ---- 0 版本 / 健康 / 解释器一致性 ----
    st, health, hraw = call("/api/health")
    check("health 200", st == 200 and bool(health.get("ok")), st)
    check("服务版本 2.0.3", health.get("version") == "2.0.4", health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema 保持 16", isinstance(ver, int) and ver == 16, ver)
    envh = health.get("env") or {}
    check("health env.python_exe_mismatch 为布尔值", isinstance(envh.get("python_exe_mismatch"), bool), envh)
    check("接口响应无 sk- 明文", not re.search(r"sk-[A-Za-z0-9]{8,}", hraw or ""))
    check("hubkit 版本 2.0.3", __import__("hubkit").__version__ == "2.0.4", __import__("hubkit").__version__)

    # ---- A 外部服务不可达诊断（子进程调用 hub.diagnose，避免污染验收进程） ----
    code = r'''
import json, hub
cases = [
 "ConnectionRefusedError: [WinError 10061] No connection could be made because the target machine actively refused it 127.0.0.1:6333 qdrant",
 "Error: model not found: llama3.2 (ollama 11434)",
 "ConnectionRefusedError: [Errno 111] Connection refused localhost:7777 AgentOS",
 "ModuleNotFoundError: No module named 'qdrant_client'",
 "openai.AuthenticationError: No api key provided (401)",
]
print(json.dumps([hub.diagnose(x, 1, "run") for x in cases], ensure_ascii=False))
'''
    proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    try:
        diags = json.loads((proc.stdout or "[]").strip().splitlines()[-1])
    except Exception:
        diags = []
    check("Qdrant 连接拒绝诊断为 missing_service",
          len(diags) >= 1 and diags[0].get("error_type") == "missing_service"
          and "Qdrant" in (diags[0].get("error_message", "") + diags[0].get("suggestion", "")), (diags[:1], proc.stderr[:200]))
    check("Ollama 缺模型诊断为 missing_service 且建议拉取模型",
          len(diags) >= 2 and diags[1].get("error_type") == "missing_service"
          and "ollama pull" in diags[1].get("suggestion", "").lower(), diags[1:2])
    check("本地 7777 拒绝诊断为 missing_service",
          len(diags) >= 3 and diags[2].get("error_type") == "missing_service" and "7777" in json.dumps(diags[2], ensure_ascii=False), diags[2:3])
    check("纯缺包日志不被误判为 missing_service",
          len(diags) >= 4 and diags[3].get("error_type") == "missing_package", diags[3:4])
    check("纯缺凭证日志不被误判为 missing_service",
          len(diags) >= 5 and diags[4].get("error_type") == "missing_credential", diags[4:5])
    st, capr, _ = call("/api/agents/rag-tutorials-local-rag-agent/capability")
    cap = capr.get("capability") or {}
    cap_text = json.dumps(cap, ensure_ascii=False)
    check("RAG 能力卡含 Qdrant + Ollama + 模型前置说明",
          st == 200 and "Qdrant" in cap_text and "Ollama" in cap_text
          and "非一次性脚本/常驻 AgentOS" in cap_text and cap.get("prereq_note"), cap_text[:200])

    # ---- B 环境任务详情接口 ----
    st, lst, _ = call("/api/env/tasks?limit=30&include_test=1&include_archived=1")
    tasks = lst.get("tasks") or []
    sample = {}
    for cand in tasks:
        cid = cand.get("id") or ""
        if not cid:
            continue
        st_c, dr_c, _ = call("/api/env/tasks/%s" % cid)
        ct = (dr_c.get("task") or {}).get("detail") or {}
        if ct.get("commands"):
            sample = cand
            break
    tid = sample.get("id") or ""
    if tid:
        st, dr, draw = call("/api/env/tasks/%s" % tid)
        task = dr.get("task") or {}
        detail = task.get("detail") or {}
        check("环境任务详情返回 200", st == 200 and dr.get("ok") is True, st)
        check("详情含 venv/解释器/基础解释器/打开路径",
              all(k in detail for k in ("venv_path", "python_path", "base_python", "open_path")), sorted(detail.keys()))
        cmds = detail.get("commands") or []
        check("详情含安装/校验命令且阶段时间线/进度字段齐全",
              isinstance(cmds, list) and len(cmds) >= 1 and all(k in detail for k in ("stages", "percent", "progress_detail", "elapsed_sec")),
              cmds[:1])
        check("详情日志入口与重试/取消操作标记",
              all(k in detail for k in ("log_url", "can_retry", "can_cancel")) and all(k in task for k in ("stages", "stage_cn")),
              sorted(detail.keys()))
        st2, lr, lraw = call("/api/env/tasks/%s/log?offset=0" % tid)
        log_text = lr.get("text") or ""
        check("环境日志接口可读且响应/日志无 sk- 明文",
              st2 == 200 and bool(lr.get("task")) and not re.search(r"sk-[A-Za-z0-9]{8,}", log_text + lraw))
        check("环境详情接口响应无 sk- 明文", not re.search(r"sk-[A-Za-z0-9]{8,}", draw or ""))
    else:
        for nm in ("环境任务详情返回 200", "详情含 venv/解释器/基础解释器/打开路径",
                   "详情含安装/校验命令且阶段时间线/进度字段齐全", "详情日志入口与重试/取消操作标记",
                   "环境日志接口可读且响应/日志无 sk- 明文", "环境详情接口响应无 sk- 明文"):
            check(nm, False, "没有环境任务样本")

    # ---- C1 export_report 默认去噪 / include_test ----
    biz_name = "P83业务夹具-%s" % STAMP
    test_name = "P83测试夹具-%s" % STAMP
    arch_name = "P83归档夹具-%s" % STAMP
    st_b, rb, biz_job = new_job({"name": biz_name, "prompt": "业务夹具", "timeout": 60,
                                 "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    st_t, rt, test_job = new_job({"name": test_name, "prompt": "测试夹具", "timeout": 60, "is_test": 1,
                                  "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    st_a, ra, arch_job = new_job({"name": arch_name, "prompt": "归档夹具", "timeout": 60,
                                  "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    biz_done = wait_job(biz_job.get("id")) if biz_job.get("id") else {}
    test_done = wait_job(test_job.get("id")) if test_job.get("id") else {}
    arch_done = wait_job(arch_job.get("id")) if arch_job.get("id") else {}
    check("夹具任务创建并完成（业务/测试/归档）",
          st_b == 200 and st_t == 200 and st_a == 200
          and biz_done.get("status") == "success" and test_done.get("status") == "success"
          and arch_done.get("status") == "success",
          (st_b, st_t, st_a, biz_done.get("status"), test_done.get("status"), arch_done.get("status")))
    if arch_job.get("id"):
        call("/api/jobs/%s" % arch_job["id"], {"archived": True}, method="PATCH")

    st_e, re_r, exp_job = new_job({
        "name": "P83报告导出-%s" % STAMP, "prompt": "内置动作导出", "timeout": 60,
        "steps": [{"step_type": "builtin", "action": "export_report",
                   "action_args": {"title": "P83 业务汇总"}}],
    })
    exp_done = wait_job(exp_job.get("id")) if exp_job.get("id") else {}
    check("export_report 内置动作任务成功", st_e == 200 and exp_done.get("status") == "success", (st_e, exp_done.get("status")))
    report_text = ""
    if exp_job.get("id"):
        st_r, rr, _ = call("/api/artifacts/%s/report.md" % exp_job["id"])
        report_text = rr.get("text") or ""
    check("report.md 头部标明统计范围与排除规则",
          "统计范围" in report_text and "排除规则" in report_text
          and "is_test=1" in report_text and "归档" in report_text, report_text[:300])
    check("默认报告包含业务任务，排除测试任务与归档任务",
          biz_name in report_text and test_name not in report_text and arch_name not in report_text
          and "P81验收" not in report_text and "P82验收" not in report_text,
          {"biz": biz_name in report_text, "test": test_name in report_text, "arch": arch_name in report_text})

    st_e2, re_r2, exp_job2 = new_job({
        "name": "P83报告含测试-%s" % STAMP, "prompt": "内置动作导出含测试", "timeout": 60,
        "steps": [{"step_type": "builtin", "action": "export_report",
                   "action_args": {"title": "P83 含测试汇总", "include_test": True}}],
    })
    exp_done2 = wait_job(exp_job2.get("id")) if exp_job2.get("id") else {}
    report2 = ""
    if exp_job2.get("id"):
        _, rr2, _ = call("/api/artifacts/%s/report.md" % exp_job2["id"])
        report2 = rr2.get("text") or ""
    check("显式 include_test=true 时报告包含测试任务但仍排除归档",
          st_e2 == 200 and exp_done2.get("status") == "success" and test_name in report2 and arch_name not in report2
          and "未排除测试任务" in report2, report2[:300])

    # ---- C2 失败任务 task.md 完整内容 ----
    fail_prompt = "P83 失败输入：检查检索质量"
    st_f, rf, fail_job = new_job({
        "name": "P83失败任务-%s" % STAMP, "prompt": fail_prompt, "timeout": 60,
        "inputs": {"topic": "rag-quality"},
        "steps": [{"step_type": "builtin", "action": "export_report",
                   "action_args": {"title": "{{inputs.missing_var}}"}}],
    })
    fail_done = wait_job(fail_job.get("id")) if fail_job.get("id") else {}
    check("失败夹具任务状态 failed 且有 error_type", st_f == 200 and fail_done.get("status") == "failed"
          and bool(fail_done.get("error_type")), (st_f, fail_done.get("status"), fail_done.get("error_type")))
    task_md = ""
    if fail_job.get("id"):
        p = os.path.join(ROOT, "data", "runs", fail_job["id"], "task.md")
        if os.path.isfile(p):
            task_md = open(p, encoding="utf-8").read()
    check("失败任务 task.md 含任务名/输入/输入变量",
          "P83失败任务" in task_md and fail_prompt in task_md and "rag-quality" in task_md, task_md[:300])
    check("失败任务 task.md 含步骤状态、错误类型、诊断摘要与建议",
          "## 步骤" in task_md and "状态：failed" in task_md and "undefined_variable" in task_md
          and "## 失败诊断与建议" in task_md and "建议：" in task_md, task_md[:500])
    check("失败任务 task.md 含日志路径与失败步骤",
          "日志：" in task_md and "data" in task_md and "日志路径" in task_md, task_md[-400:])
    check("失败任务 task.md 不含凭证明文", not re.search(r"sk-[A-Za-z0-9]{8,}", task_md))

    # ---- D 前端静态契约 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("前端缓存版本升级到 ?v=37", bool(vers) and all(v == 37 for v in vers), vers)
    check("任务页使用统一 switch 类与 seg-btn 筛选按钮",
          all(x in app for x in ("function switchHtml", '"switch sw', "seg-btn", "aria-pressed", "aria-checked")))
    check("任务页开关/筛选局部刷新且保留滚动位置",
          all(x in app for x in ("function syncJobsToolbar", "function loadJobs(showLoading)", "jobsReqSeq",
                                 "keepTop", "is-loading", "window.scrollTo")) and "renderJobsView();" not in app.split("async function renderJobsView()")[1].split("async function loadJobs")[0].split("function syncJobsToolbar")[1])
    check("任务页开关标签语义明确（关闭=隐藏 / 开启=显示）",
          "关闭：已隐藏" in app and "开启：显示中" in app and "当前显示" in app)
    check("任务页默认隐藏测试并走 exclude_test=1",
          'localStorage.getItem("hub.hideNoise") !== "0"' in app and 'q.push("exclude_test=1")' in app
          and "隐藏验收类" in app)
    check("任务页样式含统一开关/分段按钮/focus 与 loading 状态",
          all(x in css for x in (".switch.sw", ".switch.sw.on", ".switch-row", ".seg-btn", ".seg-btn.on",
                                  ".seg-btn:focus-visible", "#jtable.is-loading")))
    check("环境页筛选与任务页一致（全部/运行中/排队/成功/失败）",
          all(x in app for x in ('["all", "全部"], ["running", "运行中"], ["queued", "排队"], ["success", "成功"], ["failed", "失败"]',
                                 'S.envPageStatus === "running"', 'S.envPageStatus === "queued"')))
    check("环境任务详情抽屉含 venv/解释器/命令/阶段/进度/日志/操作",
          all(x in app for x in ("function openEnvDetail", "data-envdetail", "env-detail", "envDetailStaticHtml",
                                 "envDetailSummaryHtml", "envd-open", "envd-retry", "envd-cancel", "envd-log",
                                 "打开环境目录", "终端日志", "实际执行命令", "venv 路径", "环境解释器",
                                 "data-envcopy")))
    check("环境详情样式已追加", all(x in css for x in (".env-cmd", ".env-cmd-pre", ".env-row:hover")))
    check("失败卡片补充明确原因/建议/前置条件/完整日志入口",
          all(x in app for x in ("ws-fail-card", "ws-fail-log", "ws-fail-advice", "ws-fail-prereq",
                                 "ws-fail-service", "明确原因", "前置条件：", "missing_service",
                                 "查看完整日志", "Qdrant")))
    check("前端包含环境详情与外部服务诊断关键字（node --check 通过）",
          subprocess.run(["node", "--check", os.path.join(ROOT, "web", "app.js")],
                         capture_output=True, text=True).returncode == 0)

    # ---- E 文档 / 版本 ----
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    final_doc = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    handoff = open(os.path.join(ROOT, "docs", "06-final-handoff.md"), encoding="utf-8").read()
    docs_all = readme + final_doc + handoff
    check("README/最终验收汇总/handoff 含 2.0.3", all("2.0.3" in x for x in (readme, final_doc, handoff)))
    check("文档版本口径含 schema 16 / v2.0.3 且保留 v2.0.2 历史",
          ("schema 16" in final_doc or "v16" in final_doc) and "v2.0.3" in final_doc and "2.0.2" in final_doc)
    check("文档记录 v2.0.3 关键修复与 P8-3",
          "P8-3" in final_doc and all(x in docs_all for x in ("missing_service", "环境详情", "export_report", "is_test", "开关")))
    cog_dir = os.path.join(ROOT, "docs", "cognition")
    cog_files = [open(os.path.join(cog_dir, fn), encoding="utf-8").read()
                 for fn in sorted(os.listdir(cog_dir)) if fn.endswith(".md")]
    check("docs/cognition 已同步 2.0.3/schema 16",
          any("2.0.3" in t for t in cog_files) and any("schema 16" in t or "v16" in t for t in cog_files))

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


def cleanup():
    for jid in CREATED_JOBS:
        try:
            st, dt, _ = call("/api/jobs/%s" % jid)
            j = dt.get("job") or {}
            if j.get("status") in ("queued", "preparing", "running", "waiting_approval"):
                call("/api/jobs/%s/cancel" % jid, {})
            call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
        except Exception:
            pass


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        cleanup()
    raise SystemExit(rc)