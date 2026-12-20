# -*- coding: utf-8 -*-
"""P7-2 验收：工作流模板库与内置场景工作流（v1.7.0，schema v12）。

前置：python hub.py --port 8720（version >= 1.7.0，schema >= 12）。
不联网、不调真实模型；所有内置动作确定性执行。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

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


def call(method, path, data=None, timeout=30):
    raw = None
    headers = {"Content-Type": "application/json"}
    if method in ("POST", "PUT", "PATCH"):
        raw = json.dumps(data if data is not None else {}).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=raw, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(body) if body.strip().startswith(("{", "[")) else {"raw": body})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"raw": body}


def wait_job(jid, timeout=25):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        st, r = call("GET", "/api/jobs/" + jid)
        if st == 200 and r.get("job"):
            last = r["job"]
            if last.get("status") == "waiting_approval":
                aid = last.get("id")
                call("POST", "/api/jobs/%s/approve" % aid, {"note": "验收自动审批"})
                last = {"status": "queued"}
                continue
            if last.get("status") in ("success", "failed", "stopped", "timeout", "canceled"):
                return last
        time.sleep(0.25)
    return last or {}


def version_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))[:3]
    return tuple(int(x) for x in nums) + (0,) * (3 - len(nums))


def main():
    st, health = call("GET", "/api/health")
    ver = (health.get("db") or {}).get("schema_version")
    check("health 200", st == 200 and health.get("ok"), st)
    check("服务版本 >= 1.7.0", version_tuple(health.get("version")) >= (1, 7, 0), health.get("version"))
    check("schema_version >= 12", isinstance(ver, int) and ver >= 12, ver)
    mig = health.get("migration") or {}
    check("迁移 to 为当前版本且幂等/留备份", mig.get("to") == ver and (mig.get("from") == ver or any("pre-v12" in f for f in backups)), mig)
    backups = os.listdir(os.path.join(ROOT, "data", "backup")) if os.path.isdir(os.path.join(ROOT, "data", "backup")) else []
    check("存在迁移前 pre-v12 备份", any("pre-v12" in f for f in backups), backups[-3:])
    sys.path.insert(0, ROOT)
    import hubkit
    check("hubkit.__version__ 与服务同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)

    # ---- 内置模板 ----
    st, r = call("GET", "/api/workflows")
    wfs = r.get("workflows") or []
    ids = {w["id"] for w in wfs}
    want = {"ops-daily-digest", "workflow-eval-monitor", "failure-root-cause",
            "rag-quality-audit", "product-content-batch", "support-ticket-draft"}
    check("内置 6 个模板加载", st == 200 and want.issubset(ids), sorted(ids))
    required_fields = ("name", "category", "description", "tags", "step_count",
                       "required_credentials", "env_hint", "risk_notes", "outputs", "schedule_hint", "builtin")
    check("模板摘要字段完整", all(all(k in w for k in required_fields) for w in wfs if w["id"] in want), "")
    zero = {"ops-daily-digest", "workflow-eval-monitor", "failure-root-cause"}
    check("前 3 模板零凭证", all(not (w.get("required_credentials") or []) for w in wfs if w["id"] in zero), "")
    check("后 3 模板标注依赖/风险", all((w.get("required_credentials") or w.get("risk_notes")) for w in wfs
                                  if w["id"] in (want - zero)), "")
    st, d = call("GET", "/api/workflows/ops-daily-digest")
    tpl = d.get("workflow") or {}
    check("模板详情含 inputs/steps/builtin", st == 200 and tpl.get("builtin") is True
          and len(tpl.get("steps") or []) == 3 and isinstance(tpl.get("inputs"), list), "")

    # ---- 校验错误 ----
    bad_use = {"name": "坏动作", "steps": [{"step_type": "builtin", "action": "send_email"}]}
    st, r = call("POST", "/api/workflows", bad_use)
    check("非法内置动作 400", st == 400, (st, r.get("error")))
    st, r = call("POST", "/api/workflows", {"name": "不存在代理", "steps": [{"step_type": "agent", "agent_id": "no-such-agent-xyz"}]})
    check("不存在代理 400", st == 400, (st, r.get("error")))
    st, r = call("POST", "/api/workflows", {"name": "超步数", "steps": [{"step_type": "builtin", "action": "render_digest"}] * 7})
    check("步骤数 >6 返回 400", st == 400, (st, r.get("error")))
    st, r = call("POST", "/api/workflows/ops-daily-digest/instantiate", {"inputs": {}, "mode": "plan", "batch_text": "\n".join("x%d" % i for i in range(21))})
    check("批量 >20 返回 400", st == 400, (st, r.get("error")))
    st, r = call("POST", "/api/workflows/failure-root-cause/instantiate", {"inputs": {}, "mode": "plan"})
    check("缺少必填变量 400", st == 400 and "incident" in str(r.get("error")), (st, r.get("error")))

    # ---- 自定义 CRUD / 复制 / 导入导出 ----
    custom = {
        "name": "验收自定义工作流", "category": "验收",
        "inputs": [{"name": "who", "label": "对象", "type": "text", "required": True}],
        "steps": [{"step_type": "builtin", "action": "render_template_text",
                   "action_args": {"kind": "ops_rca", "topic": "{{who}}"}}],
        "tags": ["自定义"], "outputs": ["草稿"],
    }
    st, r = call("POST", "/api/workflows", custom)
    cid = (r.get("workflow") or {}).get("id")
    check("创建自定义模板", st == 200 and bool(cid), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/%s/instantiate" % cid, {"inputs": {}, "mode": "plan"})
    check("实例化缺变量 400 且提示变量名", st == 400 and "who" in str(r.get("error")), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/%s/instantiate" % cid, {"inputs": {"who": "验收对象"}, "mode": "plan"})
    plan_id = (r.get("plan") or {}).get("id")
    check("自定义模板实例化为计划", st == 200 and bool(plan_id), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/%s/instantiate" % cid, {
        "inputs": {"who": "验收对象"}, "mode": "plan"})
    check("计划含变量替换", st == 200 and "验收对象" in json.dumps((r.get("plan") or {}).get("payload") or {}, ensure_ascii=False), st)
    st, r = call("PATCH", "/api/workflows/" + cid, {"description": "已更新"})
    check("编辑自定义模板", st == 200 and (r.get("workflow") or {}).get("description") == "已更新", st)
    st, r = call("POST", "/api/workflows/ops-daily-digest/copy", {})
    copy_id = (r.get("workflow") or {}).get("id")
    check("复制内置模板为自定义", st == 200 and bool(copy_id) and copy_id != "ops-daily-digest", (st, r.get("error")))
    st, r = call("DELETE", "/api/workflows/ops-daily-digest")
    check("内置模板不可删除（409）", st == 409, (st, r.get("error")))
    st, r = call("PATCH", "/api/workflows/ops-daily-digest", {"name": "改名"})
    check("内置模板不可改（409）", st == 409, (st, r.get("error")))
    st, r = call("GET", "/api/workflows/export")
    check("导出含自定义模板", st == 200 and any(x.get("id") == cid for x in r.get("templates") or []), st)
    st, r = call("POST", "/api/workflows/import", {"templates": [dict(custom, id="wf-imported-acc")], "force": False})
    check("导入自定义模板", st == 200 and "wf-imported-acc" in (r.get("imported") or []), r)
    call("DELETE", "/api/workflows/wf-imported-acc")
    if copy_id:
        call("DELETE", "/api/workflows/" + copy_id)

    # ---- 前 3 模板：计划 -> 确认 -> 执行成功 ----
    for wid, inputs in (("ops-daily-digest", {"date": "验收日"}),
                        ("workflow-eval-monitor", {"focus": "缺包"}),
                        ("failure-root-cause", {"incident": "验收失败事件", "days": "7"})):
        st, r = call("POST", "/api/workflows/%s/instantiate" % wid, {"inputs": inputs, "mode": "plan"})
        pid = (r.get("plan") or {}).get("id")
        ok_plan = st == 200 and bool(pid)
        job = {}
        if ok_plan:
            st2, c = call("POST", "/api/plans/%s/confirm" % pid, {})
            jid = (c.get("job") or {}).get("id")
            if st2 == 200 and c.get("ok") and jid:
                job = wait_job(jid)
                st, ws = call("GET", "/api/jobs/%s/workspace" % jid)
                parts = ws.get("workspace") or {}
                arts = parts.get("artifacts") or []
                check("模板 %s 执行成功且有产物" % wid,
                      job.get("status") == "success" and bool(arts)
                      and any(s.get("artifact_path") for s in parts.get("steps") or []),
                      (job.get("status"), job.get("error_type"), len(arts)))
                check("模板 %s 任务带 template_id 与内置步骤" % wid,
                      (parts.get("job") or {}).get("template_id") == wid
                      and all(s.get("step_type") == "builtin" for s in parts.get("steps") or []), "")
            else:
                check("模板 %s 计划确认" % wid, False, (st2, c))
        else:
            check("模板 %s 实例化计划" % wid, False, (st, r.get("error")))

    # ---- 直接建任务：必须显式确认 ----
    st, r = call("POST", "/api/workflows/support-ticket-draft/instantiate",
                 {"inputs": {"ticket": "无法登录，提示超时"}, "mode": "job"})
    check("直接建任务未确认返回 400", st == 400 and "confirm" in str(r.get("error")), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/support-ticket-draft/instantiate",
                 {"inputs": {"ticket": "无法登录，提示超时"}, "mode": "job", "confirm": True})
    jid = (r.get("job") or {}).get("id")
    job = wait_job(jid) if jid else {}
    check("直接建任务（显式确认）成功", st == 200 and job.get("status") == "success", (st, job.get("status"), r.get("error")))
    if jid:
        st, j = call("GET", "/api/jobs/" + jid)
        check("批量/模板字段落在 job 上", (j.get("job") or {}).get("template_id") == "support-ticket-draft", "")

    # ---- 批量 ----
    lines = "\n".join(["商品A", "商品B", "商品C"])
    st, r = call("POST", "/api/workflows/product-content-batch/instantiate",
                 {"inputs": {}, "mode": "job", "batch_text": lines, "confirm": True})
    batch_id = r.get("batch_id")
    check("批量实例化返回 batch_id 与逐条结果", st == 200 and bool(batch_id) and r.get("count") == 3 and len(r.get("results") or []) == 3, (st, r.get("error")))
    check("批量逐条成功", r.get("succeeded") == 3 and all(x.get("ok") for x in r.get("results") or []), r)
    if batch_id:
        st, jl = call("GET", "/api/jobs?limit=30")
        matched = [j for j in jl.get("jobs") or [] if j.get("batch_id") == batch_id]
        check("批量任务落 batch_id 且防重（3 条）", len(matched) == 3, len(matched))
        for j in matched:
            wait_job(j["id"])

    # ---- 设为定时 ----
    st, r = call("POST", "/api/workflows/ops-daily-digest/instantiate",
                 {"inputs": {"date": "定时验收"}, "mode": "schedule", "schedule": {"cron": "0 9 * * *", "name": "P7-2 验收定时"}})
    sid = (r.get("schedule") or {}).get("id")
    check("模板设为定时", st == 200 and bool(sid) and bool((r.get("schedule") or {}).get("next_run_at")), (st, r.get("error")))
    if sid:
        call("DELETE", "/api/schedules/" + sid)
    st, r = call("POST", "/api/workflows/ops-daily-digest/instantiate",
                 {"inputs": {}, "mode": "schedule", "schedule": {"cron": "bad cron"}})
    check("非法 cron 返回 400", st == 400, st)

    # ---- 缺凭证提示（只提示键名，不含值） ----
    st, r = call("POST", "/api/workflows", {
        "id": "wf-acc-missing-cred", "name": "缺凭证模板", "category": "验收",
        "steps": [{"step_type": "builtin", "action": "render_digest"}],
        "required_credentials": ["ACC_MISSING_KEY_FOR_TEST"],
    })
    st, r = call("POST", "/api/workflows/wf-acc-missing-cred/instantiate",
                 {"inputs": {}, "mode": "job", "confirm": True})
    check("缺凭证阻止直接执行并只提示键名", st == 400 and "ACC_MISSING_KEY_FOR_TEST" in str(r.get("error")) and "sk-" not in str(r.get("error")), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/wf-acc-missing-cred/instantiate", {"inputs": {}, "mode": "plan"})
    check("缺凭证计划仍返回预览提示", st == 200 and "ACC_MISSING_KEY_FOR_TEST" in ((r.get("plan") or {}).get("missing_credentials") or []), st)
    call("DELETE", "/api/workflows/wf-acc-missing-cred")
    if cid:
        call("DELETE", "/api/workflows/" + cid)

    # ---- 前端静态与安全 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    versions = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("前端缓存键升到 30", bool(versions) and min(versions) >= 30, versions)
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    check("app.js 含工作流模板入口/批量/预览/防重",
          all(k in app for k in ("openWorkflowDrawer", "工作流模板", "从模板新建", "openWorkflowForm",
                                 "batch_text", "工作流模板实例化", "withBusy", "模板 JSON")), "")
    node = shutil_which("node")
    if node:
        out = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")], capture_output=True, text=True)
        check("node --check web/app.js 通过", out.returncode == 0, (out.stderr or "")[:200])
    else:
        check("node --check（未装 node，跳过）", True, "skip")
    try:
        raw = json.dumps([wfs, health], ensure_ascii=False)
        check("响应无 sk- 明文", not re.search(r"sk-[A-Za-z0-9]{8,}", raw), "")
    except Exception:
        check("响应无 sk- 明文", False, "")
    try:
        sraw = open(os.path.join(ROOT, "data", "settings.json"), encoding="utf-8").read()
        sdata = json.loads(sraw)
        keys = sdata.get("api_keys") or {}
        ok_dpapi = all((not isinstance(v, str)) or v == "" or v.startswith("dpapi:") for v in keys.values())
        check("settings.json 凭证仍为 dpapi: 前缀且无明文", ok_dpapi and not re.search(r"sk-[A-Za-z0-9]{8,}", sraw), "")
    except (OSError, ValueError):
        check("settings.json 可读", False, "")

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


def shutil_which(cmd):
    import shutil
    return shutil.which(cmd)


if __name__ == "__main__":
    sys.exit(main())