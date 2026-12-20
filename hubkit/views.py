# -*- coding: utf-8 -*-
"""视图契约：只允许白名单组件与受限数据源，禁止任意 HTML/JS/SQL/URL。

视图 = 一个只读快照的声明。渲染由前端按 type 选择组件；数据由中台在刷新时算好写进
view_snapshots，前端只负责画，不执行任何来自视图的代码。
"""
from __future__ import annotations

import re

VIEW_TYPES = ("metric_card", "table", "svg_trend", "distribution", "status_list", "text_fallback")
DATA_SOURCES = ("report_summary", "health", "tasks", "job_events", "schedules",
                "credentials_bool", "ports", "runtime_handles",
                "workflow_kpi", "artifact_summary")
QUERY_KEYS = ("metric", "days", "limit", "status")
SAFE_ID = re.compile(r"^[a-z0-9_]{3,40}$")

DEFAULT_VIEWS = [
    {"view_id": "task_summary_metrics", "agent_id": "builtin-stats", "type": "metric_card",
     "title": "任务概览", "data_source": "report_summary",
     "query": {"metric": "overview", "days": 7}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "任务指标暂不可用", "enabled": 1},
    {"view_id": "failure_reasons", "agent_id": "builtin-stats", "type": "table",
     "title": "失败原因 Top5", "data_source": "report_summary",
     "query": {"metric": "error_type", "limit": 5, "days": 7}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "失败原因暂不可用（近 7 天，已排除测试/归档与取消/停止）", "enabled": 1},
    {"view_id": "seven_day_trend", "agent_id": "builtin-stats", "type": "svg_trend",
     "title": "7 天任务趋势", "data_source": "job_events",
     "query": {"metric": "daily", "days": 7}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "趋势暂不可用", "enabled": 1},
    {"view_id": "agent_distribution", "agent_id": "builtin-stats", "type": "distribution",
     "title": "代理任务分布", "data_source": "report_summary",
     "query": {"metric": "agent", "limit": 6}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "分布暂不可用", "enabled": 1},
    {"view_id": "health_status", "agent_id": "builtin-monitor", "type": "status_list",
     "title": "健康六段", "data_source": "health",
     "query": {}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "健康检查暂不可用", "enabled": 1},
    {"view_id": "ports_status", "agent_id": "builtin-monitor", "type": "table",
     "title": "端口占用", "data_source": "ports",
     "query": {"limit": 10}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "端口信息暂不可用", "enabled": 1},
    {"view_id": "schedule_status", "agent_id": "builtin-monitor", "type": "table",
     "title": "定时任务状态", "data_source": "schedules",
     "query": {"limit": 10}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "定时状态暂不可用", "enabled": 1},
    {"view_id": "alerts_list", "agent_id": "builtin-monitor", "type": "status_list",
     "title": "告警与重试", "data_source": "schedules",
     "query": {"metric": "alerts"}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "告警列表暂不可用", "enabled": 1},
    {"view_id": "workflow_kpi", "agent_id": "builtin-stats", "type": "table",
     "title": "工作流 KPI", "data_source": "workflow_kpi",
     "query": {"metric": "summary", "days": 30}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "工作流指标暂不可用", "enabled": 1},
    {"view_id": "artifact_summary", "agent_id": "builtin-stats", "type": "table",
     "title": "产物概览", "data_source": "artifact_summary",
     "query": {"limit": 10}, "refresh": {"mode": "manual", "interval_sec": 0},
     "permissions": {"scope": "read_only"}, "fallback_text": "产物统计暂不可用", "enabled": 1},
]


def validate_view(payload: dict) -> dict:
    """校验一条视图声明；不合法直接抛 ValueError（调用方转 400）。"""
    if not isinstance(payload, dict):
        raise ValueError("视图声明必须是对象")
    vid = str(payload.get("view_id") or "").strip()
    if not SAFE_ID.match(vid):
        raise ValueError("view_id 只能是小写字母/数字/下划线，3-40 位")
    vtype = str(payload.get("type") or "").strip()
    if vtype not in VIEW_TYPES:
        raise ValueError("type 只能是：%s" % "、".join(VIEW_TYPES))
    ds = str(payload.get("data_source") or "").strip()
    if ds not in DATA_SOURCES:
        raise ValueError("data_source 只能是：%s" % "、".join(DATA_SOURCES))
    query = payload.get("query") or {}
    if not isinstance(query, dict):
        raise ValueError("query 必须是对象")
    bad = set(query) - set(QUERY_KEYS)
    if bad:
        raise ValueError("query 只支持字段：%s" % "、".join(QUERY_KEYS))
    for k in ("days", "limit"):
        if k in query:
            try:
                query[k] = int(query[k])
            except (TypeError, ValueError):
                raise ValueError("query.%s 需要是整数" % k)
            if not 1 <= query[k] <= 365:
                raise ValueError("query.%s 需在 1-365 之间" % k)
    refresh = payload.get("refresh") or {"mode": "manual", "interval_sec": 0}
    if refresh.get("mode") not in ("manual", "poll"):
        raise ValueError("refresh.mode 只能是 manual / poll")
    try:
        iv = int(refresh.get("interval_sec") or 0)
    except (TypeError, ValueError):
        raise ValueError("refresh.interval_sec 需要是整数")
    if iv < 0 or iv > 3600:
        raise ValueError("refresh.interval_sec 需在 0-3600 之间")
    title = str(payload.get("title") or "").strip()
    if not title or len(title) > 60:
        raise ValueError("title 必填且不超过 60 字")
    return {
        "view_id": vid,
        "agent_id": str(payload.get("agent_id") or "builtin-stats"),
        "type": vtype,
        "title": title,
        "data_source": ds,
        "query": query,
        "refresh": {"mode": refresh["mode"], "interval_sec": iv},
        "permissions": {"scope": "read_only"},
        "fallback_text": str(payload.get("fallback_text") or "视图暂不可用")[:120],
        "enabled": 1 if payload.get("enabled", 1) else 0,
    }
