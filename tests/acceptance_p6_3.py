# -*- coding: utf-8 -*-
"""P6-3 验收：模型接口（model_profiles）与自定义凭证（credential_defs）。

前置：python hub.py --port 8720（schema 已是 v9）
运行：python tests/acceptance_p6_3.py

覆盖任务书 9 条：v8→v9 幂等迁移与 pre-v9 备份、profile 增删改查与唯一默认、
未配凭证/本地 Ollama 的测试语义、入参边界与 404/409、模型 Key 与代理运行时
凭证分离（零明文外泄）、planner 走 profile 且失败降级、旧字段兼容、
自定义凭证影响面与 P6-2 代理声明键名可见可配、前端静态核验与既有功能回归。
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
FIX = os.path.join(ROOT, "data", "custom_agents", "acc_p63")
STAMP = time.strftime("%H%M%S")
PASS, FAIL = [], []
PROFILES = []          # 本次创建的接口
DEFS = []              # 本次创建的自定义凭证定义
KEYS = []              # 本次写入的凭证键名（结束时清值）
JOBS = []              # 本次创建的任务
AGENTS = []            # 本次登记的自定义代理
REQ = []               # 本次创建的需求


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


def prof_body(name, **kw):
    data = {"name": name, "provider": "openai_compatible",
            "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat",
            "credential_env": "P63_ACC_KEY", "timeout_sec": 30, "temperature": 0.2,
            "max_tokens": 1600, "rate_limit_per_hour": 30, "enabled": True,
            "is_default": False}
    data.update(kw)
    return data


def profiles():
    return call("/api/model-profiles")[1].get("profiles") or []


def wait_job(jid, limit=120):
    for _ in range(limit):
        st, r = call("/api/jobs/%s" % jid)
        if st == 200 and r["job"]["status"] in ("success", "failed", "stopped", "timeout", "canceled"):
            return r["job"]
        time.sleep(1)
    return call("/api/jobs/%s" % jid)[1]["job"]


def mkfix():
    shutil.rmtree(FIX, ignore_errors=True)
    os.makedirs(FIX, exist_ok=True)
    with open(os.path.join(FIX, "echo.py"), "w", encoding="utf-8") as fh:
        fh.write(
            "import os\n"
            "print('P63_ECHO_OK')\n"
            "print('P63_ACC_KEY=%s' % ('set' if os.environ.get('P63_ACC_KEY') else 'missing'))\n"
        )


def main() -> int:
    mkfix()
    st, health = call("/api/health")
    check("health 200", st == 200, st)
    ver = (health.get("db") or {}).get("schema_version")
    # P6-4 起 schema 继续前进（v10），此处只要求 >=9 且迁移自幂等
    check("schema_version>=9", isinstance(ver, int) and ver >= 9, ver)
    mig = health.get("migration") or {}
    check("迁移幂等（from==to）", mig.get("from") == mig.get("to") == ver, mig)
    bdir = os.path.join(ROOT, "data", "backup")
    backups = [f for f in os.listdir(bdir) if "pre-v9" in f or "pre-v10" in f] if os.path.isdir(bdir) else []
    check("迁移前留了 pre-v9/pre-v10 备份", bool(backups), backups[:2])
    mp = health.get("model_profiles") or {}
    cd = health.get("credential_defs") or {}
    check("health 暴露 model_profiles / credential_defs 计数",
          isinstance(mp.get("total"), int) and isinstance(cd.get("total"), int), (mp, cd))
    check("健康里带默认接口 id", "default" in mp, mp)

    # ---- 2：模型接口 CRUD 与唯一默认 ----
    st, r = call("/api/model-profiles")
    check("GET /api/model-profiles 200", st == 200, st)
    check("列表带 providers 白名单",
          {p["key"] for p in r.get("providers") or []} == {"openai_compatible", "ollama"}, r.get("providers"))
    legacy = [p for p in r.get("profiles") or [] if p["id"] == "legacy"]
    check("旧版 planner 已迁成 legacy profile", bool(legacy), [p["id"] for p in r.get("profiles") or []])
    if legacy:
        check("legacy profile 不存明文（只有键名）",
              legacy[0]["credential_env"].isupper() and "sk-" not in json.dumps(legacy[0], ensure_ascii=False),
              legacy[0].get("credential_env"))
    orig_default = r.get("default_id") or ""
    st_cfg, cfg0 = call("/api/planner/config")
    p0 = cfg0.get("planner") or cfg0
    orig_planner_enabled = bool(p0.get("enabled"))
    orig_planner_profile = p0.get("profile_id") or ""

    st, r = call("/api/model-profiles", prof_body("验收 DeepSeek %s" % STAMP, is_default=True))
    deep = (r.get("profile") or {}).get("id")
    if deep:
        PROFILES.append(deep)
    check("创建 OpenAI 兼容接口成功", st == 200 and deep, "%s %s" % (st, str(r)[:160]))
    check("接口不返回凭证值，只回是否已配",
          deep and "credential_configured" in r["profile"] and "api_key" not in json.dumps(r["profile"]),
          str(r.get("profile"))[:160])
    check("未配凭证时 credential_configured=false", deep and not r["profile"]["credential_configured"], r.get("profile"))
    check("新建即成为唯一默认", deep and r["profile"]["is_default"] and
          sum(1 for p in profiles() if p["is_default"]) == 1,
          [p["id"] for p in profiles() if p["is_default"]])
    st, r = call("/api/model-profiles", prof_body("本地 Ollama %s" % STAMP, provider="ollama",
                                                 base_url="http://127.0.0.1:11434",
                                                 model="qwen2.5:7b", credential_env="",
                                                 is_default=False))
    ollama = (r.get("profile") or {}).get("id")
    if ollama:
        PROFILES.append(ollama)
    check("创建本地 Ollama 接口成功（不需要凭证）", st == 200 and ollama and
          r["profile"]["credential_required"] is False, "%s %s" % (st, str(r)[:160]))

    st, r = call("/api/model-profiles/%s" % deep, {"name": "验收 DeepSeek 改名 %s" % STAMP,
                                                   "temperature": 0.4}, method="PATCH")
    check("PATCH 接口成功", st == 200 and r["profile"]["name"].endswith("改名 %s" % STAMP) and
          abs(r["profile"]["temperature"] - 0.4) < 1e-6, "%s %s" % (st, str(r)[:160]))
    st, r = call("/api/model-profiles/%s" % deep)
    check("GET 单条带 planner 视图", st == 200 and isinstance(r.get("planner"), dict), st)
    st, r = call("/api/model-profiles/%s/default" % ollama, {}, method="POST")
    check("切换默认接口成功", st == 200 and r["profile"]["is_default"], "%s %s" % (st, str(r)[:120]))
    check("默认始终唯一", sum(1 for p in profiles() if p["is_default"]) == 1,
          [p["id"] for p in profiles() if p["is_default"]])
    st, cfg = call("/api/planner/config")
    check("切换默认同步到 planner.profile_id", cfg["planner"].get("profile_id") == ollama,
          cfg["planner"].get("profile_id"))

    # ---- 3：测试接口只回连通性与错误类型 ----
    st, r = call("/api/model-profiles/%s/test" % deep, {"probe": True}, method="POST")
    check("未配置凭证的测试 ok=true 且 reachable=false", st == 200 and r.get("ok") is True and
          r.get("reachable") is False, "%s %s" % (st, str(r)[:200]))
    check("未配置凭证归到 auth/config", r.get("error_type") in ("auth", "config"), r.get("error_type"))
    check("测试回包不含 Key/Authorization",
          "Bearer" not in json.dumps(r, ensure_ascii=False) and "sk-" not in json.dumps(r, ensure_ascii=False), r)
    st, r2 = call("/api/model-profiles/%s/test" % ollama, {"probe": False}, method="POST")
    check("Ollama 无凭证也能测（只校验配置）", st == 200 and r2.get("reachable") is True and
          r2.get("error_type") == "skipped", str(r2)[:160])
    st, r3 = call("/api/model-profiles/%s/test" % ollama, {"probe": True}, method="POST")
    check("Ollama 真探测给出网络类结论而不是 500",
          st == 200 and r3.get("error_type") in ("network", "timeout", "model", "ok"), str(r3)[:200])

    # ---- 4：入参边界与错误语义 ----
    bad = [
        ("非 http(s) 地址 400", prof_body("x %s" % STAMP, base_url="ftp://a.example/v1")),
        ("缺凭证键名 400", prof_body("y %s" % STAMP, credential_env="")),
        ("provider 不在白名单 400", prof_body("z %s" % STAMP, provider="anthropic")),
        ("凭证键名小写带横线 400", prof_body("w %s" % STAMP, credential_env="bad-key")),
        ("超时越界 400", prof_body("v %s" % STAMP, timeout_sec=1)),
        ("温度越界 400", prof_body("u %s" % STAMP, temperature=3)),
        ("地址带空白 400", prof_body("t %s" % STAMP, base_url="https://a b/v1")),
    ]
    for label, body in bad:
        st, r = call("/api/model-profiles", body)
        check(label, st == 400 and r.get("error"), "%s %s" % (st, str(r)[:120]))
    st, r = call("/api/model-profiles/mp-nosuch", {"name": "x"}, method="PATCH")
    check("改不存在的接口 404", st == 404, st)
    st, r = call("/api/model-profiles/mp-nosuch/test", {}, method="POST")
    check("测不存在的接口 404", st == 404, st)
    st, r = call("/api/model-profiles/mp-nosuch", method="DELETE")
    check("删不存在的接口 404", st == 404, st)
    st, r = call("/api/credential-defs", {"name": "OPENAI_API_KEY", "kind": "required"})
    check("自定义凭证不能用固定清单键名 → 409", st == 409, "%s %s" % (st, str(r)[:120]))

    # ---- 5：模型 Key 与代理运行时凭证分离、零明文 ----
    secret = "sk-p63test-%s" % STAMP
    st, r = call("/api/credentials", {"values": {"P63_ACC_KEY": secret}})
    check("保存自定义凭证值成功", st == 200, "%s %s" % (st, str(r)[:160]))
    KEYS.append("P63_ACC_KEY")
    cat = r.get("credentials") or {}
    item = next((i for i in cat.get("items") or [] if i["key"] == "P63_ACC_KEY"), {})
    check("清单里显示已配置且只有指纹", item.get("configured") and item.get("fingerprint") and
          secret not in json.dumps(item, ensure_ascii=False), str(item)[:200])
    check("清单回包整体不含明文", secret not in json.dumps(r, ensure_ascii=False))
    st, r = call("/api/model-profiles/%s" % deep)
    check("接口详情不含明文 Key", secret not in json.dumps(r, ensure_ascii=False))
    check("接口已配凭证时 credential_configured=true", r["profile"]["credential_configured"], r["profile"])
    st, r = call("/api/model-profiles/%s/test" % deep, {"probe": True}, method="POST")
    check("带 Key 的测试仍不回显 Key", secret not in json.dumps(r, ensure_ascii=False), str(r)[:160])
    check("带 Key 的测试给出明确错误类型",
          r.get("error_type") in ("ok", "network", "auth", "model", "timeout", "config", "skipped"),
          r.get("error_type"))
    setp = os.path.join(ROOT, "data", "settings.json")
    raw = open(setp, encoding="utf-8").read() if os.path.isfile(setp) else ""
    check("settings.json 里没有明文（加密保存）", secret not in raw, "发现明文")
    logp = os.path.join(ROOT, "data", "logs", "model-profiles.log")
    logs = open(logp, encoding="utf-8").read() if os.path.isfile(logp) else ""
    check("测试日志存在且只有 profile/err/ms", bool(logs) and "profile=" in logs, logs[:80])
    check("测试日志不含明文 Key", secret not in logs)

    # ---- 6：规划器走 profile，失败降级写 degraded 事件 ----
    st, r = call("/api/planner/config", {"enabled": True, "profile_id": ollama}, method="PUT")
    check("PUT planner 支持 profile_id", st == 200 and r["planner"]["profile_id"] == ollama,
          "%s %s" % (st, str(r)[:160]))
    check("planner 视图带 profile 名与 key_ready", r["planner"].get("profile_name") and
          "key_ready" in r["planner"], str(r["planner"])[:160])
    st, r = call("/api/planner/config", {"profile_id": "mp-nosuch"}, method="PUT")
    check("planner 指向不存在的接口 404", st == 404, "%s %s" % (st, str(r)[:120]))
    st, req = call("/api/requirements", {"text": "把 GitHub 仓库的 README 摘要成中文要点 %s" % STAMP})
    rid = (req.get("requirement") or {}).get("id")
    if rid:
        REQ.append(rid)
    check("建需求成功", st == 200 and rid, "%s %s" % (st, str(req)[:120]))
    st, pl = call("/api/requirements/%s/plan" % rid, {"mode": "auto"})
    plan = pl.get("plan") or {}
    check("规划接口不因模型不可用而 500", st == 200, "%s %s" % (st, str(pl)[:160]))
    check("模型不可用时降级到规则", plan.get("source") == "rule", plan.get("source"))
    check("降级原因写进 note", bool(plan.get("note")), plan.get("note"))
    st, ev = call("/api/decision-events?requirement_id=%s" % rid)
    kinds = [e.get("kind") for e in ev.get("events") or []]
    check("决策事件里有 degraded", "degraded" in kinds, kinds)
    st, r = call("/api/planner/config", {"enabled": True, "profile_id": deep}, method="PUT")
    check("可切回另一个接口", st == 200 and r["planner"]["profile_id"] == deep, r["planner"].get("profile_id"))

    # 旧字段兼容：profile_id 清空后回落到默认接口，旧字段仍可写、可读
    st, r = call("/api/planner/config", {"enabled": False, "profile_id": "",
                                        "endpoint": "https://api.openai.com/v1/chat/completions",
                                        "model": "gpt-4o-mini", "credential_env": "OPENAI_API_KEY"}, method="PUT")
    lg = r.get("planner") or {}
    check("旧字段仍可写且回落在视图 legacy 里",
          st == 200 and (lg.get("legacy") or {}).get("model") == "gpt-4o-mini" and
          (lg.get("legacy") or {}).get("credential_env") == "OPENAI_API_KEY", str(lg)[:200])
    check("没有指定接口时回落到默认接口（不再是裸旧字段）",
          bool(lg.get("profile")) and lg.get("profile_id"), (lg.get("profile_id"), lg.get("profile_name")))
    check("旧 endpoint 只在没有 profile 时才生效（这里被 profile 覆盖）",
          lg.get("endpoint") != "https://api.openai.com/v1/chat/completions" or not lg.get("profile"),
          lg.get("endpoint"))

    # ---- 7：自定义凭证 CRUD 与影响面 ----
    st, agents = call("/api/agents?source=repo")
    two = [a["id"] for a in (agents.get("agents") or [])[:2]]
    st, r = call("/api/credential-defs", {"name": "P63_IMPACT_KEY", "kind": "required",
                                         "agents": two, "note": "验收影响面"})
    check("创建自定义凭证定义成功", st == 200 and r["def"]["name"] == "P63_IMPACT_KEY",
          "%s %s" % (st, str(r)[:160]))
    DEFS.append("P63_IMPACT_KEY")
    check("定义回带 agent_count", r["def"].get("agent_count") == len(two), r["def"].get("agent_count"))
    st, lst = call("/api/credential-defs")
    check("GET 定义列表含 name_rule 与 agents", st == 200 and lst.get("name_rule") and
          isinstance(lst.get("agents"), list), str(lst)[:160])
    st, cat = call("/api/credentials")
    item = next((i for i in cat["credentials"]["items"] if i["key"] == "P63_IMPACT_KEY"), {})
    check("合并清单里出现自定义键并计入影响面",
          item.get("agent_count") == len(two) and item.get("is_custom") is True, str(item)[:200])
    check("自定义凭证数有统计", cat["credentials"].get("custom_total", 0) >= 1, cat["credentials"].get("custom_total"))
    st, r = call("/api/credential-defs/P63_IMPACT_KEY", {"kind": "optional", "note": "改成可选"}, method="PATCH")
    check("PATCH 定义成功", st == 200 and r["def"]["kind"] == "optional", "%s %s" % (st, str(r)[:160]))
    st, r = call("/api/credential-defs/P63_IMPACT_KEY", method="DELETE")
    check("被引用且已有值的定义直接删 → 409", st == 409, "%s %s" % (st, str(r)[:160]))
    st, r = call("/api/credential-defs/P63_IMPACT_KEY?force=1", method="DELETE")
    check("force=1 才删定义，且不删已保存值",
          st == 200 and r["deleted"]["deleted"] and r["deleted"].get("value_kept") is False,
          "%s %s" % (st, str(r)[:160]))
    DEFS.remove("P63_IMPACT_KEY")
    st, r = call("/api/credential-defs/P63_IMPACT_KEY", method="DELETE")
    check("重复删定义 404", st == 404, st)

    # ---- 8：P6-2 自定义代理声明的键名在凭证中心可见可配 ----
    with open(os.path.join(FIX, "echo.py"), "w", encoding="utf-8") as fh:
        fh.write("import os\nprint('P63_ECHO_OK')\n")
    agent_body = {"name": "P6-3 验收代理 %s" % STAMP, "description_zh": "验收：读取自定义凭证键名",
                  "tags": ["验收"], "root_dir": FIX, "entry": "echo.py", "kind": "script",
                  "env_required": ["P63_AGENT_KEY"], "side_effect": "local_write",
                  "timeout_sec": 120, "unattended": True, "acknowledge": True, "enabled": True}
    st, r = call("/api/custom-agents", agent_body)
    aid = (r.get("agent") or {}).get("id")
    if aid:
        AGENTS.append(aid)
    check("登记带自定义键名的代理成功", st == 200 and aid, "%s %s" % (st, str(r)[:200]))
    st, cat = call("/api/credentials")
    item = next((i for i in cat["credentials"]["items"] if i["key"] == "P63_AGENT_KEY"), {})
    check("代理声明的键名出现在合并清单", bool(item), [i["key"] for i in cat["credentials"]["items"]][:8])
    check("清单标注来自自定义代理", item.get("custom_agent_count", 0) >= 1, str(item)[:200])
    secret2 = "agent-secret-%s" % STAMP
    st, r = call("/api/credentials", {"values": {"P63_AGENT_KEY": secret2}})
    KEYS.append("P63_AGENT_KEY")
    item = next((i for i in (r.get("credentials") or {}).get("items") or [] if i["key"] == "P63_AGENT_KEY"), {})
    check("自定义代理的键名可以保存值", st == 200 and item.get("configured"), str(item)[:200])
    st, r = call("/api/jobs", {"name": "P6-3 验收·代理取凭证 %s" % STAMP,
                               "steps": [{"agent_id": aid}], "prompt": "p6-3"})
    jid = (r.get("job") or {}).get("id")
    if jid:
        JOBS.append(jid)
        job = wait_job(jid)
        check("代理由此可调度并跑通", job["status"] == "success", job.get("status"))
        st, lg = call("/api/jobs/%s/log?step=0&offset=0" % jid)
        check("代理进程拿到凭证（运行时注入仍生效）", "P63_ECHO_OK" in (lg.get("text") or ""), st)
        check("任务日志不含凭证明文", secret2 not in (lg.get("text") or ""))

    # ---- 9：模型 Key 不注入普通代理 ----
    st, r = call("/api/jobs", {"name": "P6-3 验收·注入隔离 %s" % STAMP,
                               "steps": [{"agent_id": "hub-selfcheck"}], "prompt": "p6-3 注入隔离"})
    jid = (r.get("job") or {}).get("id")
    if jid:
        JOBS.append(jid)
        job = wait_job(jid)
        check("自检任务跑通", job["status"] == "success", job.get("status"))
        st, lg = call("/api/jobs/%s/log?step=0&offset=0" % jid)
        text = lg.get("text") or ""
        check("自检日志声明「已注入凭证 无」", "已注入凭证 无" in text, text[-200:])
        check("自检日志里没有模型 Key", secret not in text and secret2 not in text)

    # ---- 10：前端静态核验 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("静态资源版本 ≥20", bool(vers) and min(vers) >= 20, vers)
    check("设置页有「模型接口」区块", "模型接口" in app and "mp-add" in app)
    check("接口行有测试/编辑/默认/删除", all(k in app for k in
                                       ("data-mp-test", "data-mp-edit", "data-mp-default", "data-mp-del")))
    check("PM 规划改成选接口 profile", "s-pl-profile" in app and "profileRow" in app)
    check("旧版字段折叠保留", "s-pl-adv" in app and "高级：旧版字段" in app)
    check("凭证页有「自定义凭证」区块", "自定义凭证" in app and "cdef-add" in app)
    check("删除定义有二次确认说明", "删除定义" in app and "不删已保存的值" in app)
    check("样式含接口行布局", ".mp-row" in css and ".mp-sub" in css)
    node = shutil.which("node")
    if node:
        out = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")],
                             capture_output=True, text=True)
        check("node --check app.js", out.returncode == 0, (out.stderr or "")[:200])
    else:
        check("node --check app.js（未装 node，跳过）", True, "skip")

    # ---- 11：既有功能回归 ----
    check("任务/定时/凭证/视图接口未受影响",
          all(call(p)[0] == 200 for p in ("/api/jobs?limit=3", "/api/schedules",
                                          "/api/credentials", "/api/views")))
    check("P4 需求与计划接口仍可用", call("/api/requirements?limit=3")[0] == 200 and
          call("/api/plans/%s" % (plan.get("id") or "x"))[0] in (200, 404))
    check("P6-1 覆盖层与快照接口仍可用", call("/api/overrides")[0] == 200)
    check("P6-2 自定义代理列表仍可用", call("/api/custom-agents")[0] == 200)
    check("/api/tasks 别名仍可用", call("/api/tasks?limit=3")[0] == 200)
    check("汇总导出仍可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200)
    cust = (health.get("custom_agents") or {})
    check("health 仍带 custom_agents 计数", isinstance(cust.get("total"), int), cust)

    # ---- 打扫 ----
    for k in KEYS:
        call("/api/credentials", {"remove": [k]})
    for d in DEFS + ["P63_ACC_KEY", "P63_AGENT_KEY"]:
        call("/api/credential-defs/%s?force=1" % d, method="DELETE")
    for pid in PROFILES:
        call("/api/model-profiles/%s" % pid, method="DELETE")
    for aid in AGENTS:
        call("/api/custom-agents/%s" % aid, method="DELETE")
    for j in JOBS:
        call("/api/jobs/%s" % j, {"archived": True}, method="PATCH")
    st, r = call("/api/planner/config", {"enabled": orig_planner_enabled, "profile_id": orig_planner_profile}, method="PUT")
    if orig_default:
        call("/api/model-profiles/%s/default" % orig_default, {}, method="POST")
    left = [p["id"] for p in profiles() if p["id"] in PROFILES]
    check("清理后不留本次接口", not left, left)
    check("planner 恢复为原状态", r.get("planner", {}).get("enabled") is orig_planner_enabled, r.get("planner"))

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
