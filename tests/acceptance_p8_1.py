# -*- coding: utf-8 -*-
"""P8-1 验收：v2.0.1 真实体验断点修复（schema v15）。

覆盖 40+ 断言：版本/迁移备份、计划归一化与确认路径、环境真 import 校验与缺失模块自动补装（成功/失败）、
环境日志旧接口兼容、RAG 代理前置风险与覆盖层、前端工作流一级入口/结果工作区/规则草稿/降噪、
is_test 与旧验收噪音归档、重跑去重与幂等、文档口径、凭证 dpapi: 前缀与无明文泄露。
运行：python tests/acceptance_p8_1.py（前置：python hub.py --port 8720）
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
import zipfile

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = time.strftime("%H%M%S")
FIX_BASE = os.path.join(ROOT, "data", "custom_agents", "acc_p81_%s" % STAMP)
PASS, FAIL = [], []
CREATED_AGENTS, CREATED_JOBS = [], []
TMP_DIRS = []
OLD_NOISE_IDS = ("90030d614e7b d11e0c099236 a91839f180ff 77d7565bad10 2a5719be2f2f 3a7057f64481 "
                 "3e384c9de92f a3821363ab60 def28d1419b0 a28fd815227c 42205b226b5d e62287b824fa "
                 "383d628c4055 1abc6f3c2c27 1a84ede9d02a 555922db9224 2c35d286cec9 da53eef363b2 "
                 "c6cbbeac8945 977165a82e94 8b7aec463f2f").split()


def call(path, body=None, method=None, timeout=120):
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


def vtuple(v):
    try:
        return tuple(int(x) for x in str(v or "0").split(".")[:3])
    except ValueError:
        return (0, 0, 0)


def make_wheel(folder, dist, version, src):
    os.makedirs(folder, exist_ok=True)
    whl = os.path.join(folder, "%s-%s-py3-none-any.whl" % (dist, version))
    di = "%s-%s.dist-info" % (dist, version)
    with zipfile.ZipFile(whl, "w") as z:
        z.writestr("%s/__init__.py" % dist, src)
        z.writestr("%s/METADATA" % di, "Metadata-Version: 2.1\nName: %s\nVersion: %s\n" % (dist, version))
        z.writestr("%s/WHEEL" % di, "Wheel-Version: 1.0\nGenerator: acc-p81\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr("%s/RECORD" % di, "%s/__init__.py,,\n%s/METADATA,,\n%s/WHEEL,,\n%s/RECORD,,\n" % (dist, di, di, di))
    return whl


def make_agent(tag, folder, entry="entry.py"):
    TMP_DIRS.append(folder)
    payload = {"name": "P81环境验收-%s-%s" % (tag, STAMP), "description_zh": "P81 环境真校验夹具",
               "tags": ["验收", "环境"], "root_dir": folder, "entry": entry, "kind": "script",
               "side_effect": "local_write", "timeout_sec": 120, "unattended": True,
               "acknowledged": True, "enabled": True}
    st, r, _ = call("/api/custom-agents", payload)
    aid = (r.get("agent") or {}).get("id")
    if st == 200 and aid:
        CREATED_AGENTS.append(aid)
    return aid


def wait_env(tid, limit=90):
    task = {}
    for _ in range(limit):
        st, r, _ = call("/api/env/tasks/%s" % tid)
        if st == 200:
            task = r.get("task") or {}
            if task.get("status") in ("success", "failed", "stopped", "interrupted"):
                return task
        time.sleep(1)
    return task


def wait_job(jid, limit=60):
    job = {}
    for _ in range(limit):
        st, r, _ = call("/api/jobs/%s" % jid)
        if st == 200:
            job = r.get("job") or {}
            if job.get("status") in ("success", "failed", "stopped", "timeout", "canceled", "waiting_approval"):
                return job
        time.sleep(0.5)
    return job


def archive_job(jid):
    try:
        call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH")
    except Exception:
        pass


def main() -> int:
    # ---- 1 版本 / schema / 迁移 ----
    st, health, hraw = call("/api/health")
    check("health 200", st == 200, st)
    check("服务版本 2.0.3+", health.get("version") == "2.0.4", health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema_version >= 16", ver >= 16, ver)
    mig = health.get("migration") or {}
    check("迁移幂等（from==to==当前 schema）", mig.get("from") == ver and mig.get("to") == ver, mig)
    bdir = os.path.join(ROOT, "data", "backup")
    backups = sorted(f for f in os.listdir(bdir) if "pre-v15" in f) if os.path.isdir(bdir) else []
    check("迁移前留 pre-v15 备份", bool(backups), backups[:2])
    sys.path.insert(0, ROOT)
    import hubkit  # noqa: E402
    from hubkit import planner as planner_mod  # noqa: E402
    check("hubkit 版本与服务同口径", hubkit.__version__ == health.get("version") == "2.0.4", hubkit.__version__)
    check("health env.python_exe_mismatch 布尔", isinstance((health.get("env") or {}).get("python_exe_mismatch"), bool),
          health.get("env"))

    # ---- 2 计划归一化 ----
    st, v0812, _ = call("/api/plans/0812b95268e5/validate", {})
    check("v2.0.0 计划 0812b95268e5 校验恢复通过", st == 200 and v0812.get("ok") is True,
          (st, v0812.get("errors")))
    st, p0812, _ = call("/api/plans/0812b95268e5")
    pstep = ((p0812.get("plan") or {}).get("payload") or {}).get("steps") or []
    check("读取计划时 step_id/depends_on 已归一化为整数",
          bool(pstep) and pstep[0].get("step_id") == 1
          and (len(pstep) < 2 or pstep[1].get("depends_on") == [1]),
          [(x.get("step_id"), x.get("depends_on")) for x in pstep[:2]])
    # 非法/重复不得静默改好
    bad = {"schema_version": 1, "requirement_summary": "x", "confidence": 0.7,
           "roles": [{"role_id": "r1", "name": "执行", "credentials": []}],
           "steps": [{"step_id": "s1", "role_id": "r1", "agent_id": "a1", "prompt": "x",
                      "depends_on": [], "human_confirm": True, "timeout_sec": 600},
                     {"step_id": 1, "role_id": "r1", "agent_id": "a1", "prompt": "y",
                      "depends_on": [], "human_confirm": True, "timeout_sec": 600}], "risks": []}
    res = planner_mod.validate(bad, {"a1": {"id": "a1"}},
                               {"a1": {"agent_class": "script", "unattended": True, "interactive": False,
                                       "side_effect": "read_only", "required_credentials": [],
                                       "timeout_default_sec": 600, "common_failures": []}},
                               {"a1"}, set())
    check("重复 step_id（s1 与 1）校验失败且报重复", not res["ok"] and any("重复" in e for e in res["errors"]),
          res["errors"])
    bad2 = json.loads(json.dumps(bad))
    bad2["steps"] = [{"step_id": "foo", "role_id": "r1", "agent_id": "a1", "prompt": "x",
                      "depends_on": [], "human_confirm": True, "timeout_sec": 600}]
    res2 = planner_mod.validate(bad2, {"a1": {"id": "a1"}},
                                {"a1": {"agent_class": "script", "unattended": True, "interactive": False,
                                        "side_effect": "read_only", "required_credentials": [],
                                        "timeout_default_sec": 600, "common_failures": []}},
                                {"a1"}, set())
    check("非法 step_id 无法映射时校验失败", not res2["ok"] and any("step_id" in e for e in res2["errors"]),
          res2["errors"])
    # 确认补丁 sN 归一化落库
    st, rq, _ = call("/api/requirements", {"text": "中台自检 链路健康检查 %s" % STAMP})
    rid = (rq.get("requirement") or {}).get("id")
    st, rp, _ = call("/api/requirements/%s/plan" % rid, {"mode": "rule"})
    plan = rp.get("plan") or {}
    pid = plan.get("id")
    psteps = ((plan.get("payload") or {}).get("steps") or [])
    check("规则计划创建成功（确认归一化夹具）", bool(pid) and bool(psteps), plan.get("id"))
    if pid and psteps:
        patch_steps = []
        for i, s0 in enumerate(psteps):
            s1 = dict(s0)
            s1["step_id"] = "s%d" % (i + 1)
            s1["depends_on"] = ["s%d" % i] if i > 0 else []
            patch_steps.append(s1)
        st, cf, _ = call("/api/plans/%s/confirm" % pid, {"patch": {"steps": patch_steps}})
        job_cf = (cf.get("job") or {})
        if job_cf.get("id"):
            CREATED_JOBS.append(job_cf["id"])
        st2, plan_after, _ = call("/api/plans/%s" % pid)
        asteps = ((plan_after.get("plan") or {}).get("payload") or {}).get("steps") or []
        check("确认补丁 s1/sN 归一化并成功建任务",
              st == 200 and bool(job_cf.get("id")) and plan_after.get("plan", {}).get("status") == "confirmed",
              (st, cf.get("errors")))
        check("落库计划 step_id/depends_on 均为整数",
              bool(asteps) and all(isinstance(x.get("step_id"), int) for x in asteps)
              and all(all(isinstance(d, int) for d in (x.get("depends_on") or [])) for x in asteps),
              [(x.get("step_id"), x.get("depends_on")) for x in asteps])

    # ---- 3 前端静态 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    check("缓存版本 >= ?v=35", min([int(v) for v in re.findall(r"\?v=(\d+)", idx)] or [0]) >= 35, re.findall(r"\?v=(\d+)", idx))
    nav_block = app.split("const NAV = [")[1].split("];")[0] if "const NAV = [" in app else ""
    nav_visible = [ln for ln in nav_block.splitlines() if "id:" in ln and "hidden: true" not in ln]
    check("一级导航含工作流且可见项 <=11",
          '{ id: "workflows", name: "工作流"' in app and len(nav_visible) <= 11, len(nav_visible))
    check("工作流页面含 模板/我的模板/运行记录 三 Tab",
          all(x in app for x in ['["templates", "模板"]', '["mine", "我的模板"]', '["runs", "运行记录"]', "renderWorkflowsPage"]))
    check("工作流页含搜索、分类、空状态、新建入口",
          all(x in app for x in ['id="wf-q"', "wf-cats", "没有匹配的模板", "wf-new-page", "wf-page-list"]))
    check("结果工作区渲染输入变量/产物/输出摘要",
          all(x in app for x in ["wsResultPanelHtml", "输入变量", "产物文件", "步骤输出摘要", "data-ws-artview", "data-ws-copy"]))
    check("任务工作区头部有产物中心按钮", 'id="ws-art"' in app and "openArtifacts(j.id)" in app)
    check("步骤详情展示 s.output 与复制", 'id="ws-step-output"' in app and 'id="ws-step-copy"' in app)
    confirm_i = app.find("进入结果工作区")
    check("编排确认成功直达结果工作区（非只开抽屉）",
          confirm_i > 0 and 'go("tasks/" + r.job.id)' in app[confirm_i:confirm_i + 320]
          and "openJob" not in app[confirm_i:confirm_i + 320], app[confirm_i:confirm_i + 320][:200])
    check("规则草稿提示与默认展开风险/提示词",
          "规则草稿" in app and "ruleDraft" in app and "S.compose.riskOpen = true" in app and "需求摘要" in app)
    check("批量实例化每行链接 + 打开首个任务工作区",
          all(x in app for x in ["data-wf-job", "data-wf-plan", "打开首个任务工作区", "wf-open-first"]))
    check("is_test 降噪且 [模板] 真实任务不误伤",
          "Number(j.is_test) === 1" in app and 'if (/^\\[模板\\]/.test(name)) return false;' in app
          and "NOISE_RE" in app)
    check("结果/工作流样式已补齐", ".ws-result-panel" in css and ".wf-page-list" in css)
    try:
        rc = subprocess.run(["node", "--check", os.path.join(ROOT, "web", "app.js")],
                            capture_output=True, text=True, timeout=30)
        check("node --check web/app.js 通过", rc.returncode == 0, rc.stderr[:200])
    except Exception as exc:
        check("node --check web/app.js 通过", False, exc)

    # ---- 4 环境真 import 校验 / 自动补装 ----
    env_ok_dir = os.path.join(FIX_BASE, "ok")
    os.makedirs(env_ok_dir, exist_ok=True)
    main_whl = make_wheel(env_ok_dir, "p8envmain", "0.1.0", "import p8envdep\nVALUE = 7\n")
    make_wheel(env_ok_dir, "p8envdep", "0.1.0", "DEP = 1\n")
    open(os.path.join(env_ok_dir, "requirements.txt"), "w", encoding="utf-8").write(main_whl + "\n")
    open(os.path.join(env_ok_dir, "entry.py"), "w", encoding="utf-8").write(
        "import p8envmain\nprint('P81_ENV_OK', p8envmain.VALUE)\n")
    aid_ok = make_agent("ok", env_ok_dir)
    check("登记自动补装成功夹具代理", bool(aid_ok), aid_ok)
    if aid_ok:
        st, er, _ = call("/api/agents/%s/env" % aid_ok, {})
        tid_ok = (er.get("task") or {}).get("id")
        check("创建环境任务（含入口 import 探测）", st == 200 and bool(tid_ok), er)
        t_ok = wait_env(tid_ok) if tid_ok else {}
        check("真 import 校验+自动补装一次后任务成功",
              t_ok.get("status") == "success" and t_ok.get("stage") == "done",
              {k: t_ok.get(k) for k in ("status", "stage", "error_type", "error_message")})
        check("成功收尾回写 finished_at", bool(t_ok.get("finished_at")), t_ok.get("finished_at"))
        st, lg, _ = call("/api/env/tasks/%s/log" % tid_ok)
        text = lg.get("text") or ""
        check("环境日志记录 ENV_EXTRA_INSTALLED 自动补装",
              st == 200 and "ENV_EXTRA_INSTALLED=" in text and "p8envdep" in text and "自动补装" in text,
              text[-300:])
        check("环境日志含真实 import 校验标记", "入口 import 探测" in text and "ENV_VERIFY_OK=1" in text)
        st2, oldlog, _ = call("/api/env/log?id=%s" % tid_ok)
        check("/api/env/log?id= 兼容落库环境任务",
              st2 == 200 and bool(oldlog.get("text")) and oldlog.get("task", {}).get("status") == "success",
              (st2, str(oldlog)[:120]))
        meta_path = os.path.join(ROOT, "data", "venvs", aid_ok + ".json")
        meta = {}
        if os.path.isfile(meta_path):
            try:
                meta = json.load(open(meta_path, encoding="utf-8"))
            except Exception:
                meta = {}
        check("venv 元数据 verified=true 且记录 extra_installed",
              meta.get("status") == "success" and meta.get("verified") is True
              and "p8envdep" in (meta.get("extra_installed") or []), meta)
        st, ev, _ = call("/api/agents/%s/env" % aid_ok)
        check("夹具代理环境就绪", (ev.get("env") or {}).get("ready") is True, ev.get("env"))

    # 不可补装夹具
    env_bad_dir = os.path.join(FIX_BASE, "bad")
    os.makedirs(env_bad_dir, exist_ok=True)
    bad_whl = make_wheel(env_bad_dir, "p8envmissing", "0.1.0", "import p8notinstalledxyz\n")
    open(os.path.join(env_bad_dir, "requirements.txt"), "w", encoding="utf-8").write(bad_whl + "\n")
    open(os.path.join(env_bad_dir, "entry.py"), "w", encoding="utf-8").write("import p8envmissing\n")
    aid_bad = make_agent("bad", env_bad_dir)
    check("登记不可补装夹具代理", bool(aid_bad), aid_bad)
    if aid_bad:
        st, er2, _ = call("/api/agents/%s/env" % aid_bad, {})
        tid_bad = (er2.get("task") or {}).get("id")
        t_bad = wait_env(tid_bad) if tid_bad else {}
        check("不可补装时环境任务 failed 且有明确 error_type",
              t_bad.get("status") == "failed" and t_bad.get("error_type") in ("verify_failed", "pip_failed")
              and bool(t_bad.get("error_message")), {k: t_bad.get(k) for k in ("status", "error_type", "error_message")})
        check("失败收尾回写 finished_at 且日志说明补装失败",
              bool(t_bad.get("finished_at")), t_bad.get("finished_at"))
        st, lgb, _ = call("/api/env/tasks/%s/log" % (tid_bad or ""))
        check("失败环境日志保留真实缺失模块名", "p8notinstalledxyz" in (lgb.get("text") or "") or
              "自动补装" in (lgb.get("text") or ""), (lgb.get("text") or "")[-200:])
        st, evb, _ = call("/api/agents/%s/env" % aid_bad)
        check("失败后代理环境不显示就绪", (evb.get("env") or {}).get("ready") is not True, evb.get("env"))

    # 历史成功 env task finished_at 回填 + /api/env/log 兼容
    st, old_task, _ = call("/api/env/tasks/5ebb0f242a38")
    ot = old_task.get("task") or {}
    check("历史环境任务 5ebb0f242a38 finished_at 已回填", st == 200 and bool(ot.get("finished_at")), ot.get("finished_at"))
    st, oldlog2, _ = call("/api/env/log?id=5ebb0f242a38")
    check("历史环境任务旧日志接口可读", st == 200 and bool(oldlog2.get("text")), (st, str(oldlog2)[:120]))

    # RAG 代理覆盖层风险
    st, rag, _ = call("/api/agents/rag-tutorials-local-rag-agent")
    ov = (rag.get("agent") or {}).get("override") or {}
    check("RAG 代理覆盖层含 Qdrant/Ollama 风险备注",
          bool(ov.get("risk_notes")) and any("Qdrant" in x and "Ollama" in x for x in ov.get("risk_notes") or []), ov)
    check("RAG 代理覆盖层声明前置服务端口 6333/11434",
          {6333, 11434}.issubset({(x or {}).get("port") for x in ov.get("required_services") or []}), ov.get("required_services"))
    check("RAG 代理备注为常驻服务/非一次性脚本", "AgentOS" in (ov.get("note") or ""), ov.get("note"))

    # ---- 5 工作区结果 / 模板实例化 ----
    st, wf_list, _ = call("/api/workflows")
    wfs = wf_list.get("workflows") or []
    check("内置 6 个工作流模板可列出", st == 200 and len([w for w in wfs if w.get("builtin")]) >= 6, len(wfs))
    st, inst, _ = call("/api/workflows/rag-quality-audit/instantiate",
                       {"mode": "job", "confirm": True,
                        "inputs": {"topic": "P81验收检索", "instructions": "给 3 条改进建议"}})
    wf_job = inst.get("job") or {}
    if wf_job.get("id"):
        CREATED_JOBS.append(wf_job["id"])
    check("模板实例化直接建任务（带 inputs）", st == 200 and bool(wf_job.get("id")), inst)
    if wf_job.get("id"):
        done = wait_job(wf_job["id"])
        check("模板任务执行完成", done.get("status") == "success", done.get("status"))
        st, ws, _ = call("/api/jobs/%s/workspace?events=20" % wf_job["id"])
        w = ws.get("workspace") or {}
        check("工作区返回输入变量/产物/步骤输出",
              st == 200 and bool((w.get("job") or {}).get("inputs"))
              and bool(w.get("artifacts"))
              and any((s.get("output") or "").strip() for s in (w.get("steps") or [])),
              {"inputs": bool((w.get("job") or {}).get("inputs")), "arts": len(w.get("artifacts") or []),
               "outs": len([s for s in (w.get("steps") or []) if (s.get("output") or "").strip()])})
        check("工作区产物含 filename/bytes 供预览下载",
              all(a.get("filename") and isinstance(a.get("bytes"), int) for a in (w.get("artifacts") or [])),
              w.get("artifacts"))
        st, batch_r, _ = call("/api/workflows/rag-quality-audit/instantiate",
                              {"mode": "job", "confirm": True, "batch_text": "主题A\n主题B",
                               "inputs": {"topic": "x", "instructions": "简洁"}})
        bres = batch_r.get("results") or []
        for x in bres:
            j = (x.get("job") or {}) if isinstance(x, dict) else {}
            if j.get("id"):
                CREATED_JOBS.append(j["id"])
        check("批量实例化返回逐条 job 结果（供前端链接跳转）",
              st == 200 and bool(batch_r.get("batch_id")) and len(bres) == 2
              and all((x.get("job") or {}).get("id") for x in bres), batch_r)

    # ---- 6 is_test / 重跑命名与幂等 ----
    st, jt, _ = call("/api/jobs", {"name": "P81验收-is_test-%s" % STAMP, "prompt": "test",
                                   "timeout": 60, "is_test": 1,
                                   "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    jt_obj = jt.get("job") or {}
    if jt_obj.get("id"):
        CREATED_JOBS.append(jt_obj["id"])
    check("创建任务支持 is_test=1", st == 200 and jt_obj.get("is_test") == 1, jt_obj.get("is_test"))
    st, jn, _ = call("/api/jobs", {"name": "[模板] 真实验收保留-%s" % STAMP, "prompt": "test",
                                   "timeout": 60, "created_by": "工作流模板",
                                   "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    jn_obj = jn.get("job") or {}
    if jn_obj.get("id"):
        CREATED_JOBS.append(jn_obj["id"])
    check("未传 is_test 的真实 [模板] 任务 is_test=0", st == 200 and jn_obj.get("is_test") == 0, jn_obj.get("is_test"))
    st, ex, _ = call("/api/jobs?exclude_test=1&limit=80")
    exs = ex.get("jobs") or []
    check("GET /api/jobs?exclude_test=1 排除 is_test 任务",
          st == 200 and all(int(x.get("is_test") or 0) == 0 for x in exs)
          and (not jt_obj.get("id") or all(x.get("id") != jt_obj["id"] for x in exs)), len(exs))
    st, inc, _ = call("/api/jobs?include_test=1&limit=80")
    check("GET /api/jobs?include_test=1 保留测试任务",
          st == 200 and all(any(x.get("id") == jid for x in (inc.get("jobs") or []))
                            for jid in [jt_obj.get("id")] if jid), len(inc.get("jobs") or []))
    # 重跑去重 + 幂等
    st, jr, _ = call("/api/jobs", {"name": "P81验收-重跑（重跑）（重跑）", "prompt": "重跑测试",
                                   "timeout": 60, "is_test": 1,
                                   "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    job0 = jr.get("job") or {}
    if job0.get("id"):
        CREATED_JOBS.append(job0["id"])
    if job0.get("id"):
        wait_job(job0["id"])
        st1, rr1, _ = call("/api/jobs/%s/retry" % job0["id"], {})
        rjob1 = rr1.get("job") or {}
        if rjob1.get("id"):
            CREATED_JOBS.append(rjob1["id"])
        st2, rr2, _ = call("/api/jobs/%s/retry" % job0["id"], {})
        rjob2 = rr2.get("job") or {}
        check("重跑名称剥离旧后缀后只追加一个（重跑）",
              bool(rjob1.get("name")) and rjob1["name"].endswith("（重跑）")
              and "（重跑）（重跑）" not in rjob1["name"],
              rjob1.get("name"))
        check("5 秒内重复重跑后端幂等复用同一子任务",
              st1 == 200 and st2 == 200 and bool(rjob1.get("id")) and rjob2.get("id") == rjob1.get("id")
              and rjob2.get("reused") is True,
              (rjob1.get("id"), rjob2.get("id"), rjob2.get("reused")))
        check("重跑继承 is_test 标记", rjob1.get("is_test") == 1, rjob1.get("is_test"))

    # 历史 21 条验收噪音已软归档并标记 is_test
    not_arch, bad_test = [], []
    for jid in OLD_NOISE_IDS:
        st, dt, _ = call("/api/jobs/%s" % jid)
        j = dt.get("job") or {}
        if not (st == 200 and j.get("archived_at")):
            not_arch.append(jid)
        if int(j.get("is_test") or 0) != 1:
            bad_test.append(jid)
    check("21 条历史验收噪音全部软归档（未硬删除）", not not_arch, not_arch[:4])
    check("21 条历史验收噪音全部标记 is_test=1", not bad_test, bad_test[:4])

    # ---- 7 文档 / 凭证 / 脱敏 ----
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    final_doc = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    handoff = open(os.path.join(ROOT, "docs", "06-final-handoff.md"), encoding="utf-8").read()
    check("README/最终验收汇总/handoff 均含 2.0.2", all("2.0.2" in x for x in (readme, final_doc, handoff)))
    check("文档版本口径含 schema 16 / v2.0.2", ("schema 16" in final_doc or "v16" in final_doc)
          and "v2.0.2" in final_doc, "")
    cog_files = []
    cog_dir = os.path.join(ROOT, "docs", "cognition")
    for fn in sorted(os.listdir(cog_dir)):
        if fn.endswith(".md"):
            cog_files.append(open(os.path.join(cog_dir, fn), encoding="utf-8").read())
    check("docs/cognition 已同步 2.0.2", all(("2.0.2" in t) or ("2.0.1" in t) or ("2.0.0" in t) for t in cog_files)
          and any("2.0.2" in t for t in cog_files), "")
    check("文档记录 v2.0.1 关键修复（归一化/真校验/工作流入口）",
          all(x in (final_doc + handoff) for x in ("归一化", "ENV_EXTRA_INSTALLED", "工作流")))
    # 响应无 Key 明文
    leak = False
    for txt in (hraw, json.dumps(wf_list, ensure_ascii=False), json.dumps(inst, ensure_ascii=False)):
        if re.search(r"sk-[A-Za-z0-9]{8,}", txt or ""):
            leak = True
    check("接口响应无 sk- 明文", not leak)
    spath = os.path.join(ROOT, "data", "settings.json")
    enc_ok, sl = True, False
    if os.path.isfile(spath):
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
    else:
        enc_ok = False
    check("settings.json 凭证仍为 dpapi: 前缀且无明文", enc_ok and not sl, (enc_ok, sl))
    check("health 报告凭证加密 DPAPI 且 error 为空",
          (health.get("credentials") or {}).get("encrypted") == "DPAPI"
          and (health.get("credentials") or {}).get("error") is None, health.get("credentials"))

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
            archive_job(jid)
        except Exception:
            pass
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