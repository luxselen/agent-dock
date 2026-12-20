# -*- coding: utf-8 -*-
"""PM 规划器：把一句需求变成可审核的结构化计划。

边界（写死在代码里，不靠提示词自觉）：
* 只输出计划，不执行、不授权、不建任务；
* 只能从候选 Top20 里选代理，选不到就明说候选不足；
* 上下文里只有能力卡摘要，凭证只以“变量名”形式出现，永远不带值；
* 模型不可用 / 无 Key / 输出非法 → 降级为规则候选 + 人工选择，并记录 degraded。

模型接入只用标准库 urllib.request，兼容 OpenAI Chat Completions 风格端点。
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

from hubkit import workflows as wf_mod

SCHEMA_VERSION = 1
MAX_STEPS = 6
MAX_ROLES = 5
HANDOFFS = ("text", "file", "view")
FAILURE_POLICIES = ("retry", "fallback", "human")
RISK_TYPES = ("missing_credential", "missing_package", "interactive", "low_confidence", "side_effect",
              "service_prerequisite")
STEP_REF_RE = re.compile(r"^[sS]?(\d+)$")
KEY_RE = re.compile(r"\b(sk-[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_\-]{20,}|gsk_[A-Za-z0-9]{20,})\b")
RAW_EXCERPT_LIMIT = 800
MIN_PLAN_MAX_TOKENS = 8192
DEFAULT_STEP_TIMEOUT = 300


def _redact_text(text: str, redact=None) -> str:
    """统一脱敏模型输出中的凭证形态。"""
    raw = text or ""
    if redact:
        try:
            raw = redact(raw)
        except Exception:
            pass
    raw = KEY_RE.sub("sk-***", raw)
    return re.sub(r"dpapi:[A-Za-z0-9+/=]+", "dpapi:***", raw)


def _safe_excerpt(text: str, redact=None, limit: int = RAW_EXCERPT_LIMIT) -> str:
    """脱敏并截断模型原始输出，最多 800 字符，绝不把凭证写进日志。"""
    return _redact_text(text, redact)[:limit]


def _log_bad_plan_raw(content: str, redact=None, finish_reason: str = "", max_tokens=None) -> None:
    """仅当 JSON 解析失败时记录脱敏截断样本，便于定位模型输出形态。"""
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_dir = os.path.join(root, "data", "logs")
        os.makedirs(log_dir, exist_ok=True)
        clean = _redact_text(content, redact)
        record = {
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "kind": "bad_plan_raw",
            "raw_len": len(content or ""),
            "finish_reason": finish_reason or "",
            "max_tokens": max_tokens,
            "head": clean[:400],
            "tail": clean[-400:] if len(clean) > 400 else "",
        }
        with open(os.path.join(log_dir, "planner.log"), "a", encoding="utf-8") as fh:
            fh.write("[RAW] " + json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass

DEFAULT_CONFIG = {
    "enabled": False,
    "endpoint": "https://api.openai.com/v1/chat/completions",
    "model": "gpt-4o-mini",
    "credential_env": "OPENAI_API_KEY",
    "timeout": 30,
    "max_tokens": 1600,
    "temperature": 0.2,
    "max_calls_per_hour": 30,
}


# --------------------------------------------------------------------------- #
# 规则降级
# --------------------------------------------------------------------------- #
def rule_plan(requirement: str, candidates: list[dict]) -> dict:
    """无模型时的降级计划：只给候选与建议步骤，全部标人工确认。

    对明确要求「自检→汇总报告」的需求，给出零凭证自检 + 内置汇总报告两步计划；
    其他需求仍保持单步低置信度草稿。
    """
    usable = [c for c in candidates if c.get("unattended")] or candidates
    top = usable[0] if usable else None
    steps = []
    roles = []
    cand_map = {}
    req_text = requirement or ""
    wants_selfcheck = any(k in req_text for k in ("自检", "selfcheck", "自检代理"))
    wants_report = any(k in req_text for k in ("汇总", "报告", "导出", "report", "digest"))
    self_agent = next(
        (c for c in usable
         if str(c.get("agent_id") or "") == "hub-selfcheck"
         or any(k in (str(c.get("agent_name") or "") + " " + str(c.get("agent_id") or "")).lower()
                for k in ("自检", "selfcheck"))), None)
    if wants_selfcheck and wants_report and self_agent:
        allowed = [self_agent["agent_id"]]
        roles = [
            {"role_id": "r1", "name": "自检执行", "responsibility": "执行只读自检，产出检查结果",
             "inputs": ["text"], "outputs": ["text"],
             "allowed_credentials": list(self_agent.get("required_credentials") or []),
             "allowed_agent_ids": allowed, "failure_policy": "human", "human_confirm": True},
            {"role_id": "r2", "name": "汇总报告", "responsibility": "把自检结果汇总导出为报告产物",
             "inputs": ["text"], "outputs": ["artifact"],
             "allowed_credentials": [], "allowed_agent_ids": [],
             "failure_policy": "human", "human_confirm": True},
        ]
        steps = [
            {"step_id": 1, "role_id": "r1", "agent_id": self_agent["agent_id"],
             "prompt": req_text, "depends_on": [], "timeout_sec": 300,
             "handoff": "text", "human_confirm": True},
            {"step_id": 2, "role_id": "r2", "step_type": "builtin",
             "action": "export_report", "action_args": {"title": "自检汇总报告"},
             "prompt": "汇总自检结果并导出报告", "depends_on": [1], "timeout_sec": 60,
             "handoff": "file", "human_confirm": True},
        ]
        cand_map["r1"] = [{"agent_id": self_agent["agent_id"],
                           "reason": self_agent.get("reason") or "规则召回：零凭证自检代理",
                           "confidence": self_agent.get("confidence", 0.5),
                           "backup_agent_ids": []}]
        top = self_agent
    elif top:
        roles.append({
            "role_id": "r1",
            "name": "执行者",
            "responsibility": "按需求执行一步任务，产出文本结果",
            "inputs": ["text"],
            "outputs": ["text"],
            "allowed_credentials": list(top.get("required_credentials") or []),
            "allowed_agent_ids": [c["agent_id"] for c in usable[:5]],
            "failure_policy": "human",
            "human_confirm": True,
        })
        steps.append({
            "step_id": 1,
            "role_id": "r1",
            "step_type": "agent",
            "agent_id": top["agent_id"],
            "prompt": requirement,
            "depends_on": [],
            "timeout_sec": 300,
            "handoff": "text",
            "human_confirm": True,
        })
        cand_map["r1"] = [{"agent_id": c["agent_id"], "reason": c.get("reason") or "规则召回",
                           "confidence": c.get("confidence", 0.3),
                           "backup_agent_ids": [x["agent_id"] for x in usable[1:3]]}
                          for c in usable[:5]]
    return {
        "requirement_summary": requirement.strip()[:200],
        "acceptance_criteria": [],
        "roles": roles,
        "steps": steps,
        "candidates": cand_map,
        "risks": [{"type": "low_confidence", "agent_id": top["agent_id"] if top else "",
                   "detail": "未启用模型规划，按规则召回给出候选",
                   "suggestion": "确认前可更换代理，或到设置页开启 PM 模型"}] if top else [],
        "confidence": 0.55 if len(steps) > 1 else (0.3 if top else 0.0),
        "human_confirm_points": ["全部步骤"],
        "fallback": "规则召回 + 人工选择",
        "degraded": True,
        "source": "rule",
    }


# --------------------------------------------------------------------------- #
# 模型调用
# --------------------------------------------------------------------------- #
def _candidates_brief(candidates: list[dict]) -> str:
    rows = []
    for c in candidates:
        rows.append({
            "agent_id": c["agent_id"],
            "name": c.get("agent_name"),
            "kind": c.get("runtime_kind"),
            "unattended": c.get("unattended"),
            "side_effect": c.get("side_effect"),
            "required_credentials": c.get("required_credentials") or [],
            "success_rate": c.get("success_rate") if "success_rate" in c else None,
            "reason": c.get("reason"),
        })
    return json.dumps(rows, ensure_ascii=False, indent=1)


SYSTEM_PROMPT = """你是多代理调度中台的规划器（PM Agent）。你只能输出一个 JSON 对象，不能输出解释文字、Markdown 围栏或前后说明。
硬规则：
1. 只能从给定候选列表里选 agent_id，绝不能编造；候选里没有合适的就少写步骤并在 risks 说明。
2. 步骤数 1-6，角色数 1-5。
3. 每个角色的 allowed_credentials 必须是该代理声明凭证的子集，只写变量名，永远不要写凭证值。
4. unattended=false 或 interactive=true 的代理，必须设 human_confirm=true。
5. 有外部副作用（side_effect=external_api）的步骤必须 human_confirm=true。
6. 输出必须是单一 JSON 对象，字段：requirement_summary, acceptance_criteria, roles, steps,
   candidates, risks, confidence, human_confirm_points, fallback。
roles[]: role_id, name, responsibility, inputs, outputs, allowed_credentials, allowed_agent_ids,
failure_policy(retry|fallback|human), human_confirm
steps[]: step_id, role_id, agent_id, prompt, depends_on, timeout_sec, handoff(text|file|view), human_confirm
硬规则补充：step_id 必须是整数 1..6（禁止 "s1"/"S1" 字符串）；depends_on 必须是整数数组（禁止 ["s1"]）；timeout_sec 为整数秒。
candidates{r1:[{agent_id,reason,confidence,backup_agent_ids}]}
risks[]: type(missing_credential|missing_package|interactive|low_confidence|side_effect|service_prerequisite), agent_id, detail, suggestion
"""


def build_messages(requirement: str, candidates: list[dict]) -> list[dict]:
    user = ("需求：\n%s\n\n候选代理（只能从这里选）：\n%s\n\n请输出计划 JSON。"
            % (requirement.strip(), _candidates_brief(candidates)))
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user}]


def extract_json(text: str) -> dict | None:
    """从模型输出里抠出第一个 JSON 对象，容忍 ```json 围栏与前后废话。"""
    if not text:
        return None
    raw = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.S)
    if fence:
        raw = fence.group(1)
    start, depth, in_str, esc = None, 0, False, False
    for i, ch in enumerate(raw):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if start is None:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    return json.loads(raw[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def call_model(cfg: dict, requirement: str, candidates: list[dict], api_key: str,
               redact=None) -> dict:
    """调一次模型，返回 {ok, plan|error_type, message, raw_len}。

    支持两种接口：provider=openai_compatible（Chat Completions）与 provider=ollama（/api/chat）。
    凭证只在本次请求内存里出现，不进日志。
    """
    if not cfg.get("enabled"):
        return {"ok": False, "error_type": "disabled", "message": "PM 模型未启用"}
    provider = (cfg.get("provider") or "openai_compatible").lower()
    if provider not in ("openai_compatible", "ollama"):
        return {"ok": False, "error_type": "config", "message": "接口类型不在白名单内"}
    if provider == "openai_compatible" and not api_key:
        return {"ok": False, "error_type": "missing_credential",
                "message": "未配置 %s" % cfg.get("credential_env")}
    messages = build_messages(requirement, candidates)
    temperature = float(cfg.get("temperature") or 0.2)
    max_tokens = int(cfg.get("max_tokens") or 1600)
    if provider == "openai_compatible":
        # 规划 JSON 通常超过 1600 tokens；预算过低会被截断成半截 JSON。
        max_tokens = max(max_tokens, MIN_PLAN_MAX_TOKENS)
    if provider == "ollama":
        body = json.dumps({"model": cfg.get("model"), "messages": messages, "stream": False,
                           "options": {"temperature": temperature}}, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    else:
        body = json.dumps({"model": cfg.get("model"), "messages": messages,
                           "temperature": temperature, "max_tokens": max_tokens},
                          ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Authorization": "Bearer %s" % api_key}
    req = urllib.request.Request(cfg["endpoint"], data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=float(cfg.get("timeout") or 30)) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        et = "auth" if exc.code in (401, 403) else ("timeout" if exc.code in (408, 429, 504) else "http_error")
        return {"ok": False, "error_type": et, "message": "HTTP %s" % exc.code}
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return {"ok": False, "error_type": "network", "message": "网络不可达：%s" % exc}
    except json.JSONDecodeError:
        return {"ok": False, "error_type": "bad_response", "message": "模型返回不是 JSON"}
    try:
        if provider == "ollama":
            content = payload["message"]["content"]
        else:
            content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return {"ok": False, "error_type": "bad_response",
                "message": "返回结构不符合 %s 协议" % ("Ollama /api/chat" if provider == "ollama" else "Chat Completions")}
    try:
        finish_reason = (payload.get("done_reason") if provider == "ollama"
                         else payload["choices"][0].get("finish_reason")) or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        finish_reason = ""
    plan = extract_json(content)
    if not plan:
        _log_bad_plan_raw(content, redact, finish_reason=finish_reason, max_tokens=max_tokens)
        message = ("模型输出被截断（finish_reason=length），未形成完整 JSON"
                   if finish_reason == "length" else "模型输出里没有可解析的 JSON 计划")
        return {"ok": False, "error_type": "bad_plan", "message": message,
                "raw_len": len(content), "finish_reason": finish_reason}
    if redact:
        plan = json.loads(redact(json.dumps(plan, ensure_ascii=False)))
    plan["degraded"] = False
    plan["source"] = "model"
    plan["model"] = cfg.get("model")
    return {"ok": True, "plan": plan, "raw_len": len(content)}


# --------------------------------------------------------------------------- #
# 校验
# --------------------------------------------------------------------------- #
def _as_int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _as_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _parse_step_ref(value):
    """把整数/数字字符串/'s1'/'S1' 解析成正整数；非法返回 None（不静默改坏）。"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    s = str(value).strip()
    if not s:
        return None
    m = STEP_REF_RE.match(s)
    if not m:
        return None
    try:
        n = int(m.group(1))
    except (TypeError, ValueError):
        return None
    return n if n >= 1 else None


def _normalize_step_refs(plan: dict) -> dict:
    """统一 step_id / depends_on 为整数，兼容模型返回的 's1' 与 ['s1']。

    只改写能确定映射的引用；空值、非法值与重复值保留原样，交给 validate/depth_ok 报错。
    """
    if not isinstance(plan, dict):
        return plan
    steps = plan.get("steps")
    if not isinstance(steps, list):
        return plan
    ref_map: dict[str, int] = {}
    for st in steps:
        if not isinstance(st, dict):
            continue
        raw = st.get("step_id")
        parsed = _parse_step_ref(raw)
        if parsed is not None:
            st["step_id"] = parsed
            ref_map.setdefault(str(parsed), parsed)
            ref_map.setdefault("s%d" % parsed, parsed)
        # 记录原始写法（如 "S1"）到整数的映射，供 depends_on 引用
        if raw is not None and parsed is not None:
            for key in (str(raw).strip(), str(raw).strip().lower()):
                if key:
                    ref_map.setdefault(key, parsed)
    for st in steps:
        if not isinstance(st, dict):
            continue
        deps = st.get("depends_on")
        if not isinstance(deps, list):
            continue
        out = []
        for dep in deps:
            parsed = _parse_step_ref(dep)
            if parsed is not None:
                out.append(parsed)
                continue
            key = str(dep).strip() if dep is not None else ""
            if key in ref_map:
                out.append(ref_map[key])
            elif key.lower() in ref_map:
                out.append(ref_map[key.lower()])
            else:
                out.append(dep)
        st["depends_on"] = out
    return plan


def normalize_plan(plan: dict, default_timeout=None) -> dict:
    """补齐模型可能返回的 null 数值字段，并归一化 step_id/depends_on。

    只处理 dict；timeout_sec 缺失时回退到调用方给的全局默认值，
    未传时用 DEFAULT_STEP_TIMEOUT。confidence 缺失时归零。
    """
    if not isinstance(plan, dict):
        return plan
    _normalize_step_refs(plan)
    fallback = _as_int(default_timeout, DEFAULT_STEP_TIMEOUT) or DEFAULT_STEP_TIMEOUT
    for st in plan.get("steps") or []:
        if isinstance(st, dict) and _as_int(st.get("timeout_sec")) is None:
            st["timeout_sec"] = fallback
    if plan.get("confidence") is None:
        plan["confidence"] = 0.0
    return plan


def validate(plan: dict, agents: dict, cards: dict, candidate_ids: set,
             secrets: list[str] | None = None,
             default_timeout: int | None = None) -> dict:
    """计划校验：越权、编造、不可执行、含明文凭证，全部在这里挡住。"""
    errors: list[str] = []
    warnings: list[str] = []
    confirms: list[str] = []
    secrets = [s for s in (secrets or []) if s and len(s) >= 8]
    fallback_timeout = _as_int(default_timeout, DEFAULT_STEP_TIMEOUT) or DEFAULT_STEP_TIMEOUT

    def err(msg):
        errors.append(msg)

    if not isinstance(plan, dict):
        return {"ok": False, "errors": ["计划必须是 JSON 对象"], "warnings": [], "human_confirm_points": []}
    _normalize_step_refs(plan)

    blob = json.dumps(plan, ensure_ascii=False)
    for s in secrets:
        if s in blob:
            err("计划里出现凭证明文，已拒绝")
            break
    if KEY_RE.search(blob):
        err("计划里出现疑似 Key 的字符串，已拒绝")

    roles = plan.get("roles") or []
    steps = plan.get("steps") or []
    cands = plan.get("candidates") or {}
    if not isinstance(roles, list) or not isinstance(steps, list):
        err("roles / steps 必须是数组")
        roles, steps = [], []
    if not steps:
        err("计划没有任何步骤")
    if len(steps) > MAX_STEPS:
        err("步骤数 %d 超过上限 %d" % (len(steps), MAX_STEPS))
    if len(roles) > MAX_ROLES:
        err("角色数 %d 超过上限 %d" % (len(roles), MAX_ROLES))

    role_ids = set()
    for r in roles:
        rid = str(r.get("role_id") or "")
        if not rid:
            err("角色缺少 role_id")
            continue
        if rid in role_ids:
            err("角色 role_id 重复：%s" % rid)
        role_ids.add(rid)
        if r.get("failure_policy") and r["failure_policy"] not in FAILURE_POLICIES:
            err("角色 %s 的 failure_policy 非法：%s" % (rid, r["failure_policy"]))
        allowed = r.get("allowed_agent_ids") or []
        for aid in allowed:
            if aid not in agents:
                err("角色 %s 允许的代理不存在：%s" % (rid, aid))
            elif candidate_ids and aid not in candidate_ids:
                err("角色 %s 允许的代理不在候选 Top20 内：%s" % (rid, aid))

    step_ids = set()
    for st in steps:
        sid = _as_int(st.get("step_id"))
        if sid is None:
            err("步骤缺少 step_id")
        elif sid in step_ids:
            err("step_id 重复：%s" % sid)
        else:
            step_ids.add(sid)
        stype = str(st.get("step_type") or "agent").lower()
        rid = str(st.get("role_id") or "")
        if stype not in ("agent", "builtin"):
            err("步骤 %s 的 step_type 非法：%s" % (st.get("step_id"), stype))
            continue
        if role_ids and rid not in role_ids:
            err("步骤 %s 引用了不存在的角色：%s" % (st.get("step_id"), rid))
        handoff = st.get("handoff") or "text"
        if handoff not in HANDOFFS:
            err("步骤 %s 的 handoff 非法：%s" % (st.get("step_id"), handoff))
        t = _as_int(st.get("timeout_sec"))
        if t is None:
            t = fallback_timeout
            st["timeout_sec"] = t
            warnings.append("步骤 %s 未设置 timeout_sec，已回退默认 %d 秒"
                            % (st.get("step_id"), t))
        if t < 10 or t > 7200:
            err("步骤 %s 的 timeout_sec 需在 10-7200 秒之间" % st.get("step_id"))
        if stype == "builtin":
            action = str(st.get("action") or "")
            if not wf_mod.is_builtin_action(action):
                err("步骤 %s 的内置动作不在白名单：%s" % (st.get("step_id"), action or "空"))
            continue
        aid = str(st.get("agent_id") or "")
        if aid not in agents:
            err("步骤 %s 选了不存在的代理：%s" % (st.get("step_id"), aid))
            continue
        if candidate_ids and aid not in candidate_ids:
            err("步骤 %s 的代理不在候选 Top20 内：%s" % (st.get("step_id"), aid))
        for dep in st.get("depends_on") or []:
            if _as_int(dep) not in step_ids and _as_int(dep) is not None:
                # 允许前向引用，最终再做一次集合校验
                pass
        card = cards.get(aid) or {}
        if card.get("interactive") and not st.get("human_confirm"):
            err("步骤 %s 的代理需要交互，必须标 human_confirm=true" % st.get("step_id"))
        if card.get("side_effect") == "external_api" and not st.get("human_confirm"):
            warnings.append("步骤 %s 会调用外部 API，建议人工确认" % st.get("step_id"))
        if not card.get("unattended") and not st.get("human_confirm"):
            warnings.append("步骤 %s 的代理不适合无人值守，建议人工确认" % st.get("step_id"))
        role = next((r for r in roles if str(r.get("role_id")) == rid), None)
        if role:
            declared = set(card.get("required_credentials") or []) | set(card.get("optional_credentials") or [])
            used = set(role.get("allowed_credentials") or [])
            extra = used - declared
            if extra:
                err("角色 %s 申请了代理未声明的凭证：%s" % (rid, "、".join(sorted(extra))))

    for aid, lst in cands.items():
        if not isinstance(lst, list):
            err("candidates.%s 必须是数组" % aid)
            continue
        for c in lst:
            cid = str((c or {}).get("agent_id") or "")
            if cid not in agents:
                err("候选里出现不存在的代理：%s" % cid)
            elif candidate_ids and cid not in candidate_ids:
                err("候选里出现不在 Top20 的代理：%s" % cid)

    for rk in plan.get("risks") or []:
        if rk.get("type") and rk["type"] not in RISK_TYPES:
            warnings.append("未识别的风险类型：%s" % rk["type"])

    if _as_float(plan.get("confidence"), 0.0) < 0.5:
        confirms.append("整体置信度偏低，请人工逐步骤确认")
    if plan.get("human_confirm_points"):
        confirms.extend(str(x) for x in plan["human_confirm_points"])
    confirms = list(dict.fromkeys(confirms))

    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "human_confirm_points": confirms}


def plan_risks(cards: dict, steps: list[dict], have_credentials: set | None = None) -> list[dict]:
    """按能力卡把风险写进计划：缺凭证、需交互、重依赖、副作用、不可无人值守。"""
    have = {str(k).upper() for k in (have_credentials or set())}
    out: list[dict] = []
    seen: set = set()
    for st in steps:
        aid = str(st.get("agent_id") or "")
        card = cards.get(aid) or {}
        if not card:
            continue
        key = (aid, st.get("step_id"))
        missing = [k for k in (card.get("required_credentials") or []) if k.upper() not in have]
        if missing and (aid, "cred") not in seen:
            seen.add((aid, "cred"))
            out.append({"type": "missing_credential", "agent_id": aid,
                        "detail": "缺少凭证：%s" % "、".join(missing),
                        "suggestion": "先到凭证中心配置，否则该步必然失败"})
        if card.get("interactive") and (aid, "inter") not in seen:
            seen.add((aid, "inter"))
            out.append({"type": "interactive", "agent_id": aid,
                        "detail": "该代理会等待键盘/聊天输入，非交互环境下会立刻失败",
                        "suggestion": "改选 script 形态的代理，或只用它的人工界面"})
        if not card.get("unattended") and (aid, "unatt") not in seen:
            seen.add((aid, "unatt"))
            out.append({"type": "low_confidence", "agent_id": aid,
                        "detail": "该代理不适合无人值守（形态 %s）" % card.get("runtime_kind"),
                        "suggestion": "保留人工确认，或换成可批跑的同类代理"})
        if card.get("side_effect") == "external_api" and (aid, "side") not in seen:
            seen.add((aid, "side"))
            out.append({"type": "side_effect", "agent_id": aid,
                        "detail": "会调用外部 API（第三方依赖 + 凭证）",
                        "suggestion": "确认网络与额度，必要时先跑一次小样本"})
        if card.get("common_failures") and (aid, "fail") not in seen:
            seen.add((aid, "fail"))
            out.append({"type": "missing_package", "agent_id": aid,
                        "detail": "历史上出现过：%s" % "、".join(card["common_failures"]),
                        "suggestion": "首次运行前按 requirements.txt 建独立环境"})
        notes = card.get("risk_notes") or []
        if notes and (aid, "precondition") not in seen:
            seen.add((aid, "precondition"))
            out.append({"type": "service_prerequisite", "agent_id": aid,
                        "detail": "；".join(str(x) for x in notes)[:400],
                        "suggestion": "先确认本地前置服务/模型已启动；不要当作一次性脚本直接批跑"})
        del key
    return out


def depth_ok(plan: dict) -> tuple[bool, str]:
    """依赖必须指向已存在且序号更小的步骤，避免成环。"""
    _normalize_step_refs(plan)
    steps = plan.get("steps") or []
    by_id = {_as_int(s.get("step_id")): s for s in steps}
    for st in steps:
        sid = _as_int(st.get("step_id"))
        if sid is None:
            return False, "步骤缺少有效的 step_id"
        for dep in st.get("depends_on") or []:
            d = _as_int(dep)
            if d is None:
                return False, "步骤 %s 依赖了无效的步骤 %s" % (sid, dep)
            if d not in by_id:
                return False, "步骤 %s 依赖了不存在的步骤 %s" % (sid, dep)
            if d >= sid:
                return False, "步骤 %s 的依赖 %s 必须早于自身" % (sid, d)
    return True, ""
