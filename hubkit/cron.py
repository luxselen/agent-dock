# -*- coding: utf-8 -*-
"""cron：表达式解析、下次触发时间、到点触发（单实例锁 + 补跑策略）。

tick 只做「判断该不该跑」，真正建任务由调用方注入 create_job，
这样 cron 模块不依赖 hub.py，也不会形成循环导入。
"""
from __future__ import annotations

import time
from datetime import datetime

CRON_ALIASES = {
    "@hourly": "0 * * * *",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@weekly": "0 0 * * 1",
    "@monthly": "0 0 1 * *",
}

TICK_SECONDS = 15
GRACE_SECONDS = 3600      # 错过触发在 1 小时内视为「该补跑」


def _field_match(value: int, expr: str, lo: int, hi: int, is_dow: bool = False) -> bool:
    if expr.strip() == "*":
        return True
    if is_dow and value == 0:
        value = 7
    for part in expr.split(","):
        part = part.strip()
        if not part:
            continue
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            try:
                step = max(1, int(s))
            except ValueError:
                step = 1
        if part in ("*", ""):
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            try:
                start, end = int(a), int(b)
            except ValueError:
                continue
        else:
            try:
                start = end = int(part)
            except ValueError:
                continue
        if start <= value <= end and (value - start) % step == 0:
            return True
    return False


def valid(expr: str) -> bool:
    expr = CRON_ALIASES.get((expr or "").strip(), (expr or "").strip())
    parts = expr.split()
    if len(parts) != 5:
        return False
    return cron_next(expr) is not None


def cron_next(expr: str, base: float | None = None) -> float | None:
    expr = CRON_ALIASES.get((expr or "").strip(), (expr or "").strip())
    parts = expr.split()
    if len(parts) != 5:
        return None
    minute, hour, dom, month, dow = parts
    t = int((base or time.time()) // 60 * 60) + 60
    for _ in range(60 * 24 * 370):
        dt = datetime.fromtimestamp(t)
        if (_field_match(dt.minute, minute, 0, 59) and _field_match(dt.hour, hour, 0, 23)
                and _field_match(dt.day, dom, 1, 31) and _field_match(dt.month, month, 1, 12)
                and _field_match(dt.isoweekday() % 7, dow, 0, 6, is_dow=True)):
            return float(t)
        t += 60
    return None


def human_next(ts: float | None) -> str:
    if not ts:
        return "不再触发"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def due(schedule: dict, now: float | None = None, catchup: bool = True) -> bool:
    """该不该触发：到点，且（补跑模式下）没有过期太久。"""
    now = now or time.time()
    nxt = schedule.get("next_run_at") or schedule.get("next_run") or 0
    if not nxt:
        return False
    if nxt > now:
        return False
    if not catchup and now - nxt > GRACE_SECONDS:
        return False
    locked = schedule.get("locked_until") or 0
    return locked <= now


def tick(schedules: list[dict], create_job, update, now: float | None = None,
         lock_seconds: float = 120) -> dict:
    """遍历定时任务：到点的加锁、建任务、推进 next_run_at、记账。

    schedules: 已启用的行（dict）
    create_job(payload) -> dict
    update(sid, patch_dict) -> None
    """
    now = now or time.time()
    fired, skipped, errors = [], [], []
    for sc in schedules:
        catchup = bool(sc.get("catchup", 1))
        if not due(sc, now, catchup):
            # 未到点但 next_run_at 为空 -> 补算一次，避免永远不动
            if not (sc.get("next_run_at") or sc.get("next_run")):
                nxt = cron_next(sc.get("cron") or "")
                update(sc["id"], {"next_run_at": nxt or 0, "next_run": nxt or 0})
            continue
        # 单实例锁：先抢锁再干活，抢不到就跳过
        if (sc.get("locked_until") or 0) > now:
            skipped.append({"id": sc["id"], "reason": "locked"})
            continue
        update(sc["id"], {"locked_until": now + lock_seconds})
        try:
            spec = sc.get("spec")
            if isinstance(spec, str):
                import json
                spec = json.loads(spec or "{}")
            spec = spec or {}
            job = create_job({
                "name": "[定时] " + (sc.get("name") or "任务"),
                "prompt": spec.get("prompt", ""),
                "steps": spec.get("steps") or [],
                "timeout": spec.get("timeout"),
                "template_id": spec.get("template_id", ""),
                "batch_id": spec.get("batch_id", ""),
                "inputs": spec.get("inputs") or {},
                "created_by": "定时调度",
                "parent_job_id": None,
                "schedule_id": sc.get("id"),
            })
            nxt = cron_next(sc.get("cron") or "", now) or 0
            missed = 0
            if catchup and now - (sc.get("next_run_at") or now) > 60:
                missed = 1
            update(sc["id"], {
                "last_run_at": now, "last_run": now,
                "last_status": "queued", "last_error": None,
                "last_job_id": job.get("id") if isinstance(job, dict) else None,
                "next_run_at": nxt, "next_run": nxt,
                "run_count": int(sc.get("run_count") or 0) + 1,
                "locked_until": 0,
                "missed": missed,
            })
            fired.append({"id": sc["id"], "job_id": job.get("id") if isinstance(job, dict) else None,
                          "next_run_at": nxt})
        except Exception as exc:
            nxt = cron_next(sc.get("cron") or "", now) or 0
            update(sc["id"], {"last_run_at": now, "last_run": now, "last_status": "failed",
                              "last_error": str(exc)[:400], "locked_until": 0,
                              "next_run_at": nxt, "next_run": nxt})
            errors.append({"id": sc["id"], "error": str(exc)[:200]})
    return {"fired": fired, "skipped": skipped, "errors": errors}
