# -*- coding: utf-8 -*-
"""P7-3 验收：变量管道 / 人工审批关卡 / 产物中心（v1.8.0，schema v13）。"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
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


def call(method, path, data=None, timeout=30):
    raw = None
    headers = {"Content-Type": "application/json"}
    if method in ("POST", "PUT", "PATCH"):
        raw = json.dumps(data if data is not None else {}).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=raw, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            ctype = resp.headers.get("Content-Type") or ""
            if "json" in ctype:
                return resp.status, json.loads(body.decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body.decode("utf-8"))
        except ValueError:
            return exc.code, body


def wait_job(jid, approvals=0, timeout=25):
    end = time.time() + timeout
    last = {}
    approved = 0
    while time.time() < end:
        st, r = call("GET", "/api/jobs/" + jid)
        if st == 200 and r.get("job"):
            last = r["job"]
            stt = last.get("status")
            if stt == "waiting_approval" and approved < approvals:
                call("POST", "/api/jobs/%s/approve" % jid, {"note": "验收审批"})
                approved += 1
                time.sleep(0.15)
                continue
            if stt in ("success", "failed", "stopped", "timeout", "canceled"):
                return last
            if stt == "waiting_approval" and approvals == 0:
                return last
        time.sleep(0.2)
    return last


def version_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))[:3]
    return tuple(int(x) for x in nums) + (0,) * (3 - len(nums))


def main():
    st, health = call("GET", "/api/health")
    ver = (health.get("db") or {}).get("schema_version")
    check("health 200", st == 200 and health.get("ok"), st)
    check("服务版本 >= 1.8.0", version_tuple(health.get("version")) >= (1, 8, 0), health.get("version"))
    check("schema_version >= 13", isinstance(ver, int) and ver >= 13, ver)
    mig = health.get("migration") or {}
    check("迁移 to 为当前版本", mig.get("to") == ver, mig)
    backups = os.listdir(os.path.join(ROOT, "data", "backup"))
    check("存在 pre-v13 迁移备份", any("pre-v13" in f for f in backups), backups[-3:])
    sys.path.insert(0, ROOT)
    import hubkit
    check("hubkit 版本与 health 同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)

    created_wf = []

    # ---- 1. 变量管道 ----
    tpl = {
        "name": "P7-3 变量管道验收", "category": "验收",
        "inputs": [{"name": "x", "label": "输入", "type": "text", "required": True}],
        "steps": [
            {"step_type": "builtin", "action": "render_template_text", "alias": "draft",
             "action_args": {"kind": "support_draft", "ticket": "{{x}}"}},
            {"step_type": "builtin", "action": "render_template_text", "alias": "summary",
             "action_args": {"kind": "ops_rca",
                             "topic": "输出={{steps.s1.output}} 产物={{steps.draft.artifact}}"}},
        ],
    }
    st, r = call("POST", "/api/workflows", tpl)
    wid = (r.get("workflow") or {}).get("id")
    created_wf.append(wid)
    check("创建管道模板", st == 200 and bool(wid), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/%s/instantiate" % wid,
                 {"inputs": {"x": "变量管道输入ABC"}, "mode": "job", "confirm": True, "is_test": 1})
    jid = (r.get("job") or {}).get("id")
    job = wait_job(jid) if jid else {}
    check("管道任务执行成功", st == 200 and job.get("status") == "success", (st, job.get("status"), job.get("error"), r.get("error")))
    st, ws = call("GET", "/api/jobs/%s/workspace" % jid)
    steps = (ws.get("workspace") or {}).get("steps") or []
    s1 = steps[0] if len(steps) > 0 else {}
    s2 = steps[1] if len(steps) > 1 else {}
    check("{{inputs.x}} 在步骤 1 生效", "变量管道输入ABC" in (s1.get("output") or ""), "")
    check("{{steps.s1.output}} 与 {{steps.draft.artifact}} 解析",
          bool(s1.get("artifact_path")) and (s1.get("artifact_path") in (s2.get("output") or "")
                                             and "输出=" in (s2.get("output") or "")), (s2.get("output") or "")[:200])

    # 未来/自身步骤引用：实例化阶段 400
    bad = dict(tpl, name="未来引用", steps=[
        {"step_type": "builtin", "action": "render_template_text", "alias": "a",
         "action_args": {"kind": "ops_rca", "topic": "{{steps.s2.output}}"}}])
    st, r = call("POST", "/api/workflows", bad)
    bad_id = (r.get("workflow") or {}).get("id")
    if bad_id:
        created_wf.append(bad_id)
        st, r = call("POST", "/api/workflows/%s/instantiate" % bad_id, {"inputs": {}, "mode": "plan"})
        check("引用未来步骤被 400 拒绝", st == 400, (st, r.get("error")))
    selfref = dict(tpl, name="自身引用", steps=[
        {"step_type": "builtin", "action": "render_template_text", "alias": "a",
         "action_args": {"kind": "ops_rca", "topic": "{{steps.s1.output}}"}}])
    st, r = call("POST", "/api/workflows", selfref)
    self_id = (r.get("workflow") or {}).get("id")
    if self_id:
        created_wf.append(self_id)
        st, r = call("POST", "/api/workflows/%s/instantiate" % self_id, {"inputs": {}, "mode": "plan"})
        check("引用自身步骤被 400 拒绝", st == 400, (st, r.get("error")))

    # 运行期未定义变量：直接建任务（绕过模板校验）
    st, r = call("POST", "/api/jobs", {
        "name": "P7-3 未定义变量", "prompt": "x", "is_test": 1,
        "steps": [{"step_type": "builtin", "action": "render_template_text",
                   "action_args": {"kind": "ops_rca", "topic": "{{inputs.nope}}"}}]})
    uj = (r.get("job") or {}).get("id")
    uj_done = wait_job(uj) if uj else {}
    check("运行期未定义变量失败为 undefined_variable",
          uj_done.get("status") == "failed" and uj_done.get("error_type") == "undefined_variable",
          (uj_done.get("status"), uj_done.get("error_type"), uj_done.get("error")))

    # 超长变量落 artifact 并附路径
    big = "超长变量内容" * 900
    st, r = call("POST", "/api/workflows/%s/instantiate" % wid,
                 {"inputs": {"x": big}, "mode": "job", "confirm": True, "is_test": 1})
    lj = (r.get("job") or {}).get("id")
    lj_done = wait_job(lj) if lj else {}
    st, lws = call("GET", "/api/jobs/%s/workspace" % lj)
    lsteps = (lws.get("workspace") or {}).get("steps") or []
    art_names = os.listdir(os.path.join(ROOT, "data", "runs", lj)) if lj and os.path.isdir(os.path.join(ROOT, "data", "runs", lj)) else []
    check("超长变量任务成功且变量落在 artifact",
          lj_done.get("status") == "success" and any(n.startswith("var-step") for n in art_names)
          and "完整内容已落产物" in ((lsteps[0].get("output") if lsteps else "") + (lsteps[1].get("output") if len(lsteps) > 1 else "")),
          (lj_done.get("status"), art_names[:5]))

    # ---- 2. 人工审批关卡 ----
    st, r = call("POST", "/api/workflows/support-ticket-draft/instantiate",
                 {"inputs": {"ticket": "审批拒绝测试"}, "mode": "job", "confirm": True, "is_test": 1})
    rj = (r.get("job") or {}).get("id")
    rst = wait_job(rj, approvals=0) if rj else {}
    check("暂停步骤使任务进入 waiting_approval", rst.get("status") == "waiting_approval", (rst.get("status"), rst.get("error")))
    st, ev = call("GET", "/api/jobs/%s/events" % rj)
    check("落 job.waiting_approval 事件", any(e.get("kind") == "job.waiting_approval" for e in ev.get("events") or []), "")
    st, wsr = call("GET", "/api/jobs/%s/workspace" % rj)
    wsteps = (wsr.get("workspace") or {}).get("steps") or []
    check("等待步骤状态为 waiting_approval 且未审批", wsteps and wsteps[0].get("status") == "waiting_approval"
          and wsteps[0].get("approved_at") is None, wsteps[:1])
    check("waiting_approval 不属于失败/已结束状态",
          rst.get("status") not in ("failed", "stopped", "timeout", "canceled"), "")
    st, rej = call("POST", "/api/jobs/%s/reject" % rj, {"note": "内容不达标"})
    rr = rej.get("job") or {}
    check("reject 后任务 stopped 且 error_type=approval_rejected",
          st == 200 and rr.get("status") == "stopped" and rr.get("error_type") == "approval_rejected",
          (st, rr.get("status"), rr.get("error_type"), rej.get("error")))
    st, wsr2 = call("GET", "/api/jobs/%s/workspace" % rj)
    wsteps2 = (wsr2.get("workspace") or {}).get("steps") or []
    check("reject 后后续步骤 skipped", len(wsteps2) > 1 and wsteps2[1].get("status") == "skipped", [x.get("status") for x in wsteps2])
    st, ev2 = call("GET", "/api/jobs/%s/events" % rj)
    check("落 job.rejected 事件", any(e.get("kind") == "job.rejected" for e in ev2.get("events") or []), "")

    st, r = call("POST", "/api/workflows/support-ticket-draft/instantiate",
                 {"inputs": {"ticket": "审批通过测试"}, "mode": "job", "confirm": True, "is_test": 1})
    aj = (r.get("job") or {}).get("id")
    ast = wait_job(aj, approvals=0) if aj else {}
    check("审批通过前任务暂停", ast.get("status") == "waiting_approval", ast.get("status"))
    st, ap = call("POST", "/api/jobs/%s/approve" % aj, {"note": "同意继续"})
    check("approve 返回 200", st == 200 and ap.get("ok"), (st, ap.get("error")))
    a_done = wait_job(aj, approvals=1) if aj else {}
    check("approve 后任务收敛为 success", a_done.get("status") == "success", (a_done.get("status"), a_done.get("error_type"), a_done.get("error")))
    st, aws = call("GET", "/api/jobs/%s/workspace" % aj)
    asteps = (aws.get("workspace") or {}).get("steps") or []
    check("审批通过落 approved_at 与备注", asteps and asteps[0].get("approved_at") and asteps[0].get("approval_note") == "同意继续", asteps[:1])
    st, aev = call("GET", "/api/jobs/%s/events" % aj)
    check("落 job.approved 事件", any(e.get("kind") == "job.approved" for e in aev.get("events") or []), "")
    st, conf = call("POST", "/api/jobs/%s/approve" % aj, {})
    check("非待审批任务 approve 返回 409", st == 409, (st, conf.get("error")))
    st, conf2 = call("POST", "/api/jobs/%s/reject" % aj, {})
    check("非待审批任务 reject 返回 409", st == 409, (st, conf2.get("error")))
    st, conf3 = call("POST", "/api/jobs/nonexistent-xyz/approve", {})
    check("未知任务 approve 返回 404", st == 404, st)

    # 等待审批任务可被取消
    st, r = call("POST", "/api/workflows/support-ticket-draft/instantiate",
                 {"inputs": {"ticket": "审批前取消"}, "mode": "job", "confirm": True, "is_test": 1})
    cj = (r.get("job") or {}).get("id")
    cst = wait_job(cj, approvals=0) if cj else {}
    if cst.get("status") == "waiting_approval":
        st, cc = call("POST", "/api/jobs/%s/cancel" % cj, {})
        check("待审批任务可取消且收敛为 stopped", st == 200 and (cc.get("job") or {}).get("status") == "stopped",
              (st, (cc.get("job") or {}).get("status")))
    else:
        check("待审批任务可取消且收敛为 stopped", False, cst.get("status"))

    # ---- 3. 产物中心 ----
    st, al = call("GET", "/api/artifacts?job_id=" + jid)
    arts = al.get("artifacts") or []
    check("产物列表按 job_id 过滤", st == 200 and al.get("count") == len(arts) and len(arts) >= 2, (st, len(arts)))
    check("产物字段齐全", all(k in arts[0] for k in ("job_id", "filename", "rel", "size", "mtime", "job_name", "job_status", "template_id")) if arts else False, arts[:1])
    check("产物只含安全扩展名", all(os.path.splitext(a["filename"])[1].lower() in (".md", ".json", ".csv", ".txt") for a in arts), [a["filename"] for a in arts])
    if arts:
        fn = arts[0]["filename"]
        st, pv = call("GET", "/api/artifacts/%s/%s" % (jid, fn))
        check("产物预览返回文本与截断标记", st == 200 and isinstance(pv.get("text"), str) and "truncated" in pv, (st, pv.get("truncated")))
        st, raw = call("GET", "/api/artifacts/%s/%s?download=1" % (jid, fn))
        check("产物下载返回原始字节", st == 200 and isinstance(raw, bytes) and len(raw) > 0, (st, type(raw).__name__))
    st, tr = call("GET", "/api/artifacts/%s/%s" % (jid, "..%5C..%5Cdata%5Csettings.json"))
    check("路径穿越/非法文件名返回 404", st == 404, st)
    st, dis = call("GET", "/api/artifacts/%s/foo.db" % jid)
    check("非白名单扩展名返回 404", st == 404, st)
    st, miss = call("GET", "/api/artifacts/no-such-job-xyz/report.md")
    check("不存在任务产物返回 404", st == 404, st)
    st, zraw = call("GET", "/api/artifacts/export.zip?job_id=" + jid)
    ok_zip = False
    names = []
    if st == 200 and isinstance(zraw, bytes) and zraw[:2] == b"PK":
        try:
            zf = zipfile.ZipFile(io.BytesIO(zraw))
            names = zf.namelist()
            ok_zip = len(names) >= 2 and all(n.startswith(jid + "/") for n in names)
        except zipfile.BadZipFile:
            ok_zip = False
    check("导出 ZIP 为合法压缩包且仅含目标任务产物", ok_zip, (st, names[:5]))
    st, zempty = call("GET", "/api/artifacts/export.zip?job_id=no-such-job-xyz")
    check("空结果 ZIP 仍是合法 zip", st == 200 and isinstance(zempty, bytes) and zempty[:2] == b"PK", st)
    st, tmpl_al = call("GET", "/api/artifacts?template_id=support-ticket-draft&limit=5")
    check("产物列表支持 template_id 过滤", st == 200 and all(a.get("template_id") == "support-ticket-draft" for a in tmpl_al.get("artifacts") or []),
          [a.get("template_id") for a in tmpl_al.get("artifacts") or []])

    # ---- 4. 前端静态与安全 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    versions = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("前端缓存键升到 31", bool(versions) and min(versions) >= 31, versions)
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    check("前端含产物中心/审批关卡/变量提示",
          all(k in app for k in ("openArtifacts", "openArtifactPreview", "产物中心", "导出 ZIP",
                                 "waiting_approval", "待审批", "ws-approve", "ws-reject",
                                 "人工审批关卡", "通过并继续", "job:approve", "job:reject")), "")
    node = shutil.which("node")
    if node:
        out = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")], capture_output=True, text=True)
        check("node --check web/app.js 通过", out.returncode == 0, (out.stderr or "")[:200])
    else:
        check("node --check（未装 node，跳过）", True, "skip")
    try:
        sraw = open(os.path.join(ROOT, "data", "settings.json"), encoding="utf-8").read()
        sdata = json.loads(sraw)
        keys = sdata.get("api_keys") or {}
        ok_dpapi = all((not isinstance(v, str)) or v == "" or v.startswith("dpapi:") for v in keys.values())
        check("settings.json 凭证仍为 dpapi: 且无明文", ok_dpapi and not re.search(r"sk-[A-Za-z0-9]{8,}", sraw), "")
    except (OSError, ValueError):
        check("settings.json 可读", False, "")
    raw_resp = json.dumps([health, al, pv], ensure_ascii=False)
    check("响应无 sk- 明文", not re.search(r"sk-[A-Za-z0-9]{8,}", raw_resp), "")

    for x in created_wf:
        if x:
            call("DELETE", "/api/workflows/" + x)
    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())