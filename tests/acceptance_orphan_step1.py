# -*- coding: utf-8 -*-
"""验收：中台被强杀后重启，能清理上一次残留的服务进程与端口。"""
import json
import subprocess
import sys
import time
import urllib.request

B = "http://127.0.0.1:8720"
SERVE = "advanced-llm-apps-llm-apps-with-memory-tutorials-ai-travel-agent-memory"
sys.stdout.reconfigure(encoding="utf-8")


def call(path, data=None):
    req = urllib.request.Request(B + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        return {"http": e.code, "body": e.read().decode()}


j = call("/api/jobs", {"name": "孤儿清理验收", "prompt": "ping",
                       "steps": [{"agent_id": SERVE, "mode": "serve"}]})["job"]
t0 = time.time()
while time.time() - t0 < 90:
    d = call("/api/jobs/" + j["id"]).get("job") or {}
    st = (d.get("steps") or [{}])[0]
    if st.get("url"):
        break
    time.sleep(0.5)
port = st.get("port")
pid = st.get("pid")
print("服务已就绪：端口 %s，pid %s" % (port, pid))

handle = subprocess.run(["powershell", "-NoProfile", "-Command",
                         "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" |"
                         " Where-Object { $_.CommandLine -like '*hub.py*' } |"
                         " ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"],
                        capture_output=True, text=True)
print("已强杀中台（模拟崩溃），等待 2 秒")
time.sleep(2)
alive = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" |"
                        " Where-Object { $_.CommandLine -like '*streamlit*' } |"
                        " Measure-Object | Select-Object -ExpandProperty Count"],
                       capture_output=True, text=True).stdout.strip()
print("崩溃后仍存活的 streamlit 进程数：%s（预期 >=1，说明真的产生了孤儿）" % alive)
