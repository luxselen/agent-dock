# -*- coding: utf-8 -*-
"""代理能力卡 + 规则候选召回。

能力卡把 registry 的静态字段、覆盖层修正、历史执行统计合成一张“能不能派活”的卡片：
形态、是否无人值守、副作用、凭证、默认超时、成功率、常见失败。PM 规划器只看这张卡，
不接触代理源码、不接触凭证明文。

召回先用规则打分（标签/分类/形态/凭证/无人值守/成功率），产出 Top20 供 PM 从中挑选；
没有模型 Key 时，召回的 Top N 直接作为人工选择的候选列表。
"""
from __future__ import annotations

import os
import re

READ_ONLY_KINDS = ("script", "skill")
SERVE_KINDS = ("streamlit", "gradio", "web", "api")
INTERACTIVE_RE = re.compile(r"input\s*\(|chat_input|st\.form|st\.button")

# 副作用粗判：这些关键词出现说明会写外部系统或本地文件
WRITE_HINTS = ("write", "save", "upload", "post", "create", "delete", "update", "push", "commit")
READ_HINTS = ("read", "search", "analy", "summar", "report", "inspect", "review", "explain", "answer")
# 依赖里出现这些 SDK，说明会往外发请求（即使 Key 从 .env 读，扫描不到 os.environ）
SDK_HINTS = ("openai", "anthropic", "google-generativeai", "google-genai", "google-adk", "langchain",
             "litellm", "groq", "mistralai", "cohere", "ollama", "qwen", "together", "replicate",
             "mem0ai", "qdrant-client", "chromadb", "pinecone", "weaviate", "elevenlabs", "deepgram")


def _entry_source(agent: dict, limit: int = 60000) -> str:
    entry = agent.get("entry") or ""
    path = os.path.join(agent.get("path") or "", entry) if entry else ""
    if not path or not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _stats(q, agent_id: str) -> dict:
    """历史执行统计：成功率与常见失败类型。"""
    if q is None:
        return {"runs": 0, "success_rate": 0.0, "common_failures": [], "avg_sec": 0.0}
    row = q("SELECT COUNT(*) c, SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) ok,"
            " AVG(CASE WHEN ended_at IS NOT NULL AND started_at IS NOT NULL"
            " THEN ended_at-started_at END) avg_sec"
            " FROM steps WHERE agent_id=?", (agent_id,), one=True)
    runs = int((row or {}).get("c") or 0)
    ok = int((row or {}).get("ok") or 0)
    fails = q("SELECT error_type, COUNT(*) c FROM steps WHERE agent_id=? AND error_type IS NOT NULL"
              " AND error_type<>'' GROUP BY error_type ORDER BY c DESC LIMIT 3", (agent_id,))
    return {
        "runs": runs,
        "success_rate": round(ok / runs, 3) if runs else 0.0,
        "common_failures": [r["error_type"] for r in fails or []],
        "avg_sec": round(float((row or {}).get("avg_sec") or 0), 1),
    }


def build_card(agent: dict, override: dict | None = None, stats: dict | None = None,
               ready: bool = True, credentials_ready: bool = True) -> dict:
    """由 registry 记录 + 覆盖层 + 统计合成能力卡。"""
    override = override or {}
    stats = stats or {"runs": 0, "success_rate": 0.0, "common_failures": [], "avg_sec": 0.0}
    kind = override.get("kind") or agent.get("kind") or "unknown"
    aid = agent.get("id") or ""
    src = _entry_source(agent)
    interactive = bool(INTERACTIVE_RE.search(src))
    caps = {str(t).lower() for t in (agent.get("tags") or [])}

    if aid.startswith("builtin-"):
        agent_class = "resident"
    else:
        agent_class = "task"

    inputs = ["text"]
    if kind in SERVE_KINDS:
        inputs.append("interactive")
    outputs = ["text"]
    if kind in ("script", "api"):
        outputs.append("markdown")
    if kind in SERVE_KINDS:
        outputs = ["view", "text"]
    if kind == "skill":
        outputs = []

    side = "read_only"
    if any(h in " ".join(caps) for h in WRITE_HINTS) and not any(h in " ".join(caps) for h in READ_HINTS):
        side = "local_write"
    reqs = {str(r).lower().split("[")[0].split("==")[0].strip() for r in (agent.get("requirements") or [])}
    if agent.get("env_required") or (reqs & set(SDK_HINTS)):
        side = "external_api"

    timeout = override.get("timeout") or agent.get("timeout_hint") or 120
    try:
        timeout = int(timeout)
    except (TypeError, ValueError):
        timeout = 120

    return {
        "agent_id": aid,
        "agent_name": agent.get("name") or aid,
        "agent_class": agent_class,
        "category": agent.get("category") or "",
        "tags": list(agent.get("tags") or []),
        "inputs": inputs,
        "outputs": outputs,
        "artifact_types": ["md"] if "markdown" in outputs else [],
        "runtime_kind": kind,
        "unattended": bool(kind in READ_ONLY_KINDS and ready and not interactive),
        "interactive": interactive,
        "required_credentials": list(agent.get("env_required") or []),
        "optional_credentials": list(agent.get("env_optional") or []),
        "credentials_ready": bool(credentials_ready),
        "side_effect": side,
        "timeout_default_sec": timeout,
        "success_rate": stats.get("success_rate", 0.0),
        "runs": stats.get("runs", 0),
        "avg_sec": stats.get("avg_sec", 0.0),
        "common_failures": stats.get("common_failures", []),
        "view_capable": aid in ("builtin-stats", "builtin-monitor"),
        "notes": override.get("note") or "",
        "risk_notes": list(override.get("risk_notes") or []),
        "required_services": list(override.get("required_services") or []),
    }


def _terms(text: str) -> set:
    text = (text or "").lower()
    out = set(re.findall(r"[a-z0-9_]{3,}", text))
    out |= {ch for ch in re.findall(r"[\u4e00-\u9fa5]{2,}", text)}
    return out


def recall(cards: list[dict], requirement: str, limit: int = 20) -> list[dict]:
    """规则召回：按需求关键词给能力卡打分，返回 Top N（带可解释理由）。"""
    want = _terms(requirement)
    scored = []
    for c in cards:
        if c.get("runtime_kind") == "builtin" or c.get("agent_class") == "resident":
            continue          # 驻留视图代理不参与任务派发
        hay = " ".join([c["agent_name"], c.get("category") or "", " ".join(c.get("tags") or []),
                        c.get("notes") or ""])
        hits = [t for t in want if t and t in hay.lower()]
        score = 3.0 * len(hits)
        reasons = []
        if hits:
            reasons.append("关键词命中：%s" % "、".join(hits[:4]))
        if c["unattended"]:
            score += 2.0
            reasons.append("可无人值守")
        if not c["required_credentials"]:
            score += 1.0
            reasons.append("无需凭证")
        elif not c.get("credentials_ready", True):
            score -= 1.5
            reasons.append("缺凭证，需先配置")
        if c["runs"]:
            score += 2.0 * c["success_rate"]
            if c["success_rate"] >= 0.8:
                reasons.append("历史成功率 %.0f%%" % (c["success_rate"] * 100))
        if c["side_effect"] == "read_only":
            score += 0.5
        elif c["side_effect"] == "external_api":
            reasons.append("会调外部 API")
        if c["interactive"]:
            score -= 2.0
            reasons.append("需要交互，不能无人值守")
        if c["runtime_kind"] == "skill":
            score -= 5.0
            reasons.append("技能包不是可执行任务")
        scored.append({
            "agent_id": c["agent_id"],
            "agent_name": c["agent_name"],
            "score": round(score, 2),
            "reason": "；".join(reasons) or "同类形态兜底",
            "confidence": round(min(0.95, 0.35 + 0.08 * len(hits) + (0.1 if c["unattended"] else 0)), 2),
            "unattended": c["unattended"],
            "side_effect": c["side_effect"],
            "required_credentials": c["required_credentials"],
            "runtime_kind": c["runtime_kind"],
        })
    scored.sort(key=lambda x: (-x["score"], x["agent_id"]))
    return scored[:limit]
