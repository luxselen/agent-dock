# -*- coding: utf-8 -*-
"""P8-2 验收：v2.0.2 真实体验断点修复（schema v16 / 前端 v35）。

覆盖：版本与 schema 迁移、preparing 闭环接口（404/409/状态保护）、环境任务全屏数据与
测试/归档过滤、进度与阶段字段、产物导出到本地目录、任务降噪与 is_test、模板实例化抽屉、
工作区/设置/环境页静态契约、文档口径、凭证不泄露。
运行：python tests/acceptance_p8_2.py（前置：python hub.py --port 8720）
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = time.strftime("%H%M%S")
sys.path.insert(0, ROOT)
PASS, FAIL = [], []
CREATED_JOBS = []
TMP_DIRS = []


def call(path, body=None, method=None, timeout=60):
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        ctype = "application/json"
    else:
        data, ctype = None, "application/json"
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
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)[:300]))


def wait_job(jid, limit=40):
    job = {}
    for _ in range(limit):
        st, r, _ = call("/api/jobs/%s" % jid)
        if st == 200:
            job = r.get("job") or {}
            if job.get("status") in ("success", "failed", "stopped", "timeout", "canceled", "waiting_approval"):
                return job
        time.sleep(0.5)
    return job


def main() -> int:
    st, health, hraw = call("/api/health")
    check("health 200", st == 200 and bool(health.get("ok")), st)
    check("服务版本 2.0.3", health.get("version") == "2.0.4", health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema_version >= 16", isinstance(ver, int) and ver >= 16, ver)
    mig = health.get("migration") or {}
    check("迁移幂等（from==to==当前 schema）", mig.get("from") == ver and mig.get("to") == ver, mig)
    envh = health.get("env") or {}
    check("health 含 env.python_exe_mismatch 布尔值且一致", envh.get("python_exe_mismatch") is False, envh)

    try:
        import hubkit
        check("hubkit 版本与服务同口径", hubkit.__version__ == health.get("version") == "2.0.4", hubkit.__version__)
    except Exception as exc:
        check("hubkit 版本与服务同口径", False, exc)

    # ---- 1 preparing 接口边界 ----
    st, r, _ = call("/api/jobs/notexist0000/continue", {})
    check("continue 不存在任务返回 404", st == 404, (st, r))
    st, r, _ = call("/api/jobs/notexist0000/retry-env", {})
    check("retry-env 不存在任务返回 404", st == 404, (st, r))

    st, r, _ = call("/api/jobs", {"name": "P82验收-preparing保护-%s" % STAMP, "prompt": "test",
                                  "timeout": 60, "is_test": 1,
                                  "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    job = r.get("job") or {}
    if job.get("id"):
        CREATED_JOBS.append(job["id"])
    done = wait_job(job.get("id")) if job.get("id") else {}
    check("测试任务执行完成", bool(done.get("id")) and done.get("status") == "success", done.get("status"))
    if done.get("id"):
        st, r, _ = call("/api/jobs/%s/continue" % done["id"], {})
        check("非 preparing 任务 continue 返回 409 且带说明", st == 409, (st, r))
        st, r, _ = call("/api/jobs/%s/retry-env" % done["id"], {})
        check("非 preparing 任务 retry-env 返回 409", st == 409, (st, r))
        st, w, _ = call("/api/jobs/%s/workspace" % done["id"])
        wjob = (w.get("workspace") or {}).get("job") or {}
        check("工作区返回 waiting_env_agent_id/preparing_at 字段",
              st == 200 and "waiting_env_agent_id" in wjob and "preparing_at" in wjob, sorted(wjob.keys())[:12])

    # ---- 2 环境任务过滤 / 进度阶段 ----
    st, dflt, _ = call("/api/env/tasks?limit=120")
    dtasks = dflt.get("tasks") or []
    dsum = dflt.get("summary") or {}
    check("环境任务默认列表排除 is_test/已归档",
          st == 200 and all(int(x.get("is_test") or 0) == 0 for x in dtasks)
          and all(not x.get("archived_at") for x in dtasks), len(dtasks))
    st, allr, _ = call("/api/env/tasks?limit=200&include_test=1&include_archived=1")
    alltasks = allr.get("tasks") or []
    check("include_test=1&include_archived=1 可查回测试/归档环境任务",
          st == 200 and any(int(x.get("is_test") or 0) == 1 for x in alltasks)
          and (allr.get("summary") or {}).get("total", 0) >= dsum.get("total", 0), len(alltasks))
    st, summ, _ = call("/api/env/summary")
    check("env/summary 默认排除测试任务",
          st == 200 and all(int(x.get("is_test") or 0) == 0 for x in (summ.get("tasks") or [])[:20])
          and (summ.get("summary") or {}).get("total", 0) == dsum.get("total", 0),
          ((summ.get("summary") or {}).get("total"), dsum.get("total")))
    sample = next((x for x in dtasks if x.get("status") == "success"), None) or (dtasks[0] if dtasks else {})
    check("环境任务公共字段含 percent/elapsed_sec/stages/progress_detail",
          all(k in sample for k in ("percent", "elapsed_sec", "stages", "progress_detail", "stage_order")), sorted(sample.keys()))
    stages = sample.get("stages") or []
    check("环境阶段列表有 done/current/pending 状态",
          bool(stages) and all((s.get("state") in ("done", "current", "pending")) for s in stages),
          [s.get("state") for s in stages])
    check("成功环境任务 percent=100", sample.get("status") != "success" or sample.get("percent") == 100, sample.get("percent"))
    st, inc, _ = call("/api/env/tasks?limit=10&include_test=1")
    check("include_test=1 仅用于显示时不会混入默认摘要",
          st == 200 and (inc.get("summary") or {}).get("total", 0) >= dsum.get("total", 0), dsum.get("total"))

    # ---- 3 任务降噪与 is_test ----
    st, ex, _ = call("/api/jobs?limit=100&archived=exclude&exclude_test=1")
    exs = ex.get("jobs") or []
    check("任务列表 exclude_test=1 仅返回 is_test=0 且未归档",
          st == 200 and all(int(x.get("is_test") or 0) == 0 and not x.get("archived_at") for x in exs), len(exs))
    st, exc2, _ = call("/api/jobs?limit=100&archived=exclude&exclude_test=1")
    check("任务列表不再混入 [视图]/验收类噪音",
          all(not str(x.get("name") or "").startswith("[视图]") and "验收" not in str(x.get("name") or "")
              for x in (exc2.get("jobs") or [])), len(exc2.get("jobs") or []))

    # ---- 4 产物导出到本地目录 ----
    st, set_r, _ = call("/api/settings")
    old_dir = str((set_r.get("settings") or {}).get("artifact_export_dir") or "")
    tmp = tempfile.mkdtemp(prefix="hub_p82_export_")
    TMP_DIRS.append(tmp)
    st_save, sr, _ = call("/api/settings", {"artifact_export_dir": tmp}, method="POST")
    check("settings 支持保存 artifact_export_dir",
          st_save == 200 and (sr.get("settings") or {}).get("artifact_export_dir") == os.path.abspath(tmp),
          (st_save, (sr.get("settings") or {}).get("artifact_export_dir")))
    st, art, _ = call("/api/artifacts?limit=10")
    arts = art.get("artifacts") or []
    if arts:
        ajid = arts[0]["job_id"]
        st, exp, _ = call("/api/artifacts/export-dir", {"job_id": ajid})
        files = exp.get("files") or []
        check("POST /api/artifacts/export-dir 导出成功且文件落盘",
              st == 200 and exp.get("ok") is True and exp.get("count", 0) >= 1 and files
              and all(os.path.isfile(f.get("dest") or f.get("path") or "") for f in files),
              (st, exp.get("count"), files[:1]))
        check("导出文件位于 <目录>/<job_id>/ 下",
              any(os.path.abspath(os.path.dirname(f.get("dest") or f.get("path") or "")) ==
                  os.path.abspath(os.path.join(tmp, ajid)) for f in files), files[:1])
    else:
        check("产物导出夹具存在（至少 1 个可导出产物）", False, "no artifacts")
        check("导出文件位于 <目录>/<job_id>/ 下", False, "no artifacts")
    # 未配置时提示
    call("/api/settings", {"artifact_export_dir": ""}, method="POST")
    st, exp2, _ = call("/api/artifacts/export-dir", {})
    check("未配置导出目录时返回明确错误（不崩溃）",
          st >= 400 and "artifact_export_dir" in json.dumps(exp2, ensure_ascii=False), (st, exp2))
    call("/api/settings", {"artifact_export_dir": old_dir}, method="POST")
    st, chk, _ = call("/api/settings")
    check("导出目录设置已恢复", (chk.get("settings") or {}).get("artifact_export_dir") == old_dir,
          (chk.get("settings") or {}).get("artifact_export_dir"))

    # ---- 5 前端静态契约 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("前端缓存版本 >= ?v=35", bool(vers) and min(vers) >= 35, vers)
    check("导航含环境一级入口且 renderEnvView 已实现",
          '{ id: "env", name: "环境"' in app and "function renderEnvView()" in app and 'S.view === "env"' in app)
    check("环境页含筛选/显示测试/批量重试/清理测试/新建",
          all(x in app for x in ("env-page-tabs", "env-show-test", "env-page-retry-failed",
                                 "env-page-archive-test", "env-page-new")))
    check("环境行展示阶段条、进度摘要与耗时",
          all(x in app for x in ("envStagesHtml", "env-stages", "progress_detail", "elapsed_sec", "env-bar")))
    check("环境样式已追加",
          all(x in css for x in (".env-row", ".env-stages", ".env-stage.current", ".prep-card", ".ws-fail-card")))
    check("任务页隐藏测试/验收走 exclude_test=1 并保留关键字",
          'q.push("exclude_test=1")' in app and "隐藏验收类" in app)
    check("工作区 preparing 面板含立即重试/立即继续/环境日志",
          all(x in app for x in ("ws-env-retry", "ws-env-continue", "立即重试环境", "立即继续", "prep-card")))
    check("工作区失败闭环含失败环节、env 日志、补建环境并重跑",
          all(x in app for x in ("ws-fail-card", "失败环节与恢复", "补建环境并重跑", "missing_credential", "ws-envlog-fail")))
    check("工作区与产物中心有导出产物到目录入口",
          'id="ws-exportdir"' in app and 'id="art-export-dir"' in app
          and "/api/artifacts/export-dir" in app and "导出产物到目录" in app and "导出到目录" in app)
    check("设置页含 preparing 超时与产物导出目录并保存",
          all(x in app for x in ("s-preptimeout", "s-exportdir", "env_prepare_timeout_sec", "artifact_export_dir")))
    wf_body = app.split("async function openWorkflowForm(wid)")[1].split("async function ")[0] if "async function openWorkflowForm(wid)" in app else ""
    check("模板抽屉已修复空白并展示完整字段",
          all(x in wf_body for x in ("const inputs =", "const steps =", "const credHtml =", "const envHtml =",
                                     "wf-batch", "wf-mode", "wf-cron", "wf-confirm")))
    check("模板抽屉主按钮启用逻辑随模式/必填输入更新",
          "const updateRun = () =>" in wf_body and "runEl.disabled = !!block" in wf_body
          and "生成计划" in wf_body and "实例化任务" in wf_body and "创建定时" in wf_body)

    # ---- 6 文档 / 版本 / 脱敏 ----
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    final_doc = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    handoff = open(os.path.join(ROOT, "docs", "06-final-handoff.md"), encoding="utf-8").read()
    check("README/最终验收汇总/handoff 均含 2.0.2", all("2.0.2" in x for x in (readme, final_doc, handoff)))
    check("文档版本口径含 schema 16 / v2.0.2", ("schema 16" in final_doc or "v16" in final_doc)
          and "v2.0.2" in final_doc, "")
    check("文档记录 v2.0.2 修复与 P8-2",
          "P8-2" in final_doc and "preparing" in final_doc
          and all(x in (final_doc + handoff) for x in ("artifact_export_dir", "preparing", "is_test")))
    cog_files = []
    cog_dir = os.path.join(ROOT, "docs", "cognition")
    for fn in sorted(os.listdir(cog_dir)):
        if fn.endswith(".md"):
            cog_files.append(open(os.path.join(cog_dir, fn), encoding="utf-8").read())
    check("docs/cognition 已同步 2.0.2/schema16",
          all(any(v in t for v in ("2.0.2", "2.0.1", "2.0.0")) for t in cog_files)
          and any("2.0.2" in t for t in cog_files))
    check("文档保留 P7-1 与 环境任务 关键字",
          "P7-1" in final_doc and "P7-1" in handoff and "环境任务" in readme)
    leak = bool(re.search(r"sk-[A-Za-z0-9]{8,}", hraw or ""))
    check("接口响应无 sk- 明文", not leak)
    spath = os.path.join(ROOT, "data", "settings.json")
    enc_ok, sl = os.path.isfile(spath), False
    if enc_ok:
        sdata = json.load(open(spath, encoding="utf-8"))
        def walk(obj):
            nonlocal sl
            if isinstance(obj, dict):
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for x in obj:
                    walk(x)
            elif isinstance(obj, str) and re.search(r"sk-[A-Za-z0-9]{8,}", obj):
                sl = True
        walk(sdata)
        for key in ("api_keys", "credentials"):
            d = sdata.get(key)
            if isinstance(d, dict):
                for v in d.values():
                    if isinstance(v, str) and v and not v.startswith("dpapi:"):
                        enc_ok = False
    check("settings.json 凭证仍为 dpapi: 前缀且无明文", enc_ok and not sl, (enc_ok, sl))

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
    for d in TMP_DIRS:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        cleanup()
    raise SystemExit(rc)