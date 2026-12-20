# -*- coding: utf-8 -*-
"""工作流模板：内置场景模板、白名单内置动作、变量渲染与引用校验。

边界：
* 模板只描述步骤与变量，不携带凭证值；需要凭证时只写键名；
* 内置动作白名单写死，未知动作直接 400；
* 变量只做文本替换，不做表达式/模板执行；引用不存在的步骤或未来步骤直接拒绝。
"""
from __future__ import annotations

import json
import os
import re

BUILTIN_ACTIONS = (
    "refresh_view", "export_report", "render_digest",
    "analyze_failures", "render_template_text",
)
# 明确禁止的对外发送/发布类动作：模板与自定义都不允许挂进来
FORBIDDEN_ACTIONS = ("send_email", "publish", "post_crm", "post_erp", "post_feishu", "webhook")
MAX_TEMPLATE_STEPS = 6
MAX_BATCH_LINES = 20
VAR_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{2,48}$")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILTIN_DIR = os.path.join(ROOT, "builtins", "workflows")


def is_builtin_action(action: str) -> bool:
    return str(action or "") in BUILTIN_ACTIONS


def _str_list(value, field: str, limit: int = 12) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = [x.strip() for x in re.split(r"[,，\n]+", value) if x.strip()]
    if not isinstance(value, list):
        raise ValueError("%s 需要是字符串数组" % field)
    out = []
    for v in value[:limit]:
        s = str(v or "").strip()
        if s:
            out.append(s[:120])
    return out


def normalize_inputs(value) -> list[dict]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            raise ValueError("inputs 需要是数组")
    if not isinstance(value, list):
        raise ValueError("inputs 需要是数组")
    out = []
    seen = set()
    for it in value[:12]:
        if not isinstance(it, dict):
            raise ValueError("inputs 每项必须是对象")
        name = str(it.get("name") or "").strip()
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$", name):
            raise ValueError("输入变量名不合法：%s" % name)
        if name in seen:
            raise ValueError("输入变量名重复：%s" % name)
        seen.add(name)
        typ = str(it.get("type") or "text").strip().lower()
        if typ not in ("text", "textarea", "number"):
            raise ValueError("变量 %s 的 type 只能是 text/textarea/number" % name)
        item = {
            "name": name,
            "label": str(it.get("label") or name)[:60],
            "type": typ,
            "required": bool(it.get("required")),
            "default": it.get("default", ""),
            "placeholder": str(it.get("placeholder") or "")[:120],
        }
        out.append(item)
    return out


def normalize_steps(value, agents: dict | None = None) -> list[dict]:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            raise ValueError("steps 需要是数组")
    if not isinstance(value, list) or not value:
        raise ValueError("模板至少需要 1 个步骤")
    if len(value) > MAX_TEMPLATE_STEPS:
        raise ValueError("模板步骤数不能超过 %d" % MAX_TEMPLATE_STEPS)
    out = []
    for i, raw in enumerate(value):
        if not isinstance(raw, dict):
            raise ValueError("步骤 %d 必须是对象" % (i + 1))
        stype = str(raw.get("step_type") or "builtin").strip().lower()
        if stype not in ("builtin", "agent"):
            raise ValueError("步骤 %d 的 step_type 只能是 builtin/agent" % (i + 1))
        action = str(raw.get("action") or "").strip()
        if stype == "builtin":
            if action in FORBIDDEN_ACTIONS:
                raise ValueError("步骤 %d 使用了禁止的对外发送动作：%s" % (i + 1, action))
            if not is_builtin_action(action):
                raise ValueError("步骤 %d 的内置动作不在白名单：%s（允许 %s）"
                                 % (i + 1, action or "空", "、".join(BUILTIN_ACTIONS)))
            aid = ""
        else:
            aid = str(raw.get("agent_id") or "").strip()
            if agents is not None:
                if not aid or aid not in agents:
                    raise ValueError("步骤 %d 引用了不存在的代理：%s" % (i + 1, aid or "空"))
        args = raw.get("action_args")
        if args is None:
            args = raw.get("action_args_json")
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except (TypeError, ValueError):
                raise ValueError("步骤 %d 的 action_args 不是合法 JSON" % (i + 1))
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise ValueError("步骤 %d 的 action_args 必须是对象" % (i + 1))
        try:
            timeout_sec = int(raw.get("timeout_sec") or 60)
        except (TypeError, ValueError):
            raise ValueError("步骤 %d 的 timeout_sec 需要是整数" % (i + 1))
        timeout_sec = max(10, min(timeout_sec, 7200))
        out.append({
            "idx": i,
            "step_type": stype,
            "action": action if stype == "builtin" else "",
            "agent_id": aid,
            "prompt": str(raw.get("prompt") or ""),
            "action_args": args,
            "alias": str(raw.get("alias") or (action if stype == "builtin" else "")).strip()[:40],
            "role_id": str(raw.get("role_id") or "wf"),
            "timeout_sec": timeout_sec,
            "handoff": str(raw.get("handoff") or "text"),
            "human_confirm": bool(raw.get("human_confirm", False)),
            "pause_for_approval": bool(raw.get("pause_for_approval", False)),
            "depends_on": raw.get("depends_on") if isinstance(raw.get("depends_on"), list) else [],
        })
    return out


def load_builtin_templates() -> dict[str, dict]:
    out = {}
    if not os.path.isdir(BUILTIN_DIR):
        return out
    for fn in sorted(os.listdir(BUILTIN_DIR)):
        if not fn.lower().endswith(".json"):
            continue
        path = os.path.join(BUILTIN_DIR, fn)
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(raw, dict) or not raw.get("id"):
            continue
        try:
            tpl = normalize_template(raw, agents=None)
        except ValueError:
            continue
        tpl["builtin"] = True
        out[tpl["id"]] = tpl
    return out


def normalize_template(raw: dict, agents: dict | None = None) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("模板必须是对象")
    tid = str(raw.get("id") or "").strip()
    if tid and not SAFE_ID.match(tid):
        raise ValueError("模板 id 只能是小写字母/数字/短横线/下划线，3-48 位")
    name = str(raw.get("name") or "").strip()
    if not name or len(name) > 80:
        raise ValueError("模板名称必填且不超过 80 字")
    category = str(raw.get("category") or "通用").strip()[:30] or "通用"
    desc = str(raw.get("description") or "").strip()[:500]
    risk_notes = _str_list(raw.get("risk_notes"), "risk_notes", 10)
    outputs = _str_list(raw.get("outputs"), "outputs", 10)
    creds = [c.strip().upper() for c in _str_list(raw.get("required_credentials"),
                                                  "required_credentials", 12) if c.strip()]
    return {
        "id": tid,
        "name": name,
        "category": category,
        "description": desc,
        "tags": _str_list(raw.get("tags"), "tags", 10),
        "inputs": normalize_inputs(raw.get("inputs")),
        "steps": normalize_steps(raw.get("steps"), agents=agents),
        "required_credentials": creds,
        "env_hint": str(raw.get("env_hint") or "").strip()[:300],
        "risk_notes": risk_notes,
        "outputs": outputs,
        "schedule_hint": str(raw.get("schedule_hint") or "").strip()[:120],
        "enabled": 1 if raw.get("enabled", 1) else 0,
        "builtin": bool(raw.get("builtin", False)),
    }


def template_summary(tpl: dict) -> dict:
    return {
        "id": tpl.get("id"),
        "name": tpl.get("name"),
        "category": tpl.get("category"),
        "description": tpl.get("description") or "",
        "tags": tpl.get("tags") or [],
        "builtin": bool(tpl.get("builtin")),
        "step_count": len(tpl.get("steps") or []),
        "required_credentials": tpl.get("required_credentials") or [],
        "env_hint": tpl.get("env_hint") or "",
        "risk_notes": tpl.get("risk_notes") or [],
        "outputs": tpl.get("outputs") or [],
        "schedule_hint": tpl.get("schedule_hint") or "",
        "enabled": bool(tpl.get("enabled", 1)),
        "updated_at": tpl.get("updated_at") or "",
    }


def render_value(value, mapping: dict):
    """递归替换字符串里的 {{name}}；未知变量（除 prev/steps.* 运行时变量）报错。"""
    if isinstance(value, str):
        def repl(m):
            key = m.group(1)
            if key == "prev" or key.startswith("steps."):
                return m.group(0)
            if key not in mapping:
                raise ValueError("变量未定义：%s" % key)
            return "" if mapping[key] is None else str(mapping[key])
        return VAR_RE.sub(repl, value)
    if isinstance(value, list):
        return [render_value(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: render_value(v, mapping) for k, v in value.items()}
    return value


def resolve_inputs(tpl: dict, provided: dict | None) -> dict:
    provided = provided if isinstance(provided, dict) else {}
    out = {}
    for spec in tpl.get("inputs") or []:
        name = spec["name"]
        if name in provided and provided[name] not in (None, ""):
            raw = provided[name]
        else:
            raw = spec.get("default", "")
        if spec.get("required") and (raw is None or str(raw).strip() == ""):
            raise ValueError("缺少必填变量：%s（%s）" % (spec.get("label") or name, name))
        if raw is not None and str(raw) != "":
            if spec.get("type") == "number":
                try:
                    float(raw)
                except (TypeError, ValueError):
                    raise ValueError("变量 %s 需要是数字" % name)
            out[name] = str(raw).strip()
        else:
            out[name] = ""
    # 允许运行时变量 line 以及额外输入（只做字符串）
    for k, v in provided.items():
        if k not in out and re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$", str(k)):
            out[k] = "" if v is None else str(v).strip()
    return out


def var_refs_in(value) -> list[str]:
    refs = []
    if isinstance(value, str):
        refs.extend(VAR_RE.findall(value))
    elif isinstance(value, list):
        for v in value:
            refs.extend(var_refs_in(v))
    elif isinstance(value, dict):
        for v in value.values():
            refs.extend(var_refs_in(v))
    return refs


def validate_var_refs(steps: list[dict], inputs: dict) -> None:
    """计划/实例化阶段校验变量引用：只允许 inputs.*、prev、已存在的更早步骤。"""
    step_ids = set()
    aliases = {}
    for i, st in enumerate(steps):
        sid = i + 1
        step_ids.add(sid)
        alias = str(st.get("alias") or "").strip()
        if alias:
            aliases[alias] = sid
        if st.get("action") and st.get("action") not in aliases and st.get("step_type") == "builtin":
            aliases.setdefault(st["action"], sid)
    for i, st in enumerate(steps):
        sid = i + 1
        blob = {"prompt": st.get("prompt") or "", "action_args": st.get("action_args") or {}}
        for ref in var_refs_in(blob):
            if ref == "prev":
                continue
            if ref.startswith("inputs."):
                name = ref.split(".", 1)[1]
                if name not in inputs:
                    raise ValueError("步骤 %d 引用了未定义的输入变量：%s" % (sid, ref))
                continue
            if ref.startswith("steps."):
                parts = ref.split(".")
                if len(parts) < 3 or parts[2] not in ("output", "artifact"):
                    raise ValueError("步骤 %d 的变量引用不合法：%s" % (sid, ref))
                target = parts[1]
                target_id = None
                if target.startswith("s") and target[1:].isdigit():
                    target_id = int(target[1:])
                elif target in aliases:
                    target_id = aliases[target]
                if target_id is None:
                    raise ValueError("步骤 %d 引用了不存在的步骤：%s" % (sid, ref))
                if target_id >= sid:
                    raise ValueError("步骤 %d 不能引用未来或自身步骤：%s" % (sid, ref))
                continue
            raise ValueError("步骤 %d 使用了不允许的变量：%s" % (sid, ref))


def parse_step_refs(value) -> list[str]:
    return var_refs_in(value)


def step_depends(steps: list[dict]) -> list[list[int]]:
    """从变量引用推导步骤依赖（0 基索引）；供 DAG / 时间线渲染，不改变执行语义。"""
    aliases = {}
    for i, st in enumerate(steps):
        alias = str(st.get("alias") or "").strip()
        if alias:
            aliases[alias] = i
        if st.get("step_type") == "builtin" and st.get("action"):
            aliases.setdefault(st["action"], i)
    out: list[list[int]] = []
    for i, st in enumerate(steps):
        deps: set[int] = set()
        blob = {"prompt": st.get("prompt") or "", "action_args": st.get("action_args") or {}}
        for ref in var_refs_in(blob):
            if ref == "prev":
                if i > 0:
                    deps.add(i - 1)
                continue
            if not ref.startswith("steps."):
                continue
            parts = ref.split(".")
            if len(parts) < 3:
                continue
            target = parts[1]
            tid = None
            if target.startswith("s") and target[1:].isdigit():
                tid = int(target[1:]) - 1
            elif target in aliases:
                tid = aliases[target]
            if tid is not None and 0 <= tid < i:
                deps.add(tid)
        out.append(sorted(deps))
    return out