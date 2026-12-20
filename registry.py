# -*- coding: utf-8 -*-
"""
registry.py —— 代理注册表扫描器

扫描 awesome-llm-apps 仓库，把每个可独立运行的代理应用抽成一条注册记录：
路径、分类、入口文件、运行形态（服务/脚本/前端）、依赖清单、所需环境变量、README 摘要。

用法：
    python registry.py            # 扫描并写入 data/registry.json
    python registry.py --print    # 只打印统计
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
REGISTRY_PATH = os.path.join(DATA_DIR, "registry.json")

DEFAULT_ROOT = os.environ.get("AGENT_HUB_REGISTRY_ROOT") or os.path.join(os.path.expanduser("~"), "awesome-llm-apps")

# 一级目录 -> (中文分类名, 一句话说明)
CATEGORY_MAP = {
    "starter_ai_agents": ("入门单代理", "单个代理干一件事，最短路径上手"),
    "voice_ai_agents": ("语音代理", "能听会说的实时语音代理"),
    "mcp_ai_agents": ("MCP 协议代理", "通过 MCP 连浏览器、GitHub、Notion 等外部系统"),
    "rag_tutorials": ("RAG 检索增强", "文档问答与知识库检索的各种做法"),
    "generative_ui_agents": ("生成式 UI", "对话直接生成看板、组件、应用界面"),
    "agent_skills": ("代理技能", "给编码代理加装的能力模块"),
    "advanced_llm_apps": ("高级 LLM 应用", "带记忆、微调、优化的完整应用"),
    "advanced_ai_agents": ("高级代理", "面向真实业务流程的代理实现"),
    "always_on_agents": ("常驻代理", "定时自唤醒、持续盯梢的代理"),
    "ai_agent_framework_crash_course": ("框架速成", "ADK 与 OpenAI SDK 的分步示例"),
    "autonomous_game_playing_agent_apps": ("自主游戏代理", "代理自己下棋、玩游戏"),
    "single_agent_apps": ("高级单代理", "单个代理承担完整业务流程"),
    "multi_agent_apps": ("多代理协作", "多个代理分工协作完成复杂任务"),
}

# 二级目录 -> 归类（用于 advanced_ai_agents 这类三层结构）
SUBCATEGORY_MAP = {
    "single_agent_apps": "single_agent_apps",
    "multi_agent_apps": "multi_agent_apps",
    "autonomous_game_playing_agent_apps": "autonomous_game_playing_agent_apps",
}

SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "env", "node_modules", ".next",
    "dist", "build", ".pytest_cache", "assets", "images", "data", "tests",
    "test", ".github", "public", "static", "docs",
}

ENTRY_PRIORITY = [
    "app.py", "streamlit_app.py", "main.py", "agent.py", "run.py",
    "server.py", "cli.py", "chat.py", "app_streamlit.py",
]

ENV_RE = re.compile(
    r"""(?:os\.environ(?:\.get)?\s*[\(\[]\s*|getenv\s*\(\s*|st\.secrets\s*\[\s*)['"]([A-Z][A-Z0-9_]{2,})['"]"""
)
ENV_SUFFIX_OK = ("KEY", "TOKEN", "SECRET", "ID", "URL", "MODEL", "ENDPOINT", "PROJECT", "REGION")

# 必需凭证：不填就跑不起来的凭据类变量
ENV_REQUIRED_SUFFIX = ("_API_KEY", "_KEY", "_TOKEN", "_SECRET", "_PRIVATE_KEY",
                       "_CLIENT_ID", "_REFRESH_TOKEN", "_PASSWORD", "_ACCESS_KEY")
# 可选配置：模型名、自定义端点、项目号这类有默认值或可留空的东西
ENV_OPTIONAL_SUFFIX = ("_MODEL", "_BASE_URL", "_URL", "_PROJECT", "_REGION", "_ENDPOINT",
                       "_HOST", "_PORT", "_PATH", "_TEMPERATURE", "_MAX_TOKENS", "_VERSION")
ENV_OPTIONAL_EXACT = {"GOOGLE_CLOUD_PROJECT", "MCP_SERVER_URL", "SELLER_URL", "OPENAI_BASE_URL",
                      "LLM_BASE_URL", "AGENTSCOUT_WEBHOOK_URL", "RELEASE_RADAR_WEBHOOK_URL"}


def classify_env(key: str) -> str:
    """把一个环境变量归为 required（凭据，缺了必阻塞）或 optional（配置项，缺了给默认值）。"""
    k = key.upper()
    if k in ENV_OPTIONAL_EXACT:
        return "optional"
    if k.endswith(ENV_REQUIRED_SUFFIX):
        return "required"
    if k.endswith(ENV_OPTIONAL_SUFFIX):
        return "optional"
    return "optional"


def _clean_readme(text: str) -> str:
    """从 README 里抽出 H1 标题与第一段有信息量的正文。"""
    lines = text.splitlines()
    title = ""
    para: list[str] = []
    started = False
    for raw in lines:
        line = raw.strip()
        if not title and re.match(r"^#{1,2}\s", line):
            title = re.sub(r"[#*`]|:[a-z0-9_+-]+:", "", line).strip()
            title = "".join(ch for ch in title if ord(ch) < 0x1F000).strip()
            continue
        if not title:
            continue
        if line.startswith("#"):
            if started:
                break
            continue
        if not line:
            if started and para:
                break
            continue
        # 跳过徽章、图片、纯链接、目录行、提示块
        if line.startswith(("![", "[!", "<img", "|", "```", ">", "**👉", "- [", "* [")):
            continue
        if line.startswith("**") and line.endswith("**") and len(line) < 40:
            continue
        if line.startswith(("-", "*", "•", "|", "1.", "2.")) and not started:
            continue
        if re.fullmatch(r"[=\-*_\s]+", line):
            continue
        started = True
        para.append(line)
    desc = " ".join(para)
    desc = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", desc)
    desc = re.sub(r"[*`_]{1,3}", "", desc)
    desc = re.sub(r"\s+", " ", desc).strip()
    if len(desc) > 300:
        desc = desc[:297].rstrip() + "..."
    return title, desc


def _detect_entry(module_dir: str) -> str:
    files = [f for f in os.listdir(module_dir) if f.endswith(".py")]
    for name in ENTRY_PRIORITY:
        if name in files:
            return name
    candidates = [f for f in files if not re.search(r"test|setup|__init__|conftest", f, re.I)]
    if candidates:
        candidates.sort(key=lambda f: os.path.getsize(os.path.join(module_dir, f)), reverse=True)
        return candidates[0]
    return ""


def _detect_kind(module_dir: str, entry: str) -> str:
    if os.path.exists(os.path.join(module_dir, "package.json")):
        return "web"
    if entry:
        try:
            head = open(os.path.join(module_dir, entry), encoding="utf-8", errors="ignore").read(6000)
        except OSError:
            head = ""
        if "streamlit" in head:
            return "streamlit"
        if "gradio" in head:
            return "gradio"
        if "FastAPI(" in head or "Flask(" in head:
            return "api"
        return "script"
    if any(f.endswith(".ipynb") for f in os.listdir(module_dir)):
        return "notebook"
    if os.path.exists(os.path.join(module_dir, "index.html")):
        return "web"
    return "unknown"


def _env_keys(module_dir: str, entry: str) -> list[str]:
    keys: set[str] = set()
    targets = []
    if entry:
        targets.append(entry)
    for f in sorted(os.listdir(module_dir)):
        if f.endswith(".py") and f not in targets:
            targets.append(f)
    for f in targets[:25]:
        try:
            text = open(os.path.join(module_dir, f), encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for key in ENV_RE.findall(text):
            if key.endswith(ENV_SUFFIX_OK) and len(key) <= 48:
                keys.add(key)
    return sorted(keys)


def _read_requirements(module_dir: str) -> list[str]:
    path = os.path.join(module_dir, "requirements.txt")
    if not os.path.exists(path):
        return []
    out = []
    try:
        for line in open(path, encoding="utf-8", errors="ignore"):
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            name = re.split(r"[<>=!~\[;]", line)[0].strip()
            if name:
                out.append(name)
    except OSError:
        pass
    return out


def _slug(rel: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", rel).strip("-").lower()
    return s[:80] or "agent"


ZH_PATH = os.path.join(DATA_DIR, "descriptions_zh.json")
OVERRIDES_PATH = os.path.join(DATA_DIR, "overrides.json")


def load_overrides() -> dict:
    """人工覆盖层：不修改原仓库，只在中台侧修正入口/形态/名称。

    格式：{"代理id": {"entry": "app.py", "kind": "streamlit", "note": "为什么这么改"}}
    """
    try:
        with open(OVERRIDES_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _apply_overrides(agents: list[dict]) -> dict:
    """把覆盖层合进扫描结果，并重新推导 runnable / 环境变量。"""
    ov = load_overrides()
    if not ov:
        return {}
    applied = {}
    for a in agents:
        o = ov.get(a["id"])
        if not isinstance(o, dict) or not o:
            continue
        before = {k: a.get(k) for k in ("entry", "kind", "name", "category")}
        entry = o.get("entry") or a.get("entry")
        kind = o.get("kind") or a.get("kind")
        if o.get("name"):
            a["name"] = o["name"]
        if o.get("category"):
            for key, (cname, _hint) in CATEGORY_MAP.items():
                if cname == o["category"]:
                    a["category"], a["category_key"] = cname, key
                    break
        a["kind"] = kind
        a["entry"] = entry
        a["runnable"] = kind in ("script", "streamlit", "api", "gradio", "web")
        if o.get("mode"):
            a["modes_hint"] = [o["mode"]]
        if entry and entry != before.get("entry"):
            env_all = _env_keys(a["path"], entry)
            a["env_keys"] = env_all
            a["env_required"] = [k for k in env_all if classify_env(k) == "required"]
            a["env_optional"] = [k for k in env_all if classify_env(k) != "required"]
        # 人工覆盖层可以直接改写凭证口径与默认超时（只存键名，不含值）
        if isinstance(o.get("env_required"), list):
            a["env_required"] = [str(k).upper() for k in o["env_required"]]
            a["env_keys"] = sorted(set(a["env_required"]) | set(a.get("env_optional") or []))
        if isinstance(o.get("env_optional"), list):
            a["env_optional"] = [str(k).upper() for k in o["env_optional"]]
            a["env_keys"] = sorted(set(a.get("env_required") or []) | set(a["env_optional"]))
        if o.get("timeout"):
            try:
                a["timeout_hint"] = int(o["timeout"])
            except (TypeError, ValueError):
                pass
        if o.get("note"):
            a["override_note"] = o["note"]
        a["override_of"] = before
        a["override_note"] = o.get("note") or ""
        applied[a["id"]] = o
    return applied


def _dir_signature(dirpath: str) -> str:
    """目录指纹：目录 mtime + 关键文件 mtime/大小。变了才重扫。"""
    try:
        st = os.stat(dirpath)
        parts = ["%d" % int(st.st_mtime)]
        for name in sorted(os.listdir(dirpath)):
            if name in ("README.md", "requirements.txt", "package.json", "SKILL.md") or name.endswith(".py"):
                try:
                    s2 = os.stat(os.path.join(dirpath, name))
                    parts.append("%s:%d:%d" % (name, int(s2.st_mtime), s2.st_size))
                except OSError:
                    continue
        return "|".join(parts)
    except OSError:
        return ""



def _load_zh() -> dict:
    """中文能力描述（人工撰写，按代理 id 索引）。缺失时退化为规则生成。"""
    try:
        with open(ZH_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(v, list) and v:
            out[k] = (str(v[0]), list(v[1]) if len(v) > 1 else [])
        elif isinstance(v, str):
            out[k] = (v, [])
    return out


FORM_WORD = {
    "streamlit": "网页界面", "web": "前端工程", "api": "接口服务",
    "gradio": "网页界面", "script": "命令行脚本", "skill": "技能包",
    "notebook": "笔记本", "unknown": "文档模块",
}


def _fallback_zh(cat_name: str, name: str, desc: str) -> str:
    """没有人工描述时，用分类与 README 首段拼一句还算能读的说明。"""
    word = cat_name.replace(" ", "")
    head = (desc or "").strip()
    head = re.sub(r"^(This|The)\s+", "", head)
    head = head[:80].rstrip(" .。")
    if head:
        return "%s方向的可运行模块，原说明：%s" % (word, head)
    return "%s方向的可运行模块，进入目录可看代码与说明" % word


def scan(root: str = DEFAULT_ROOT, prev: dict | None = None) -> dict:
    agents = []
    if not os.path.isdir(root):
        return {"generated_at": time.time(), "root": root, "count": 0, "agents": [],
                "error": "仓库目录不存在: %s" % root}
    zh_map = _load_zh()
    prev_by_path = {}
    for a in (prev or {}).get("agents") or []:
        if a.get("path"):
            prev_by_path[a["path"]] = a
    reused = 0

    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        depth = 0 if rel == "." else len(rel.split(os.sep))
        if depth == 0:
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            continue
        if depth > 3:
            dirnames[:] = []
            continue
        if "README.md" not in filenames:
            continue
        has_py = any(f.endswith(".py") for f in filenames)
        has_req = "requirements.txt" in filenames
        has_node = "package.json" in filenames
        has_skill = "SKILL.md" in filenames
        if not (has_py or has_req or has_node or has_skill):
            continue

        parts = rel.split(os.sep)
        top = parts[0]
        if top not in CATEGORY_MAP:
            continue
        sub_key = ""
        if len(parts) >= 3 and parts[1] in SUBCATEGORY_MAP:
            sub_key = parts[1]
            cat_key = sub_key
        else:
            cat_key = top
        cat_name, cat_desc = CATEGORY_MAP.get(cat_key, CATEGORY_MAP.get(top, ("未分类", "")))

        try:
            readme = open(os.path.join(dirpath, "README.md"), encoding="utf-8", errors="ignore").read(20000)
        except OSError:
            readme = ""
        title, desc = _clean_readme(readme)
        entry = _detect_entry(dirpath)
        kind = _detect_kind(dirpath, entry)
        if kind in ("unknown", "notebook"):
            if has_node:
                kind = "web"
            elif has_skill:
                kind = "skill"
        runnable = kind in ("script", "streamlit", "api", "gradio", "web")
        name = title or parts[-1].replace("_", " ").title()
        name = re.sub(r"^[\s\W]+", "", name)[:80]

        aid = _slug(rel)
        zh, tags = zh_map.get(aid, ("", []))
        sig = _dir_signature(dirpath)
        old = prev_by_path.get(os.path.join(root, rel))
        if old and old.get("sig") == sig and sig:
            rec = dict(old)                    # 目录没变，直接复用上次解析结果
            rec["zh"] = zh or rec.get("zh") or _fallback_zh(cat_name, name, desc)
            rec["zh_curated"] = bool(zh) or bool(rec.get("zh_curated"))
            rec["tags"] = tags or rec.get("tags") or []
            agents.append(rec)
            reused += 1
            continue
        env_all = _env_keys(dirpath, entry)
        env_req = [k for k in env_all if classify_env(k) == "required"]
        env_opt = [k for k in env_all if classify_env(k) != "required"]
        agents.append({
            "id": aid,
            "name": name,
            "slug": parts[-1],
            "category": cat_name,
            "category_key": cat_key,
            "category_hint": cat_desc,
            "path": os.path.join(root, rel),
            "rel": rel,
            "zh": zh or _fallback_zh(cat_name, name, desc),
            "zh_curated": bool(zh),
            "tags": tags,
            "desc": desc or "该模块未在 README 中写明用途，进入目录查看代码与说明。",
            "kind": kind,
            "runnable": runnable,
            "entry": entry,
            "requirements": _read_requirements(dirpath),
            "env_keys": env_all,
            "env_required": env_req,
            "env_optional": env_opt,
            "files": len(filenames),
            "doc_url": _extract_url(readme),
            "sig": sig,
        })

    applied = _apply_overrides(agents)
    agents.sort(key=lambda a: (a["category_key"], a["name"].lower()))
    return {
        "generated_at": time.time(),
        "root": root,
        "count": len(agents),
        "categories": _category_summary(agents),
        "agents": agents,
        "reused": reused,
        "overrides_applied": len(applied),
    }


def _extract_url(readme: str) -> str:
    m = re.search(r"\((https?://[^)\s]+)\)", readme)
    return m.group(1) if m else ""


def _category_summary(agents: list[dict]) -> list[dict]:
    order = ["starter_ai_agents", "advanced_ai_agents", "multi_agent_apps", "single_agent_apps",
             "mcp_ai_agents", "rag_tutorials", "voice_ai_agents", "generative_ui_agents",
             "agent_skills", "advanced_llm_apps", "always_on_agents",
             "ai_agent_framework_crash_course", "autonomous_game_playing_agent_apps"]
    seen: dict[str, dict] = {}
    for a in agents:
        c = seen.setdefault(a["category_key"], {
            "key": a["category_key"],
            "name": a["category"],
            "hint": a["category_hint"],
            "count": 0,
        })
        c["count"] += 1
    items = list(seen.values())
    items.sort(key=lambda c: (order.index(c["key"]) if c["key"] in order else 99, -c["count"]))
    return items


def build(root: str = DEFAULT_ROOT, save: bool = True, incremental: bool = True) -> dict:
    prev = None
    if incremental:
        try:
            with open(REGISTRY_PATH, encoding="utf-8") as fh:
                prev = json.load(fh)
            if (prev or {}).get("root") != root:
                prev = None
        except (OSError, ValueError):
            prev = None
    data = scan(root, prev=prev)
    if save:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = REGISTRY_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, REGISTRY_PATH)
    return data


def load_or_build(root: str = DEFAULT_ROOT) -> dict:
    if os.path.exists(REGISTRY_PATH):
        try:
            with open(REGISTRY_PATH, encoding="utf-8") as fh:
                data = json.load(fh)
            if data.get("agents"):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return build(root)


if __name__ == "__main__":
    target = DEFAULT_ROOT
    for i, arg in enumerate(sys.argv[1:]):
        if not arg.startswith("-"):
            target = arg
    data = build(target, save="--print" not in sys.argv)
    print("仓库: %s" % data["root"])
    print("代理总数: %d" % data["count"])
    for c in data["categories"]:
        print("  %-28s %3d  %s" % (c["name"], c["count"], c["hint"]))
    kinds: dict[str, int] = {}
    for a in data["agents"]:
        kinds[a["kind"]] = kinds.get(a["kind"], 0) + 1
    print("运行形态:", kinds)
    if "--print" not in sys.argv:
        print("已写入:", REGISTRY_PATH)
