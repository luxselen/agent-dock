# -*- coding: utf-8 -*-
"""验收脚本：服务型代理反复启停，检查端口泄漏 / 孤儿进程 / 状态收敛。"""
import json
import sys
import time
import urllib.error
import urllib.request

B = "http://127.0.0.1:8720"
AID = "advanced-llm-apps-llm-apps-with-memory-tutorials-ai-travel-agent-memory"
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 20

sys.stdout.reconfigure(encoding="utf-8")


def call(path, data=None):
    req = urllib.request.Request(B + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        return {"http": e.code, "body": e.read().decode()}


def wait_state(jid, want, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = call("/api/jobs/" + jid).get("job") or {}
        st = (j.get("steps") or [{}])[0]
        if st.get("status") in want and (st.get("url") or st.get("status") != "running"):
            return j
        time.sleep(0.4)
    return call("/api/jobs/" + jid).get("job") or {}


ok, leaks, slow = 0, [], []
for i in range(1, ROUNDS + 1):
    r = call("/api/jobs", {"name": "端口压测 #%d" % i, "prompt": "ping",
                           "steps": [{"agent_id": AID, "mode": "serve"}]})
    jid = r["job"]["id"]
    j = wait_state(jid, {"running", "failed", "stopped", "timeout"}, 75)
    st = (j.get("steps") or [{}])[0]
    port = st.get("port")
    if st.get("status") != "running" or not st.get("url"):
        print("轮次 %d 未就绪：%s / %s" % (i, st.get("status"), st.get("error")))
        call("/api/tasks/%s/cancel" % jid, {})
        continue
    c = call("/api/tasks/%s/cancel" % jid, {})
    j2 = wait_state(jid, {"stopped", "success", "failed", "timeout"}, 25)
    status = j2.get("status")
    health = call("/api/health")
    in_use = health["ports"]["in_use"]
    handles = health["runtime_handles"]
    if status == "stopped" and str(port) not in in_use and not handles:
        ok += 1
        print("轮次 %2d 端口 %s 就绪→停止，状态 %s，端口池干净" % (i, port, status))
    else:
        leaks.append({"round": i, "port": port, "status": status, "in_use": in_use, "handles": handles})
        print("轮次 %2d 异常：status=%s 端口占用=%s 句柄=%s" % (i, status, in_use, handles))

print("\n完成 %d/%d 轮无泄漏；异常 %s" % (ok, ROUNDS, leaks or "无"))
