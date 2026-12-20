# -*- coding: utf-8 -*-
"""任务汇总与报告导出：把散落在各步骤的产物聚成可读的 Markdown。

设计要点：
* 不依赖第三方库，也不 import hub.py（避免循环导入），所有数据库访问通过传入的 `q` 回调；
* 产物文件统一放在 `data/runs/<任务id>/`，命名 `step-<序号>.md`，步骤有输出就落文件；
* 报告里的输出统一脱敏（调用方传入 redact）。
"""
from __future__ import annotations

import os
import time

STATUS_CN = {
    "queued": "排队", "preparing": "准备", "running": "运行中", "success": "成功",
    "failed": "失败", "stopped": "已停止", "timeout": "超时", "canceled": "已取消",
    "skipped": "已跳过", "pending": "等待",
}

def ts_str(t) -> str:
    if not t:
        return "—"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(t)))


def write_artifact(run_dir: str, job_id: str, idx: int, text: str, title: str = "") -> str:
    """把步骤输出写成产物文件，返回绝对路径；写失败返回空串（不阻塞任务）。"""
    if not text:
        return ""
    path = os.path.join(run_dir, "step-%d.md" % (idx + 1))
    try:
        os.makedirs(run_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# 步骤 %d 产物%s\n\n任务：`%s`\n生成：%s\n\n---\n\n"
                     % (idx + 1, ("｜" + title) if title else "", job_id, ts_str(time.time())))
            fh.write(text)
        return path
    except OSError:
        return ""


def _where(since=None, until=None, status=None, agent_id=None, job_id=None, batch_id=None,
           template_id=None, include_test=True, include_archived=True):
    sql, args = [], []
    if since:
        sql.append("j.created_at>=?")
        args.append(float(since))
    if until:
        sql.append("j.created_at<=?")
        args.append(float(until))
    if status:
        sql.append("j.status=?")
        args.append(status)
    if agent_id:
        sql.append("EXISTS(SELECT 1 FROM steps s WHERE s.job_id=j.id AND s.agent_id=?)")
        args.append(agent_id)
    if job_id:
        sql.append("j.id=?")
        args.append(job_id)
    if batch_id:
        sql.append("j.batch_id=?")
        args.append(batch_id)
    if template_id:
        sql.append("j.template_id=?")
        args.append(template_id)
    if not include_test:
        sql.append("COALESCE(j.is_test,0)=0")
    if not include_archived:
        sql.append("(j.archived_at IS NULL OR j.archived_at='')")
    return (" WHERE " + " AND ".join(sql)) if sql else "", args


def _rows(cursor) -> list[dict]:
    """统一成 dict 行：调用方可能给 sqlite3.Row，也可能给已转好的 dict。"""
    return [dict(r) for r in cursor]


def list_tasks(q, since=None, until=None, status=None, agent_id=None, limit: int = 50,
               job_id=None, batch_id=None, template_id=None, include_test: bool = True,
               include_archived: bool = True) -> list[dict]:
    """任务汇总列表：一条任务一行，带步骤摘要与产物路径。

    导出报告可传 include_test=False / include_archived=False 去噪，并可按
    job_id / batch_id / template_id 限定汇总范围。
    """
    where, args = _where(since, until, status, agent_id, job_id, batch_id, template_id,
                         include_test, include_archived)
    limit = max(1, min(int(limit or 50), 500))
    jobs = _rows(q("SELECT * FROM jobs j%s ORDER BY j.created_at DESC LIMIT ?" % where, tuple(args) + (limit,)))
    out = []
    for job in jobs:
        steps = _rows(q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job["id"],)))
        arts = [s.get("artifact_path") for s in steps if s.get("artifact_path")]
        out.append({
            "id": job["id"], "name": job["name"], "status": job["status"],
            "status_cn": STATUS_CN.get(job["status"], job["status"]),
            "created_at": job["created_at"], "created_str": ts_str(job["created_at"]),
            "ended_at": job.get("ended_at"), "ended_str": ts_str(job.get("ended_at")),
            "duration": (job.get("ended_at") or time.time()) - (job.get("started_at") or job.get("created_at") or time.time()),
            "error_type": job.get("error_type"), "error": job.get("error"),
            "created_by": job.get("created_by"),
            "schedule_id": job.get("schedule_id"), "retry_of": job.get("retry_of"),
            "artifacts": arts,
            "steps": [{"idx": s["idx"], "agent_id": s["agent_id"], "agent_name": s.get("agent_name"),
                       "status": s["status"], "status_cn": STATUS_CN.get(s["status"], s["status"]),
                       "exit_code": s.get("exit_code"), "error_type": s.get("error_type"),
                       "error": s.get("error"), "url": s.get("url"),
                       "artifact_path": s.get("artifact_path"),
                       "output_len": len(s.get("output") or "")} for s in steps],
        })
    return out


def recent_days(q, days: int = 7) -> dict:
    """近 N 天成功/失败按天聚合（本地自然日）。成功率按「已出结果的任务」算。"""
    import datetime as _dt
    days = max(1, min(int(days or 7), 30))
    today = _dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    start = today - _dt.timedelta(days=days - 1)
    try:
        rows = q("SELECT created_at, status FROM jobs WHERE created_at>=?", (start.timestamp(),))
    except Exception:
        rows = []
    buckets = []
    index = {}
    for i in range(days):
        day = start + _dt.timedelta(days=i)
        item = {"date": day.strftime("%Y-%m-%d"), "label": day.strftime("%m-%d"),
                "weekday": "一二三四五六日"[day.weekday()],
                "total": 0, "success": 0, "failed": 0, "success_rate": 0.0}
        buckets.append(item)
        index[item["date"]] = item
    for r in rows:
        try:
            day = _dt.datetime.fromtimestamp(float(r["created_at"])).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            continue
        b = index.get(day)
        if not b:
            continue
        b["total"] += 1
        st = (r["status"] or "").lower()
        if st == "success":
            b["success"] += 1
        elif st in ("failed", "timeout"):
            b["failed"] += 1
    for b in buckets:
        done = b["success"] + b["failed"]
        b["success_rate"] = round(b["success"] / done * 100, 1) if done else 0.0
    total = sum(b["total"] for b in buckets)
    ok = sum(b["success"] for b in buckets)
    bad = sum(b["failed"] for b in buckets)
    return {"days": buckets, "window_days": days,
            "since": start.strftime("%Y-%m-%d"),
            "total": total, "success": ok, "failed": bad,
            "success_rate": round(ok / (ok + bad) * 100, 1) if (ok + bad) else 0.0}


def failure_counts(q, days: int = 7) -> dict:
    """失败口径（与 analyze_failures / export_report 对齐）：

    只统计最近 N 天内 failed/timeout 的业务任务，默认排除 is_test=1 与归档任务；
    canceled/stopped 单列，不计入失败次数。
    """
    days = max(1, min(int(days or 7), 30))
    since = time.time() - days * 86400
    base = ("FROM jobs j WHERE COALESCE(j.is_test,0)=0"
            " AND (j.archived_at IS NULL OR j.archived_at='') AND j.created_at>=?")
    by_type = [dict(r) for r in q(
        "SELECT j.error_type, COUNT(*) c " + base +
        " AND j.status IN ('failed','timeout') AND j.error_type IS NOT NULL AND j.error_type<>''"
        " GROUP BY j.error_type ORDER BY c DESC", (since,))]
    rows = q("SELECT COUNT(*) c " + base +
             " AND j.status IN ('failed','timeout')", (since,), one=True) or {}
    stopped = q("SELECT COUNT(*) c " + base +
                " AND j.status IN ('stopped','canceled')", (since,), one=True) or {}
    recent = q("SELECT j.id,j.name,j.status,j.error_type,j.error,j.created_at " + base +
               " AND j.status IN ('failed','timeout') ORDER BY j.created_at DESC LIMIT 8", (since,))
    return {
        "window_days": days,
        "since": since,
        "since_str": ts_str(since),
        "generated_at": ts_str(time.time()),
        "failed_count": int(rows.get("c") or 0),
        "by_error_type": by_type,
        "canceled_stopped": int(stopped.get("c") or 0),
        "recent": recent,
        "exclude_rule": "排除 is_test=1 与归档任务；canceled/stopped 单列，不计入失败",
    }


def summary(q, days: int | None = None, include_test: bool = True,
            include_archived: bool = True) -> dict:
    """按状态、按代理、按错误类型聚合。可选窗口与测试/归档口径。"""
    where, args = [], []
    if days:
        where.append("created_at>=?")
        args.append(time.time() - max(1, int(days)) * 86400)
    if not include_test:
        where.append("COALESCE(is_test,0)=0")
    if not include_archived:
        where.append("(archived_at IS NULL OR archived_at='')")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    by_status = {r["status"]: r["c"] for r in q(
        "SELECT status, COUNT(*) c FROM jobs" + clause + " GROUP BY status", tuple(args))}
    by_type = [dict(r) for r in q(
        "SELECT error_type, COUNT(*) c FROM jobs" + clause +
        (" AND" if where else " WHERE") +
        " error_type IS NOT NULL AND error_type<>''"
        " AND status IN ('failed','timeout') GROUP BY error_type ORDER BY c DESC", tuple(args))]
    by_agent = [dict(r) for r in q(
        "SELECT s.agent_id, s.agent_name, COUNT(*) c,"
        " SUM(CASE WHEN s.status='success' THEN 1 ELSE 0 END) ok"
        " FROM steps s JOIN jobs j ON j.id=s.job_id" +
        (clause.replace("created_at", "j.created_at").replace("is_test", "j.is_test")
              .replace("archived_at", "j.archived_at") if where else "") +
        " GROUP BY s.agent_id ORDER BY c DESC LIMIT 20", tuple(args))]
    total = sum(by_status.values())
    ok = by_status.get("success", 0)
    return {
        "total": total,
        "success": ok,
        "failed": by_status.get("failed", 0) + by_status.get("timeout", 0),
        "timeout": by_status.get("timeout", 0),
        "stopped": by_status.get("stopped", 0) + by_status.get("canceled", 0),
        "running": by_status.get("running", 0) + by_status.get("queued", 0) + by_status.get("preparing", 0),
        "success_rate": round(ok / total * 100, 1) if total else 0.0,
        "by_status": by_status,
        "by_error_type": by_type,
        "by_agent": by_agent,
        "recent7": recent_days(q, 7),
    }


def tasks_markdown(tasks: list[dict], filters: dict | None = None) -> str:
    """把任务列表导出成一份可贴进文档的报告。"""
    filters = filters or {}
    scope = []
    for k, label in (("since", "起"), ("until", "止"), ("status", "状态"), ("agent_id", "代理")):
        if filters.get(k):
            scope.append("%s=%s" % (label, filters[k]))
    scope_desc = filters.get("scope") or ("，".join(scope) if scope else "全部任务")
    ok = sum(1 for t in tasks if t["status"] == "success")
    lines = [
        "# 任务汇总报告",
        "",
        "- 生成时间：%s" % ts_str(time.time()),
        "- 统计范围：%s" % scope_desc,
    ]
    for k, label in (("since", "起"), ("until", "止"), ("status", "状态"), ("agent_id", "代理")):
        if filters.get(k) and filters.get("scope"):
            lines.append("- 过滤条件：%s=%s" % (label, filters[k]))
    if filters.get("exclude"):
        lines.append("- 排除规则：%s" % filters["exclude"])
    lines.append("- 统计快照：生成时快照（导出时刻状态；报告自身任务不计入统计）")
    lines += [
        "- 任务数：%d（成功 %d，其余 %d）" % (len(tasks), ok, len(tasks) - ok),
        "",
        "## 一、任务清单",
        "",
        "| 任务 | 状态 | 创建 | 耗时 | 步骤 | 失败类型 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t in tasks:
        lines.append("| %s | %s | %s | %.1fs | %d | `%s` |"
                     % (t["name"], t["status_cn"], t["created_str"], t["duration"] or 0,
                        len(t["steps"]), t.get("error_type") or "—"))
    lines += ["", "## 二、逐任务明细", ""]
    for t in tasks:
        lines += ["### %s" % t["name"], "",
                  "- 编号：`%s`" % t["id"],
                  "- 状态：**%s**（%s）" % (t["status_cn"], t["status"]),
                  "- 创建 / 结束：%s / %s" % (t["created_str"], t["ended_str"]),
                  "- 耗时：%.1f 秒" % (t["duration"] or 0)]
        if t.get("created_by"):
            lines.append("- 来源：%s" % t["created_by"])
        if t.get("error_type"):
            lines.append("- 失败类型：`%s`" % t["error_type"])
        if t.get("error"):
            lines.append("- 失败说明：%s" % str(t["error"]).replace("\n", " ")[:400])
        lines += ["", "| 步骤 | 代理 | 状态 | 退出码 | 产物 |", "| --- | --- | --- | --- | --- |"]
        for s in t["steps"]:
            art = ("`%s`" % s["artifact_path"]) if s.get("artifact_path") else "—"
            lines.append("| %d | %s | %s | %s | %s |"
                         % (s["idx"] + 1, s.get("agent_name") or s["agent_id"], s["status_cn"],
                            s.get("exit_code") if s.get("exit_code") is not None else "—", art))
        lines.append("")
    if not tasks:
        lines.append("（该范围内没有任务）")
    return "\n".join(lines) + "\n"
