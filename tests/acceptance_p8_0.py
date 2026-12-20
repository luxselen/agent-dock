# -*- coding: utf-8 -*-
"""P8-0 验收：v2.0.0 端到端回归（模板 → 变量 → 审批 → DAG → 产物 → 视图 → bundle → 清理）。"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

BASE = os.environ.get("HUB_URL", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL = [], []


def check(name, ok, detail=""):
    if ok:
        PASS.append(name)
        print("[通过] %s" % name)
    else:
        FAIL.append(name)
        print("[失败] %s %s" % (name, detail))


def call(method, path, data=None, timeout=30, raw_body=None, ctype="application/json"):
    raw = raw_body
    headers = {"Content-Type": ctype}
    if raw is None and method in ("POST", "PUT", "PATCH"):
        raw = json.dumps(data if data is not None else {}).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=raw, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            ct = resp.headers.get("Content-Type") or ""
            if "json" in ct:
                return resp.status, json.loads(body.decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body.decode("utf-8"))
        except ValueError:
            return exc.code, body


def wait_status(jid, targets, approvals=0, timeout=25):
    end = time.time() + timeout
    last = {}
    approved = 0
    while time.time() < end:
        st, r = call("GET", "/api/jobs/" + jid)
        if st == 200 and r.get("job"):
            last = r["job"]
            stt = last.get("status")
            if stt == "waiting_approval" and approved < approvals:
                call("POST", "/api/jobs/%s/approve" % jid, {"note": "P8-0 自动审批"})
                approved += 1
                time.sleep(0.15)
                continue
            if stt in targets:
                return last
        time.sleep(0.2)
    return last


def main():
    st, health = call("GET", "/api/health")
    ver = int((health.get("db") or {}).get("schema_version") or 0)
    check("health 200 且 ok", st == 200 and health.get("ok"), st)
    check("版本 >= 2.0.0", str(health.get("version") or "").startswith("2.0"), health.get("version"))
    check("schema >= 14 且迁移已完成", ver >= 14 and (health.get("migration") or {}).get("to") == ver, ver)
    check("health.env 含 python_exe_mismatch 布尔值",
          isinstance((health.get("env") or {}).get("python_exe_mismatch"), bool), (health.get("env") or {}).keys())
    sys.path.insert(0, ROOT)
    import hubkit
    check("hubkit 版本与 health 同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)
    backups = os.listdir(os.path.join(ROOT, "data", "backup"))
    check("存在 pre-v14 迁移备份", any("pre-v14" in f for f in backups), backups[-2:])

    # ---- 端到端：模板 → 变量 → 审批关卡 → DAG → 产物 ----
    tpl = {
        "name": "P8-0 端到端验收", "category": "验收",
        "description": "v2.0.0 端到端回归",
        "inputs": [{"name": "ticket", "label": "工单", "type": "text", "required": True}],
        "steps": [
            {"step_type": "builtin", "action": "render_template_text", "alias": "draft",
             "action_args": {"kind": "support_draft", "ticket": "{{ticket}}"}},
            {"step_type": "builtin", "action": "render_template_text", "alias": "review",
             "pause_for_approval": True,
             "action_args": {"kind": "support_draft", "ticket": "复核：{{steps.draft.output}}"}},
            {"step_type": "builtin", "action": "render_template_text", "alias": "final",
             "action_args": {"kind": "ops_rca", "topic": "总结：{{prev}} / {{steps.s1.artifact}}"}},
        ],
    }
    st, r = call("POST", "/api/workflows", tpl)
    wid = (r.get("workflow") or {}).get("id")
    check("创建端到端模板", st == 200 and bool(wid), (st, r.get("error")))
    st, r = call("GET", "/api/workflows/" + wid)
    check("模板详情含输入/步骤/风险输出", st == 200 and bool((r.get("workflow") or {}).get("steps")),
          (st, r.get("error")))
    st, r = call("POST", "/api/workflows/%s/instantiate" % wid,
                 {"inputs": {"ticket": "P8-0 端到端工单"}, "mode": "job", "confirm": True, "is_test": 1})
    jid = (r.get("job") or {}).get("id")
    job = wait_status(jid, ("waiting_approval", "failed", "success"), approvals=0) if jid else {}
    check("实例化任务进入 waiting_approval", st == 200 and job.get("status") == "waiting_approval",
          (st, job.get("status"), r.get("error")))
    st, r = call("GET", "/api/jobs/%s/workspace" % jid)
    ws = r.get("workspace") or {}
    check("待审批工作区 dag 有 3 节点", len((ws.get("dag") or {}).get("nodes") or []) == 3,
          len((ws.get("dag") or {}).get("nodes") or []))
    st, r = call("POST", "/api/jobs/%s/approve" % jid, {"note": "P8-0 审批通过"})
    check("审批通过 200", st == 200 and r.get("ok"), (st, r.get("error")))
    job = wait_status(jid, ("success", "failed", "stopped", "timeout"), approvals=0)
    check("审批后任务执行成功", job.get("status") == "success",
          (job.get("status"), job.get("error")))
    st, r = call("GET", "/api/jobs/%s/workspace" % jid)
    ws = r.get("workspace") or {}
    steps = ws.get("steps") or []
    dag = ws.get("dag") or {}
    check("workspace 3 步全部 success", len(steps) == 3 and all(s.get("status") == "success" for s in steps),
          [s.get("status") for s in steps])
    check("dag 边覆盖变量依赖", len(dag.get("edges") or []) >= 2, dag.get("edges"))
    check("步骤 2 依赖步骤 1", 0 in (steps[1].get("depends_on") or []), steps[1].get("depends_on"))
    check("步骤 3 依赖前序步骤", len(steps[2].get("depends_on") or []) >= 1, steps[2].get("depends_on"))
    check("审批记录已写入步骤", bool(steps[1].get("approved_at")) and steps[1].get("approval_note") == "P8-0 审批通过",
          (steps[1].get("approved_at"), steps[1].get("approval_note")))
    st, r = call("GET", "/api/jobs/%s/events" % jid)
    evs = r.get("events") or []
    check("任务事件含 job.approved", any(e.get("kind") == "job.approved" for e in evs),
          [e.get("kind") for e in evs])
    st, r = call("GET", "/api/artifacts?job_id=" + jid)
    arts = r.get("artifacts") or []
    check("产物中心列出该任务产物", st == 200 and len(arts) >= 1, (st, len(arts)))
    if arts:
        st, r = call("GET", "/api/artifacts/%s/%s" % (jid, arts[0]["filename"]))
        check("产物预览返回内容", st == 200 and r.get("ok") and bool(r.get("text")),
              (st, r.get("error")))
        check("产物下载返回字节", call("GET", "/api/artifacts/%s/%s?download=1" % (jid, arts[0]["filename"]))[0] == 200, "")
    else:
        check("产物预览返回内容", False, "no artifacts")
        check("产物下载返回字节", False, "no artifacts")

    # ---- 只读视图 ----
    st, r = call("POST", "/api/views/workflow_kpi/refresh", {})
    snap = ((r.get("view") or {}).get("snapshot") or {})
    kp = snap.get("payload") or {}
    check("workflow_kpi 刷新成功且为 table", st == 200 and snap.get("status") == "success" and kp.get("kind") == "table",
          (st, snap.get("status"), kp.get("kind")))
    check("workflow_kpi summary 含模板数/任务数/成功率/平均耗时/等待审批",
          all(k in (kp.get("summary") or {}) for k in ("template_count", "job_count", "success_rate",
                                                       "avg_duration_sec", "waiting_approval")), kp.get("summary"))
    check("workflow_kpi 表格含本次模板行", any(row and row[0] == wid for row in (kp.get("rows") or [])),
          [row[0] for row in (kp.get("rows") or [])[:4]])
    st, r = call("POST", "/api/views/artifact_summary/refresh", {})
    ap = ((r.get("view") or {}).get("snapshot") or {}).get("payload") or {}
    check("artifact_summary 刷新成功且含计数", st == 200 and (ap.get("summary") or {}).get("artifact_count", 0) >= 1,
          ap.get("summary"))

    # ---- bundle 导出/导入 ----
    st, raw = call("GET", "/api/export/bundle")
    names = []
    if st == 200 and isinstance(raw, bytes) and raw[:2] == b"PK":
        names = zipfile.ZipFile(io.BytesIO(raw)).namelist()
    check("bundle 导出为白名单 zip", st == 200 and set(names) == {
        "manifest.json", "README.md", "workflow_templates.json", "custom_agents.json",
        "overrides.json", "descriptions_zh.json"}, names)
    check("bundle 不含 settings.json / db / 日志",
          not any("settings" in n or n.endswith(".db") or "log" in n for n in names), names)
    st, r = call("POST", "/api/import/bundle", {"bundle_base64": base64.b64encode(raw).decode("ascii"),
                                                "force": False})
    check("bundle 默认导入冲突跳过", st == 200 and wid in ((r.get("workflow_templates") or {}).get("skipped") or []),
          (st, r.get("workflow_templates")))
    st, r = call("POST", "/api/import/bundle", {"bundle_base64": base64.b64encode(raw).decode("ascii"),
                                                "force": True})
    check("bundle force=true 覆盖导入", st == 200 and wid in ((r.get("workflow_templates") or {}).get("imported") or []),
          (st, r.get("workflow_templates")))
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"kind": "agent-hub-bundle", "schema": 1}))
        zf.writestr("../escape.txt", "x")
    st, r = call("POST", "/api/import/bundle", raw_body=bad.getvalue(), ctype="application/zip")
    check("恶意路径 bundle 返回 400", st == 400, st)

    # ---- 清理 dry-run & 保护 ----
    st, r = call("POST", "/api/maintenance/cleanup", {"max_age_days": 30})
    check("cleanup 默认 dry-run", st == 200 and r.get("dry_run") is True, (st, r.get("dry_run")))
    check("cleanup 返回策略与保护字段", bool(r.get("policy")) and isinstance(r.get("protected"), list), "")
    check("活动/新任务不在清理候选",
          not any(x.get("id") == jid for x in ((r.get("archived_jobs") or {}).get("candidates") or [])), "")
    st, r = call("POST", "/api/maintenance/cleanup", {"max_age_days": 1})
    check("cleanup 返回 protected 列表", isinstance(r.get("protected"), list), type(r.get("protected")).__name__)

    # ---- 前端与文档收口 ----
    index = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    versions = [int(v) for v in re.findall(r"\?v=(\d+)", index)]
    check("前端缓存键升到 33", bool(versions) and min(versions) >= 33, versions)
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    check("app.js 含 DAG 与 bundle 入口",
          all(k in app for k in ("dagHtml", "data-dagstep", "s-bundle-export", "s-bundle-import",
                                 "/api/import/bundle", "/api/export/bundle")), "")
    try:
        rc = subprocess.run(["node", "--check", os.path.join(ROOT, "web", "app.js")],
                            cwd=ROOT, capture_output=True, text=True, timeout=30)
        check("node --check web/app.js 通过", rc.returncode == 0, rc.stderr[-300:])
    except Exception as exc:
        check("node --check web/app.js 通过", False, exc)
    cur = str(health.get("version") or "")
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    fsum = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    handoff = open(os.path.join(ROOT, "docs", "06-final-handoff.md"), encoding="utf-8").read()
    check("README 写当前版本与 P8-0", cur in readme and "P8-0" in readme, cur)
    check("最终验收汇总写当前版本与 P8-0", cur in fsum and "P8-0" in fsum, cur)
    check("06-final-handoff 写当前版本与 P8-0", cur in handoff and "P8-0" in handoff, cur)

    # ---- 凭证与脱敏红线 ----
    with open(os.path.join(ROOT, "data", "settings.json"), encoding="utf-8") as fh:
        settings_obj = json.load(fh)
    keys = settings_obj.get("api_keys") or {}
    check("settings.api_keys 均为空或 dpapi: 前缀",
          all((not v) or str(v).startswith("dpapi:") for v in keys.values()), list(keys))
    leak = False
    for fn in os.listdir(os.path.join(ROOT, "data", "logs")):
        full = os.path.join(ROOT, "data", "logs", fn)
        if not os.path.isfile(full):
            continue
        try:
            with open(full, "rb") as fh:
                if re.search(rb"sk-[A-Za-z0-9]{16,}", fh.read()):
                    leak = True
                    break
        except OSError:
            pass
    check("日志无 sk- 明文 Key", not leak, "redacted")
    st, r = call("GET", "/api/decision-events?limit=30")
    check("决策事件响应无 sk- 明文", st == 200 and not re.search(r"sk-[A-Za-z0-9]{16,}", json.dumps(r)), "redacted")

    if wid:
        call("DELETE", "/api/workflows/" + wid)

    print("\nP8-0 通过 %d / %d" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())