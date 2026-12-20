# -*- coding: utf-8 -*-
"""P6-6 验收：认知资产入库与 5 项一致性收口（v1.5.5）。

前置：python hub.py --port 8720（schema v10，version >= 1.5.5）
运行：python tests/acceptance_p6_6.py

覆盖任务书第 4 节 8 条：
1. /api/health.version >= 1.5.5，schema 仍为 10；
2. GET /api/agents/refresh 返回 405/400，POST 仍 200；
3. HTTP 响应头 Server 含当前版本；
4. README、最终汇总、06-final-handoff 不再出现「400 个」矛盾表述；
5. 启动中台.cmd 首行不是孤立 bat；
6. 既有接口回归（任务、代理、模型接口、凭证、视图、报告）；
7. 前端静态资源版本升级且 node --check 通过；
8. docs/cognition 11 个文件存在且被 Git 跟踪。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
HOST, PORT = "127.0.0.1", 8720
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL = [], []

COGNITION = [
    "00-project-overview.md", "01-architecture.md", "02-dependencies.md",
    "03-api-contracts.md", "04-data-models.md", "05-flows-and-risks.md",
    "06-decisions.md", "07-readme-gaps.md", "08-delta-vs-existing.md",
    "AGENTS.md", "README.md",
]


def call(path, body=None, method=None, raw=None, timeout=60):
    if raw is not None:
        data, ctype = raw.encode("utf-8"), "application/json; charset=utf-8"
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
                return r.status, json.loads(text), dict(r.headers)
            except json.JSONDecodeError:
                return r.status, {"raw": text}, dict(r.headers)
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(text), dict(exc.headers)
        except json.JSONDecodeError:
            return exc.code, {"raw": text}, dict(exc.headers)


def raw_get(path, timeout=10):
    """绕过 urllib 的路径归一化，原样把 path 发给服务。"""
    with socket.create_connection((HOST, PORT), timeout=timeout) as s:
        s.sendall(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nConnection: close\r\n\r\n"
                   % (path, HOST, PORT)).encode("latin-1"))
        buf = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    head, _, body = buf.partition(b"\r\n\r\n")
    status = int(head.split(b" ")[1]) if head.startswith(b"HTTP/") else 0
    return status, head.decode("latin-1"), body


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)))


def version_at_least(value, minimum=(1, 5, 5)):
    try:
        return tuple(int(x) for x in str(value).split(".")) >= minimum
    except (TypeError, ValueError):
        return False


def main() -> int:
    # ---- 1：版本与 schema ----
    st, health, headers = call("/api/health")
    check("health 200", st == 200, st)
    check("服务版本 >= 1.5.5", version_at_least(health.get("version")), health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema_version >= 10（v11 起兼容）", isinstance(ver, int) and ver >= 10, ver)
    sys.path.insert(0, ROOT)
    import hubkit  # noqa: E402
    check("hubkit.__version__ 与服务同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)
    cred = health.get("credentials") or {}
    check("health.credentials.error 仍可观测", "error" in cred, cred)

    # ---- 2：GET refresh 不再空壳 ----
    st, r, _ = call("/api/agents/refresh")
    check("GET refresh 返回 405", st == 405, (st, r))
    check("GET refresh 文案指向 POST", "POST" in str(r.get("error") or ""), r)
    st, r, _ = call("/api/agents/refresh", {})
    check("POST refresh 仍 200", st == 200 and bool(r.get("ok")), (st, r))
    check("POST refresh 返回 count", isinstance(r.get("count"), int), r)

    # ---- 3：Server 头版本同源 ----
    server = headers.get("Server") or ""
    server_version = str(health.get("version") or "")
    check("HTTP Server 头含当前版本", bool(server_version) and server_version in server, server)
    check("HTTP Server 头不再写 1.0", "AgentHub/1.0" not in server, server)

    # ---- 4：端口口径与文档 ----
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    fsum = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    handoff = open(os.path.join(ROOT, "docs", "06-final-handoff.md"), encoding="utf-8").read()
    check("README 写 399 个与端口区间", "399 个" in readme and "8601–8999" in readme, "")
    check("README 不再写 400 个", "400 个" not in readme, "")
    check("最终汇总不再写 400 个", "400 个" not in fsum, "")
    check("06-final-handoff 不再写 400 个", "400 个" not in handoff, "")
    check("README 版本与 health 同口径", bool(server_version) and server_version in readme, "")
    check("最终汇总覆盖 P6-6 且版本同口径", "P6-6" in fsum and server_version in fsum, "")
    check("06-final-handoff 版本与 health 同口径", server_version in handoff, "")

    # ---- 5：启动脚本首行 ----
    cmd_path = os.path.join(ROOT, "启动中台.cmd")
    cmd_bytes = open(cmd_path, "rb").read()
    cmd_text = cmd_bytes.decode("utf-8-sig")
    first = cmd_text.splitlines()[0].strip() if cmd_text.splitlines() else ""
    check("启动中台.cmd 首行不是 bat", first.lower() != "bat", first)
    check("启动中台.cmd 首行是 cd /d", first.lower().startswith("cd /d "), first)
    check("启动中台.cmd 保留 CRLF", b"\r\n" in cmd_bytes, "")
    check("启动中台.cmd 无 BOM", not cmd_bytes.startswith(b"\xef\xbb\xbf"), cmd_bytes[:3])

    # ---- 6：既有接口回归 ----
    paths = ["/api/jobs?limit=3", "/api/agents?limit=3", "/api/model-profiles", "/api/credentials",
             "/api/views", "/api/reports/summary", "/api/decision-events?limit=2",
             "/api/custom-agents", "/api/schedules", "/api/requirements?limit=3"]
    bad = [(p, call(p)[0]) for p in paths if call(p)[0] != 200]
    check("既有接口全部 200", not bad, bad)
    check("报告导出仍可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200, "")

    # ---- 7：前端版本与语法 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("静态资源版本不低于 27", bool(vers) and min(vers) >= 27, vers)
    check("/app.js 200", call("/app.js")[0] == 200, "")
    check("/styles.css 200", call("/styles.css")[0] == 200, "")
    node = shutil.which("node")
    if node:
        res = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")],
                             capture_output=True, text=True)
        check("node --check web/app.js", res.returncode == 0, (res.stderr or "")[:300])
    else:
        check("node --check（未装 node，跳过）", True, "skip")

    # ---- 8：认知资产入库 ----
    missing = [n for n in COGNITION if not os.path.exists(os.path.join(ROOT, "docs", "cognition", n))]
    check("docs/cognition 11 个文件齐全", not missing, missing)
    git = shutil.which("git") or "git"
    res = subprocess.run([git, "-C", ROOT, "ls-files", "docs/cognition"],
                         capture_output=True, text=True)
    tracked = [x.strip().replace("docs/cognition/", "") for x in res.stdout.splitlines() if x.strip()]
    check("Git 跟踪 docs/cognition 11 个文件", res.returncode == 0 and len(tracked) == 11,
          (res.returncode, len(tracked), res.stderr[-300:]))
    check("Git 跟踪清单与文件清单一致", set(tracked) == set(COGNITION),
          (sorted(set(COGNITION) - set(tracked)), sorted(set(tracked) - set(COGNITION))))

    # ---- 9：源码口径（注释与单一版本源）----
    hub_src = open(os.path.join(ROOT, "hub.py"), encoding="utf-8").read()
    check("服务版本读 hubkit 单一来源", 'out["version"] = HUB_VERSION' in hub_src, "")
    check("Server 头复用同一来源", 'server_version = "AgentHub/" + HUB_VERSION' in hub_src, "")
    check("load_settings 注释说明降级语义", "降级为空 map" in hub_src and "credentials.error" in hub_src, "")

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
