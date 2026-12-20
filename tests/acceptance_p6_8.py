# -*- coding: utf-8 -*-
"""P6-8 验收：真实联调修复入库与解释器一致性收口（v1.5.5）。

前置：python hub.py --port 8720（schema v10，version >= 1.5.5）
运行：python tests/acceptance_p6_8.py

覆盖：
1. health version >= 1.5.5、schema=10、env.python_exe_mismatch=false；
2. hubkit.__version__ 与 Server 头同源；
3. planner 配置启用、DeepSeek Flash、max_tokens>=8192；
4. 真实模型计划 c5b22f173d6e：source=model、degraded=false、3 步、无 degraded 事件；
5. streamlit ready 数 >0；serve 任务 a3821363ab60 端口 8601 且已停止；
6. README、最终验收汇总、06-final-handoff 已写当前版本 / P6-8；
7. health、plan、job 响应不含 `sk-` 明文。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL = [], []


def call(path, timeout=30):
    req = urllib.request.Request(BASE + path, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            try:
                data = json.loads(body.decode("utf-8", "replace"))
            except json.JSONDecodeError:
                data = {"raw": body.decode("utf-8", "replace")}
            return r.status, data, body, dict(r.headers)
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            data = json.loads(body.decode("utf-8", "replace"))
        except json.JSONDecodeError:
            data = {"raw": body.decode("utf-8", "replace")}
        return exc.code, data, body, dict(exc.headers)


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)))


def version_at_least(value, minimum=(1, 5, 5)):
    try:
        return tuple(int(x) for x in str(value).split(".")) >= minimum
    except (TypeError, ValueError):
        return False


def payload_of(plan):
    payload = plan.get("payload") or {}
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            payload = {}
    return payload if isinstance(payload, dict) else {}


def main() -> int:
    st, health, health_raw, headers = call("/api/health")
    check("health 200", st == 200, st)
    check("服务版本 >= 1.5.5", version_at_least(health.get("version")), health.get("version"))
    check("schema_version >= 10（v11 起兼容）", isinstance((health.get("db") or {}).get("schema_version"), int)
          and (health.get("db") or {}).get("schema_version") >= 10,
          health.get("db"))
    sys.path.insert(0, ROOT)
    import hubkit  # noqa: E402
    check("hubkit.__version__ 与服务同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)
    env = health.get("env") or {}
    check("health.env.python_exe_mismatch 存在且为布尔",
          isinstance(env.get("python_exe_mismatch"), bool), env)
    check("python_exe 与服务解释器一致", env.get("python_exe_mismatch") is False, env)
    current_version = str(health.get("version") or "")
    check("HTTP Server 头含当前版本", bool(current_version) and current_version in (headers.get("Server") or ""),
          headers.get("Server"))

    st, cfg, _, _ = call("/api/planner/config")
    p = cfg.get("planner") or cfg.get("config") or cfg
    check("planner 已启用", st == 200 and p.get("enabled") is True, (st, p.get("enabled")))
    check("planner 指向 DeepSeek 接口", p.get("profile_id") == "mp-07ee06b0",
          p.get("profile_id"))
    check("planner max_tokens >= 8192", int(p.get("max_tokens") or 0) >= 8192,
          p.get("max_tokens"))

    st, d, plan_raw, _ = call("/api/plans/c5b22f173d6e")
    plan = d.get("plan") or d
    body = payload_of(plan)
    check("真实计划 200", st == 200 and bool(plan), st)
    check("真实计划 source=model", plan.get("source") == "model", plan.get("source"))
    check("真实计划 degraded=false", body.get("degraded") is False, body.get("degraded"))
    check("真实计划 3 步", len(body.get("steps") or []) == 3,
          len(body.get("steps") or []))

    st, ev, _, _ = call("/api/decision-events?plan_id=c5b22f173d6e")
    events = ev.get("events") or ev.get("items") or []
    degraded = [e for e in events
                if "degrad" in str(e.get("kind", "")).lower()
                or "degrad" in str(e.get("payload", "")).lower()]
    check("真实计划无 degraded 事件", st == 200 and not degraded, (st, degraded))

    st, agents, _, _ = call("/api/agents?ready=1")
    ready = agents.get("agents") or []
    streamlit = [a for a in ready if a.get("kind") == "streamlit"]
    check("streamlit ready 数 > 0", st == 200 and len(streamlit) > 0,
          (st, len(streamlit)))

    st, jd, job_raw, _ = call("/api/jobs/a3821363ab60")
    job = jd.get("job") or jd
    steps = job.get("steps") or []
    step = steps[0] if steps else {}
    check("streamlit serve 任务已停止", st == 200 and step.get("status") == "stopped",
          (st, job.get("status"), step.get("status")))
    check("serve 端口 8601 且地址匹配",
          step.get("port") == 8601 and "8601" in str(step.get("url") or ""),
          (step.get("port"), step.get("url")))

    def read(path):
        return open(os.path.join(ROOT, path), encoding="utf-8").read()

    readme = read("README.md")
    fsum = read(os.path.join("docs", "最终验收汇总.md"))
    handoff = read(os.path.join("docs", "06-final-handoff.md"))
    check("README 写当前版本与 P6-8", current_version in readme and "P6-8" in readme, "")
    check("最终汇总写当前版本与 P6-8", current_version in fsum and "P6-8" in fsum, "")
    check("06-final-handoff 写当前版本与 P6-8", current_version in handoff and "P6-8" in handoff, "")
    check("健康/计划/任务响应无 sk- 明文",
          not any(b"sk-" in blob for blob in (health_raw, plan_raw, job_raw)), "")

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())
