# -*- coding: utf-8 -*-
"""P6-5 验收：最终收口对齐（版本、归档口径、死常量、坏 JSON、凭证可观测、静态路径、LICENSE）。

前置：python hub.py --port 8720（schema v10，version >= 1.5.5；P6-5 原断言随版本升级为下限断言）
运行：python tests/acceptance_p6_5.py

覆盖任务书 3.1–3.7 与第 4 节 9 条：
1. schema 仍为 10，服务版本 >= 1.5.5，hubkit 版本同步；
2. overview 今日计数排除归档（软归档语义一致）；
3. 死常量 ARTIFACT_MIN 已移除；
4. POST 空 body 正常、坏 JSON 400；
5. /api/health 有 credentials.error 且正常为空，解密失败路径可观测；
6. 静态资源路径穿越 404、/app.js 与 /styles.css 200；
7. LICENSE 存在且为 MIT；
8. 既有接口回归（任务、代理、模型接口、凭证、视图、报告）；
9. 前端静态资源版本升级且 node --check 通过。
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
STAMP = time.strftime("%H%M%S")
PASS, FAIL = [], []
JOBS = []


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
                return r.status, json.loads(text)
            except json.JSONDecodeError:
                return r.status, {"raw": text}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(text)
        except json.JSONDecodeError:
            return exc.code, {"raw": text}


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
    return status, body


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)))


def version_at_least(value, minimum=(1, 5, 5)):
    try:
        return tuple(int(x) for x in str(value).split(".")) >= minimum
    except (TypeError, ValueError):
        return False


def today_total():
    return ((call("/api/overview")[1].get("overview") or {}).get("jobs") or {}).get("today_total")


def main() -> int:
    # ---- 1：版本与 schema ----
    st, health = call("/api/health")
    check("health 200", st == 200, st)
    check("服务版本 >= 1.5.5", version_at_least(health.get("version")), health.get("version"))
    ver = (health.get("db") or {}).get("schema_version")
    check("schema_version >= 10（v11 起兼容）", isinstance(ver, int) and ver >= 10, ver)
    mig = health.get("migration") or {}
    check("迁移幂等（from==to==ver）", mig.get("from") == ver and mig.get("to") == ver, mig)
    sys.path.insert(0, ROOT)
    import hubkit  # noqa: E402
    check("hubkit.__version__ 与服务同口径", hubkit.__version__ == health.get("version"), hubkit.__version__)
    mods = {f[:-3] for f in os.listdir(os.path.join(ROOT, "hubkit"))
            if f.endswith(".py") and f != "__init__.py"}
    check("__all__ 覆盖全部模块", set(hubkit.__all__) == mods, (sorted(hubkit.__all__), sorted(mods)))

    # ---- 2：今日计数排除归档 ----
    b0 = today_total()
    st, created = call("/api/jobs", {"name": "P6-5 归档口径验收 %s" % STAMP,
                                     "prompt": "P6-5 验收：仅用于验证今日计数排除归档，跑完即归档",
                                     "steps": [{"agent_id": "hub-selfcheck", "mode": "run"}]})
    job = created.get("job") or {}
    jid = job.get("id")
    if jid:
        JOBS.append(jid)
    check("创建验收任务成功", st == 200 and bool(jid), (st, created))
    b1 = today_total()
    check("未归档时计入今日", b1 == b0 + 1, (b0, b1))
    st, pr = call("/api/jobs/%s" % jid, {"archived": True}, method="PATCH") if jid else (0, {})
    check("归档成功", st == 200 and (pr.get("job") or {}).get("archived_at"), (st, pr))
    b2 = today_total()
    check("归档后今日计数回落（与软归档语义一致）", b2 == b1 - 1 and b2 == b0, (b0, b1, b2))
    st, ov = call("/api/overview")
    check("overview 明确给出 today_total/success/failed 三个字段",
          {"today_total", "today_success", "today_failed"} <= set((ov.get("overview") or {}).get("jobs") or {}), "")

    # ---- 3：死常量已删 ----
    rep_src = open(os.path.join(ROOT, "hubkit", "reports.py"), encoding="utf-8").read()
    check("reports.py 不含 ARTIFACT_MIN", "ARTIFACT_MIN" not in rep_src, "")
    check("reports 模块无该属性", not hasattr(__import__("hubkit.reports", fromlist=["*"]), "ARTIFACT_MIN"), "")

    # ---- 4：坏 JSON 400，空 body 正常 ----
    st, r = call("/api/agents/refresh", raw="")
    check("空 body POST 正常", st == 200 and r.get("ok") is not False, (st, r))
    st, r = call("/api/jobs", raw="{bad json")
    check("坏 JSON 返回 400", st == 400, (st, r))
    check("坏 JSON 文案明确", "JSON" in str(r.get("error") or ""), r)
    st, r = call("/api/jobs", raw="[1,2,3]")
    check("非对象 JSON 返回 400", st == 400 and "对象" in str(r.get("error") or ""), (st, r))

    # ---- 5：credentials.error 可观测 ----
    cred = health.get("credentials") or {}
    check("health.credentials 有 error 字段", "error" in cred, cred)
    check("正常时 credentials.error 为空", cred.get("error") in (None, ""), cred)
    check("health 不含密文前缀", "dpapi:" not in json.dumps(health, ensure_ascii=False), "")
    probe = (
        "import base64,json,os,sys,tempfile\n"
        "sys.path.insert(0, %r)\n"
        "import hub\n"
        "d = tempfile.mkdtemp()\n"
        "p = os.path.join(d, 'settings.json')\n"
        "bad = 'dpapi:' + base64.b64encode(b'not-a-real-blob').decode()\n"
        "open(p, 'w', encoding='utf-8').write(json.dumps({'api_keys': {'X_API_KEY': bad}}))\n"
        "hub.SETTINGS_PATH = p\n"
        "s = hub.load_settings()\n"
        "print(json.dumps({'has_keys': bool(s.get('api_keys')), 'err': s.get('_credential_error')}, ensure_ascii=False))\n"
    ) % ROOT
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True,
                         cwd=ROOT, timeout=120)
    try:
        payload = json.loads((out.stdout or "").strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        payload = {}
    check("解密失败路径给出可读原因",
          bool(payload.get("err")) and not payload.get("has_keys"), (out.stdout, out.stderr[-400:]))
    check("错误原因不含密文", "dpapi:" not in str(payload.get("err") or ""), payload.get("err"))

    # ---- 6：静态路径加固 ----
    hub_src = open(os.path.join(ROOT, "hub.py"), encoding="utf-8").read()
    check("static 用 commonpath 判断归属", "os.path.commonpath" in hub_src, "")
    st, _ = call("/app.js")
    check("/app.js 200", st == 200, st)
    st, _ = call("/styles.css")
    check("/styles.css 200", st == 200, st)
    st, body = raw_get("/../hub.py")
    check("明文 ../ 穿越 404", st == 404, (st, body[:120]))
    st, _ = call("/..%2fhub.py")
    check("编码 ../ 穿越 404", st == 404, st)
    st, _ = call("/..%2fREADME.md")
    check("编码 ../ 读关键文件 404", st == 404, st)
    st, body = raw_get("/nonexistent-p65.js")
    check("不存在的静态资源 404 JSON", st == 404 and b"error" in body.lower(), (st, body[:120]))

    # ---- 7：LICENSE ----
    lic_path = os.path.join(ROOT, "LICENSE")
    lic = open(lic_path, encoding="utf-8").read() if os.path.exists(lic_path) else ""
    check("LICENSE 存在", bool(lic), lic_path)
    check("LICENSE 是 MIT", "MIT License" in lic and "Permission is hereby granted" in lic, "")
    check("LICENSE 年份 2026 与署名", "2026" in lic and "luxselen" in lic, "")

    # ---- 8：既有接口回归 ----
    paths = ["/api/jobs?limit=3", "/api/agents?limit=3", "/api/model-profiles", "/api/credentials",
             "/api/views", "/api/reports/summary", "/api/decision-events?limit=2",
             "/api/custom-agents", "/api/schedules", "/api/requirements?limit=3"]
    bad = [(p, call(p)[0]) for p in paths if call(p)[0] != 200]
    check("既有接口全部 200", not bad, bad)
    check("报告导出仍可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200, "")

    # ---- 9：前端版本与语法 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("静态资源版本 ≥25", bool(vers) and min(vers) >= 25, vers)
    node = shutil.which("node")
    if node:
        res = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")],
                             capture_output=True, text=True)
        check("node --check web/app.js", res.returncode == 0, (res.stderr or "")[:300])
    else:
        check("node --check（未装 node，跳过）", True, "skip")

    # ---- 文档口径 ----
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    check("README 版本与 health 同口径", str(health.get("version") or "") in readme, "")
    check("README 写明今日计数排除归档", "归档" in readme and "今日完成" in readme, "")
    check("README 写明 credentials.error", "credentials.error" in readme, "")
    check("README 验收命令含 P6-5", "acceptance_p6_5.py" in readme, "")
    check("README 提到 LICENSE", "LICENSE" in readme, "")
    handoff = os.path.join(ROOT, "docs", "06-final-handoff.md")
    check("存在 docs/06-final-handoff.md", os.path.exists(handoff), handoff)
    fsum = open(os.path.join(ROOT, "docs", "最终验收汇总.md"), encoding="utf-8").read()
    check("最终验收汇总覆盖 P6-5", "P6-5" in fsum and "1.5.1" in fsum, "")

    # ---- 打扫：取消并归档验收任务 ----
    if jid:
        call("/api/jobs/%s/cancel" % jid, {})
    left = [j for j in JOBS if not (call("/api/jobs/%s" % j)[1].get("job") or {}).get("archived_at")]
    check("验收任务已归档", not left, left)

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
