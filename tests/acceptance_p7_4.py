# -*- coding: utf-8 -*-
"""P7-4 验收：步骤 DAG / KPI 视图 / bundle 导出导入 / 清理策略（v1.9.0，schema v14）。"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import zipfile

BASE = os.environ.get("HUB_URL", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "hub.db")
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
    check("服务版本 >= 1.9.0", version_tuple(health.get("version")) >= (1, 9, 0), health.get("version"))
    check("schema_version >= 14", isinstance(ver, int) and ver >= 14, ver)
    mig = health.get("migration") or {}
    check("迁移 to 为当前版本", mig.get("to") == ver, mig)
    backups = os.listdir(os.path.join(ROOT, "data", "backup"))
    check("存在 pre-v14 迁移备份", any("pre-v14" in f for f in backups), backups[-3:])
    sys.path.insert(0, ROOT)
    import hubkit
    check("hubkit 版本与 health 同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)

    created_wf = []

    # ---- 1. 只读视图：workflow_kpi / artifact_summary ----
    st, r = call("GET", "/api/views")
    vids = [v.get("view_id") for v in (r.get("views") or [])]
    check("GET /api/views 200", st == 200 and bool(vids), (st, r.get("error")))
    check("默认视图含 workflow_kpi", "workflow_kpi" in vids, vids)
    check("默认视图含 artifact_summary", "artifact_summary" in vids, vids)
    st, r = call("POST", "/api/views/workflow_kpi/refresh", {})
    snap = (r.get("view") or {}).get("snapshot") or {}
    payload = snap.get("payload") or {}
    s3 = payload.get("summary") or {}
    check("刷新 workflow_kpi 200", st == 200 and r.get("ok"), (st, r.get("error")))
    check("workflow_kpi 快照为 table", payload.get("kind") == "table" and bool(payload.get("columns")), payload.get("kind"))
    check("workflow_kpi summary 含模板数/任务数/成功率/平均耗时/等待审批",
          all(k in s3 for k in ("template_count", "job_count", "success_rate",
                                "avg_duration_sec", "waiting_approval")), s3)
    st, r = call("POST", "/api/views/artifact_summary/refresh", {})
    ap = ((r.get("view") or {}).get("snapshot") or {}).get("payload") or {}
    check("刷新 artifact_summary 200", st == 200 and r.get("ok"), (st, r.get("error")))
    check("artifact_summary 快照为 table 且含 artifact_count",
          ap.get("kind") == "table" and "artifact_count" in (ap.get("summary") or {}), ap.get("summary"))

    # ---- 2. DAG：变量引用推导依赖 ----
    tpl = {
        "name": "P7-4 DAG 验收", "category": "验收",
        "inputs": [{"name": "x", "label": "输入", "type": "text", "required": True}],
        "steps": [
            {"step_type": "builtin", "action": "render_template_text", "alias": "draft",
             "action_args": {"kind": "support_draft", "ticket": "{{x}}"}},
            {"step_type": "builtin", "action": "render_template_text", "alias": "summary",
             "action_args": {"kind": "ops_rca", "topic": "{{steps.draft.output}}"}},
            {"step_type": "builtin", "action": "render_template_text", "alias": "final",
             "action_args": {"kind": "support_draft", "ticket": "{{prev}} / {{steps.s1.artifact}}"}},
        ],
    }
    st, r = call("POST", "/api/workflows", tpl)
    wid = (r.get("workflow") or {}).get("id")
    created_wf.append(wid)
    check("创建 DAG 模板", st == 200 and bool(wid), (st, r.get("error")))
    st, r = call("POST", "/api/workflows/%s/instantiate" % wid,
                 {"inputs": {"x": "DAG 输入"}, "mode": "job", "confirm": True})
    jid = (r.get("job") or {}).get("id")
    job = wait_job(jid) if jid else {}
    check("DAG 任务执行成功", st == 200 and job.get("status") == "success",
          (st, job.get("status"), job.get("error"), r.get("error")))
    st, r = call("GET", "/api/jobs/%s/workspace" % jid)
    ws = r.get("workspace") or {}
    dag = ws.get("dag") or {}
    nodes = dag.get("nodes") or []
    edges = dag.get("edges") or []
    steps = ws.get("steps") or []
    check("workspace 返回 dag", st == 200 and len(nodes) == 3, (st, len(nodes)))
    check("dag 节点含 id/label/status/depends_on",
          all(all(k in n for k in ("id", "label", "status", "depends_on")) for n in nodes), nodes[:1])
    check("dag 边数量 >= 3（s1→s2，s1/s2→s3）", len(edges) >= 3, edges)
    check("dag 边 from/to 指向存在节点",
          all(e.get("from") in [n["id"] for n in nodes] and e.get("to") in [n["id"] for n in nodes]
              for e in edges), edges)
    check("workspace steps 带 depends_on", steps and steps[0].get("depends_on") == []
          and 0 in (steps[1].get("depends_on") or []) and 1 in (steps[2].get("depends_on") or []),
          [x.get("depends_on") for x in steps])
    check("dag 节点状态为 success", all(n.get("status") == "success" for n in nodes),
          [n.get("status") for n in nodes])

    # ---- 3. bundle 导出 ----
    st, raw = call("GET", "/api/export/bundle")
    is_zip = st == 200 and isinstance(raw, bytes) and raw[:2] == b"PK"
    check("GET /api/export/bundle 返回 zip", is_zip, (st, type(raw).__name__))
    names, manifest, tpls, agents_meta, ovs, zh = [], {}, [], [], {}, {}
    if is_zip:
        zf = zipfile.ZipFile(io.BytesIO(raw))
        names = zf.namelist()
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        tpls = json.loads(zf.read("workflow_templates.json").decode("utf-8")).get("templates") or []
        agents_meta = json.loads(zf.read("custom_agents.json").decode("utf-8")).get("agents") or []
        ovs = json.loads(zf.read("overrides.json").decode("utf-8"))
        zh = json.loads(zf.read("descriptions_zh.json").decode("utf-8"))
    allowed = {"manifest.json", "README.md", "workflow_templates.json", "custom_agents.json",
               "overrides.json", "descriptions_zh.json"}
    check("bundle 只含白名单文件", set(names) == allowed, names)
    check("bundle manifest 标识正确", manifest.get("kind") == "agent-hub-bundle"
          and manifest.get("schema") == 1, manifest.get("kind"))
    check("bundle 不含 settings.json / hub.db / 日志", not any(
        n.endswith("settings.json") or n.endswith(".db") or "log" in n for n in names), names)
    check("bundle 含已创建模板", any(t.get("id") == wid for t in tpls), [t.get("id") for t in tpls])
    check("bundle custom_agents 为元数据数组", isinstance(agents_meta, list), type(agents_meta).__name__)
    check("bundle overrides/descriptions 为对象", isinstance(ovs, dict) and isinstance(zh, dict), (type(ovs), type(zh)))
    raw_text = b"".join([raw]) if is_zip else b""
    check("bundle 文本不含 sk- 明文 Key", b"sk-" not in raw_text or
          not re.search(rb"sk-[A-Za-z0-9]{10,}", raw_text), "redacted")

    # ---- 4. bundle 导入 & 安全校验 ----
    st, r = call("POST", "/api/import/bundle", {"bundle_base64": base64.b64encode(raw).decode("ascii"),
                                                "force": False})
    check("JSON base64 导入 200", st == 200 and r.get("ok"), (st, r.get("error")))
    check("默认冲突跳过已存在模板", wid in ((r.get("workflow_templates") or {}).get("skipped") or [])
          and wid not in ((r.get("workflow_templates") or {}).get("imported") or []),
          r.get("workflow_templates"))
    st, r = call("POST", "/api/import/bundle", {"bundle_base64": base64.b64encode(raw).decode("ascii"),
                                                "force": True})
    check("force=true 覆盖导入成功", st == 200 and wid in ((r.get("workflow_templates") or {}).get("imported") or []),
          (st, r.get("workflow_templates"), r.get("error")))
    st, r = call("POST", "/api/import/bundle", raw_body=raw, ctype="application/zip")
    check("原始 zip 二进制导入 200", st == 200 and r.get("ok"), (st, r.get("error")))
    bad_buf = io.BytesIO()
    with zipfile.ZipFile(bad_buf, "w") as zf:
        zf.writestr("../evil.json", "{}")
    st, r = call("POST", "/api/import/bundle", raw_body=bad_buf.getvalue(), ctype="application/zip")
    check("路径穿越 zip 返回 400", st == 400, (st, str(r)[:120]))
    bad2 = io.BytesIO()
    with zipfile.ZipFile(bad2, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"kind": "agent-hub-bundle", "schema": 1}))
        zf.writestr("settings.json", "{}")
    st, r = call("POST", "/api/import/bundle", raw_body=bad2.getvalue(), ctype="application/zip")
    check("包含 settings.json 的 zip 返回 400", st == 400, (st, str(r)[:120]))
    st, r = call("POST", "/api/import/bundle", {"bundle_base64": "bm90LWEtemlw"})
    check("非法 zip 返回 400", st == 400, (st, str(r)[:120]))

    # ---- 5. 清理策略：默认 dry-run、apply 真删、保护 pinned/活动/审批中 ----
    # 准备一个已归档测试任务，并把 archived_at / 产物 mtime 调旧
    jid2 = jid
    st, r = call("PATCH", "/api/jobs/" + jid2, {"archived": True})
    check("测试任务归档成功", st == 200, (st, r.get("error")))
    con = sqlite3.connect(DB, timeout=10)
    con.execute("UPDATE jobs SET archived_at=? WHERE id=?", ("2020-01-01 00:00:00", jid2))
    con.commit()
    con.close()
    run_dir = os.path.join(ROOT, "data", "runs", jid2)
    old_ts = time.time() - 86400 * 60
    if os.path.isdir(run_dir):
        for root, _d, files in os.walk(run_dir):
            for fn in files:
                try:
                    os.utime(os.path.join(root, fn), (old_ts, old_ts))
                except OSError:
                    pass
    st, r = call("POST", "/api/maintenance/cleanup", {"max_age_days": 30})
    check("cleanup 默认 dry-run", st == 200 and r.get("dry_run") is True, (st, r.get("dry_run")))
    arch_ids = [x["id"] for x in ((r.get("archived_jobs") or {}).get("candidates") or [])]
    check("dry-run 列出已归档旧任务候选", jid2 in arch_ids, arch_ids[:5])
    check("dry-run 不删除任务", call("GET", "/api/jobs/" + jid2)[0] == 200, jid2)
    art_c = [(x.get("path") or "") for x in ((r.get("artifacts") or {}).get("candidates") or [])]
    check("dry-run 列出旧产物候选", any(jid2 in p for p in art_c), art_c[:5])
    check("cleanup 返回策略与保护字段", bool(r.get("policy")) and "protected" in r, r.get("policy"))
    st, r = call("POST", "/api/maintenance/cleanup", {"max_age_days": 30, "apply": True})
    check("apply=true 真删 200", st == 200 and r.get("dry_run") is False, (st, r.get("dry_run")))
    check("apply 删除已归档旧任务", jid2 in ((r.get("archived_jobs") or {}).get("deleted") or []),
          (r.get("archived_jobs") or {}).get("deleted"))
    check("apply 后旧任务 404", call("GET", "/api/jobs/" + jid2)[0] == 404, jid2)

    # pinned 任务保护：取一个 pinned 任务（若存在）确认不在候选
    st, r = call("GET", "/api/jobs/sidebar")
    pinned_ids = [x.get("id") for x in (r.get("pinned") or [])]
    st, r = call("POST", "/api/maintenance/cleanup", {"max_age_days": 1})
    prot = set(r.get("protected") or [])
    check("pinned 任务在保护集合中", all(pid in prot for pid in pinned_ids), (pinned_ids, sorted(prot)[:5]))
    arch_ids2 = [x["id"] for x in ((r.get("archived_jobs") or {}).get("candidates") or [])]
    check("清理候选不含保留任务", not any(pid in arch_ids2 for pid in pinned_ids), arch_ids2[:5])

    # ---- 6. 凭证与日志脱敏 ----
    settings_path = os.path.join(ROOT, "data", "settings.json")
    with open(settings_path, encoding="utf-8") as fh:
        settings_obj = json.load(fh)
    keys = (settings_obj.get("api_keys") or {})
    check("settings.api_keys 均为空或 dpapi: 前缀",
          all((not v) or str(v).startswith("dpapi:") for v in keys.values()), list(keys))
    check("settings.api_keys 无 sk- 明文",
          not any("sk-" in str(v) for v in keys.values()), "redacted")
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
    st, r = call("GET", "/api/decision-events?limit=20")
    check("决策事件响应无 sk- 明文", st == 200 and not re.search(r"sk-[A-Za-z0-9]{16,}", json.dumps(r)), "redacted")

    # ---- 清理本次创建的测试模板 ----
    for w in created_wf:
        if w:
            call("DELETE", "/api/workflows/" + w)

    print("\nP7-4 通过 %d / %d" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())