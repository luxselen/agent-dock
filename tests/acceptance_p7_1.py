# -*- coding: utf-8 -*-
"""P7-1 验收：傻瓜式环境 / 依赖管理与批量安装（v1.6.0，schema v11）。

前置：python hub.py --port 8720（schema v11，version >= 1.6.0）。

覆盖：
1. health version/1.6.0、schema=11 幂等迁移与 pre-v11 备份、hubkit 版本同口径；
2. 设置新键默认值、/api/env/summary、/api/env/tasks、/api/agents/<id>/env；
3. 本地纯 Python wheel 夹具：自定义代理带 requirements.txt → 独立 venv 安装成功并可校验；
4. 同一代理重复建环境复用进行中任务；日志脱敏；
5. 批量安装：已就绪/无依赖跳过、未知代理报错、缺依赖创建；
6. 自动准备：POST /api/jobs → preparing + env_task_id → 环境就绪后自动执行成功；
7. 并发上限、取消、重试、中断重试接口、fix-env 路由错误语义；
8. 前端 ?v=29 与关键入口、node --check；
9. 文档与版本口径、响应/日志无 sk- 明文、settings.json 凭证仍 dpapi: 开头。
"""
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

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = time.strftime("%H%M%S")
FIX_BASE = os.path.join(ROOT, "data", "custom_agents", "acc_p71_%s" % STAMP)
PASS, FAIL = [], []
CREATED_AGENTS = []
TMP_DIRS = []


def call(path, body=None, method=None, timeout=90):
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


def version_tuple(v):
    try:
        return tuple(int(x) for x in str(v or "0").split(".")[:3])
    except ValueError:
        return (0, 0, 0)


def make_wheel(folder):
    os.makedirs(folder, exist_ok=True)
    whl = os.path.join(folder, "envfakepkg-0.1.0-py3-none-any.whl")
    with zipfile.ZipFile(whl, "w") as z:
        z.writestr("envfakepkg/__init__.py", "VALUE = 42\n")
        z.writestr("envfakepkg-0.1.0.dist-info/METADATA",
                   "Metadata-Version: 2.1\nName: envfakepkg\nVersion: 0.1.0\n")
        z.writestr("envfakepkg-0.1.0.dist-info/WHEEL",
                   "Wheel-Version: 1.0\nGenerator: acc-p71\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr("envfakepkg-0.1.0.dist-info/RECORD",
                   "envfakepkg/__init__.py,,\nenvfakepkg-0.1.0.dist-info/METADATA,,\n"
                   "envfakepkg-0.1.0.dist-info/WHEEL,,\nenvfakepkg-0.1.0.dist-info/RECORD,,\n")
    open(os.path.join(folder, "requirements.txt"), "w", encoding="utf-8").write(whl + "\n")
    open(os.path.join(folder, "echo.py"), "w", encoding="utf-8").write(
        "import os, sys\nprint('P71_ECHO_OK')\nopen('receipt.txt', 'w', encoding='utf-8').write('ok\\n')\n")
    return whl


def make_agent(tag, with_req=True):
    folder = os.path.join(FIX_BASE, tag)
    os.makedirs(folder, exist_ok=True)
    if with_req:
        make_wheel(folder)
    else:
        open(os.path.join(folder, "echo.py"), "w", encoding="utf-8").write("print('P71_PLAIN_OK')\n")
    TMP_DIRS.append(folder)
    payload = {"name": "P71环境验收-%s-%s" % (tag, STAMP), "description_zh": "P71 环境验收夹具",
               "tags": ["验收", "环境"], "root_dir": folder, "entry": "echo.py", "kind": "script",
               "side_effect": "local_write", "timeout_sec": 120, "unattended": True,
               "acknowledged": True, "enabled": True}
    st, r, _ = call("/api/custom-agents", payload)
    aid = (r.get("agent") or {}).get("id")
    if st == 200 and aid:
        CREATED_AGENTS.append(aid)
    return aid, folder


def wait_env_tid(tid, limit=120):
    task = None
    for _ in range(limit):
        st, r, _ = call("/api/env/tasks/%s" % tid)
        if st == 200:
            task = r.get("task") or {}
            if task.get("status") in ("success", "failed", "stopped", "interrupted"):
                return task
        time.sleep(1)
    return task or {}


def wait_job_tid(jid, limit=120):
    job = None
    for _ in range(limit):
        st, r, _ = call("/api/jobs/%s" % jid)
        if st == 200:
            job = r.get("job") or {}
            if job.get("status") in ("success", "failed", "stopped", "timeout", "canceled"):
                return job
        time.sleep(1)
    return job or {}


def main() -> int:
    # ---- 1：版本 / schema / 迁移 ----
    st, health, health_raw = call("/api/health")
    check("health 200", st == 200, st)
    check("服务版本 >= 1.6.0", version_tuple(health.get("version")) >= (1, 6, 0), health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema_version >= 11", isinstance(ver, int) and ver >= 11, ver)
    mig = health.get("migration") or {}
    check("迁移幂等（from==to==ver）", mig.get("from") == ver and mig.get("to") == ver, mig)
    bdir = os.path.join(ROOT, "data", "backup")
    backups = [f for f in os.listdir(bdir) if "pre-v11" in f] if os.path.isdir(bdir) else []
    check("迁移前留了 pre-v11 备份", bool(backups), backups[:2])
    sys.path.insert(0, ROOT)
    import hubkit  # noqa: E402
    check("hubkit.__version__ 与服务同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)

    # ---- 2：设置新键 / 摘要 / 列表 ----
    st, sr, _ = call("/api/settings")
    s = sr.get("settings") or {}
    check("settings 新键存在且类型正确",
          isinstance(s.get("auto_prepare_env"), bool)
          and isinstance(s.get("env_concurrency"), int) and 1 <= s.get("env_concurrency") <= 4
          and isinstance(s.get("env_timeout_sec"), int) and 30 <= s.get("env_timeout_sec") <= 7200
          and isinstance(s.get("pip_index_url"), str),
          {k: s.get(k) for k in ("auto_prepare_env", "env_concurrency", "env_timeout_sec", "pip_index_url")})
    st, sm, _ = call("/api/env/summary")
    summ = sm.get("summary") or {}
    check("/api/env/summary 返回计数",
          st == 200 and all(isinstance(summ.get(k), int) for k in
                            ("queued", "running", "success", "failed", "interrupted", "stopped", "active", "total")),
          summ)
    st, tl, tasks_raw = call("/api/env/tasks?limit=5")
    check("/api/env/tasks 返回任务列表与计数", st == 200 and isinstance(tl.get("tasks"), list) and isinstance(tl.get("summary"), dict), tl)
    check("health 带 env_tasks 摘要", isinstance(health.get("env_tasks"), dict) and "active" in health["env_tasks"])

    # ---- 3：夹具与单代理环境任务 ----
    aid_a, _ = make_agent("a")
    aid_b, _ = make_agent("b")
    check("登记夹具自定义代理 A/B", bool(aid_a) and bool(aid_b), (aid_a, aid_b))
    st, ag, _ = call("/api/agents?limit=500")
    hit = next((a for a in (ag.get("agents") or []) if a.get("id") == aid_a), {})
    check("代理列表带 env 摘要字段", isinstance(hit.get("env"), dict) and "needs_env" in hit["env"], hit.get("env"))
    st, ev, _ = call("/api/agents/%s/env" % aid_a)
    e = ev.get("env") or {}
    check("单代理环境详情：需建环境 + 识别包名",
          st == 200 and e.get("has_requirements") is True and e.get("needs_env") is True
          and e.get("mode") == "missing" and "envfakepkg" in (e.get("requirement_names") or []),
          {k: e.get(k) for k in ("has_requirements", "needs_env", "mode", "requirement_names")})
    st, t1, _ = call("/api/agents/%s/env" % aid_a, {})
    task_a = t1.get("task") or {}
    st2, t2, _ = call("/api/agents/%s/env" % aid_a, {})
    task_a2 = t2.get("task") or {}
    check("同代理重复请求复用进行中环境任务",
          st == 200 and bool(task_a.get("id")) and task_a2.get("id") == task_a.get("id") and task_a2.get("reused") is True,
          (task_a.get("id"), task_a2.get("id"), task_a2.get("reused")))
    done_a = wait_env_tid(task_a.get("id"))
    check("独立环境安装成功（success/done）",
          done_a.get("status") == "success" and done_a.get("stage") == "done"
          and done_a.get("progress_current") == done_a.get("progress_total") >= 1, done_a)
    st, lg, log_raw = call("/api/env/tasks/%s/log" % task_a.get("id"))
    check("环境日志可读且含完成标记", st == 200 and "已就绪" in (lg.get("text") or ""), (lg.get("text") or "")[-120:])
    st, ev2, _ = call("/api/agents/%s/env" % aid_a)
    e2 = ev2.get("env") or {}
    check("安装后代理环境就绪（mode=venv）",
          e2.get("ready") is True and e2.get("mode") == "venv" and e2.get("has_venv") is True,
          {k: e2.get(k) for k in ("ready", "mode", "has_venv", "venv_status")})

    # ---- 4：批量安装 ----
    st, br, _ = call("/api/env/tasks/batch", {"agent_ids": [aid_a, aid_b, "hub-selfcheck", "no-such-agent-%s" % STAMP]})
    items = br.get("items") or []
    by_id = {it.get("agent_id"): it for it in items}
    b_task = (by_id.get(aid_b) or {}).get("task") or {}
    check("批量安装：返回批次与计数",
          st == 200 and bool(br.get("batch_id")) and br.get("created") == 1 and br.get("skipped") == 2
          and br.get("errors") == 1, {k: br.get(k) for k in ("batch_id", "created", "reused", "skipped", "errors")})
    check("批量安装：已就绪/无依赖跳过、未知报错",
          (by_id.get(aid_a) or {}).get("action") == "skipped"
          and (by_id.get("hub-selfcheck") or {}).get("action") == "skipped"
          and (by_id.get("no-such-agent-%s" % STAMP) or {}).get("action") == "error",
          [(it.get("agent_id"), it.get("action")) for it in items])
    done_b = wait_env_tid(b_task.get("id"))
    check("批量安装任务成功", done_b.get("status") == "success" and done_b.get("batch_id") == br.get("batch_id"), done_b)
    st, by_batch, _ = call("/api/env/tasks?batch_id=%s" % br.get("batch_id"))
    check("按 batch_id 查询环境任务", st == 200 and len(by_batch.get("tasks") or []) == 1, by_batch.get("tasks"))

    # ---- 5：自动准备环境 ----
    aid_c, _ = make_agent("c")
    st, jr, _ = call("/api/jobs", {"name": "P71自动准备-%s" % STAMP, "prompt": "打印回执", "timeout": 120,
                                    "priority": 8, "steps": [{"agent_id": aid_c, "mode": "run"}]})
    job = jr.get("job") or {}
    jid = job.get("id")
    check("自动准备：建任务即 preparing 且带 env_task_id",
          st == 200 and job.get("status") == "preparing" and bool(job.get("env_task_id")), (job.get("status"), job.get("env_task_id")))
    st, ws, _ = call("/api/jobs/%s/workspace?events=20" % jid)
    w = ws.get("workspace") or {}
    check("任务工作区带 env_task 摘要", st == 200 and bool(w.get("env_task")) and w["env_task"].get("id") == job.get("env_task_id"),
          (w.get("env_task") or {}).get("id"))
    final = wait_job_tid(jid)
    st, ws2, _ = call("/api/jobs/%s/workspace?events=30" % jid)
    kinds = [e.get("kind") for e in ((ws2.get("workspace") or {}).get("events_tail") or [])]
    check("自动准备完成后任务自动执行成功",
          final.get("status") == "success" and "job.preparing" in kinds and "job.env_ready" in kinds,
          (final.get("status"), final.get("error_type"), kinds))

    # ---- 6：并发上限、取消、重试 ----
    call("/api/settings", {"env_concurrency": 1})
    aid_d, _ = make_agent("d")
    aid_e, _ = make_agent("e")
    st, bd, _ = call("/api/env/tasks/batch", {"agent_ids": [aid_d, aid_e]})
    tasks_d = {it.get("agent_id"): (it.get("task") or {}) for it in (bd.get("items") or [])}
    td, te = tasks_d.get(aid_d, {}), tasks_d.get(aid_e, {})
    time.sleep(0.6)
    st, act, _ = call("/api/env/tasks?status=running&limit=50")
    running_for_pair = [t for t in (act.get("tasks") or []) if t.get("agent_id") in (aid_d, aid_e)]
    check("并发上限=1：两个新任务同时最多 1 个在运行",
          st == 200 and len(running_for_pair) <= 1 and bool(td.get("id")) and bool(te.get("id")),
          len(running_for_pair))
    # 取消排队/运行中的任务
    cancel_ok = True
    for t in (td, te):
        stc, cr, _ = call("/api/env/tasks/%s/cancel" % t.get("id"), {})
        after = wait_env_tid(t.get("id"), limit=20)
        if stc != 200 or after.get("status") not in ("stopped", "success"):
            cancel_ok = False
    check("取消环境任务：排队/运行都可停止", cancel_ok, "")
    st, ev_e, _ = call("/api/agents/%s/env" % aid_e)
    last_e = (ev_e.get("env") or {}).get("last_task") or {}
    check("取消后任务终态为 stopped 且标记 canceled",
          last_e.get("status") in ("stopped", "success")
          and (last_e.get("status") != "stopped" or last_e.get("error_type") == "canceled"), last_e)
    st, rt, _ = call("/api/env/tasks/%s/retry" % last_e.get("id"), {})
    retry_task = rt.get("task") or {}
    check("重试环境任务：生成新任务或复用", st == 200 and bool(retry_task.get("id")), (st, rt))
    if retry_task.get("id") and retry_task.get("id") != last_e.get("id"):
        call("/api/env/tasks/%s/cancel" % retry_task.get("id"), {})
        wait_env_tid(retry_task.get("id"), limit=20)

    # ---- 7：其他路由语义 ----
    st, ri, _ = call("/api/env/tasks/retry-interrupted", {})
    check("重试中断任务接口可用", st == 200 and "count" in ri and isinstance(ri.get("items"), list), ri)
    st, nf, _ = call("/api/jobs/no-such-job-%s/fix-env" % STAMP, {})
    check("fix-env 未知任务返回 404", st == 404, st)
    st, fx, _ = call("/api/jobs/%s/fix-env" % jid, {})
    check("fix-env 无失败步骤返回 400", st == 400, (st, fx))
    st, nf2, _ = call("/api/env/tasks/no-such-task/log?offset=0")
    check("环境日志未知任务返回 404", st == 404, st)
    st, bad, _ = call("/api/env/tasks?status=bogus")
    check("环境任务非法状态返回 400", st == 400, (st, bad))

    # 恢复并发默认
    call("/api/settings", {"env_concurrency": 2})
    st, sr2, _ = call("/api/settings")
    check("设置 env_concurrency 已恢复为 2", (sr2.get("settings") or {}).get("env_concurrency") == 2,
          (sr2.get("settings") or {}).get("env_concurrency"))

    # ---- 8：前端与文档 ----
    index = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    versions = [int(v) for v in re.findall(r"\?v=(\d+)", index)]
    check("前端缓存键升到 29", bool(versions) and min(versions) >= 29, versions)
    check("app.js 含环境任务入口/批量/预检/补建",
          all(k in app for k in ("openEnvTasks", "/api/env/tasks/batch", "envPrecheckHtml",
                                 "补建环境并重跑", "openEnvLog", "s-envconc", "ENV_STATUS_CN", "auto_prepare_env")), "")
    check("app.js 任务工作区展示准备环境", "准备环境" in app and "env_task" in app, "")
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
    check("README 写当前版本与 schema v11/环境任务",
          cur in readme and ("v11" in readme or "schema v11" in readme.lower()) and "环境任务" in readme, "")
    check("最终汇总与 handoff 写当前版本与 P7-1",
          cur in fsum and "P7-1" in fsum and cur in handoff and "P7-1" in handoff, "")

    # ---- 9：脱敏与 settings.json ----
    blobs = [health_raw, tasks_raw, log_raw]
    st, _, ag_raw = call("/api/agents?limit=500")
    blobs.append(ag_raw)
    check("响应/日志无 sk- 明文", not any(re.search(r"sk-[A-Za-z0-9]{8,}", b or "") for b in blobs), "")
    spath = os.path.join(ROOT, "data", "settings.json")
    if os.path.isfile(spath):
        try:
            sdata = json.load(open(spath, encoding="utf-8"))
        except Exception:
            sdata = {}
        enc_ok, leak = True, False

        def walk(obj):
            nonlocal enc_ok, leak
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, str) and re.search(r"sk-[A-Za-z0-9]{8,}", v):
                        leak = True
                    walk(v)
            elif isinstance(obj, list):
                for x in obj:
                    walk(x)
            elif isinstance(obj, str):
                if re.search(r"sk-[A-Za-z0-9]{8,}", obj):
                    leak = True

        walk(sdata)
        ak = sdata.get("api_keys")
        if isinstance(ak, dict):
            for k, v in ak.items():
                if isinstance(v, str) and v and not v.startswith("dpapi:"):
                    enc_ok = False
        cred = sdata.get("credentials")
        if isinstance(cred, dict):
            for k, v in cred.items():
                if isinstance(v, str) and v and not v.startswith("dpapi:"):
                    enc_ok = False
        check("settings.json 凭证仍为 dpapi: 前缀且无明文", enc_ok and not leak, (enc_ok, leak))
    else:
        check("settings.json 存在", False, spath)

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


def cleanup():
    for aid in CREATED_AGENTS:
        try:
            call("/api/custom-agents/%s" % aid, method="DELETE")
        except Exception:
            pass
    shutil.rmtree(FIX_BASE, ignore_errors=True)


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        cleanup()
    raise SystemExit(rc)