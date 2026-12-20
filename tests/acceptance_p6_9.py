# -*- coding: utf-8 -*-
"""P6-9 验收：主操作防重复点击 + 治理非目标文档化（v1.5.5）。

前置：python hub.py --port 8720（schema v10，version >= 1.5.5）
运行：python tests/acceptance_p6_9.py

覆盖：
1. health version >= 1.5.5、schema=10、Server 头同源；
2. 前端静态资源 ?v=28，app.js 含 inFlight / withBusy / aria-busy / finally；
3. README 写明前端防重、跨客户端不保证幂等、不提供治理项；
4. docs/cognition/05 有「刻意不做的治理项」，06 有 D26；
5. 既有接口回归；
6. node --check web/app.js 通过。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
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
            body = r.read().decode("utf-8", "replace")
            try:
                data = json.loads(body)
            except json.JSONDecodeError:
                data = {"raw": body}
            return r.status, data, dict(r.headers)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            data = {"raw": body}
        return exc.code, data, dict(exc.headers)


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)))


def version_at_least(value, minimum=(1, 5, 5)):
    try:
        return tuple(int(x) for x in str(value).split(".")) >= minimum
    except (TypeError, ValueError):
        return False


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def main() -> int:
    st, health, headers = call("/api/health")
    check("health 200", st == 200, st)
    current = str(health.get("version") or "")
    check("服务版本 >= 1.5.5", version_at_least(current), current)
    check("schema_version >= 10（v11 起兼容）", isinstance((health.get("db") or {}).get("schema_version"), int)
          and (health.get("db") or {}).get("schema_version") >= 10,
          health.get("db"))
    sys.path.insert(0, ROOT)
    import hubkit  # noqa: E402
    check("hubkit.__version__ 与服务同口径", hubkit.__version__ == current, hubkit.__version__)
    check("HTTP Server 头含当前版本", bool(current) and current in (headers.get("Server") or ""),
          headers.get("Server"))

    index = read(os.path.join("web", "index.html"))
    app = read(os.path.join("web", "app.js"))
    versions = [int(v) for v in re.findall(r"\?v=(\d+)", index)]
    check("前端缓存键 >= 28（v1.6.0 起为 29）", bool(versions) and min(versions) >= 28, versions)
    check("app.js 有 inFlight Set", "const inFlight = new Set()" in app, "")
    check("app.js 有 withBusy 封装", "async function withBusy(" in app, "")
    check("app.js 请求结束在 finally 恢复", "finally" in app and "endAction(btn, active)" in app, "")
    check("app.js 设置 aria-busy", 'setAttribute("aria-busy", "true")' in app, "")
    check("app.js 覆盖生成/建任务/保存/停止", all(k in app for k in
          ("compose:generate", "compose:confirm", "dispatch:create", "cred:save",
           "settings:save", "agent:save:", "override:save:", "job:cancel:")), "")

    readme = read("README.md")
    flow = read(os.path.join("docs", "cognition", "05-flows-and-risks.md"))
    decision = read(os.path.join("docs", "cognition", "06-decisions.md"))
    fsum = read(os.path.join("docs", "最终验收汇总.md"))
    handoff = read(os.path.join("docs", "06-final-handoff.md"))
    check("README 版本与 health 同口径", current in readme, "")
    check("README 写明主操作前端防重", "防重复点击" in readme, "")
    check("README 写明跨客户端不保证幂等", "跨客户端/直接调 API 不保证幂等" in readme, "")
    check("README 写明不提供治理项", all(k in readme for k in ("MCP", "熔断", "分布式锁", "异步框架")), "")
    check("cognition 05 有刻意不做的治理项", "刻意不做的治理项" in flow, "")
    check("cognition 05 覆盖五类非目标", all(k in flow for k in
          ("MCP", "熔断", "分布式锁", "异步框架", "跨客户端")), "")
    check("cognition 06 有 D26", "D26" in decision and "只做前端主操作防重" in decision, "")
    check("最终汇总覆盖 P6-9", "P6-9" in fsum and current in fsum, "")
    check("06-final-handoff 覆盖 P6-9", "P6-9" in handoff and current in handoff, "")

    ok = True
    for path in ("/api/agents", "/api/jobs", "/api/credentials", "/api/model-profiles",
                 "/api/planner/config", "/api/overview", "/api/views", "/api/settings"):
        st2, _, _ = call(path)
        if st2 != 200:
            ok = False
            check("接口回归 " + path, False, st2)
    check("既有接口回归", ok, "")

    node = None
    try:
        node = subprocess.run(["node", "--check", os.path.join(ROOT, "web", "app.js")],
                              cwd=ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        check("node --check web/app.js", False, exc)
    else:
        check("node --check web/app.js", node.returncode == 0,
              (node.returncode, node.stderr[-300:]))

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())
