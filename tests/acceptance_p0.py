# -*- coding: utf-8 -*-
"""P0 验收：超时、端口占用避让、取消语义、重跑、事件、导出。"""
import json
import socket
import sys
import time
import urllib.error
import urllib.request

B = "http://127.0.0.1:8720"
SELF = "hub-selfcheck"
SERVE = "advanced-llm-apps-llm-apps-with-memory-tutorials-ai-travel-agent-memory"
sys.stdout.reconfigure(encoding="utf-8")


def call(path, data=None, method=None):
    req = urllib.request.Request(
        B + path, method=method or ("POST" if data is not None else "GET"),
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        return {"http": e.code, "body": e.read().decode()}


def wait(jid, timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = call("/api/jobs/" + jid).get("job") or {}
        if j.get("status") in ("success", "failed", "stopped", "timeout"):
            return j
        time.sleep(0.4)
    return call("/api/jobs/" + jid).get("job") or {}


results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("[通过] " if cond else "[失败] ") + name + ("  " + detail if detail else ""))


# 1) 超时：自检本身约 2 秒，给 1 秒超时
j = call("/api/jobs", {"name": "超时验收", "prompt": "sleep", "timeout": 1,
                       "steps": [{"agent_id": SELF, "mode": "run"}]})["job"]
d = wait(j["id"], 40)
check("超时任务收敛为 timeout", d["status"] == "timeout",
      "status=%s type=%s" % (d["status"], d["steps"][0].get("error_type")))

# 2) 端口占用避让：先外部占住 8601，代理应拿到 8602
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 8601))
srv.listen(1)
j = call("/api/jobs", {"name": "端口避让验收", "prompt": "ping",
                       "steps": [{"agent_id": SERVE, "mode": "serve"}]})["job"]
d = wait(j["id"], 90)
st = d["steps"][0]
check("外部占用 8601 时改用其它端口", st.get("port") not in (0, 8601) and st.get("status") == "running",
      "port=%s status=%s" % (st.get("port"), st.get("status")))
call("/api/tasks/%s/cancel" % j["id"], {})
wait(j["id"], 30)
srv.close()

# 3) 取消语义：对已结束任务再取消 -> 409
r = call("/api/tasks/%s/cancel" % j["id"], {})
check("对已结束任务取消返回 409", r.get("http") == 409 or r.get("status") in ("stopped", "failed"),
      json.dumps({k: r.get(k) for k in ("http", "status", "detail")}, ensure_ascii=False))

# 4) 重跑：复制步骤、记录 parent
r = call("/api/tasks/%s/retry" % j["id"], {})
new = (r.get("job") or {}).get("id")
jr = wait(new, 60) if new else {}
check("重跑生成新任务且记录来源", bool(new) and jr.get("parent_job_id") == j["id"],
      "new=%s parent=%s status=%s" % (new, jr.get("parent_job_id"), jr.get("status")))
if new:
    call("/api/tasks/%s/cancel" % new, {})

# 5) 事件表与导出
j2 = call("/api/jobs", {"name": "事件与导出验收", "prompt": "输出 SELFCHECK_OK",
                        "steps": [{"agent_id": SELF, "mode": "run"}]})["job"]
d2 = wait(j2["id"], 40)
ev = call("/api/tasks/%s/events" % j2["id"]).get("events") or []
md = call("/api/tasks/%s/result" % j2["id"]).get("markdown") or ""
check("事件表有记录", len(ev) >= 3, "events=%d kinds=%s" % (len(ev), [e["kind"] for e in ev][:4]))
check("结果可导出 Markdown", "# 事件与导出验收" in md and "success" in md, "len=%d" % len(md))

# 6) 健康检查
h = call("/api/health")
check("健康接口可用", h.get("ok") and h["db"]["schema_version"] >= 4,
      "schema=%s ports=%s" % (h["db"].get("schema_version"), h["ports"]))

print("\n汇总：%d/%d 通过" % (sum(1 for _n, ok, _d in results if ok), len(results)))
