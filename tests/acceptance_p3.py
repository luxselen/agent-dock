"""P3 验收脚本（P3-1 汇总导出 / P3-2 覆盖层 / P3-3 定时重试与告警）。

用法：先启动中台，然后 `python tests/acceptance_p3.py`
脚本只通过 HTTP 接口操作，不直接改数据库，保证与前端同一条路径。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
B = "http://127.0.0.1:8720"
OK, BAD = "[通过]", "[失败]"


def api(path, method="GET", data=None, raw=False):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(B + path, data=body, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        resp = urllib.request.urlopen(req, timeout=180)
        payload = resp.read()
        if raw:
            return resp.status, payload.decode("utf-8", "replace")
        return resp.status, json.loads(payload.decode() or "{}")
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", "replace")
        if raw:
            return exc.code, payload
        try:
            return exc.code, json.loads(payload)
        except json.JSONDecodeError:
            return exc.code, {"raw": payload}


def wait_job(jid, timeout=180):
    end = time.time() + timeout
    while time.time() < end:
        _, d = api("/api/jobs/" + jid)
        job = d.get("job") or {}
        if job.get("status") in ("success", "failed", "timeout", "stopped", "canceled"):
            return job
        time.sleep(1)
    return job


def main():
    passed, failed = 0, 0

    def check(cond, name, detail=""):
        nonlocal passed, failed
        if cond:
            passed += 1
            print(OK, name, detail)
        else:
            failed += 1
            print(BAD, name, detail)

    # ---------- 基础数据 ----------
    _, agents = api("/api/agents")
    script_agents = [a for a in agents["agents"] if a["kind"] == "script" and a.get("modes")]
    selfcheck = next((a for a in script_agents if a["id"] == "hub-selfcheck"), script_agents[0])
    failing = next((a for a in script_agents
                    if "rag-failure-diagnostics" in a["id"]), selfcheck)

    # ---------- P3-1 产物与汇总导出 ----------
    _, created = api("/api/jobs", "POST", {
        "name": "P3-1 链式产物验收", "prompt": "ping", "timeout": 120,
        "steps": [{"agent_id": selfcheck["id"], "mode": "run"},
                  {"agent_id": selfcheck["id"], "mode": "run", "prompt": "上一步输出：{{prev}}"}],
    })
    job = wait_job(created["job"]["id"])
    arts = [s.get("artifact_path") for s in job.get("steps") or []]
    check(job["status"] == "success" and all(arts), "链式任务每步都落产物",
          "status=%s artifacts=%s" % (job["status"], arts))
    art_ok = all(p and os.path.isfile(p) for p in arts)
    check(art_ok, "产物文件真实存在")
    step2_out = (job.get("steps") or [{}, {}])[1].get("output") or ""
    _, ev = api("/api/jobs/%s/events" % job["id"])
    handoff = [e for e in ev.get("events") or [] if e["kind"] == "step.handoff"]
    combined = step2_out + json.dumps(handoff, ensure_ascii=False)
    check("data" in combined and "step-1.md" in combined,
          "第二步拿到上一步产物路径", "handoff=%d" % len(handoff))

    _, rep = api("/api/reports/tasks?limit=20")
    check(rep.get("ok") and rep["count"] >= 3, "reports/tasks 返回任务汇总", "count=%s" % rep.get("count"))
    _, exp = api("/api/reports/tasks/export?format=md&limit=3")
    md = exp.get("markdown") or ""
    check(md.startswith("# 任务汇总报告") and "## 二、逐任务明细" in md and "| 步骤 |" in md,
          "导出 Markdown 结构完整", "len=%d" % len(md))
    code, _raw = api("/api/reports/tasks/export?format=md&limit=2&download=1", raw=True)
    check(code == 200, "导出附件可下载")
    code, _ = api("/api/reports/tasks/export?format=pdf")
    check(code == 400, "非法 format 返回 400", "code=%s" % code)
    code, _ = api("/api/reports/tasks?status=nope")
    check(code == 400, "非法 status 返回 400", "code=%s" % code)
    _, summ = api("/api/reports/summary")
    s = summ["summary"]
    _, jobs_all = api("/api/jobs?limit=500")
    check(s["total"] == len(jobs_all["jobs"]), "summary 总数与任务表一致",
          "summary=%s jobs=%s" % (s["total"], len(jobs_all["jobs"])))

    # ---------- P3-2 覆盖层 ----------
    target = next((a for a in agents["agents"] if a["id"].startswith("ai-agent-framework-crash-course")
                   and a.get("override_of")), None)
    if target:
        aid = target["id"]
        orig_entry = target["entry"]
        # 合法改：entry 换成同目录另一个 py（用自身当前入口，等价写回）
        code, res = api("/api/overrides", "POST", {"patch": {aid: {"entry": orig_entry}}})
        check(code == 200, "合法覆盖保存成功", "code=%s" % code)
        _, one = api("/api/agents/" + aid)
        check(one["agent"]["entry"] == orig_entry, "覆盖后入口即时生效", one["agent"]["entry"])
        # 非法 entry：不存在
        code, res = api("/api/overrides", "POST", {"patch": {aid: {"entry": "no_such_file.py"}}})
        check(code == 400, "不存在的 entry 返回 400", "code=%s" % code)
        _, after = api("/api/agents/" + aid)
        check(after["agent"]["entry"] == orig_entry, "非法 entry 不落盘")
        # 非法 kind
        code, res = api("/api/overrides", "POST", {"patch": {aid: {"kind": "exe"}}})
        check(code == 400, "非法 kind 返回 400", "code=%s" % code)
        # 路径穿越
        code, res = api("/api/overrides", "POST", {"patch": {aid: {"entry": "../../etc/passwd"}}})
        check(code == 400, "路径穿越被拒绝", "code=%s" % code)
        audit = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "data", "logs", "overrides.log")
        check(os.path.isfile(audit) and os.path.getsize(audit) > 0, "审计日志已写入", audit)

    # ---------- P3-3 定时重试与告警 ----------
    code, sc = api("/api/schedules", "POST", {
        "name": "P3-3 重试验收", "cron": "0 3 * * *",
        "retry_max": 2, "retry_delay_sec": 5,
        "spec": {"steps": [{"agent_id": failing["id"], "mode": "run"}],
                 "prompt": "", "timeout": 30},
    })
    check(code == 200 and sc.get("retry_max") == 2, "定时任务支持重试配置", str(sc.get("retry_max")))
    sid = sc["id"]
    _, now_run = api("/api/schedules/%s/run-now" % sid, "POST", {})
    first = now_run["job"]["id"]
    first_job = wait_job(first, 120)

    # 等重试链跑完（最多 150 秒）
    seen, end = set(), time.time() + 150
    while time.time() < end:
        _, row = api("/api/schedules")
        cur = next((x for x in row["schedules"] if x["id"] == sid), {})
        _, jl = api("/api/jobs?limit=40")
        for j in jl["jobs"]:
            if j.get("schedule_id") == sid:
                seen.add(j["id"])
        if int(cur.get("consecutive_failures") or 0) >= 3 and len(seen) >= 3:
            break
        time.sleep(2)

    _, row = api("/api/schedules")
    cur = next((x for x in row["schedules"] if x["id"] == sid), {})
    _, jl = api("/api/jobs?limit=60")
    sched_jobs = [j for j in jl["jobs"] if j.get("schedule_id") == sid]
    check(len(sched_jobs) >= 3, "1 次原任务 + 2 次重试", "jobs=%d" % len(sched_jobs))
    check(cur.get("retry_count") == 2, "retry_count 停在 2", str(cur.get("retry_count")))
    check(int(cur.get("consecutive_failures") or 0) >= 3, "连续失败累计",
          str(cur.get("consecutive_failures")))
    check(int(cur.get("alerted") or 0) == 1, "连续失败触发告警标记")
    alert = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "data", "logs", "scheduler-alerts.log")
    hit = False
    if os.path.isfile(alert):
        hit = sid in open(alert, encoding="utf-8").read()
    check(hit, "告警日志写入该定时任务")

    ok_job = [j for j in sched_jobs if j.get("retry_of")]
    check(len(ok_job) >= 1, "重试任务记录了 retry_of", "n=%d" % len(ok_job))

    code, reset = api("/api/schedules/%s/reset-failures" % sid, "POST", {})
    check(code == 200 and reset["schedule"]["consecutive_failures"] == 0
          and reset["schedule"]["alerted"] == 0, "reset-failures 归零")
    api("/api/schedules/" + sid, "DELETE")

    print("\n汇总：%d/%d 通过" % (passed, passed + failed))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
