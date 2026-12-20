# -*- coding: utf-8 -*-
"""
hub.py —— Agent Dock（代理坞，原 Agent Hub）

一个不依赖第三方库的本地调度服务：
  - 代理注册表（读 registry.json，143 个代理）
  - 任务队列 + 并发工作线程
  - 单代理任务 / 多代理链式编排（上一步输出喂给下一步）
  - 子进程执行、日志落盘、实时尾部读取
  - cron 定时调度
  - SQLite 持久化、HTTP API、静态前端

启动：
    python hub.py             # http://127.0.0.1:8720
    python hub.py --port 8800 --open
"""
from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import importlib.util
import json
import os
import queue
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import registry as registry_mod
from hubkit import __version__ as HUB_VERSION, capability as cap_mod
from hubkit import cron as cron_mod
from hubkit import planner as planner_mod
from hubkit import reports as reports_mod
from hubkit import runtime as rt
from hubkit import security as sec
from hubkit import store as store_mod
from hubkit import views as views_mod
from hubkit import workflows as wf_mod

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(BASE_DIR, "web")
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(DATA_DIR, "logs")
RUN_DIR = os.path.join(DATA_DIR, "runs")
RUNTIME_DIR = os.path.join(DATA_DIR, "runtime")
VENV_DIR = os.path.join(DATA_DIR, "venvs")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
DB_PATH = os.path.join(DATA_DIR, "hub.db")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
OVERRIDES_PATH = os.path.join(DATA_DIR, "overrides.json")
CUSTOM_DIR = os.path.join(DATA_DIR, "custom_agents")
CUSTOM_LOG = os.path.join(LOG_DIR, "custom-agents.log")
PROMPT_LIB_DIR = os.environ.get("AGENT_HUB_PROMPT_LIB") or os.path.join(os.path.expanduser("~"), "提示词工程")

DEFAULT_SETTINGS = {
    "python_exe": sys.executable,
    "concurrency": 2,
    "default_timeout": 900,
    "registry_root": registry_mod.DEFAULT_ROOT,
    "api_keys": {},
    "auto_open_service": True,
    "prompt_lib_dir": PROMPT_LIB_DIR,
    "cron_catchup": True,
    "use_agent_venv": True,
    # v11：傻瓜式环境管理
    "auto_prepare_env": True,
    "env_concurrency": 2,
    "pip_index_url": "",
    "env_timeout_sec": 1800,
    # v16：preparing 超时阈值 / 产物导出目录（空表示未配置）
    "env_prepare_timeout_sec": 600,
    "artifact_export_dir": "",
    "planner_legacy_migrated": False,
    "planner": {
        "enabled": False,
        "profile_id": "",
        "endpoint": "https://api.openai.com/v1/chat/completions",
        "model": "gpt-4o-mini",
        "credential_env": "OPENAI_API_KEY",
        "timeout": 30,
        "max_tokens": 1600,
        "temperature": 0.2,
        "max_calls_per_hour": 30,
    },
}

SERVE_TIMEOUT = 120          # 服务型代理探活等待上限（秒）
STOP_WAIT = 15               # 取消时等待进程收敛的上限（秒）
ALERT_THRESHOLD = 3          # 连续失败多少次写告警
ALERT_LOG = os.path.join(LOG_DIR, "scheduler-alerts.log")

RUN_SAFE = ("script", "api")
SERVE_KINDS = ("streamlit", "gradio", "api", "web")

_db_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def now() -> float:
    return time.time()


def ts_str(t: float | None = None) -> str:
    return datetime.fromtimestamp(t or now()).strftime("%Y-%m-%d %H:%M:%S")


def ensure_dirs() -> None:
    for d in (DATA_DIR, LOG_DIR, RUN_DIR, RUNTIME_DIR, VENV_DIR, BACKUP_DIR, CUSTOM_DIR):
        os.makedirs(d, exist_ok=True)


_MIGRATION_INFO: dict = {}


def db() -> sqlite3.Connection:
    global _conn, _MIGRATION_INFO
    with _db_lock:
        if _conn is None:
            ensure_dirs()
            _MIGRATION_INFO = store_mod.migrate(DB_PATH, BACKUP_DIR)
            _conn = store_mod.connect(DB_PATH)
        return _conn


def q(sql: str, args=(), one: bool = False):
    with _db_lock:
        cur = db().execute(sql, args)
        rows = [dict(r) for r in cur.fetchall()]
        db().commit()
    if one:
        return rows[0] if rows else None
    return rows


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as fh:
            s.update(json.load(fh) or {})
    except (OSError, json.JSONDecodeError):
        pass
    planner_cfg = dict(DEFAULT_SETTINGS["planner"])
    planner_cfg.update(s.get("planner") or {})
    s["planner"] = planner_cfg
    if not s.get("python_exe") or not os.path.exists(str(s.get("python_exe"))):
        s["python_exe"] = sys.executable
    s["concurrency"] = max(1, min(8, int(s.get("concurrency") or 2)))
    s["default_timeout"] = max(30, int(s.get("default_timeout") or 900))
    raw_auto = s.get("auto_prepare_env", True)
    if isinstance(raw_auto, str):
        s["auto_prepare_env"] = raw_auto.strip().lower() not in ("0", "false", "no", "off", "")
    else:
        s["auto_prepare_env"] = bool(raw_auto)
    try:
        s["env_concurrency"] = max(1, min(4, int(s.get("env_concurrency") or 2)))
    except (TypeError, ValueError):
        s["env_concurrency"] = 2
    try:
        s["env_timeout_sec"] = max(30, min(7200, int(s.get("env_timeout_sec") or 1800)))
    except (TypeError, ValueError):
        s["env_timeout_sec"] = 1800
    try:
        s["env_prepare_timeout_sec"] = max(60, min(7200, int(s.get("env_prepare_timeout_sec") or 600)))
    except (TypeError, ValueError):
        s["env_prepare_timeout_sec"] = 600
    s["artifact_export_dir"] = str(s.get("artifact_export_dir") or "").strip()
    s["pip_index_url"] = str(s.get("pip_index_url") or "").strip()
    # 磁盘上是密文，内存里是明文；解密失败时降级为空 map（不阻止启动），原因写入 credentials.error
    raw = s.get("api_keys") or {}
    if isinstance(raw, dict) and raw:
        try:
            s["api_keys"] = sec.decrypt_map(raw)
        except sec.SecurityError as exc:
            print("[凭证] 解密失败：%s" % exc, file=sys.stderr)
            s["api_keys"] = {}
            s["_credential_error"] = str(exc)
    else:
        s["api_keys"] = {}
    return s


def migrate_plaintext_keys() -> dict:
    """首次启动：把 settings.json 里的明文 Key 加密回写。

    加密失败时不动原文件，只报明确错误。
    """
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {"migrated": 0, "skipped": "no-settings"}
    keys = raw.get("api_keys") or {}
    plain = {k: v for k, v in keys.items() if v and not sec.is_encrypted(v)}
    if not plain:
        return {"migrated": 0, "skipped": "already-encrypted"}
    if not sec.platform_supports_encryption():
        raise sec.SecurityError("检测到 %d 个明文凭证，但当前平台不支持 DPAPI，"
                                "已停止写入以避免明文落盘。请在 Windows 上运行。" % len(plain))
    backup = SETTINGS_PATH + ".bak"
    try:
        shutil.copy2(SETTINGS_PATH, backup)
    except OSError as exc:
        raise sec.SecurityError("备份 settings.json 失败，已中止迁移：%s" % exc) from exc
    try:
        raw["api_keys"] = sec.encrypt_map(keys)
        tmp = SETTINGS_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(raw, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, SETTINGS_PATH)
    except sec.SecurityError:
        raise
    except Exception as exc:
        raise sec.SecurityError("加密写回失败，原文件未改动（备份在 %s）：%s" % (backup, exc)) from exc
    return {"migrated": len(plain), "backup": backup}


def save_settings(patch: dict) -> dict:
    s = load_settings()
    for k in ("python_exe", "concurrency", "default_timeout", "registry_root",
              "auto_open_service", "prompt_lib_dir", "cron_catchup", "use_agent_venv"):
        if k in patch and patch[k] not in (None, ""):
            s[k] = patch[k]
    if "auto_prepare_env" in patch and patch["auto_prepare_env"] is not None:
        v = patch["auto_prepare_env"]
        if isinstance(v, str):
            s["auto_prepare_env"] = v.strip().lower() in ("1", "true", "yes", "on")
        else:
            s["auto_prepare_env"] = bool(v)
    if "env_concurrency" in patch and patch["env_concurrency"] not in (None, ""):
        try:
            s["env_concurrency"] = max(1, min(4, int(patch["env_concurrency"])))
        except (TypeError, ValueError):
            raise ValueError("env_concurrency 需要是 1–4 的整数")
    if "env_timeout_sec" in patch and patch["env_timeout_sec"] not in (None, ""):
        try:
            s["env_timeout_sec"] = max(30, min(7200, int(patch["env_timeout_sec"])))
        except (TypeError, ValueError):
            raise ValueError("env_timeout_sec 需要是 30–7200 的整数")
    if "env_prepare_timeout_sec" in patch and patch["env_prepare_timeout_sec"] not in (None, ""):
        try:
            s["env_prepare_timeout_sec"] = max(60, min(7200, int(patch["env_prepare_timeout_sec"])))
        except (TypeError, ValueError):
            raise ValueError("env_prepare_timeout_sec 需要是 60–7200 的整数")
    if "artifact_export_dir" in patch:
        d = str(patch.get("artifact_export_dir") or "").strip()
        if d:
            d = os.path.abspath(os.path.expanduser(d))
            if os.path.exists(d) and not os.path.isdir(d):
                raise ValueError("artifact_export_dir 不是目录：%s" % d)
            if os.name == "nt" and len(d) < 3:
                raise ValueError("artifact_export_dir 路径无效：%s" % d)
        s["artifact_export_dir"] = d
    if "pip_index_url" in patch:
        u = str(patch.get("pip_index_url") or "").strip()
        if u and not re.match(r"^https?://", u):
            raise ValueError("pip 源地址只允许 http:// 或 https:// 开头")
        s["pip_index_url"] = u
    if "planner_legacy_migrated" in patch:
        s["planner_legacy_migrated"] = bool(patch["planner_legacy_migrated"])
    if isinstance(patch.get("planner"), dict):
        cur = dict(s.get("planner") or DEFAULT_SETTINGS["planner"])
        for k, v in patch["planner"].items():
            if k == "enabled":
                cur[k] = bool(v)
            elif k in ("timeout", "max_tokens", "max_calls_per_hour"):
                cur[k] = max(1, int(v))
            elif k == "temperature":
                cur[k] = max(0.0, min(2.0, float(v)))
            elif k == "profile_id":
                cur[k] = str(v or "").strip()
            elif k in ("endpoint", "model", "credential_env"):
                cur[k] = str(v or "").strip() or DEFAULT_SETTINGS["planner"][k]
        s["planner"] = cur
    if isinstance(patch.get("api_keys"), dict):
        keys = dict(s.get("api_keys") or {})
        for k, v in patch["api_keys"].items():
            v = (v or "").strip()
            if v:
                keys[k] = v
            else:
                keys.pop(k, None)
        s["api_keys"] = keys
    s["concurrency"] = max(1, min(8, int(s["concurrency"])))
    s["env_concurrency"] = max(1, min(4, int(s.get("env_concurrency") or 2)))
    s["env_timeout_sec"] = max(30, min(7200, int(s.get("env_timeout_sec") or 1800)))
    s["env_prepare_timeout_sec"] = max(60, min(7200, int(s.get("env_prepare_timeout_sec") or 600)))
    s["artifact_export_dir"] = str(s.get("artifact_export_dir") or "").strip()
    ensure_dirs()
    disk = dict(s)
    disk["api_keys"] = sec.encrypt_map(s.get("api_keys") or {})   # 落盘一律密文
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(disk, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS_PATH)
    return s


def public_settings(s: dict | None = None) -> dict:
    s = s if s is not None else load_settings()
    out = {k: v for k, v in s.items() if not k.startswith("_") and k != "api_keys"}
    out["api_keys"] = {k: True for k, v in (s.get("api_keys") or {}).items() if v}
    out["api_key_fp"] = {k: sec.fingerprint(v) for k, v in (s.get("api_keys") or {}).items() if v}
    out["python_ok"] = bool(s.get("python_exe") and os.path.exists(s["python_exe"]))
    out["npm_ok"] = bool(shutil.which("npm"))
    out["encryption"] = "DPAPI" if sec.platform_supports_encryption() else "unavailable"
    out["credential_error"] = s.get("_credential_error")
    p = dict(s.get("planner") or {})
    out["planner"] = p                       # 只有配置项，没有 Key
    out["planner_key_ready"] = bool((s.get("api_keys") or {}).get(p.get("credential_env") or ""))
    return out


# --------------------------------------------------------------------------- #
# 运行环境（streamlit / gradio 这类框架依赖）
# --------------------------------------------------------------------------- #
ENV_TASKS: dict[str, dict] = {}
ENV_WHITELIST = {"streamlit", "gradio"}


def env_status() -> dict:
    try:
        summary = env_task_summary()
    except Exception:
        summary = {"queued": 0, "running": 0, "success": 0, "failed": 0, "interrupted": 0,
                   "stopped": 0, "active": 0, "total": 0}
    return {
        "streamlit": _mod_ok("streamlit"),
        "gradio": _mod_ok("gradio"),
        "npm": bool(shutil.which("npm")),
        "python": "%s %s" % (platform_label(), sys.version.split()[0]),
        "tasks": [dict(v) for v in sorted(ENV_TASKS.values(), key=lambda x: x["started"], reverse=True)][:8],
        "env_tasks": summary,
    }


def platform_label() -> str:
    return {"nt": "Windows", "posix": "Linux"}.get(os.name, os.name)


def start_env_install(pkg: str) -> dict:
    pkg = (pkg or "").strip().lower()
    if pkg not in ENV_WHITELIST:
        raise ValueError("只支持安装：%s" % "、".join(sorted(ENV_WHITELIST)))
    task_id = uuid.uuid4().hex[:8]
    log_path = os.path.join(LOG_DIR, "env-%s-%s.log" % (pkg, task_id))
    task = {"id": task_id, "pkg": pkg, "status": "running", "started": now(),
            "ended": None, "log_path": log_path, "error": None}
    ENV_TASKS[task_id] = task
    s = load_settings()

    def run():
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(log_path, "w", encoding="utf-8") as lf:
            lf.write("# %s 安装 %s\n# %s -m pip install %s\n\n" % (ts_str(), pkg, s["python_exe"], pkg))
            lf.flush()
            cmd = [s["python_exe"], "-m", "pip", "install", "--disable-pip-version-check", pkg]
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                lock = threading.Lock()
                _pump(proc.stdout, lf, lock)
                code = proc.wait()
                task["status"] = "success" if code == 0 else "failed"
                if code != 0:
                    task["error"] = "pip 退出码 %s" % code
            except Exception as exc:
                task["status"] = "failed"
                task["error"] = str(exc)
                lf.write("\n[失败] %s\n" % exc)
            task["ended"] = now()
            lf.write("\n# 结束：%s\n" % task["status"])

    threading.Thread(target=run, daemon=True, name="hub-env-%s" % pkg).start()
    return task


# --------------------------------------------------------------------------- #
# 代理注册表
# --------------------------------------------------------------------------- #
BUILTIN_AGENTS = [
    {
        "id": "hub-selfcheck",
        "name": "中台自检代理",
        "slug": "selfcheck",
        "category": "中台内置",
        "category_key": "builtin",
        "category_hint": "不依赖外部服务，用来验证调度链路",
        "path": os.path.join(BASE_DIR, "builtins"),
        "rel": os.path.join("builtins", "selfcheck.py"),
        "desc": "读取任务提示词，打印运行环境与凭证注入情况，产出回执文件，用固定格式回传摘要。用来验证排队、执行、日志、链式接力是否通畅。",
        "zh": "中台内置自检代理，跑一遍就能确认调度管道、日志回传与链式接力都通",
        "zh_curated": True,
        "tags": ["中台", "自检"],
        "kind": "script",
        "runnable": True,
        "entry": "selfcheck.py",
        "requirements": [],
        "env_keys": [],
        "files": 1,
        "doc_url": "",
    },
    {
        "id": "builtin-stats",
        "name": "统计视图代理",
        "slug": "stats_view",
        "category": "中台内置",
        "category_key": "builtin",
        "category_hint": "只读驻留：把任务统计算成看板快照",
        "path": os.path.join(BASE_DIR, "builtins"),
        "rel": os.path.join("builtins", "stats_view.py"),
        "desc": "只读驻留代理：按受限数据源计算任务总数、成功率、失败原因、代理分布与 7 天趋势，产出视图快照。不能查库、不能执行任意 SQL。",
        "zh": "内置统计代理，只读任务与事件数据，负责生成总览看板快照",
        "zh_curated": True,
        "tags": ["中台", "统计", "只读", "视图"],
        "kind": "builtin",
        "runnable": False,
        "entry": "",
        "requirements": [],
        "env_keys": [],
        "files": 1,
        "doc_url": "",
    },
    {
        "id": "builtin-monitor",
        "name": "监控视图代理",
        "slug": "monitor_view",
        "category": "中台内置",
        "category_key": "builtin",
        "category_hint": "只读驻留：把健康与运行态算成看板快照",
        "path": os.path.join(BASE_DIR, "builtins"),
        "rel": os.path.join("builtins", "monitor_view.py"),
        "desc": "只读驻留代理：读取健康六段、端口占用、定时状态与告警，产出视图快照；只走受限只读接口，不直接访问数据库。",
        "zh": "内置监控代理，只读健康与运行态，负责生成运维看板快照",
        "zh_curated": True,
        "tags": ["中台", "监控", "只读", "视图"],
        "kind": "builtin",
        "runnable": False,
        "entry": "",
        "requirements": [],
        "env_keys": [],
        "files": 1,
        "doc_url": "",
    },
]

_AGENTS: dict[str, dict] = {}
_AGENT_META: dict = {}


def load_registry(force: bool = False) -> dict:
    global _AGENTS, _AGENT_META
    s = load_settings()
    root = s.get("registry_root") or registry_mod.DEFAULT_ROOT
    if force:
        meta = registry_mod.build(root)
    else:
        meta = registry_mod.load_or_build(root)
    agents = list(meta.get("agents", [])) + BUILTIN_AGENTS
    for a in agents:
        a.setdefault("source", "builtin" if a.get("category_key") == "builtin" else "repo")
    cats = [c for c in meta.get("categories", [])]
    if cats:
        cats.insert(0, {"key": "builtin", "name": "中台内置", "hint": "不依赖外部服务，用来验证调度链路",
                        "count": len(BUILTIN_AGENTS)})
    _AGENT_META = {k: v for k, v in meta.items() if k != "agents"}
    _AGENT_META["categories"] = cats
    _AGENT_META["count"] = len(agents)
    _AGENTS = {a["id"]: a for a in agents}
    _merge_custom_agents()          # custom > overrides > 扫描结果
    _AGENT_META["count"] = len(_AGENTS)
    return meta


def agent_by_id(aid: str) -> dict | None:
    return _AGENTS.get(aid)


def _mod_ok(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def modes_for(agent: dict) -> list[str]:
    if not agent.get("runnable"):
        return []
    if agent.get("source") == "custom" and not (agent.get("enabled") and agent.get("acknowledged")):
        return []                      # 禁用 / 未确认的自定义代理不可调度
    kind = agent.get("kind")
    if kind in ("streamlit", "gradio"):
        return ["serve"]
    if kind == "api":
        return ["serve", "run"]
    if kind == "web":
        return ["serve"]
    if kind == "script":
        return ["run"]
    return []


def preflight(agent: dict) -> dict:
    """调度前置检查：能不能跑、缺什么。"""
    s = load_settings()
    modes = modes_for(agent)
    reasons: list[str] = []
    missing_env: list[str] = []
    missing_mod: list[str] = []
    warnings: list[str] = []

    if not modes:
        if agent.get("source") == "custom":
            if not agent.get("acknowledged"):
                reasons.append("未完成信任确认，不可调度")
            elif not agent.get("enabled"):
                reasons.append("该自定义代理已禁用")
            elif agent.get("kind") == "skill":
                reasons.append("技能包只做登记，不直接调度")
            else:
                reasons.append("该模块不含可执行入口，属于技能或纯文档")
        else:
            reasons.append("该模块不含可执行入口，属于技能或纯文档")
    kind = agent.get("kind")
    entry = agent.get("entry") or ""
    if modes and kind != "web" and not entry:
        reasons.append("未找到 Python 入口文件")
    elif modes and kind != "web" and not os.path.exists(os.path.join(agent["path"], entry)):
        reasons.append("入口文件不存在：%s" % entry)

    if kind == "web":
        if not shutil.which("npm"):
            reasons.append("未检测到 npm，无法启动前端工程")
    elif kind == "streamlit" and not _mod_ok("streamlit"):
        reasons.append("解释器未安装 streamlit，需先装运行环境")
    elif kind == "gradio" and not _mod_ok("gradio"):
        reasons.append("解释器未安装 gradio，需先装运行环境")

    provided = set((s.get("api_keys") or {}).keys())
    env_ok = {k.upper() for k in provided}
    for key in agent.get("env_required") or agent.get("env_keys") or []:
        if key not in env_ok and not os.environ.get(key):
            missing_env.append(key)
    if missing_env:
        reasons.append("缺少 %d 个凭证：%s" % (len(missing_env), "、".join(missing_env[:4])))

    opt_env = [k for k in (agent.get("env_optional") or []) if k not in env_ok]
    if opt_env:
        warnings.append("可选项可留空：%s（走代码里的默认值）" % "、".join(opt_env[:5]))

    reqs = agent.get("requirements") or []
    if reqs:
        warnings.append("依赖清单 %d 项，首次运行需 pip install -r requirements.txt" % len(reqs))

    return {
        "modes": modes,
        "ready": not reasons,
        "reasons": reasons,
        "missing_env": missing_env,
        "missing_modules": missing_mod,
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- #
# 凭证中心：固定清单 + 自定义定义 + 自定义代理声明的合并视图（实现见 P6-3 段）
# --------------------------------------------------------------------------- #
def _agent_env_brief(agent: dict) -> dict:
    """列表/toolbar 用的轻量环境状态（完整版走 /api/agents/<id>/env）。"""
    try:
        st = agent_env_state(agent)
        return {"ready": st["ready"], "mode": st["mode"], "has_requirements": st["has_requirements"],
                "needs_env": st["needs_env"], "requirement_count": st["requirement_count"],
                "has_venv": st["has_venv"]}
    except Exception:
        return {"ready": False, "mode": "unknown", "has_requirements": False, "needs_env": False,
                "requirement_count": 0, "has_venv": False}


def agent_public(agent: dict) -> dict:
    pf = preflight(agent)
    return {
        "id": agent["id"],
        "name": agent["name"],
        "slug": agent.get("slug"),
        "category": agent.get("category"),
        "category_key": agent.get("category_key"),
        "rel": agent.get("rel"),
        "path": agent.get("path"),
        "desc": agent.get("desc"),
        "zh": agent.get("zh") or "",
        "tags": agent.get("tags") or [],
        "zh_curated": bool(agent.get("zh_curated")),
        "kind": agent.get("kind"),
        "entry": agent.get("entry"),
        "env_keys": agent.get("env_keys") or [],
        "env_required": agent.get("env_required") or [],
        "env_optional": agent.get("env_optional") or [],
        "requirements": (agent.get("requirements") or [])[:12],
        "env": _agent_env_brief(agent),
        "doc_url": agent.get("doc_url"),
        "ready": pf["ready"],
        "modes": pf["modes"],
        "reasons": pf["reasons"],
        "warnings": pf["warnings"],
        "missing_env": pf["missing_env"],
        "source": agent.get("source") or "repo",
        "custom": agent.get("source") == "custom",
        "enabled": agent.get("enabled", True),
        "acknowledged": agent.get("acknowledged", True),
        "side_effect": agent.get("side_effect"),
        "unattended": agent.get("unattended"),
        "notes": agent.get("notes") or "",
    }


# --------------------------------------------------------------------------- #
# 自定义智能体：用户本地脚本/目录的登记与管理（P6-2）
#
# 安全边界：
#   * 目录只能是「代理仓库根」或其子目录，或 data/custom_agents/ 下的子目录；
#   * 入口必须是目录内的相对路径，禁止绝对路径、盘符、~、..、符号链逃逸；
#   * 只登记路径与凭证键名，不存任何凭证值，也不自动装依赖、不自动执行代码；
#   * 必须信任确认（acknowledged=1）才可启用，启用才可能进入调度。
# --------------------------------------------------------------------------- #
CUSTOM_KINDS = ("script", "streamlit", "web", "gradio", "skill")
CUSTOM_RUNNABLE_KINDS = ("script", "streamlit", "web", "gradio")
CUSTOM_SIDE_EFFECTS = ("read_only", "local_write", "external_api", "destructive")
CUSTOM_KIND_CN = {"script": "命令行脚本", "streamlit": "Streamlit 页面", "web": "前端工程",
                  "gradio": "Gradio 页面", "skill": "技能包（不可直接调度）"}
CUSTOM_SIDE_EFFECT_CN = {"read_only": "只读", "local_write": "写本地文件",
                         "external_api": "调外部接口", "destructive": "有破坏性"}
ENV_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,47}$")
CUSTOM_NAME_MAX = 80
CUSTOM_DESC_MAX = 300
CUSTOM_TIMEOUT_MIN = 10
CUSTOM_TIMEOUT_MAX = 7200


def _inside_path(child: str, parent: str) -> bool:
    """child 是否等于 parent 或位于其下（大小写不敏感、已 realpath 归一）。"""
    try:
        c = os.path.normcase(os.path.realpath(child))
        p = os.path.normcase(os.path.realpath(parent))
        return c == p or os.path.commonpath([c, p]) == p
    except (ValueError, OSError):
        return False


def custom_allowed_roots() -> list[str]:
    """允许登记的两个根：代理仓库根、data/custom_agents。"""
    s = load_settings()
    roots = []
    for r in (s.get("registry_root") or registry_mod.DEFAULT_ROOT, CUSTOM_DIR):
        try:
            roots.append(os.path.realpath(r))
        except OSError:
            continue
    return roots


def resolve_custom_root(root_dir: str) -> str:
    raw = (root_dir or "").strip().strip('"')
    if not raw:
        raise ValueError("目录不能为空")
    if "\x00" in raw:
        raise ValueError("目录含非法字符")
    if raw.startswith("~"):
        raise ValueError("不支持 ~ 开头的目录，请填绝对路径")
    real = os.path.realpath(os.path.expanduser(raw))
    if not os.path.isdir(real):
        raise ValueError("目录不存在：%s" % raw)
    allowed = custom_allowed_roots()
    if not any(_inside_path(real, a) for a in allowed):
        raise ValueError("目录不在允许范围：只能是代理仓库根或 data/custom_agents 下的目录")
    return real


def check_custom_entry(root_real: str, entry: str) -> str:
    """入口必须是 root_dir 内的相对文件路径。"""
    raw = (entry or "").strip().strip('"').replace("\\", "/")
    if not raw:
        raise ValueError("入口不能为空")
    if raw.startswith("/") or re.match(r"^[a-zA-Z]:", raw) or raw.startswith("~"):
        raise ValueError("入口必须是相对路径，不能是绝对路径或盘符路径")
    if "\x00" in raw:
        raise ValueError("入口含非法字符")
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise ValueError("入口不允许包含 ..（禁止路径穿越）")
    full = os.path.realpath(os.path.join(root_real, *parts))
    if not _inside_path(full, root_real):
        raise ValueError("入口越出登记目录（禁止路径穿越）")
    if not os.path.isfile(full):
        raise ValueError("入口文件不存在：%s" % raw)
    return "/".join(parts)


def _norm_env_keys(value, field: str) -> list[str]:
    """凭证只收键名：大写、正则校验、不允许带值。"""
    if value is None:
        return []
    items = value if isinstance(value, list) else re.split(r"[,，\s]+", str(value))
    out: list[str] = []
    for item in items:
        key = str(item).strip().upper()
        if not key:
            continue
        if "=" in key or ":" in key:
            raise ValueError("%s 只能填键名，不要带值（%s）" % (field, key.split("=")[0]))
        if not ENV_KEY_RE.match(key):
            raise ValueError("%s 键名不合法：%s（大写字母开头，仅 A-Z 0-9 _，2-48 位）" % (field, key))
        if key not in out:
            out.append(key)
    if len(out) > 40:
        raise ValueError("%s 最多 40 个键名" % field)
    return out


def _custom_rows() -> list[dict]:
    try:
        rows = q("SELECT * FROM custom_agents ORDER BY created_at, id")
    except sqlite3.Error:
        return []
    return [_custom_row(r) for r in rows]


def _custom_row(row) -> dict:
    row = dict(row)
    for key, field, default in (("tags_json", "tags", []), ("env_required_json", "env_required", []),
                                ("env_optional_json", "env_optional", [])):
        raw = row.pop(key, None)
        try:
            val = json.loads(raw) if raw else list(default)
        except (TypeError, ValueError):
            val = list(default)
        row[field] = val if isinstance(val, list) else list(default)
    row["enabled"] = bool(row.get("enabled"))
    row["acknowledged"] = bool(row.get("acknowledged"))
    row["unattended"] = bool(row.get("unattended"))
    return row


def custom_rows() -> list[dict]:
    return _custom_rows()


def custom_agent_row(cid: str) -> dict | None:
    row = q("SELECT * FROM custom_agents WHERE id=?", (cid,), one=True)
    return _custom_row(row) if row else None


def _custom_id(name: str, root_real: str, entry: str) -> str:
    digest = hashlib.sha1(("%s|%s|%s" % (name, root_real, entry)).encode("utf-8")).hexdigest()[:8]
    base = "custom-" + digest
    cid, n = base, 1
    while True:
        exists = q("SELECT id FROM custom_agents WHERE id=?", (cid,), one=True)
        if not exists and cid not in _AGENTS:
            return cid
        n += 1
        cid = "%s-%d" % (base, n)


def _custom_agent_dict(row: dict) -> dict:
    """把一行登记翻译成与 registry 同构的 agent 字典（供调度、能力卡、抽屉复用）。"""
    runnable = row["kind"] in CUSTOM_RUNNABLE_KINDS and row["enabled"] and row["acknowledged"]
    entry = row.get("entry") or ""
    return {
        "id": row["id"],
        "name": row["name"],
        "slug": entry.split("/")[-1].rsplit(".", 1)[0] if entry else "custom",
        "category": row.get("category") or "自定义",
        "category_key": "custom",
        "category_hint": "你自己登记的本地代理",
        "path": row["root_dir"],
        "rel": "%s/%s" % (os.path.basename(row["root_dir"].rstrip("\\/")) or "custom", entry),
        "desc": row.get("description_zh") or row.get("notes") or "自定义登记代理",
        "zh": row.get("description_zh") or row.get("notes") or "自定义登记代理",
        "zh_curated": bool(row.get("description_zh")),
        "tags": list(row.get("tags") or []),
        "kind": row["kind"],
        "runnable": runnable,
        "entry": entry,
        "requirements": [],
        "env_keys": sorted(set(row.get("env_required") or []) | set(row.get("env_optional") or [])),
        "env_required": list(row.get("env_required") or []),
        "env_optional": list(row.get("env_optional") or []),
        "files": 0,
        "doc_url": "",
        "sig": "",
        "source": "custom",
        "enabled": row["enabled"],
        "acknowledged": row["acknowledged"],
        "side_effect": row.get("side_effect") or "local_write",
        "unattended": row["unattended"],
        "timeout_hint": row.get("timeout_sec"),
        "notes": row.get("notes") or "",
        "custom_id": row["id"],
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _merge_custom_agents() -> None:
    """把 custom_agents 表合并进内存索引：custom > overrides > 扫描结果。"""
    for aid in [k for k, v in _AGENTS.items() if v.get("source") == "custom"]:
        _AGENTS.pop(aid, None)
    for row in _custom_rows():
        a = _custom_agent_dict(row)
        _AGENTS[a["id"]] = a                # 同 id 时自定义登记覆盖仓库/覆盖层
    cats = [c for c in (_AGENT_META.get("categories") or []) if c.get("key") != "custom"]
    rows = _custom_rows()
    if rows:
        cats.insert(1 if cats and cats[0].get("key") == "builtin" else 0,
                    {"key": "custom", "name": "自定义",
                     "hint": "你自己登记的本地代理", "count": len(rows)})
    if cats:
        _AGENT_META["categories"] = cats


def reload_agents() -> None:
    load_registry(force=False)


def custom_public(row: dict, with_preflight: bool = True) -> dict:
    agent = _custom_agent_dict(row)
    out = {
        "id": row["id"],
        "name": row["name"],
        "description_zh": row.get("description_zh") or "",
        "tags": list(row.get("tags") or []),
        "category": row.get("category") or "自定义",
        "root_dir": row["root_dir"],
        "entry": row["entry"],
        "kind": row["kind"],
        "kind_cn": CUSTOM_KIND_CN.get(row["kind"], row["kind"]),
        "env_required": list(row.get("env_required") or []),
        "env_optional": list(row.get("env_optional") or []),
        "timeout_sec": row.get("timeout_sec") or 300,
        "unattended": bool(row.get("unattended")),
        "side_effect": row.get("side_effect") or "local_write",
        "side_effect_cn": CUSTOM_SIDE_EFFECT_CN.get(row.get("side_effect"), row.get("side_effect")),
        "enabled": bool(row.get("enabled")),
        "acknowledged": bool(row.get("acknowledged")),
        "notes": row.get("notes") or "",
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }
    if with_preflight:
        pf = preflight(agent)
        out["ready"] = pf["ready"]
        out["modes"] = pf["modes"]
        out["reasons"] = pf["reasons"]
        out["missing_env"] = pf["missing_env"]
    return out


def _validate_custom(data: dict, current: dict | None = None, partial: bool = False) -> dict:
    """校验并归一化自定义代理入参；partial=True 时只处理出现的字段。"""
    def has(key):
        return key in data

    out: dict = {}

    if has("name") or not partial:
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("名称不能为空")
        if len(name) > CUSTOM_NAME_MAX:
            raise ValueError("名称过长（最多 %d 字）" % CUSTOM_NAME_MAX)
        out["name"] = name
    if has("description_zh") or has("zh") or not partial:
        desc = str(data.get("description_zh") or data.get("zh") or "").strip()
        if len(desc) > CUSTOM_DESC_MAX:
            raise ValueError("中文描述过长（最多 %d 字）" % CUSTOM_DESC_MAX)
        out["description_zh"] = desc
    if has("tags") or not partial:
        tags = data.get("tags") or []
        if isinstance(tags, str):
            tags = re.split(r"[,，\s]+", tags)
        out["tags"] = [str(t).strip() for t in tags if str(t).strip()][:12]
    if has("category") or not partial:
        out["category"] = (str(data.get("category") or "自定义").strip() or "自定义")[:20]
    if has("notes") or not partial:
        out["notes"] = str(data.get("notes") or "").strip()[:1000]

    root_real = None
    if has("root_dir") or not partial:
        root_real = resolve_custom_root(str(data.get("root_dir") or ""))
        out["root_dir"] = root_real
    elif current:
        root_real = current["root_dir"]

    if has("entry") or not partial:
        if not root_real:
            raise ValueError("先填目录再填入口")
        out["entry"] = check_custom_entry(root_real, str(data.get("entry") or ""))
    elif current and has("root_dir"):
        # 只改目录时，用新目录重新校验旧入口
        out["entry"] = check_custom_entry(root_real, current["entry"])

    if has("kind") or not partial:
        kind = str(data.get("kind") or "").strip().lower()
        if kind not in CUSTOM_KINDS:
            raise ValueError("形态只能是：%s" % " / ".join(CUSTOM_KINDS))
        out["kind"] = kind
    if has("side_effect") or not partial:
        se = str(data.get("side_effect") or "local_write").strip().lower()
        if se not in CUSTOM_SIDE_EFFECTS:
            raise ValueError("副作用只能是：%s" % " / ".join(CUSTOM_SIDE_EFFECTS))
        out["side_effect"] = se
    if has("timeout_sec") or not partial:
        try:
            tmo = int(data.get("timeout_sec") or 300)
        except (TypeError, ValueError):
            raise ValueError("超时必须是整数秒")
        if not (CUSTOM_TIMEOUT_MIN <= tmo <= CUSTOM_TIMEOUT_MAX):
            raise ValueError("超时需在 %d–%d 秒之间" % (CUSTOM_TIMEOUT_MIN, CUSTOM_TIMEOUT_MAX))
        out["timeout_sec"] = tmo
    if has("unattended") or not partial:
        out["unattended"] = _as_bool(data.get("unattended", False), "unattended")
    if has("env_required") or not partial:
        out["env_required"] = _norm_env_keys(data.get("env_required"), "必需凭证")
    if has("env_optional") or not partial:
        out["env_optional"] = _norm_env_keys(data.get("env_optional"), "可选变量")
    overlap = set(out.get("env_required") or []) & set(out.get("env_optional") or [])
    if overlap:
        raise ValueError("同一键不能既是必需又是可选：%s" % "、".join(sorted(overlap)))

    # 信任确认与启用：没确认不能启用
    if has("acknowledged") or has("acknowledge") or not partial:
        ack = _as_bool(data.get("acknowledged", data.get("acknowledge", False)), "acknowledge")
        out["acknowledged"] = ack
    if has("enabled") or not partial:
        enabled = _as_bool(data.get("enabled", False), "enabled")
        ack_final = out.get("acknowledged", (current or {}).get("acknowledged", False))
        if enabled and not ack_final:
            raise ValueError("必须先勾选信任确认（acknowledge=true）才能启用")
        out["enabled"] = enabled
    return out


def _audit_custom(action: str, cid: str, detail: dict | None = None) -> None:
    """审计：只记字段与路径，不记凭证值。"""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        rec = {"at": ts_str(), "action": action, "id": cid,
               "detail": redact(json.dumps(detail or {}, ensure_ascii=False))[:1200]}
        with open(CUSTOM_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def list_custom_agents(enabled: bool | None = None, kw: str = "") -> list[dict]:
    kw = (kw or "").strip().lower()
    out = []
    for row in _custom_rows():
        if enabled is True and not row["enabled"]:
            continue
        if enabled is False and row["enabled"]:
            continue
        if kw:
            hay = " ".join([row["name"], row.get("description_zh") or "", row["root_dir"],
                            row["entry"], row["kind"], " ".join(row.get("tags") or [])]).lower()
            if kw not in hay:
                continue
        out.append(custom_public(row))
    return out


def create_custom_agent(data: dict) -> dict:
    fields = _validate_custom(data, partial=False)
    if fields.get("enabled") and not fields.get("acknowledged"):
        raise ValueError("必须信任确认后才能启用")
    cid = _custom_id(fields["name"], fields["root_dir"], fields["entry"])
    stamp = ts_str()
    q("""INSERT INTO custom_agents(id,name,description_zh,tags_json,category,root_dir,entry,kind,
         env_required_json,env_optional_json,timeout_sec,unattended,side_effect,enabled,acknowledged,
         notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
      (cid, fields["name"], fields["description_zh"], json.dumps(fields["tags"], ensure_ascii=False),
       fields["category"], fields["root_dir"], fields["entry"], fields["kind"],
       json.dumps(fields["env_required"]), json.dumps(fields["env_optional"]),
       fields["timeout_sec"], 1 if fields["unattended"] else 0, fields["side_effect"],
       1 if fields["enabled"] else 0, 1 if fields["acknowledged"] else 0,
       fields["notes"], stamp, stamp))
    _merge_custom_agents()
    _audit_custom("create", cid, {k: fields[k] for k in ("name", "root_dir", "entry", "kind",
                                                         "enabled", "acknowledged", "side_effect")})
    return custom_public(custom_agent_row(cid))


def update_custom_agent(cid: str, patch: dict) -> dict:
    cur = custom_agent_row(cid)
    if not cur:
        raise LookupError("自定义代理不存在：%s" % cid)
    fields = _validate_custom(patch, current=cur, partial=True)
    if not fields:
        raise ValueError("没有可更新的字段")
    merged = dict(cur)
    merged.update(fields)
    if merged["enabled"] and not merged["acknowledged"]:
        raise ValueError("必须先信任确认才能启用")
    cols, args = [], []
    for key in ("description_zh", "category", "root_dir", "entry", "kind", "timeout_sec",
                "side_effect", "notes", "name"):
        if key in fields:
            cols.append("%s=?" % key)
            args.append(fields[key])
    for key in ("enabled", "acknowledged", "unattended"):
        if key in fields:
            cols.append("%s=?" % key)
            args.append(1 if fields[key] else 0)
    if "tags" in fields:
        cols.append("tags_json=?")
        args.append(json.dumps(fields["tags"], ensure_ascii=False))
    if "env_required" in fields:
        cols.append("env_required_json=?")
        args.append(json.dumps(fields["env_required"]))
    if "env_optional" in fields:
        cols.append("env_optional_json=?")
        args.append(json.dumps(fields["env_optional"]))
    cols.append("updated_at=?")
    args.append(ts_str())
    args.append(cid)
    q("UPDATE custom_agents SET %s WHERE id=?" % ", ".join(cols), tuple(args))
    _merge_custom_agents()
    _audit_custom("update", cid, {"changed": sorted(fields.keys()),
                                  "enabled": merged["enabled"]})
    return custom_public(custom_agent_row(cid))


def delete_custom_agent(cid: str) -> dict:
    cur = custom_agent_row(cid)
    if not cur:
        raise LookupError("自定义代理不存在：%s" % cid)
    q("DELETE FROM custom_agents WHERE id=?", (cid,))
    _merge_custom_agents()
    _audit_custom("delete", cid, {"name": cur["name"], "root_dir": cur["root_dir"],
                                  "entry": cur["entry"], "note": "只删登记，目录与历史任务保留"})
    return {"id": cid, "name": cur["name"], "deleted": True, "root_dir": cur["root_dir"]}


def _custom_workdir(agent: dict) -> str:
    entry = (agent.get("entry") or "").replace("/", os.sep)
    sub = os.path.dirname(entry)
    return os.path.join(agent["path"], sub) if sub else agent["path"]


def preview_custom_agent(cid: str) -> dict:
    """预览将执行的命令 / 工作目录 / 解释器 / 注入的凭证键名（不含值）。"""
    row = custom_agent_row(cid)
    if not row:
        raise LookupError("自定义代理不存在：%s" % cid)
    return _preview_from_row(row)


def preview_custom_payload(data: dict) -> dict:
    """未保存时的预览：只做校验与推算，不写库、不执行。"""
    fields = _validate_custom(data, partial=False)
    row = dict(fields, id="custom-preview", created_at="", updated_at="")
    out = _preview_from_row(row)
    out["id"] = ""
    out["unsaved"] = True
    return out


def _preview_from_row(row: dict) -> dict:
    agent = _custom_agent_dict(row)
    s = load_settings()
    modes = modes_for(agent) or (["run"] if row["kind"] == "script" else ["serve"])
    mode = modes[0]
    pyexe = python_for(agent, s)
    cmd = build_cmd(dict(agent, entry=os.path.basename(agent["entry"].replace("/", os.sep))),
                    mode, 0, pyexe)
    shown = ["--server.port=<运行时分到的端口>" if c.startswith("--server.port=") else c for c in cmd]
    provided = {k.upper() for k, v in (s.get("api_keys") or {}).items() if v}
    need = list(row.get("env_required") or [])
    opt = list(row.get("env_optional") or [])
    return {
        "id": row.get("id") or "",
        "command": shown,
        "command_line": " ".join(shown),
        "workdir": _custom_workdir(agent),
        "python": pyexe,
        "kind": row["kind"],
        "kind_cn": CUSTOM_KIND_CN.get(row["kind"], row["kind"]),
        "mode": mode,
        "inject": [k for k in need if k in provided],
        "missing_env": [k for k in need if k not in provided],
        "env_required": need,
        "env_optional": opt,
        "timeout_sec": row.get("timeout_sec") or 300,
        "unattended": bool(row.get("unattended")),
        "acknowledged": bool(row.get("acknowledged")),
        "enabled": bool(row.get("enabled")),
        "side_effect": row.get("side_effect"),
        "will_run": bool(modes_for(agent)),
        "notice": "只显示凭证键名，不显示也不回传值；执行时按声明注入子进程环境。",
    }


def export_custom_agents() -> dict:
    return {"schema_version": 1, "exported_at": ts_str(),
            "agents": [{k: v for k, v in row.items()} for row in _custom_rows()]}


def import_custom_agents(payload: dict) -> dict:
    items = payload.get("agents") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise ValueError("导入内容需要形如 {\"agents\": [...]}")
    if len(items) > 200:
        raise ValueError("一次最多导入 200 条")
    strict = _as_bool(payload.get("strict", False), "strict")
    prepared, errors = [], []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append({"index": i, "error": "条目必须是对象"})
            continue
        try:
            fields = _validate_custom(item, partial=False)
            dup = q("SELECT id FROM custom_agents WHERE name=? AND root_dir=? AND entry=?",
                    (fields["name"], fields["root_dir"], fields["entry"]), one=True)
            if dup:
                errors.append({"index": i, "error": "已存在同名同入口的登记，已跳过", "id": dup["id"]})
                continue
            prepared.append(fields)
        except ValueError as exc:
            errors.append({"index": i, "error": str(exc)})
    if strict and errors:
        raise ValueError("导入校验失败 %d 条，未写入任何登记：%s"
                         % (len(errors), "；".join(e["error"] for e in errors[:3])))
    created = []
    for fields in prepared:
        cid = _custom_id(fields["name"], fields["root_dir"], fields["entry"])
        stamp = ts_str()
        q("""INSERT INTO custom_agents(id,name,description_zh,tags_json,category,root_dir,entry,kind,
             env_required_json,env_optional_json,timeout_sec,unattended,side_effect,enabled,
             acknowledged,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (cid, fields["name"], fields["description_zh"], json.dumps(fields["tags"], ensure_ascii=False),
           fields["category"], fields["root_dir"], fields["entry"], fields["kind"],
           json.dumps(fields["env_required"]), json.dumps(fields["env_optional"]),
           fields["timeout_sec"], 1 if fields["unattended"] else 0, fields["side_effect"],
           1 if fields["enabled"] else 0, 1 if fields["acknowledged"] else 0,
           fields["notes"], stamp, stamp))
        created.append(cid)
    if created:
        _merge_custom_agents()
        _audit_custom("import", ",".join(created), {"count": len(created), "errors": len(errors)})
    return {"created": created, "errors": errors, "count": len(created)}


# --------------------------------------------------------------------------- #
# v14 配置包（bundle）导出 / 导入：只含可迁移元数据，绝不含 settings/DB/日志/凭证
# --------------------------------------------------------------------------- #
BUNDLE_ALLOWED = ("manifest.json", "README.md", "workflow_templates.json",
                  "custom_agents.json", "overrides.json", "descriptions_zh.json")
BUNDLE_MAX_BYTES = 5 * 1024 * 1024
BUNDLE_MAX_ENTRIES = 50
BUNDLE_ZH_PATH = os.path.join(DATA_DIR, "descriptions_zh.json")


def _bundle_load_json(path: str, default):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def export_bundle_bytes() -> bytes:
    import io
    import zipfile
    templates = export_workflows().get("templates") or []
    agents = export_custom_agents().get("agents") or []
    # 只导出覆盖层的非凭证字段（entry/kind/mode/name/category/note/timeout/env 键名）
    overrides = {k: v for k, v in load_overrides().items() if isinstance(v, dict)}
    zh = _bundle_load_json(BUNDLE_ZH_PATH, {})
    manifest = {
        "schema": 1,
        "kind": "agent-hub-bundle",
        "hub_version": HUB_VERSION,
        "db_schema_version": store_mod.SCHEMA_VERSION,
        "exported_at": ts_str(),
        "counts": {"workflow_templates": len(templates), "custom_agents": len(agents),
                   "overrides": len(overrides), "descriptions_zh": len(zh)},
        "files": list(BUNDLE_ALLOWED),
        "excludes": ["data/settings.json", "data/hub.db", "data/backup", "data/logs",
                     "data/runs", "data/venvs", "data/runtime", "凭证值 / API Key"],
    }
    readme = ("# agent-hub 配置包\n\n本包只含工作流模板、自定义代理元数据、覆盖层与中文说明。\n"
              "不包含 settings.json、数据库、运行日志、产物、独立 venv 与任何凭证值。\n"
              "导入方式：POST /api/import/bundle（zip 二进制或 JSON base64），默认冲突跳过，force=true 才覆盖。\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr("README.md", readme)
        zf.writestr("workflow_templates.json",
                    json.dumps({"templates": templates}, ensure_ascii=False, indent=2))
        zf.writestr("custom_agents.json",
                    json.dumps({"agents": agents}, ensure_ascii=False, indent=2))
        zf.writestr("overrides.json", json.dumps(overrides, ensure_ascii=False, indent=2))
        zf.writestr("descriptions_zh.json", json.dumps(zh, ensure_ascii=False, indent=2))
    return buf.getvalue()


def _write_json_atomic(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp-%s" % uuid.uuid4().hex[:6]
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def import_bundle_zip(raw: bytes, force: bool = False) -> dict:
    import io
    import zipfile
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise ValueError("配置包为空")
    raw = bytes(raw)
    if len(raw) > BUNDLE_MAX_BYTES:
        raise ValueError("配置包超过 5MB 上限")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError("不是有效的 zip 配置包")
    with zf:
        infos = zf.infolist()
        if len(infos) > BUNDLE_MAX_ENTRIES:
            raise ValueError("配置包条目过多")
        files: dict[str, bytes] = {}
        for info in infos:
            name = info.filename
            if not name or name.startswith("/") or "\\" in name or ".." in name.split("/") or "/" in name:
                raise ValueError("配置包含非法路径：%s" % name[:80])
            if name not in BUNDLE_ALLOWED:
                raise ValueError("配置包含不允许的文件：%s" % name[:80])
            if name in files:
                raise ValueError("配置包存在重复文件：%s" % name)
            if info.file_size > BUNDLE_MAX_BYTES:
                raise ValueError("配置包单文件过大")
            files[name] = zf.read(info)
    if "manifest.json" not in files:
        raise ValueError("配置包缺少 manifest.json")
    try:
        manifest = json.loads(files["manifest.json"].decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("manifest.json 不是合法 JSON")
    if not isinstance(manifest, dict) or manifest.get("kind") != "agent-hub-bundle":
        raise ValueError("manifest.json 不是 agent-hub 配置包")

    def _read_json(name: str, default):
        if name not in files:
            return default
        try:
            data = json.loads(files[name].decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ValueError("%s 不是合法 JSON" % name)
        return data

    # 1) 工作流模板
    tpl_data = _read_json("workflow_templates.json", {"templates": []})
    if not isinstance(tpl_data, dict):
        raise ValueError("workflow_templates.json 格式不合法")
    tpl_res = import_workflows(dict(tpl_data, force=bool(force)))

    # 2) 自定义代理元数据（仅元数据；本机目录不存在时跳过并报 errors）
    agents_data = _read_json("custom_agents.json", {"agents": []})
    if not isinstance(agents_data, dict) or not isinstance(agents_data.get("agents", []), list):
        raise ValueError("custom_agents.json 格式不合法")
    agents_res = {"created": [], "errors": [], "count": 0}
    if agents_data.get("agents"):
        try:
            agents_res = import_custom_agents({"agents": agents_data["agents"], "strict": False})
        except ValueError as exc:
            agents_res = {"created": [], "errors": [{"index": -1, "error": str(exc)[:200]}], "count": 0}

    # 3) 覆盖层合并：冲突跳过，force 才覆盖
    ov_data = _read_json("overrides.json", {})
    if not isinstance(ov_data, dict):
        raise ValueError("overrides.json 格式不合法")
    cur_ov = load_overrides()
    ov_imported, ov_conflicts, ov_unchanged = [], [], []
    for aid, val in ov_data.items():
        if not isinstance(val, dict):
            continue
        aid = str(aid)
        if aid in cur_ov:
            if cur_ov[aid] == val:
                ov_unchanged.append(aid)
                continue
            if not force:
                ov_conflicts.append(aid)
                continue
        cur_ov[aid] = val
        ov_imported.append(aid)
    if ov_imported:
        _write_json_atomic(OVERRIDES_PATH, cur_ov)

    # 4) 中文说明合并：冲突跳过，force 才覆盖
    zh_data = _read_json("descriptions_zh.json", {})
    if not isinstance(zh_data, dict):
        raise ValueError("descriptions_zh.json 格式不合法")
    cur_zh = _bundle_load_json(BUNDLE_ZH_PATH, {})
    zh_imported, zh_conflicts, zh_unchanged = [], [], []
    for aid, val in zh_data.items():
        aid = str(aid)
        if aid in cur_zh:
            if cur_zh[aid] == val:
                zh_unchanged.append(aid)
                continue
            if not force:
                zh_conflicts.append(aid)
                continue
        cur_zh[aid] = val
        zh_imported.append(aid)
    if zh_imported:
        _write_json_atomic(BUNDLE_ZH_PATH, cur_zh)
        try:
            reload_agents()
        except Exception:
            pass
    log_decision("bundle_import", payload={
        "force": bool(force), "workflow_imported": len(tpl_res.get("imported") or []),
        "agent_created": len(agents_res.get("created") or []),
        "overrides_imported": len(ov_imported), "descriptions_imported": len(zh_imported),
    })
    return {"manifest": manifest,
            "workflow_templates": tpl_res,
            "custom_agents": agents_res,
            "overrides": {"imported": ov_imported, "conflicts": ov_conflicts, "unchanged": len(ov_unchanged)},
            "descriptions_zh": {"imported": zh_imported, "conflicts": zh_conflicts, "unchanged": len(zh_unchanged)},
            "conflicts": {"workflow_templates": tpl_res.get("skipped") or [],
                          "overrides": ov_conflicts, "descriptions_zh": zh_conflicts}}


# --------------------------------------------------------------------------- #
# 模型接口（model_profiles）与自定义凭证定义（credential_defs）——P6-3
#
# 边界：
#   * profile 只存 base_url / model / 凭证键名，永远不存值；
#   * base_url 只允许 http(s)，provider 只允许 openai_compatible / ollama；
#   * 同一时间最多一个 is_default=1；
#   * 中台模型 Key 只在 planner 调用时内存解密，不默认注入代理子进程。
# --------------------------------------------------------------------------- #
MODEL_PROVIDERS = ("openai_compatible", "ollama")
MODEL_PROVIDER_CN = {"openai_compatible": "OpenAI 兼容", "ollama": "本地 Ollama"}
PROFILE_NAME_MAX = 60
PROFILE_MODEL_MAX = 120
PROFILE_URL_MAX = 300
PROFILE_TIMEOUT_MIN, PROFILE_TIMEOUT_MAX = 5, 300
PROFILE_PROBE_TIMEOUT = 5.0
CRED_KINDS = ("required", "optional")
CRED_NOTE_MAX = 200
CRED_AGENTS_MAX = 60
MODEL_TEST_LOG = os.path.join(LOG_DIR, "model-profiles.log")


def _profile_row(row) -> dict:
    row = dict(row)
    for key, default in (("timeout_sec", 30), ("max_tokens", 0), ("rate_limit_per_hour", 0)):
        try:
            row[key] = int(row.get(key) if row.get(key) is not None else default)
        except (TypeError, ValueError):
            row[key] = default
    try:
        row["temperature"] = float(row.get("temperature") if row.get("temperature") is not None else 0.2)
    except (TypeError, ValueError):
        row["temperature"] = 0.2
    row["enabled"] = bool(row.get("enabled"))
    row["is_default"] = bool(row.get("is_default"))
    return row


def model_profiles(only_enabled: bool = False) -> list[dict]:
    sql = "SELECT * FROM model_profiles"
    if only_enabled:
        sql += " WHERE enabled=1"
    sql += " ORDER BY is_default DESC, created_at, id"
    try:
        rows = q(sql)
    except sqlite3.Error:
        return []
    out = []
    for r in rows:
        row = _profile_row(r)
        out.append(row)
    return out


def model_profile(pid: str) -> dict | None:
    if not pid:
        return None
    row = q("SELECT * FROM model_profiles WHERE id=?", (pid,), one=True)
    return _profile_row(row) if row else None


def public_profile(row: dict, s: dict | None = None) -> dict:
    s = s if s is not None else load_settings()
    key = (row.get("credential_env") or "").upper()
    have = bool((s.get("api_keys") or {}).get(key)) if key else row.get("provider") == "ollama"
    out = {k: row.get(k) for k in ("id", "name", "provider", "base_url", "model", "credential_env",
                                   "timeout_sec", "temperature", "max_tokens", "rate_limit_per_hour",
                                   "enabled", "is_default", "created_at", "updated_at")}
    out["provider_cn"] = MODEL_PROVIDER_CN.get(row.get("provider"), row.get("provider"))
    out["credential_configured"] = have
    out["credential_required"] = row.get("provider") != "ollama"
    out["rate_limit"] = int(row.get("rate_limit_per_hour") or 0)
    out["rate_used"] = planner_rate_window(row.get("id") or "")
    return out


def _norm_base_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise ValueError("接口地址不能为空")
    if len(url) > PROFILE_URL_MAX:
        raise ValueError("接口地址过长（最多 %d 字）" % PROFILE_URL_MAX)
    if not re.match(r"^https?://", url, re.I):
        raise ValueError("接口地址只允许 http:// 或 https://")
    rest = url.split("://", 1)[1]
    if not rest or "/" not in rest and "." not in rest.split(":")[0]:
        raise ValueError("接口地址缺少主机名")
    if any(ch in url for ch in (" ", "\t", "\n", "\r", "\x00")):
        raise ValueError("接口地址含空白字符")
    return url.rstrip("/")


def _validate_profile(data: dict, current: dict | None = None, partial: bool = False) -> dict:
    def has(k):
        return k in data and data.get(k) is not None

    out: dict = {}
    cur = current or {}

    if has("name") or not partial:
        name = str(data.get("name") or "").strip()
        if not name:
            raise ValueError("名称不能为空")
        if len(name) > PROFILE_NAME_MAX:
            raise ValueError("名称过长（最多 %d 字）" % PROFILE_NAME_MAX)
        out["name"] = name
    if has("provider") or not partial:
        provider = str(data.get("provider") or "").strip().lower()
        if provider not in MODEL_PROVIDERS:
            raise ValueError("provider 只能是：%s" % " / ".join(MODEL_PROVIDERS))
        out["provider"] = provider
    if has("base_url") or not partial:
        out["base_url"] = _norm_base_url(str(data.get("base_url") or ""))
    if has("model") or not partial:
        model = str(data.get("model") or "").strip()
        if not model:
            raise ValueError("模型名不能为空")
        if len(model) > PROFILE_MODEL_MAX:
            raise ValueError("模型名过长（最多 %d 字）" % PROFILE_MODEL_MAX)
        out["model"] = model
    provider = out.get("provider") or cur.get("provider") or ""
    if has("credential_env") or not partial:
        env = str(data.get("credential_env") or "").strip().upper()
        if env and not ENV_KEY_RE.match(env):
            raise ValueError("凭证键名不合法：%s（大写字母开头，仅 A-Z 0-9 _，2-48 位）" % env)
        if not env and provider != "ollama":
            raise ValueError("除了本地 Ollama，其他接口都要指定凭证键名")
        out["credential_env"] = env
    elif provider == "ollama":
        out["credential_env"] = ""
    if has("timeout_sec") or not partial:
        try:
            tmo = int(data.get("timeout_sec") if data.get("timeout_sec") is not None else 30)
        except (TypeError, ValueError):
            raise ValueError("超时必须是整数秒")
        if not (PROFILE_TIMEOUT_MIN <= tmo <= PROFILE_TIMEOUT_MAX):
            raise ValueError("超时需在 %d–%d 秒之间" % (PROFILE_TIMEOUT_MIN, PROFILE_TIMEOUT_MAX))
        out["timeout_sec"] = tmo
    if has("temperature") or not partial:
        try:
            temp = float(data.get("temperature") if data.get("temperature") is not None else 0.2)
        except (TypeError, ValueError):
            raise ValueError("温度必须是数字")
        if not (0.0 <= temp <= 2.0):
            raise ValueError("温度需在 0–2 之间")
        out["temperature"] = round(temp, 3)
    if has("max_tokens") or not partial:
        try:
            mt = int(data.get("max_tokens") or 0)
        except (TypeError, ValueError):
            raise ValueError("max_tokens 必须是整数")
        if not (0 <= mt <= 32000):
            raise ValueError("max_tokens 需在 0–32000 之间")
        out["max_tokens"] = mt
    if has("rate_limit_per_hour") or not partial:
        try:
            rl = int(data.get("rate_limit_per_hour") or 0)
        except (TypeError, ValueError):
            raise ValueError("每小时上限必须是整数")
        if not (0 <= rl <= 10000):
            raise ValueError("每小时上限需在 0–10000 之间")
        out["rate_limit_per_hour"] = rl
    if has("enabled") or not partial:
        out["enabled"] = _as_bool(data.get("enabled", True), "enabled")
    if has("is_default") or not partial:
        out["is_default"] = _as_bool(data.get("is_default", False), "is_default")
    return out


def _ensure_credential_defined(name: str, note: str = "") -> None:
    """profile 引用的凭证键名若还没定义，补一条自定义定义（只补定义，不存值）。"""
    name = (name or "").upper()
    if not name:
        return
    if q("SELECT name FROM credential_defs WHERE name=?", (name,), one=True):
        return
    if name in fixed_credential_keys():
        return
    stamp = ts_str()
    q("INSERT OR IGNORE INTO credential_defs(name,kind,agents_json,note,is_custom,created_at,updated_at)"
      " VALUES(?,?,?,?,1,?,?)", (name, "required", "[]", note or "模型接口引用，自动补定义", stamp, stamp))


def create_model_profile(data: dict) -> dict:
    fields = _validate_profile(data, partial=False)
    pid = "mp-" + uuid.uuid4().hex[:8]
    stamp = ts_str()
    wanted_default = bool(fields.get("is_default"))
    has_default = q("SELECT COUNT(*) c FROM model_profiles WHERE is_default=1", one=True)["c"]
    if wanted_default or not has_default:
        q("UPDATE model_profiles SET is_default=0, updated_at=?", (stamp,))
        wanted_default = True
    q("""INSERT INTO model_profiles(id,name,provider,base_url,model,credential_env,timeout_sec,
         temperature,max_tokens,rate_limit_per_hour,enabled,is_default,created_at,updated_at)
         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
      (pid, fields["name"], fields["provider"], fields["base_url"], fields["model"],
       fields.get("credential_env") or "", fields["timeout_sec"], fields["temperature"],
       fields["max_tokens"], fields["rate_limit_per_hour"], 1 if fields["enabled"] else 0,
       1 if wanted_default else 0, stamp, stamp))
    if fields.get("credential_env"):
        _ensure_credential_defined(fields["credential_env"])
    if wanted_default:
        _set_planner_profile(pid)
    return public_profile(model_profile(pid))


def update_model_profile(pid: str, patch: dict) -> dict:
    cur = model_profile(pid)
    if not cur:
        raise LookupError("模型接口不存在：%s" % pid)
    fields = _validate_profile(patch, current=cur, partial=True)
    if not fields:
        raise ValueError("没有可更新的字段")
    merged = dict(cur)
    merged.update(fields)
    if merged.get("provider") != "ollama" and not merged.get("credential_env"):
        raise ValueError("除了本地 Ollama，其他接口都要指定凭证键名")
    stamp = ts_str()
    if fields.get("is_default"):
        q("UPDATE model_profiles SET is_default=0, updated_at=?", (stamp,))
    cols, args = [], []
    for key in ("name", "provider", "base_url", "model", "credential_env", "timeout_sec",
                "temperature", "max_tokens", "rate_limit_per_hour"):
        if key in fields:
            cols.append("%s=?" % key)
            args.append(fields[key])
    for key in ("enabled", "is_default"):
        if key in fields:
            cols.append("%s=?" % key)
            args.append(1 if fields[key] else 0)
    cols.append("updated_at=?")
    args.extend([stamp, pid])
    q("UPDATE model_profiles SET %s WHERE id=?" % ", ".join(cols), tuple(args))
    if fields.get("credential_env"):
        _ensure_credential_defined(fields["credential_env"])
    if fields.get("is_default"):
        _set_planner_profile(pid)
    return public_profile(model_profile(pid))


def delete_model_profile(pid: str) -> dict:
    cur = model_profile(pid)
    if not cur:
        raise LookupError("模型接口不存在：%s" % pid)
    q("DELETE FROM model_profiles WHERE id=?", (pid,))
    try:
        q("DELETE FROM planner_call_log WHERE profile_id=?", (pid,))   # 限流计数随接口一起清
    except sqlite3.Error:
        pass
    s = load_settings()
    pl = dict(s.get("planner") or {})
    if (pl.get("profile_id") or "") == pid:
        save_settings({"planner": {"profile_id": ""}})
    left = model_profiles()
    default = next((p["id"] for p in left if p["is_default"]), "")
    return {"id": pid, "name": cur["name"], "deleted": True,
            "default_id": default, "remaining": len(left),
            "hint": "已删除默认接口，请重新指定默认" if (cur["is_default"] and left) else ""}


def set_default_model_profile(pid: str) -> dict:
    cur = model_profile(pid)
    if not cur:
        raise LookupError("模型接口不存在：%s" % pid)
    stamp = ts_str()
    q("UPDATE model_profiles SET is_default=0 WHERE id<>?", (pid,))
    q("UPDATE model_profiles SET is_default=1, updated_at=? WHERE id=?", (stamp, pid))
    _set_planner_profile(pid)
    return public_profile(model_profile(pid))


def _set_planner_profile(pid: str) -> None:
    """把 planner 指向某个 profile，并同步旧的兼容字段。"""
    prof = model_profile(pid)
    if not prof:
        raise LookupError("模型接口不存在：%s" % pid)
    patch = {"profile_id": pid, "model": prof["model"],
             "credential_env": prof.get("credential_env") or ""}
    patch["endpoint"] = planner_endpoint(prof)
    save_settings({"planner": patch})


def planner_endpoint(prof: dict) -> str:
    base = (prof.get("base_url") or "").rstrip("/")
    if prof.get("provider") == "ollama":
        return base + "/api/chat"
    return base + "/chat/completions"


def _probe_profile(prof: dict, probe: bool = True) -> dict:
    """测连通性：只回状态与错误类型，不回显 Key，也不记响应体。"""
    started = time.time()

    def done(ok, err, msg, extra=None):
        out = {"ok": ok, "error_type": err, "message": msg,
               "latency_ms": int((time.time() - started) * 1000)}
        out.update(extra or {})
        return out

    if not prof.get("enabled"):
        return done(False, "config", "该接口已禁用，先启用再测")
    if prof.get("provider") not in MODEL_PROVIDERS:
        return done(False, "config", "provider 不在白名单内")
    if not re.match(r"^https?://", prof.get("base_url") or ""):
        return done(False, "config", "接口地址必须是 http(s)")
    key = ""
    if prof.get("provider") == "openai_compatible":
        env = (prof.get("credential_env") or "").upper()
        if not env:
            return done(False, "config", "这个接口没有指定凭证键名")
        key = (load_settings().get("api_keys") or {}).get(env) or ""
        if not key:
            return done(False, "auth", "未配置凭证 %s" % env)
    if not probe:
        return done(True, "skipped", "只做了配置校验，没有发起网络请求")

    url = planner_endpoint(prof)
    if prof.get("provider") == "ollama":
        body = json.dumps({"model": prof.get("model"), "stream": False,
                           "messages": [{"role": "user", "content": "ping"}]}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
    else:
        body = json.dumps({"model": prof.get("model"), "max_tokens": 8, "temperature": 0,
                           "messages": [{"role": "user", "content": "ping"}]}).encode("utf-8")
        headers = {"Content-Type": "application/json", "Authorization": "Bearer %s" % key}
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    status = 0
    try:
        with urllib.request.urlopen(req, timeout=PROFILE_PROBE_TIMEOUT) as resp:
            status = resp.status
            resp.read(2048)
    except urllib.error.HTTPError as exc:
        status = exc.code
        if status in (401, 403):
            return done(False, "auth", "凭证被拒绝（HTTP %d）" % status, {"status": status})
        if status in (400, 404, 422):
            return done(False, "model", "接口或模型名不对（HTTP %d）" % status, {"status": status})
        if status in (408, 429, 504):
            return done(False, "timeout", "服务端超时/限流（HTTP %d）" % status, {"status": status})
        return done(False, "config", "接口返回 HTTP %d" % status, {"status": status})
    except TimeoutError:
        return done(False, "timeout", "超过 %.0f 秒没有响应" % PROFILE_PROBE_TIMEOUT)
    except (urllib.error.URLError, OSError) as exc:
        return done(False, "network", "连不上：%s" % str(exc)[:120])
    return done(True, "ok", "连通正常（HTTP %d）" % status, {"status": status})


def test_model_profile(pid: str, probe: bool = True) -> dict:
    prof = model_profile(pid)
    if not prof:
        raise LookupError("模型接口不存在：%s" % pid)
    res = _probe_profile(prof, probe=probe)
    res["id"] = pid
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(MODEL_TEST_LOG, "a", encoding="utf-8") as fh:
            fh.write("%s\tprofile=%s err=%s ms=%s\n"
                     % (ts_str(), pid, res.get("error_type"), res.get("latency_ms")))
    except OSError:
        pass
    return res


# ---------- 自定义凭证定义 ---------- #
def _cred_def_row(row) -> dict:
    row = dict(row)
    try:
        agents = json.loads(row.pop("agents_json", "[]") or "[]")
    except (TypeError, ValueError):
        agents = []
    row["agents"] = [str(a) for a in agents if str(a).strip()] if isinstance(agents, list) else []
    row["is_custom"] = bool(row.get("is_custom", 1))
    return row


def credential_def_rows() -> list[dict]:
    try:
        rows = q("SELECT * FROM credential_defs ORDER BY created_at, name")
    except sqlite3.Error:
        return []
    return [_cred_def_row(r) for r in rows]


def credential_def(name: str) -> dict | None:
    row = q("SELECT * FROM credential_defs WHERE name=?", ((name or "").upper(),), one=True)
    return _cred_def_row(row) if row else None


def fixed_credential_keys() -> set[str]:
    """仓库/内置代理声明的键名：这些属于固定清单，不允许再当自定义凭证定义。"""
    keys: set[str] = set()
    for a in _AGENTS.values():
        if a.get("source") == "custom":
            continue
        for k in (a.get("env_required") or []) + (a.get("env_optional") or []):
            keys.add(str(k).upper())
    return keys


def _agent_ref(aid: str) -> dict:
    a = _AGENTS.get(aid)
    if not a:
        return {"id": aid, "name": aid, "missing": True}
    return {"id": aid, "name": a.get("name") or aid}


def _norm_agents(value) -> list[str]:
    if value is None:
        return []
    items = value if isinstance(value, list) else re.split(r"[,，\s]+", str(value))
    out: list[str] = []
    for item in items:
        aid = str(item).strip()
        if not aid:
            continue
        if aid not in _AGENTS:
            raise ValueError("未知代理：%s" % aid)
        if aid not in out:
            out.append(aid)
    if len(out) > CRED_AGENTS_MAX:
        raise ValueError("关联代理最多 %d 个" % CRED_AGENTS_MAX)
    return out


def _validate_cred_def(data: dict, current: dict | None = None, partial: bool = False) -> dict:
    def has(k):
        return k in data and data.get(k) is not None

    out: dict = {}
    cur = current or {}
    if has("name") or not partial:
        name = str(data.get("name") or "").strip().upper()
        if not ENV_KEY_RE.match(name or ""):
            raise ValueError("凭证名不合法：需大写字母开头，仅 A-Z 0-9 _，2–48 位")
        out["name"] = name
    if has("kind") or not partial:
        kind = str(data.get("kind") or "required").strip().lower()
        if kind not in CRED_KINDS:
            raise ValueError("kind 只能是 required / optional")
        out["kind"] = kind
    if has("agents") or not partial:
        out["agents"] = _norm_agents(data.get("agents"))
    if has("note") or not partial:
        note = str(data.get("note") or "").strip()
        if len(note) > CRED_NOTE_MAX:
            raise ValueError("备注过长（最多 %d 字）" % CRED_NOTE_MAX)
        out["note"] = note
    if partial and current and out.get("kind") is None:
        pass
    return out


def create_credential_def(data: dict) -> dict:
    fields = _validate_cred_def(data, partial=False)
    name = fields["name"]
    if name in fixed_credential_keys():
        raise Conflict("固定凭证清单里已经有 %s，不能重复定义" % name)
    if credential_def(name):
        raise Conflict("自定义凭证 %s 已存在" % name)
    stamp = ts_str()
    q("INSERT INTO credential_defs(name,kind,agents_json,note,is_custom,created_at,updated_at)"
      " VALUES(?,?,?,?,1,?,?)", (name, fields["kind"],
                                json.dumps(fields.get("agents") or [], ensure_ascii=False),
                                fields.get("note") or "", stamp, stamp))
    _cred_log("create", name, {"kind": fields["kind"], "agents": fields.get("agents") or []})
    return credential_item(name)


def update_credential_def(name: str, patch: dict) -> dict:
    cur = credential_def(name)
    if not cur:
        raise LookupError("自定义凭证不存在：%s" % name)
    fields = _validate_cred_def(patch, current=cur, partial=True)
    if not fields:
        raise ValueError("没有可更新的字段")
    cols, args = [], []
    if "kind" in fields:
        cols.append("kind=?")
        args.append(fields["kind"])
    if "agents" in fields:
        cols.append("agents_json=?")
        args.append(json.dumps(fields["agents"], ensure_ascii=False))
    if "note" in fields:
        cols.append("note=?")
        args.append(fields["note"])
    cols.append("updated_at=?")
    args.extend([ts_str(), cur["name"]])
    q("UPDATE credential_defs SET %s WHERE name=?" % ", ".join(cols), tuple(args))
    _cred_log("update", cur["name"], {"changed": sorted(fields.keys())})
    return credential_item(cur["name"])


def delete_credential_def(name: str, force: bool = False) -> dict:
    cur = credential_def(name)
    if not cur:
        raise LookupError("自定义凭证不存在：%s" % name)
    key = cur["name"]
    declared = sorted({a["id"] for a in _AGENTS.values()
                       if key in [str(k).upper() for k in (a.get("env_required") or []) + (a.get("env_optional") or [])]})
    referenced = sorted(set(cur["agents"]) | set(declared))
    configured = bool((load_settings().get("api_keys") or {}).get(key))
    if (referenced or configured) and not force:
        raise Conflict(
            "「%s」仍被 %d 个代理引用%s，删除定义不会删除已保存的值；确认要删就带 force=true"
            % (key, len(referenced), "，且已有保存值" if configured else ""))
    q("DELETE FROM credential_defs WHERE name=?", (key,))
    _cred_log("delete", key, {"referenced": referenced, "configured": configured})
    return {"name": key, "deleted": True, "value_kept": configured,
            "still_referenced": referenced}


def _cred_log(action: str, name: str, detail: dict) -> None:
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        rec = {"at": ts_str(), "action": action, "name": name,
               "detail": redact(json.dumps(detail, ensure_ascii=False))[:600]}
        with open(CUSTOM_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ---------- 合并后的凭证清单 ---------- #
def credential_item(name: str) -> dict:
    """单条凭证的合并视图：固定声明 + 自定义定义 + 自定义代理声明。"""
    s = load_settings()
    keys = {k.upper(): v for k, v in (s.get("api_keys") or {}).items() if v}
    key = name.upper()
    decl_required, decl_optional = [], []
    for a in _AGENTS.values():
        req = [str(k).upper() for k in (a.get("env_required") or [])]
        opt = [str(k).upper() for k in (a.get("env_optional") or [])]
        if key in req:
            decl_required.append(a)
        elif key in opt:
            decl_optional.append(a)
    d = credential_def(key)
    extra_ids = [aid for aid in (d or {}).get("agents") or [] if aid not in {a["id"] for a in decl_required + decl_optional}]
    declared_ids = {a["id"] for a in decl_required + decl_optional}
    level = "required" if (decl_required or (d and d["kind"] == "required")) else "optional"
    agents = [{"id": a["id"], "name": a.get("name"), "zh": a.get("zh") or "",
               "custom": a.get("source") == "custom"} for a in decl_required]
    agents += [{"id": a["id"], "name": a.get("name"), "zh": a.get("zh") or "",
                "custom": a.get("source") == "custom"} for a in decl_optional
               if a["id"] not in {x["id"] for x in agents}]
    for aid in extra_ids:
        agents.append(dict(_agent_ref(aid), custom=(_AGENTS.get(aid) or {}).get("source") == "custom"))
    unique = {}
    for a in agents:
        unique.setdefault(a["id"], a)
    agents = list(unique.values())
    configured = key in keys
    return {
        "key": key,
        "name": key,
        "kind": level,
        "level": level,
        "is_custom": bool((d and d["is_custom"]) or (key not in fixed_credential_keys())),
        "defined": bool(d) or key in fixed_credential_keys(),
        "agents": agents[:60],
        "agent_count": len(agents),
        "optional_count": len(decl_optional),
        "custom_agent_count": sum(1 for a in agents if a.get("custom")),
        "configured": configured,
        "fingerprint": sec.fingerprint(keys[key]) if configured else "",
        "from_env": (not configured) and bool(os.environ.get(key)),
        "note": (d or {}).get("note") or "",
        "created_at": (d or {}).get("created_at") or "",
    }


def credentials_catalog() -> dict:
    """固定凭证 + 自定义定义 + 自定义代理声明键名，合并成一张清单。"""
    s = load_settings()
    keys = {k.upper(): v for k, v in (s.get("api_keys") or {}).items() if v}
    names: set[str] = set()
    for a in _AGENTS.values():
        for k in (a.get("env_required") or []) + (a.get("env_optional") or []):
            names.add(str(k).upper())
    defs = credential_def_rows()
    names |= {d["name"] for d in defs}
    items = []
    for name in names:
        it = credential_item(name)
        if it["configured"] and not it["fingerprint"]:
            it["fingerprint"] = sec.fingerprint(keys.get(name, ""))
        items.append(it)
    items.sort(key=lambda x: (x["level"] != "required", -x["agent_count"], x["key"]))
    req = [i for i in items if i["level"] == "required"]
    ready_now = sum(1 for a in _AGENTS.values() if preflight(a)["ready"])
    return {
        "items": items,
        "total_required": len(req),
        "configured_required": sum(1 for i in req if i["configured"]),
        "agents_total": len(_AGENTS),
        "agents_ready": ready_now,
        "custom_defs": [d["name"] for d in defs],
        "custom_total": sum(1 for i in items if i["is_custom"]),
    }


def save_credentials(values: dict, remove: list) -> dict:
    patch = {"api_keys": {}}
    for k, v in (values or {}).items():
        k = (k or "").strip().upper()
        v = (v or "").strip()
        if k and v:
            patch["api_keys"][k] = v
    for k in remove or []:
        k = (k or "").strip().upper()
        if k:
            patch["api_keys"][k] = ""
    if patch["api_keys"]:
        save_settings(patch)
    return credentials_catalog()


# ---------- 旧 planner 配置迁移 ---------- #
def ensure_legacy_profile() -> dict:
    """把 P6-2 之前那组 endpoint/model/credential_env 迁成 legacy profile（幂等）。"""
    s = load_settings()
    if s.get("planner_legacy_migrated"):
        return {"created": False, "skipped": "already-migrated"}
    try:
        count = q("SELECT COUNT(*) c FROM model_profiles", one=True)["c"]
    except sqlite3.Error:
        return {"created": False, "skipped": "no-table"}
    if count:
        save_settings({"planner_legacy_migrated": True})
        return {"created": False, "skipped": "profiles-exist"}
    pl = s.get("planner") or {}
    endpoint = str(pl.get("endpoint") or DEFAULT_SETTINGS["planner"]["endpoint"])
    provider = "ollama" if "/api/chat" in endpoint else "openai_compatible"
    base = re.sub(r"/(chat/completions|api/chat)/?$", "", endpoint) or endpoint
    stamp = ts_str()
    try:
        q("""INSERT INTO model_profiles(id,name,provider,base_url,model,credential_env,timeout_sec,
             temperature,max_tokens,rate_limit_per_hour,enabled,is_default,created_at,updated_at)
             VALUES('legacy','旧版规划配置（迁移）',?,?,?,?,?,?,?,?,?,1,?,?)""",
          (provider, base, str(pl.get("model") or DEFAULT_SETTINGS["planner"]["model"]),
           str(pl.get("credential_env") or "").upper(),
           int(pl.get("timeout") or 30), float(pl.get("temperature") or 0.2),
           int(pl.get("max_tokens") or 0), int(pl.get("max_calls_per_hour") or 0),
           1 if pl.get("enabled") else 0, stamp, stamp))
    except sqlite3.IntegrityError:
        return {"created": False, "skipped": "duplicate"}
    if provider == "openai_compatible" and pl.get("credential_env"):
        _ensure_credential_defined(str(pl["credential_env"]).upper(), "旧版规划配置引用")
    save_settings({"planner": {"profile_id": "legacy"}, "planner_legacy_migrated": True})
    return {"created": True, "id": "legacy"}


def planner_runtime(s: dict | None = None) -> tuple[dict, dict | None]:
    """解析规划器实际要用的接口配置：profile 优先，没有 profile 才回落到旧字段。"""
    s = s if s is not None else load_settings()
    pl = dict(s.get("planner") or {})
    prof = model_profile((pl.get("profile_id") or "").strip())
    if not prof:
        prof = next((p for p in model_profiles() if p["is_default"]), None)
    if prof:
        cfg = {
            "enabled": bool(pl.get("enabled")),
            "provider": prof["provider"],
            "endpoint": planner_endpoint(prof),
            "model": prof["model"],
            "credential_env": prof.get("credential_env") or "",
            "timeout": prof.get("timeout_sec") or 30,
            "max_tokens": prof.get("max_tokens") or pl.get("max_tokens") or 1600,
            "temperature": prof.get("temperature") if prof.get("temperature") is not None else 0.2,
            "max_calls_per_hour": prof.get("rate_limit_per_hour") or pl.get("max_calls_per_hour") or 30,
            "profile_id": prof["id"],
            "profile_name": prof["name"],
        }
        if not cfg["enabled"]:
            cfg["enabled"] = False
        return cfg, prof
    cfg = dict(DEFAULT_SETTINGS["planner"])
    cfg.update(pl)
    cfg["provider"] = "ollama" if "/api/chat" in str(cfg.get("endpoint") or "") else "openai_compatible"
    cfg["profile_id"] = ""
    cfg["profile_name"] = ""
    return cfg, None


def planner_config_public() -> dict:
    s = load_settings()
    cfg, prof = planner_runtime(s)
    out = dict(cfg)
    out.pop("provider", None)
    out["key_ready"] = bool((s.get("api_keys") or {}).get((cfg.get("credential_env") or "").upper())) \
        if cfg.get("credential_env") else bool(prof and prof.get("provider") == "ollama")
    out["profile"] = public_profile(prof, s) if prof else None
    out["profiles"] = [public_profile(p, s) for p in model_profiles()]
    out["rate_limit"] = int((prof or {}).get("rate_limit_per_hour") or 0)
    out["rate_used"] = planner_rate_window((prof or {}).get("id") or "")
    out["legacy"] = {k: (s.get("planner") or {}).get(k) for k in
                     ("endpoint", "model", "credential_env", "timeout", "max_tokens",
                      "temperature", "max_calls_per_hour")}
    return out


# --------------------------------------------------------------------------- #
# 任务执行
# --------------------------------------------------------------------------- #
JOB_QUEUE: "queue.PriorityQueue[tuple]" = queue.PriorityQueue()
RUNNING: dict[str, dict] = {}
_CANCEL: dict[str, threading.Event] = {}      # job_id -> cancel event
_SECRETS_CACHE: list[str] = []               # 当前已知明文，供脱敏使用
_worker_started = False
_workers = 0

# 状态机：只允许这些迁移，越界迁移会写进事件表但不会静默改状态
JOB_STATES = ("queued", "preparing", "running", "waiting_approval", "success", "failed", "stopped", "timeout", "canceled")
JOB_TERMINAL = {"success", "failed", "stopped", "timeout", "canceled"}
STEP_STATES = ("queued", "pending", "running", "waiting_approval", "success", "failed", "stopped", "timeout",
               "canceled", "skipped")
STEP_TERMINAL = {"success", "failed", "stopped", "timeout", "canceled", "skipped"}


class Conflict(RuntimeError):
    """状态冲突（如对已结束任务取消）。映射为 HTTP 409。"""


def secrets_now() -> list[str]:
    """取一份当前明文清单用于脱敏（内存中，不落盘）。"""
    global _SECRETS_CACHE
    try:
        _SECRETS_CACHE = [v for v in (load_settings().get("api_keys") or {}).values() if v]
    except Exception:
        pass
    return _SECRETS_CACHE


def redact(text: str) -> str:
    return sec.redact_text(text, _SECRETS_CACHE or secrets_now())


def free_port(start: int = 8601, end: int = 8999) -> int:
    return rt.free_port(start, end)


def port_open(port: int, timeout: float = 0.4) -> bool:
    return rt.port_open(port, timeout)


def kill_tree(proc, pid: int | None = None) -> dict:
    return rt.kill_tree(proc, pid=pid)


def build_cmd(agent: dict, mode: str, port: int, python_exe: str) -> list[str]:
    kind = agent["kind"]
    entry = agent["entry"]
    if kind == "streamlit":
        return [python_exe, "-m", "streamlit", "run", entry,
                "--server.headless=true",
                "--server.port=%d" % port,
                "--server.address=127.0.0.1",
                "--browser.gatherUsageStats=false",
                "--server.fileWatcherType=none"]
    if kind == "web":
        npm = shutil.which("npm") or "npm"
        return [npm, "run", "dev"]
    if kind == "gradio":
        return [python_exe, entry]
    return [python_exe, entry]


def python_for(agent: dict, s: dict | None = None) -> str:
    """优先用该代理的独立 venv，其次主解释器。"""
    s = s or load_settings()
    if s.get("use_agent_venv") and rt.venv_ready(VENV_DIR, agent["id"]):
        return rt.venv_paths(VENV_DIR, agent["id"])["python"]
    return s["python_exe"]


def step_env(job: dict, agent: dict, prompt: str, port: int) -> dict:
    """子进程环境变量：白名单透传 + 只注入该代理声明的凭证 + 剥掉内部令牌。"""
    s = load_settings()
    extra = {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "HUB_JOB_ID": job["id"],
        "HUB_AGENT_ID": agent["id"],
        "AGENT_PROMPT": prompt,
        "PORT": str(port or ""),
    }
    env = sec.build_child_env(agent, s.get("api_keys") or {}, os.environ, extra)
    if port:
        env["PORT"] = str(port)
        env.setdefault("HOST", "127.0.0.1")
    return env


def log_event(job_id: str, kind: str, message: str = "", step_idx: int | None = None) -> None:
    try:
        q("INSERT INTO job_events(job_id, step_idx, at, kind, message) VALUES(?,?,?,?,?)",
          (job_id, step_idx, now(), kind, redact(message)[:2000]))
    except Exception:
        pass


def set_job_status(job_id: str, status: str, **fields) -> None:
    if status not in JOB_STATES:
        raise ValueError("非法任务状态：%s" % status)
    sets, args = ["status=?"], [status]
    for k, v in fields.items():
        if k not in ("error_type", "error_message", "error", "started_at", "ended_at",
                     "finished_at", "cancel_requested", "parent_job_id", "retry_of",
                     "env_task_id", "retry_env_task"):
            continue
        sets.append("%s=?" % k)
        args.append(v)
    if status in JOB_TERMINAL and "finished_at" not in fields:
        sets.append("finished_at=?")
        args.append(now())
    args.append(job_id)
    q("UPDATE jobs SET %s WHERE id=?" % ", ".join(sets), tuple(args))
    log_event(job_id, "job." + status, fields.get("error_message") or fields.get("error") or "")


def set_step_status(step: dict, status: str, **fields) -> None:
    if status not in STEP_STATES:
        raise ValueError("非法步骤状态：%s" % status)
    sets, args = ["status=?"], [status]
    for k in ("exit_code", "started_at", "ended_at", "log_path", "port", "url", "output",
              "error", "error_type", "error_message", "pid", "agent_python", "artifact_path",
              "approved_at", "approval_note"):
        if k in fields:
            sets.append("%s=?" % k)
            args.append(fields[k])
    args.append(step["id"])
    q("UPDATE steps SET %s WHERE id=?" % ", ".join(sets), tuple(args))
    step.update(fields)
    step["status"] = status


# --------------------------------------------------------------------------- #
# 失败诊断：把「退出码 1」翻译成能直接照做的结论
# --------------------------------------------------------------------------- #
DIAG_RULES = [
    ("needs_interactive_input", ("eoferror", "eof when reading a line", "input(): "),
     "脚本在等待交互输入，已无输入可读", "这类代理原本是命令行问答式；改用它的非交互入口，或在覆盖层里指定 entry"),
    ("missing_credential", ("api key", "api_key", "authenticationerror", "invalid_api_key",
                            "no api key", "set the openai_api_key", "unauthorized"),
     "缺少或错误的 API Key", "到「凭证」页填写该代理声明的 Key 后重跑"),
    ("missing_package", ("modulenotfounderror", "importerror", "no module named",
                         "cannot find module", "is not recognized as an internal"),
     "缺少 Python 依赖包", "在该代理详情里点「建独立环境」，或按日志里的包名单独安装"),
    ("port_conflict", ("address already in use", "errno 10048", "eaddrinuse", "port is already"),
     "端口被占用", "重跑一次让中台重新分配端口；若反复出现，检查是否有残留进程"),
    ("startup_timeout", ("未在", "timed out waiting", "startup"),
     "启动超时，未监听到端口", "确认该代理真的需要 serve 模式；看日志首屏是否报依赖/Key 错误"),
    ("dependency_install_failed", ("pip", "resolutionimpossible", "could not find a version"),
     "依赖安装失败", "看安装日志里的冲突包；可先在该代理 venv 里单独装主依赖"),
    ("killed", ("killed", "terminated", "已被手动停止"),
     "进程被终止", "若是主动停止可忽略；否则检查超时设置与系统内存"),
]
DIAG_FALLBACK = ("exit_nonzero", "进程以非 0 退出码结束", "看日志最后 20 行定位具体报错")


SERVICE_PORT_ADVICE = {
    "6333": ("未检测到本地 Qdrant（默认 6333）", "请先启动 Qdrant 服务后重跑"),
    "11434": ("未检测到本地 Ollama（默认 11434）或所需模型未就绪",
              "请先启动 Ollama，并执行 ollama pull llama3.2（或 openhermes 等提示所需模型）后重跑"),
    "7777": ("本地依赖服务未启动或端口不可达（7777）",
             "该代理可能是常驻 AgentOS/本地服务（约 7777），请先手工启动对应服务后重跑"),
}


def _diagnose_missing_service(low: str) -> dict | None:
    refused = any(n in low for n in ("winerror 10061", "connection refused", "econnrefused",
                                     "connectex", "actively refused", "failed to establish a new connection"))
    model_missing = ("model not found" in low or "model not found" in low.replace("'", "")
                     or ("model" in low and "not found" in low and any(x in low for x in ("ollama", "llama", "openhermes"))))
    if not refused and not model_missing:
        return None
    if ("qdrant" in low or "6333" in low) and refused:
        msg, tip = SERVICE_PORT_ADVICE["6333"]
        return {"error_type": "missing_service", "error_message": msg, "suggestion": tip}
    if "ollama" in low or "11434" in low or model_missing:
        msg, tip = SERVICE_PORT_ADVICE["11434"]
        return {"error_type": "missing_service", "error_message": msg, "suggestion": tip}
    if "7777" in low:
        msg, tip = SERVICE_PORT_ADVICE["7777"]
        return {"error_type": "missing_service", "error_message": msg, "suggestion": tip}
    if refused:
        port = ""
        m = re.search(r"(?:127\.0\.0\.1|localhost|0\.0\.0\.0):(\d{2,5})", low)
        if not m:
            m = re.search(r"port\s+(\d{2,5})", low)
        if m:
            port = m.group(1)
        if port in SERVICE_PORT_ADVICE:
            msg, tip = SERVICE_PORT_ADVICE[port]
            return {"error_type": "missing_service", "error_message": msg, "suggestion": tip}
        return {"error_type": "missing_service",
                "error_message": "本地依赖服务未启动或端口不可达%s" % ("（端口 %s）" % port if port else ""),
                "suggestion": "检查日志中的本地端口（如 Qdrant 6333、Ollama 11434、AgentOS 7777），手工启动对应服务后重跑"}
    return None


def diagnose(log_text: str, exit_code: int | None, phase: str, timed_out: bool = False) -> dict:
    if timed_out:
        return {"error_type": "timeout", "error_message": "步骤超时被终止",
                "suggestion": "调大默认超时，或拆小任务后重跑"}
    if phase == "startup":
        return {"error_type": "startup_timeout",
                "error_message": "服务未在 %d 秒内监听端口" % SERVE_TIMEOUT,
                "suggestion": "看日志是否有依赖/Key 报错；streamlit 类代理确认入口文件是 app.py"}
    low = (log_text or "").lower()
    svc = _diagnose_missing_service(low)
    if svc:
        return svc
    for etype, needles, msg, tip in DIAG_RULES:
        if any(n in low for n in needles):
            return {"error_type": etype, "error_message": msg, "suggestion": tip}
    etype, msg, tip = DIAG_FALLBACK
    return {"error_type": etype, "exit_code": exit_code, "error_message": msg, "suggestion": tip}



def _pump(stream, log_file, lock: threading.Lock) -> None:
    try:
        for raw in iter(stream.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            line = redact(line)          # 日志落盘前脱敏
            with lock:
                log_file.write("[%s] %s\n" % (datetime.now().strftime("%H:%M:%S"), line))
                log_file.flush()
    except Exception:
        pass
    finally:
        try:
            stream.close()
        except Exception:
            pass


def run_step(job: dict, step: dict, prev_output: str) -> dict:
    """执行单个步骤：占端口 → 拉起 → 探活/等待 → 收敛 → 回收端口，全程记录状态机。"""
    if (step.get("step_type") or "agent") == "builtin":
        return run_builtin_step(job, step, prev_output)
    agent = agent_by_id(step["agent_id"])
    set_step_status(step, "running", started_at=now())
    log_event(job["id"], "step.start", "步骤 %d 开始" % (step["idx"] + 1), step["idx"])
    if not agent:
        return _fail_step(step, "failed", "unknown_agent",
                          "代理不在注册表中：%s" % step["agent_id"], "重扫仓库或在覆盖层里补登记", log_path="")

    prompt = (step.get("prompt") or job.get("prompt") or "").strip()
    try:
        prompt = resolve_runtime_value(prompt, job, step["idx"], prev_output or "")
    except Exception as exc:
        log_event(job["id"], "step.variable_error", "步骤变量解析失败：%s" % str(exc), step["idx"])
        return _fail_step(step, "failed", "undefined_variable",
                          "变量解析失败：%s" % exc, "检查 {{inputs.x}} / {{steps.sN.output}} 引用是否存在", log_path="")

    s = load_settings()
    secrets_now()
    mode = step.get("mode") or (modes_for(agent) or ["run"])[0]
    is_serve = mode == "serve"
    log_path = os.path.join(LOG_DIR, "%s-%d.log" % (job["id"][:8], step["idx"]))
    os.makedirs(os.path.dirname(log_path), exist_ok=True)

    port = 0
    if is_serve:
        try:
            port = free_port()
        except Exception as exc:
            return _fail_step(step, "failed", "port_exhausted", "端口池已耗尽：%s" % exc,
                              "停止闲置的服务型代理后重跑", log_path="")

    pyexe = python_for(agent, s)
    # 入口可能在子目录（覆盖层指定），此时工作目录要跟着下沉，否则相对导入会断
    workdir, agent_cmd = agent["path"], agent
    entry = (agent.get("entry") or "")
    if os.sep in entry or "/" in entry:
        entry_norm = entry.replace("/", os.sep)
        sub = os.path.dirname(entry_norm)
        workdir = os.path.join(agent["path"], sub)
        agent_cmd = dict(agent, entry=os.path.basename(entry_norm))
    cmd = build_cmd(agent_cmd, mode, port, pyexe)
    env = step_env(job, agent, prompt, port)
    injected = sec.injected_names(env, s.get("api_keys") or {})

    header = ("# %s\n# 任务 %s / 步骤 %d\n# 代理 %s\n# 形态 %s / 模式 %s\n# 目录 %s\n"
              "# 解释器 %s\n# 命令 %s\n# 已注入凭证 %s\n# %s\n\n"
              % (ts_str(), redact(job["name"]), step["idx"] + 1, agent["name"], agent["kind"], mode,
                 workdir, pyexe, " ".join(cmd),
                 ("、".join(injected) if injected else "无"), "-" * 60))
    with open(log_path, "w", encoding="utf-8") as lf:
        lf.write(header)

    proc, log_file, lock = None, None, threading.Lock()
    exit_code = None
    timed_out = False
    cancelled = False
    phase = "startup" if is_serve else "run"
    url = ""

    try:
        proc, log_file, lock = rt.spawn(cmd, workdir, env, log_path, append=True)
    except Exception as exc:
        if port:
            rt.POOL.release(port)
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write("\n[启动失败] %s\n" % redact(str(exc)))
        return _fail_step(step, "failed", "spawn_failed", "进程启动失败：%s" % exc,
                          "检查解释器路径、入口文件是否存在", log_path=log_path, port=port)

    RUNNING[job["id"]] = {"proc": proc, "step": step, "port": port, "mode": mode, "pid": proc.pid}
    rt.write_handle(RUNTIME_DIR, job["id"], step["idx"],
                    {"pid": proc.pid, "port": port, "agent": agent["id"], "mode": mode})
    set_step_status(step, "running", pid=proc.pid, port=port, log_path=log_path,
                    agent_python=pyexe)
    collector = threading.Thread(target=_pump, args=(proc.stdout, log_file, lock), daemon=True)
    collector.start()

    try:
        if mode == "run" and prompt:
            proc.stdin.write((prompt + "\n").encode("utf-8"))
            proc.stdin.flush()
        proc.stdin.close()
    except Exception:
        pass

    cancel_ev = _CANCEL.setdefault(job["id"], threading.Event())

    try:
        if is_serve:
            deadline = now() + SERVE_TIMEOUT
            while now() < deadline:
                if proc.poll() is not None:
                    break
                if cancel_ev.is_set():
                    cancelled = True
                    break
                if port_open(port, 0.3):
                    url = "http://127.0.0.1:%d" % port
                    break
                time.sleep(0.6)
            if url:
                set_step_status(step, "running", url=url, port=port)
                log_event(job["id"], "step.ready", "服务已就绪：%s" % url, step["idx"])
                phase = "serve"
                while proc.poll() is None:
                    if cancel_ev.is_set():
                        cancelled = True
                        break
                    time.sleep(0.8)
            elif not cancelled:
                timed_out = proc.poll() is None
            exit_code = proc.poll()
        else:
            limit = int(job.get("timeout") or s["default_timeout"])
            deadline = now() + limit
            while proc.poll() is None:
                if cancel_ev.is_set():
                    cancelled = True
                    break
                if now() > deadline:
                    timed_out = True
                    break
                time.sleep(0.15)
            exit_code = proc.poll()
    finally:
        if cancelled or timed_out or (proc.poll() is None):
            killed = kill_tree(proc)
            log_event(job["id"], "step.kill", "结束进程 %s：%s" % (killed.get("pid"), killed.get("method")),
                      step["idx"])
            if exit_code is None:
                exit_code = proc.poll()
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        collector.join(timeout=8)
        RUNNING.pop(job["id"], None)
        if port:
            rt.POOL.release(port)
        rt.clear_handle(RUNTIME_DIR, job["id"], step["idx"])
        try:
            log_file.close()
        except Exception:
            pass

    # 取消可能由另一个线程先杀掉进程，这里统一以「取消位」为准，避免被记成失败
    if cancel_ev.is_set():
        cancelled = True
        timed_out = False

    tail = read_log_tail(log_path, 6000)

    if cancelled:
        return _fail_step(step, "stopped", "canceled", "已被手动停止", "如需继续请重跑", log_path=log_path,
                          port=port, exit_code=exit_code, output=tail, url=url)
    if timed_out:
        return _fail_step(step, "timeout", "timeout",
                          "超时（%d 秒）已终止" % int(job.get("timeout") or s["default_timeout"]),
                          "调大默认超时，或把任务拆小", log_path=log_path, port=port,
                          exit_code=exit_code, output=tail, url=url)
    if is_serve and not url:
        diag = diagnose(tail, exit_code, "startup")
        return _fail_step(step, "failed", diag["error_type"],
                          diag["error_message"] + ("，退出码 %s" % exit_code if exit_code is not None else ""),
                          diag.get("suggestion", ""), log_path=log_path, port=port,
                          exit_code=exit_code, output=tail)
    if exit_code == 0:
        art = ""
        if tail.strip():
            art = reports_mod.write_artifact(os.path.join(RUN_DIR, job["id"]), job["id"],
                                             step["idx"], redact(tail), agent["name"])
            if art:
                log_event(job["id"], "step.artifact", "产物已落盘：%s" % art, step["idx"])
        set_step_status(step, "success", exit_code=0, ended_at=now(), log_path=log_path,
                        port=port, url=url, output=tail, error=None, artifact_path=art)
        log_event(job["id"], "step.success", "步骤 %d 成功" % (step["idx"] + 1), step["idx"])
        return step

    diag = diagnose(tail, exit_code, phase)
    return _fail_step(step, "failed", diag["error_type"],
                      "%s（退出码 %s）" % (diag["error_message"], exit_code),
                      diag.get("suggestion", ""), log_path=log_path, port=port,
                      exit_code=exit_code, output=tail, url=url)


def _fail_step(step: dict, status: str, error_type: str, message: str, suggestion: str = "",
               log_path: str = "", port: int = 0, exit_code=None, output: str = "",
               url: str = "") -> dict:
    msg = redact(message)
    if suggestion:
        msg = "%s｜建议：%s" % (msg, suggestion)
    set_step_status(step, status, error=msg, error_type=error_type, error_message=redact(message),
                    ended_at=now(), log_path=log_path or step.get("log_path") or "",
                    port=port or step.get("port") or 0, exit_code=exit_code,
                    output=output, url=url or step.get("url") or "")
    log_event(step.get("job_id") or "", "step." + status, msg, step.get("idx"))
    return step




def _inside_run(child: str, parent: str) -> bool:
    try:
        return os.path.commonpath([os.path.abspath(child), os.path.abspath(parent)]) == os.path.abspath(parent)
    except ValueError:
        return False


def _builtin_artifact(job_id: str, step_idx: int, filename: str, text: str,
                      title: str = "") -> str:
    """内置动作产物统一落 data/runs/<job_id>/，文件名白名单 + 边界校验。"""
    name = os.path.basename(str(filename or "").strip())
    if not re.match(r"^[A-Za-z0-9_.-]{1,80}$", name) or name in (".", ".."):
        name = "step-%d.md" % (int(step_idx) + 1)
    run_dir = os.path.join(RUN_DIR, str(job_id))
    os.makedirs(run_dir, exist_ok=True)
    path = os.path.normpath(os.path.join(run_dir, name))
    if not _inside_run(path, run_dir):
        return ""
    if path.endswith(".json"):
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(redact(text or ""))
            return path
        except OSError:
            return ""
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# %s\n\n任务：`%s`\n生成：%s\n\n---\n\n"
                     % (title or ("步骤 %d 产物" % (int(step_idx) + 1)), job_id, ts_str()))
            fh.write(redact(text or ""))
        return path
    except OSError:
        return ""


ACTION_LABEL = {
    "refresh_view": "刷新只读视图",
    "export_report": "导出汇总报告",
    "render_digest": "生成日报摘要",
    "analyze_failures": "失败根因分析",
    "render_template_text": "生成规则草稿",
}


def _builtin_refresh_view(view_id: str, job_id: str) -> tuple[str, str]:
    """内置动作 refresh_view：直接算并落快照，不递归创建视图任务。"""
    ensure_views()
    view = q("SELECT * FROM views WHERE view_id=?", (view_id,), one=True)
    if not view:
        raise LookupError("视图不存在：%s" % view_id)
    for f in ("query_json", "refresh_json", "permissions_json"):
        try:
            view[f.replace("_json", "")] = json.loads(view.get(f) or "{}")
        except (TypeError, ValueError):
            view[f.replace("_json", "")] = {}
    payload = view_payload(view)
    body = redact(json.dumps(payload, ensure_ascii=False))
    q("INSERT INTO view_snapshots(view_id,job_id,generated_at,status,payload_json)"
      " VALUES(?,?,?,?,?)", (view_id, job_id, now(), "success", body))
    log_event(job_id, "view.refresh", "内置动作刷新视图 %s（未递归建任务）" % view_id)
    log_decision("view_refresh", job_id=job_id,
                 payload={"view_id": view_id, "status": "success", "via": "builtin"})
    meta = payload.get("meta") if isinstance(payload, dict) else None
    meta_txt = ""
    if isinstance(meta, dict):
        meta_txt = "；生成时快照：%s；统计窗口：最近 %s 天；%s" % (
            meta.get("generated_at") or ts_str(), meta.get("window_days") or 7,
            meta.get("exclude_rule") or "仅业务任务")
    md = "视图 `%s` 已刷新（%s%s）。\n\n```json\n%s\n```" % (
        view_id, view.get("title") or "", meta_txt,
        json.dumps(payload, ensure_ascii=False, indent=1)[:3000])
    return md, body


def _builtin_analyze_failures(args: dict) -> str:
    try:
        days = max(1, min(int(args.get("window_days") or args.get("days") or 7), 30))
    except (TypeError, ValueError):
        days = 7
    focus = str(args.get("focus") or args.get("topic") or "整体失败情况")
    stats = reports_mod.failure_counts(q, days)
    rows = stats["by_error_type"]
    recent = stats["recent"]
    tip_map = {
        "missing_package": "到智能体库为该代理「建独立环境」，或在任务工作区点「补建环境并重跑」。",
        "missing_credential": "到凭证页补齐该代理声明的键名（只写键名，不记录值）。",
        "missing_service": "本地依赖服务未启动（Qdrant 6333 / Ollama 11434 / AgentOS 7777）：手工启动并拉取模型后重跑；中台不会自动启动服务。",
        "timeout": "调大默认超时或拆小任务；确认服务型代理是否真的需要常驻。",
        "startup_timeout": "检查日志首屏是否有缺包/Key 报错；确认入口文件路径。",
        "exit_nonzero": "查看步骤日志最后 20 行，按错误关键词定位。",
        "rate_limit": "等待下一个小时窗口，或调大模型接口的每小时上限。",
        "bad_plan": "检查模型输出形态与 max_tokens，必要时改用规则召回。",
        "approval_rejected": "人工审批拒绝会导致 stopped，不是故障。",
    }
    lines = ["# 失败/告警根因分析草稿（规则草稿）", "",
             "> 规则草稿（需人工或模型完善）：仅基于本地任务与错误类型聚类，不调用外部模型。", "",
             "- 关注点：%s" % focus,
             "- 回溯窗口：最近 %d 天（%s 起）" % (days, stats["since_str"]),
             "- 统计口径：仅 failed/timeout 业务任务；排除 is_test=1 与归档任务；canceled/stopped 单列，不计入失败",
             "- 失败任务（已出结果）：%d 条；canceled/stopped 单列：%d 条"
             % (stats["failed_count"], stats["canceled_stopped"]), "",
             "## 一、错误类型分布", ""]
    if rows:
        lines += ["| 错误类型 | 次数 | 可能原因与建议 |", "| --- | --- | --- |"]
        for r in rows:
            et = r.get("error_type") or "unknown"
            lines.append("| `%s` | %s | %s |" % (et, r["c"], tip_map.get(et, "按日志与事件逐条核对")))
    else:
        lines.append("（窗口内没有失败任务，可继续观察）")
    lines += ["", "## 二、最近失败任务", ""]
    if recent:
        for j in recent:
            lines.append("- `%s` %s（%s）%s" % (
                j["id"], redact(j.get("name") or ""), j.get("error_type") or "unknown",
                ("：" + redact(j.get("error") or "")[:160]) if j.get("error") else ""))
    else:
        lines.append("（暂无失败任务）")
    lines += ["", "## 三、建议下一步", "",
              "1. 优先处理次数最多的错误类型；", "2. 对照步骤日志确认是否缺包/缺凭证/缺本地服务；",
              "3. 修复后在任务工作区重跑，并回填处理结论。", ""]
    return "\n".join(lines)


def _builtin_render_template_text(args: dict) -> tuple[str, str]:
    kind = str(args.get("kind") or "ops_rca").strip().lower()
    banner = "> 规则草稿（需人工或模型完善），不自动对外发送/发布。"
    if kind == "product_draft":
        product = str(args.get("product") or "未命名商品")
        channel = str(args.get("channel") or "站内详情页")
        tone = str(args.get("tone") or "简洁可信")
        text = ("# 商品内容素材包（规则草稿）\n\n%s\n\n- 商品/主题：%s\n- 目标渠道：%s\n- 语气：%s\n\n"
                "## 标题备选\n1. %s｜%s\n2. %s 的 3 个实用亮点\n3. 选 %s 前先看这几条\n\n"
                "## 卖点提纲\n- 核心用途：围绕「%s」给出可验证的使用场景\n- 差异化：材质/规格/服务承诺（请补充真实参数）\n"
                "- 信任点：适用人群、售后说明、常见问题\n\n## 详情页结构\n1. 首屏主张\n2. 场景痛点\n3. 参数与对比\n4. FAQ\n5. 行动提示\n"
                % (banner, product, channel, tone, product, channel, product, product, product))
        return text, "draft-product.md"
    if kind == "support_draft":
        ticket = str(args.get("ticket") or "（未提供工单内容）")
        tone = str(args.get("tone") or "礼貌、克制")
        text = ("# 客服工单摘要与回复草稿\n\n%s\n\n- 语气：%s\n\n## 一句话摘要\n客户反馈：%s\n\n"
                "## 分类建议\n- 问题类型：待人工确认（咨询/故障/退改/其他）\n- 紧急程度：待人工确认\n\n"
                "## 回复草稿（需人工确认后发送）\n您好，感谢反馈。我们已记录您的问题：%s。"
                "接下来会按以下步骤处理：1）核实信息；2）给出处理方案；3）同步进展。如有补充请直接回复。\n"
                % (banner, tone, redact(ticket)[:300], redact(ticket)[:200]))
        return text, "draft-support.md"
    if kind == "rag_audit":
        topic = str(args.get("topic") or "RAG 检索质量")
        instr = str(args.get("instructions") or "给出指标、测试集与改进建议")
        text = ("# RAG 检索质量评估草稿\n\n%s\n\n- 主题：%s\n- 要求：%s\n\n"
                "## 指标建议\n- 召回率@K、MRR、上下文相关性\n- 答案忠实度、引用准确率、拒答率\n\n"
                "## 最小测试集\n- 覆盖事实问答、多跳、同义改写、无答案问题各 5-10 条\n\n"
                "## 改进清单\n1. 切分策略与元数据补全\n2. 混合检索 + 重排\n3. 低置信度拒答与引用展示\n\n"
                "> 真实模型评估需配置凭证或本地 Ollama，本草稿不联网调用，需人工或模型完善。\n"
                % (banner, topic, instr))
        return text, "draft-rag-audit.md"
    topic = str(args.get("topic") or "失败/告警事件")
    days = str(args.get("days") or "7")
    text = ("# 失败/告警根因分析草稿\n\n%s\n\n- 事件：%s\n- 回溯天数：%s\n\n"
            "## 已知事实\n- 见上一步失败聚类与最近失败任务清单\n\n## 根因假设\n1. 依赖缺失或环境不一致\n2. 凭证缺失/失效\n3. 超时或端口占用\n4. 模型输出异常/限流\n\n"
            "## 验证步骤\n1. 对照失败步骤日志首屏\n2. 在任务工作区查看事件时间线\n3. 修复后重跑并对比结果\n\n"
            "## 尚需人工确认\n- 是否存在外部服务变更\n- 是否需要调整定时/重试策略\n"
            % (banner, redact(topic)[:300], days))
    return text, "draft-rca.md"


def _job_inputs(job: dict) -> dict:
    raw = job.get("inputs")
    if isinstance(raw, dict):
        return raw
    try:
        val = json.loads(job.get("inputs_json") or "{}")
        return val if isinstance(val, dict) else {}
    except (TypeError, ValueError):
        return {}


def write_job_task_md(job_id: str) -> str:
    """终态回写 task.md：输入、步骤状态、失败诊断与建议、日志与产物路径。"""
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        return ""
    steps = q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    inputs = _job_inputs(job)
    run_dir = os.path.join(RUN_DIR, job_id)
    path = os.path.join(run_dir, "task.md")
    err = str(job.get("error") or "")
    cause, advice = err, ""
    if "｜建议：" in err:
        cause, advice = err.split("｜建议：", 1)
    fail_step = next((s for s in steps if s.get("status") == "failed"), None)
    if not cause and fail_step:
        fe = str(fail_step.get("error") or "")
        cause = fe.split("｜建议：", 1)[0]
        if "｜建议：" in fe:
            advice = fe.split("｜建议：", 1)[1]
    if not advice:
        for s in steps:
            se = str(s.get("error") or "")
            if "｜建议：" in se:
                advice = se.split("｜建议：", 1)[1]
                if not cause:
                    cause = se.split("｜建议：", 1)[0]
                break
    lines = [
        "# %s" % redact(job.get("name") or job_id),
        "",
        "- 任务 ID：`%s`" % job_id,
        "- 状态：%s" % (job.get("status") or ""),
        "- 创建时间：%s" % ts_str(job.get("created_at")),
        "- 结束时间：%s" % ts_str(job.get("ended_at") or job.get("finished_at")),
    ]
    if job.get("error_type"):
        lines.append("- 错误类型：`%s`" % job.get("error_type"))
    lines += ["", "## 输入", "", "- 提示词：%s" % (redact(job.get("prompt") or "") or "（空）")]
    if inputs:
        try:
            lines.append("- 输入变量：`%s`" % redact(json.dumps(inputs, ensure_ascii=False))[:1000])
        except (TypeError, ValueError):
            pass
    lines += ["", "## 步骤", ""]
    if not steps:
        lines.append("（无步骤记录）")
    for s in steps:
        idx = int(s.get("idx") or 0)
        label = s.get("agent_name") or s.get("action") or s.get("agent_id") or "步骤"
        lines.append("%d. %s — 状态：%s" % (idx + 1, redact(label), s.get("status") or ""))
        if s.get("error_type") or s.get("error"):
            lines.append("   - 错误：`%s` %s" % (s.get("error_type") or "", redact(s.get("error") or "")[:400]))
        lp = s.get("log_path") or os.path.join(LOG_DIR, "%s-%d.log" % (job_id[:8], idx))
        if lp:
            lines.append("   - 日志：`%s`" % lp)
        if s.get("artifact_path"):
            lines.append("   - 产物：`%s`" % s.get("artifact_path"))
    if cause or advice:
        lines += ["", "## 失败诊断与建议", ""]
        if job.get("error_type"):
            lines.append("- 失败类型：`%s`" % job.get("error_type"))
        if cause:
            lines.append("- 摘要：%s" % redact(cause).replace("\n", " ")[:600])
        if advice:
            lines.append("- 建议：%s" % redact(advice).replace("\n", " ")[:600])
        elif job.get("error_type") == "missing_service":
            lines.append("- 建议：请先手工启动所需本地服务（Qdrant 6333 / Ollama 11434 / AgentOS 7777）并拉取模型后重跑")
    arts = [s.get("artifact_path") for s in steps if s.get("artifact_path")]
    if arts:
        lines += ["", "## 产物路径", ""] + ["- `%s`" % a for a in arts]
    logs = []
    for s in steps:
        idx = int(s.get("idx") or 0)
        lp = s.get("log_path") or os.path.join(LOG_DIR, "%s-%d.log" % (job_id[:8], idx))
        if lp and lp not in logs:
            logs.append(lp)
    if logs:
        lines += ["", "## 日志路径", ""] + ["- `%s`" % lp for lp in logs]
    try:
        os.makedirs(run_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return path
    except OSError:
        return ""


def _var_artifact(job_id: str, step_idx: int, ref: str, text: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(ref))[:40] or "var"
    name = "var-step%d-%s-%s.md" % (int(step_idx) + 1, safe, uuid.uuid4().hex[:6])
    run_dir = os.path.join(RUN_DIR, str(job_id))
    os.makedirs(run_dir, exist_ok=True)
    path = os.path.normpath(os.path.join(run_dir, name))
    if not _inside_run(path, run_dir):
        return ""
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("# 变量 %s（任务 %s / 步骤 %d）\n\n%s\n"
                     % (ref, job_id, int(step_idx) + 1, redact(text)))
        return path
    except OSError:
        return ""


def _resolve_step_ref(job_id: str, step_idx: int, ref: str, kind: str) -> str:
    target = ref.split(".")[1]
    rows = q("SELECT * FROM steps WHERE job_id=? AND idx<? ORDER BY idx", (job_id, step_idx))
    hit = None
    if target.startswith("s") and target[1:].isdigit():
        want = int(target[1:]) - 1
        hit = next((r for r in rows if int(r.get("idx") or 0) == want), None)
    else:
        hit = next((r for r in rows if (r.get("alias") or "") == target), None)
        if hit is None:
            hit = next((r for r in rows if (r.get("action") or "") == target), None)
        if hit is None:
            hit = next((r for r in rows if (r.get("agent_id") or "") == target), None)
    if hit is None:
        raise ValueError("undefined_variable: %s（未找到已执行的步骤）" % ref)
    if kind == "output":
        return hit.get("output") or ""
    return hit.get("artifact_path") or ""


def resolve_runtime_value(value, job: dict, step_idx: int, prev_output: str):
    """解析运行时变量：{{prev}} / {{inputs.x}} / {{steps.sN.output|artifact}} / {{steps.alias.output|artifact}}。"""
    job_id = job.get("id") or ""
    inputs = _job_inputs(job)

    def one(ref: str) -> str:
        if ref == "prev":
            val = prev_output or ""
        elif ref.startswith("inputs."):
            key = ref.split(".", 1)[1]
            if key not in inputs:
                raise ValueError("undefined_variable: %s（未提供该输入变量）" % ref)
            val = "" if inputs[key] is None else str(inputs[key])
        elif ref.startswith("steps."):
            parts = ref.split(".")
            if len(parts) < 3 or parts[2] not in ("output", "artifact"):
                raise ValueError("undefined_variable: %s（引用格式不合法）" % ref)
            val = _resolve_step_ref(job_id, step_idx, ref, parts[2])
        else:
            raise ValueError("undefined_variable: 不允许的变量 %s" % ref)
        if len(val) > 4000:
            path = _var_artifact(job_id, step_idx, ref, val)
            log_event(job_id, "step.var_artifact", "变量 %s 超长，已落产物：%s" % (ref, path or "（写入失败）"), step_idx)
            val = val[:1000] + "\n\n[变量 %s 超长，完整内容已落产物：%s]" % (ref, path)
        return val

    def walk(v):
        if isinstance(v, str):
            out = wf_mod.VAR_RE.sub(lambda m: one(m.group(1)), v)
            if len(out) > 4000:
                path = _var_artifact(job_id, step_idx, "long", out)
                out = out[:1000] + "\n\n[变量超长，完整内容已落产物：%s]" % path
            return out
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        return v

    return walk(value)


def run_builtin_step(job: dict, step: dict, prev_output: str) -> dict:
    """执行内置动作步骤：状态机/日志/产物/事件与代理步骤同口径，不拉起子进程。"""
    action = (step.get("action") or "").strip()
    idx = int(step.get("idx") or 0)
    label = ACTION_LABEL.get(action, action or "内置动作")
    set_step_status(step, "running", started_at=now())
    log_event(job["id"], "step.start", "步骤 %d 开始：%s" % (idx + 1, label), idx)
    log_path = os.path.join(LOG_DIR, "%s-%d.log" % (job["id"][:8], idx))
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    try:
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write("# %s\n# 任务 %s / 步骤 %d\n# 内置动作 %s\n# %s\n\n"
                     % (ts_str(), redact(job.get("name") or job["id"]), idx + 1, action, "-" * 60))
    except OSError:
        pass
    if not wf_mod.is_builtin_action(action):
        return _fail_step(step, "failed", "invalid_action",
                          "内置动作不在白名单：%s" % action, "改用模板允许的内置动作", log_path=log_path)
    raw_args = step.get("action_args_json") or step.get("action_args") or "{}"
    if isinstance(raw_args, str):
        try:
            args = json.loads(raw_args or "{}")
        except (TypeError, ValueError):
            args = {}
    else:
        args = raw_args if isinstance(raw_args, dict) else {}
    args = dict(args)
    try:
        args = resolve_runtime_value(args, job, idx, prev_output or "")
    except Exception as exc:
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write("变量解析失败：%s\n" % redact(str(exc)))
        except OSError:
            pass
        return _fail_step(step, "failed", "undefined_variable",
                          "变量解析失败：%s" % exc, "检查模板变量引用与输入，超长变量会落产物", log_path=log_path)
    long_paths = re.findall(r"完整内容已落产物：([^\]\n]+)", json.dumps(args, ensure_ascii=False))
    long_note = ""
    if long_paths:
        uniq = []
        for pth in long_paths:
            if pth not in uniq:
                uniq.append(pth)
        long_note = "超长变量完整内容已落产物：%s\n\n" % "；".join(uniq)
        for pth in uniq:
            log_event(job["id"], "step.var_artifact", "超长变量产物：%s" % pth, idx)
    try:
        artifact = ""
        if action == "refresh_view":
            vid = str(args.get("view_id") or "task_summary_metrics")
            output, body = _builtin_refresh_view(vid, job["id"])
            artifact = _builtin_artifact(job["id"], idx, "view-%s.json" % vid, body,
                                        "视图快照 %s" % vid)
        elif action == "export_report":
            include_test = str(args.get("include_test") or "").strip().lower() in ("1", "true", "yes", "on")
            scope_job = str(args.get("job_id") or "").strip()
            if scope_job in ("current", "self"):
                scope_job = job.get("id") or ""
            scope_batch = str(args.get("batch_id") or "").strip()
            scope_tpl = str(args.get("template_id") or "").strip()
            tasks = reports_mod.list_tasks(
                q, limit=31, job_id=scope_job, batch_id=scope_batch, template_id=scope_tpl,
                include_test=include_test, include_archived=False)
            # 报告自身任务不进入统计（避免 running/failed 的报告任务污染业务报告）
            if not scope_job:
                tasks = [t for t in tasks if t.get("id") != job.get("id")][:30]
            else:
                tasks = tasks[:30]
            # 去噪：步骤引用测试/夹具/demo 代理的历史任务也不进入业务报告
            def _task_noise(t):
                for s in t.get("steps") or []:
                    aid = s.get("agent_id") or ""
                    an = str(s.get("agent_name") or "")
                    if any(k in an for k in ("验收", "自动准备", "示例回执")):
                        return True
                    if _is_test_fixture_agent(aid):
                        return True
                return False
            noise_filtered = sum(1 for t in tasks if _task_noise(t))
            tasks = [t for t in tasks if not _task_noise(t)]
            scope_parts = []
            if scope_job:
                scope_parts.append("当前任务 job_id=%s" % scope_job)
            if scope_batch:
                scope_parts.append("批次 batch_id=%s" % scope_batch)
            if scope_tpl:
                scope_parts.append("模板 template_id=%s" % scope_tpl)
            scope_desc = "；".join(scope_parts) if scope_parts else "业务任务（全部非测试、非归档）"
            exclude_desc = ("已排除归档任务；未排除测试任务（include_test=true）" if include_test
                            else "已排除测试/验收任务（is_test=1）与归档任务")
            if noise_filtered:
                exclude_desc += "；另排除步骤引用测试/夹具代理的历史任务 %d 条" % noise_filtered
            md = reports_mod.tasks_markdown(tasks, {
                "scope": scope_desc, "exclude": exclude_desc,
                "include_test": include_test, "scope_desc": scope_desc,
            })
            title = str(args.get("title") or "任务汇总报告")
            md = md.replace("# 任务汇总报告", "# %s" % title, 1)
            artifact = _builtin_artifact(job["id"], idx, "report.md", md, title)
            output = "报告已生成：%s\n\n%s" % (artifact, md[:4000])
        elif action == "render_digest":
            s = reports_mod.summary(q)
            lines = ["# %s" % (args.get("title") or "任务/运维日报复盘"), "",
                     "- 日期说明：%s" % (args.get("date_note") or "今天"),
                     "- 生成时间：%s" % ts_str(), "",
                     "## 一、任务概况", "",
                     "- 任务总数 %d，成功 %d，失败 %d，运行/排队 %d，成功率 %.1f%%"
                     % (s["total"], s["success"], s["failed"], s["running"], s["success_rate"]),
                     "- 近 7 天：总 %d，成功 %d，失败 %d，成功率 %.1f%%"
                     % (s["recent7"]["total"], s["recent7"]["success"], s["recent7"]["failed"],
                        s["recent7"]["success_rate"]), "",
                     "## 二、失败原因 Top", ""]
            if s["by_error_type"]:
                for r in s["by_error_type"][:5]:
                    lines.append("- `%s`：%d 次" % (r.get("error_type") or "unknown", r["c"]))
            else:
                lines.append("- 暂无失败记录")
            alerts = q("SELECT name,consecutive_failures,alerted FROM schedules"
                       " WHERE alerted=1 OR consecutive_failures>0 ORDER BY consecutive_failures DESC LIMIT 5")
            lines += ["", "## 三、定时与告警", ""]
            if alerts:
                for a in alerts:
                    lines.append("- %s：连续失败 %d 次%s" % (
                        a["name"], a.get("consecutive_failures") or 0,
                        "（已告警）" if a.get("alerted") else ""))
            else:
                lines.append("- 定时任务无告警")
            envs = env_task_summary()
            lines += ["", "## 四、环境任务", "",
                      "- 排队 %d / 运行 %d / 成功 %d / 失败 %d / 中断 %d"
                      % (envs.get("queued", 0), envs.get("running", 0), envs.get("success", 0),
                         envs.get("failed", 0), envs.get("interrupted", 0)),
                      "", "## 五、下一步建议", "",
                      "1. 优先处理失败次数最多的错误类型；", "2. 对待重试/告警的定时任务人工确认；",
                      "3. 本摘要为规则草稿，需人工复核后使用。", ""]
            output = "\n".join(lines)
            artifact = _builtin_artifact(job["id"], idx, "step-%d.md" % (idx + 1), output,
                                        args.get("title") or "日报摘要")
        elif action == "analyze_failures":
            output = _builtin_analyze_failures(args)
            artifact = _builtin_artifact(job["id"], idx, "step-%d.md" % (idx + 1), output,
                                        "失败根因分析草稿")
        else:  # render_template_text
            output, fname = _builtin_render_template_text(args)
            artifact = _builtin_artifact(job["id"], idx, fname, output, "规则草稿")
        output = redact((long_note + (output or "")) if long_note else output)
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(output[:6000] + "\n")
        except OSError:
            pass
        if artifact:
            log_event(job["id"], "step.artifact", "产物已落盘：%s" % artifact, idx)
        set_step_status(step, "success", ended_at=now(), log_path=log_path,
                        output=output[:6000], error=None, artifact_path=artifact)
        log_event(job["id"], "step.success", "步骤 %d 成功（%s）" % (idx + 1, label), idx)
        return step
    except Exception as exc:
        return _fail_step(step, "failed", "builtin_action_failed",
                          "内置动作 %s 失败：%s" % (action, exc), "查看任务事件与日志定位",
                          log_path=log_path)


def read_log_tail(path: str, max_chars: int = 8000) -> str:
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - max_chars * 2))
            data = fh.read().decode("utf-8", "replace")
        return data[-max_chars:]
    except OSError:
        return ""


def execute_job(job_id: str) -> None:
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        return
    if job["status"] in JOB_TERMINAL:
        return
    job["inputs"] = _job_inputs(job)
    steps = q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    cancel_ev = _CANCEL.setdefault(job_id, threading.Event())
    set_job_status(job_id, "running", started_at=job.get("started_at") or now())
    job["status"] = "running"

    prev_output = ""
    outcome = "success"        # success / failed / stopped / timeout / waiting_approval
    first_error = None
    first_type = None
    for i, step in enumerate(steps):
        if cancel_ev.is_set():
            outcome = "stopped"
            for rest in steps[i:]:
                set_step_status(rest, "stopped", ended_at=now(), error="排队阶段被取消")
            break
        if step.get("status") in ("success", "skipped"):
            if step.get("status") == "success":
                prev_output = (step.get("output") or "")[-6000:]
                art = step.get("artifact_path") or ""
                if art and step.get("output"):
                    prev_output += "\n\n[上一步完整产物] %s" % art
            continue
        if step.get("pause_for_approval") and not step.get("approved_at"):
            set_step_status(step, "waiting_approval", started_at=step.get("started_at") or now())
            log_event(job_id, "job.waiting_approval", "等待人工审批：第 %d 步" % (int(step.get("idx") or 0) + 1),
                      step.get("idx"))
            outcome = "waiting_approval"
            break
        try:
            result = run_step(job, step, prev_output)
        except Exception as exc:
            tb = redact(traceback.format_exc()[-800:])
            result = _fail_step(step, "failed", "internal_error", "中台内部异常：%s" % exc,
                                "查看 data/logs 与 server.err.log", output=tb)
        if result.get("status") == "waiting_approval":
            outcome = "waiting_approval"
            break
        prev_output = (result.get("output") or "")[-6000:]
        art = result.get("artifact_path") or ""
        if art and (result.get("output") or ""):
            # 上一步产物已落盘：接力时把路径一并交给下一步，避免截断后丢上下文
            prev_output += "\n\n[上一步完整产物] %s" % art
            log_event(job_id, "step.handoff", "第 %d 步产物交接：%s" % (result.get("idx", 0) + 1, art),
                      result.get("idx"))
        if result["status"] != "success":
            outcome = {"stopped": "stopped", "timeout": "timeout"}.get(result["status"], "failed")
            first_error = result.get("error") or "步骤未成功结束：%s" % result["status"]
            first_type = result.get("error_type") or "step_" + result["status"]
            for rest in steps[i + 1:]:
                set_step_status(rest, "skipped", ended_at=now(), error="上一步未成功，已跳过")
            break

    if outcome == "waiting_approval":
        set_job_status(job_id, "waiting_approval", error_type="waiting_approval",
                       error_message="等待人工审批")
        _CANCEL.pop(job_id, None)
        return
    fields = {"ended_at": now(), "finished_at": now()}
    if outcome == "success":
        set_job_status(job_id, "success", **fields)
    else:
        fields["error"] = first_error
        fields["error_message"] = first_error
        fields["error_type"] = first_type
        set_job_status(job_id, outcome, **fields)
    try:
        write_job_task_md(job_id)
    except Exception:
        print("[任务] task.md 回写异常：%s" % traceback.format_exc()[-300:], file=sys.stderr)
    _CANCEL.pop(job_id, None)
    try:
        schedule_after_job(job_id, outcome, first_error)
    except Exception:
        print("[定时] 失败记账异常：%s" % traceback.format_exc()[-400:], file=sys.stderr)


def cancel_job(job_id: str, wait: float = STOP_WAIT) -> dict:
    """取消任务：排队中直接停；运行中打终止位 + 杀进程树，并等状态收敛。"""
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        raise LookupError("任务不存在")
    if job["status"] in JOB_TERMINAL:
        return {"ok": False, "status": job["status"], "detail": "任务已结束，无需取消", "code": 409}
    q("UPDATE jobs SET cancel_requested=1 WHERE id=?", (job_id,))
    _CANCEL.setdefault(job_id, threading.Event()).set()
    log_event(job_id, "job.cancel", "收到取消请求")
    run = RUNNING.get(job_id)
    if run:
        kill_tree(run.get("proc"))
    if job["status"] in ("queued", "preparing", "waiting_approval"):
        if job["status"] == "waiting_approval":
            ws = q("SELECT * FROM steps WHERE job_id=? AND status='waiting_approval'", (job_id,))
            for srow in ws:
                set_step_status(srow, "stopped", ended_at=now(), error="审批前被取消")
        set_job_status(job_id, "stopped", ended_at=now(), error="排队/审批阶段被取消",
                       error_type="canceled", error_message="排队/审批阶段被取消")
        q("UPDATE steps SET status='stopped', ended_at=? WHERE job_id=? AND status IN ('queued','pending')",
          (now(), job_id))
    deadline = now() + max(1.0, wait)
    while now() < deadline:
        cur = q("SELECT status FROM jobs WHERE id=?", (job_id,), one=True)
        if cur and cur["status"] in JOB_TERMINAL:
            return {"ok": True, "status": cur["status"], "code": 200}
        time.sleep(0.3)
    return {"ok": True, "status": "stopping", "code": 202,
            "detail": "已发出终止，进程仍在收敛，稍后刷新查看"}


def _retry_name(old_name: str) -> str:
    """去掉末尾连续的（重跑）再追加一个，避免「（重跑）（重跑）…」膨胀。"""
    base = re.sub(r"(?:（重跑）)+\s*$", "", str(old_name or "")).strip() or "任务"
    suffix = "（重跑）"
    return base[:max(1, JOB_NAME_MAX - len(suffix))] + suffix


def retry_job(job_id: str) -> dict:
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        raise LookupError("任务不存在")
    if job["status"] not in JOB_TERMINAL:
        raise ValueError("任务尚未结束，不能重跑")
    # 后端短时幂等：5 秒内重复点同一源任务的重跑，复用已创建的最近一条子任务
    recent = q("SELECT id FROM jobs WHERE retry_of=? AND created_at>=? ORDER BY created_at DESC LIMIT 1",
               (job_id, now() - 5.0), one=True)
    if recent:
        out = job_detail(recent["id"]) or {}
        if out:
            out["reused"] = True
        return out
    steps = q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    payload = {
        "name": _retry_name(job["name"]),
        "prompt": job["prompt"] or "",
        "timeout": job["timeout"],
        "priority": job.get("priority") or 5,
        "created_by": "重跑",
        "parent_job_id": job_id,
        "is_test": 1 if int(job.get("is_test") or 0) else 0,
        "steps": [{"agent_id": s["agent_id"], "mode": s["mode"], "prompt": s.get("prompt") or ""}
                  for s in steps],
    }
    new = create_job(payload)
    q("UPDATE jobs SET retry_of=? WHERE id=?", (job_id, new["id"]))
    log_event(new["id"], "job.retry_of", "由 %s 重跑" % job_id)
    return new


def worker_loop(idx: int) -> None:
    while True:
        pri, _, job_id = JOB_QUEUE.get()
        try:
            execute_job(job_id)
        except Exception:
            q("UPDATE jobs SET status=?, ended_at=?, error=? WHERE id=?",
              ("failed", now(), traceback.format_exc()[-800:], job_id))
        finally:
            JOB_QUEUE.task_done()


def scale_workers() -> int:
    """按当前设置补足 worker（增加并发立即生效，减少在重启后生效）。"""
    global _workers, _worker_started
    if not _worker_started:
        return 0
    want = load_settings()["concurrency"]
    while _workers < want:
        threading.Thread(target=worker_loop, args=(_workers,), daemon=True,
                         name="hub-worker-%d" % _workers).start()
        _workers += 1
    return _workers


def ensure_workers() -> None:
    global _worker_started, _workers
    if _worker_started:
        return
    _worker_started = True
    s = load_settings()
    _workers = s["concurrency"]
    for i in range(_workers):
        threading.Thread(target=worker_loop, args=(i,), daemon=True, name="hub-worker-%d" % i).start()
    # 恢复队列：上次退出时未完成的任务标记中断（先杀可能的残留进程）
    try:
        orphans = rt.cleanup_orphans(RUNTIME_DIR, rt.POOL)
        if orphans["killed"] or orphans["released"]:
            print("[启动] 清理残留进程 %d 个、回收端口 %s"
                  % (len(orphans["killed"]), orphans["released"] or "无"))
    except Exception as exc:
        print("[启动] 残留清理失败：%s" % exc, file=sys.stderr)
    # 未进入 preparing 的 queued/running 任务在重启后标中断；preparing 保留，交给环境恢复 + 兜底扫描推进
    q("UPDATE steps SET status='failed', error_type='interrupted' WHERE status IN ('queued','running')"
      " AND job_id IN (SELECT id FROM jobs WHERE status IN ('queued','running'))", ())
    q("UPDATE jobs SET status='failed', error='服务重启，任务中断', error_type='interrupted',"
      " error_message='服务重启，任务中断', ended_at=?, finished_at=? "
      "WHERE status IN ('queued','running')", (now(), now()))
    try:
        recover_env_tasks()
    except Exception as exc:
        print("[启动] 环境任务恢复失败：%s" % exc, file=sys.stderr)
    try:
        scan_preparing_jobs()
    except Exception as exc:
        print("[启动] preparing 兜底扫描失败：%s" % exc, file=sys.stderr)


# --------------------------------------------------------------------------- #
# 任务创建
# --------------------------------------------------------------------------- #
def create_job(payload: dict) -> dict:
    steps_in = payload.get("steps") or []
    if not steps_in:
        raise ValueError("至少需要一个步骤")
    if len(steps_in) > wf_mod.MAX_TEMPLATE_STEPS:
        raise ValueError("步骤数不能超过 %d" % wf_mod.MAX_TEMPLATE_STEPS)
    # 先把代理解析完：默认任务名要用首步名称，非法代理不该留半条脏任务
    resolved = []
    for st in steps_in:
        stype = str(st.get("step_type") or "agent").strip().lower()
        if stype == "builtin":
            action = str(st.get("action") or "").strip()
            if not wf_mod.is_builtin_action(action):
                raise ValueError("内置动作不在白名单：%s" % action)
            resolved.append((st, None, "builtin"))
            continue
        agent = agent_by_id(st.get("agent_id"))
        if not agent:
            raise ValueError("未知代理：%s" % st.get("agent_id"))
        modes = modes_for(agent)
        if not modes:
            raise ValueError("「%s」不可执行：%s" % (agent["name"], "；".join(preflight(agent)["reasons"])))
        mode = st.get("mode") if st.get("mode") in modes else modes[0]
        resolved.append((st, agent, mode))
    name = (payload.get("name") or "").strip()
    if name:
        if len(name) > JOB_NAME_MAX:
            raise ValueError("任务名过长（最多 %d 字）" % JOB_NAME_MAX)
    else:
        first = resolved[0]
        name = default_job_name(first[1]) if first[1] else ("%s · %s" % (
            ACTION_LABEL.get(first[0].get("action") or "", "工作流"), datetime.now().strftime("%m-%d %H:%M")))
    prompt = (payload.get("prompt") or "").strip()
    job_id = uuid.uuid4().hex[:12]
    # 步骤没写超时就沿用代理登记里的默认超时（自定义代理可自带）
    step_timeouts = []
    for st, agent, mode in resolved:
        if mode == "builtin":
            try:
                t = int(st.get("timeout_sec") or 60)
            except (TypeError, ValueError):
                t = 60
            step_timeouts.append(t)
            continue
        try:
            t = int(st.get("timeout_sec") or 0) or int(agent.get("timeout_hint") or 0)
        except (TypeError, ValueError):
            t = 0
        if t:
            step_timeouts.append(t)
    timeout = int(payload.get("timeout") or (max(step_timeouts) if step_timeouts
                                             else load_settings()["default_timeout"]))
    priority = int(payload.get("priority") or 5)
    # v15：测试/验收标记；显式字段优先，其次识别 created_by='测试'，避免依赖名称正则
    if "is_test" in payload:
        raw_test = payload.get("is_test")
        is_test = 1 if raw_test is True or str(raw_test).strip().lower() in ("1", "true", "yes") else 0
    else:
        is_test = 1 if str(payload.get("created_by") or "").strip() in ("测试", "验收") else 0

    q("INSERT INTO jobs(id,name,status,priority,created_at,prompt,timeout,created_by,parent_job_id,"
      "schedule_id,plan_id,template_id,batch_id,inputs_json,is_test) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
      (job_id, name, "queued", priority, now(), prompt, timeout,
       payload.get("created_by") or "本机", payload.get("parent_job_id"),
       payload.get("schedule_id"), payload.get("plan_id"),
       payload.get("template_id") or "", payload.get("batch_id") or "",
       json.dumps(payload.get("inputs") or {}, ensure_ascii=False), is_test))
    log_event(job_id, "job.created", "创建任务：%s（%d 步）" % (name, len(steps_in)))
    if payload.get("plan_id"):
        log_event(job_id, "job.plan", "来自计划：%s" % payload["plan_id"])
    if payload.get("template_id"):
        log_event(job_id, "job.template", "来自工作流模板：%s" % payload["template_id"])
    for i, (st, agent, mode) in enumerate(resolved):
        if mode == "builtin":
            action = st.get("action") or ""
            stype = "builtin"
            aid = ""
            aname = ACTION_LABEL.get(action, action)
            args_json = json.dumps(st.get("action_args") or {}, ensure_ascii=False)
        else:
            stype = "agent"
            aid = agent["id"]
            aname = agent["name"]
            action = ""
            args_json = "{}"
        q("""INSERT INTO steps(job_id,idx,agent_id,agent_name,mode,status,port,prompt,role_id,
             step_type,action,action_args_json,timeout_sec,alias,pause_for_approval,depends_on_json)
             VALUES(?,?,?,?,?,?,NULL,?,?,?,?,?,?,?,?,?)""",
          (job_id, i, aid, aname, mode, "queued", (st.get("prompt") or ""),
           st.get("role_id"), stype, action, args_json, st.get("timeout_sec"),
           str(st.get("alias") or (action if mode == "builtin" else ""))[:40],
           1 if st.get("pause_for_approval") else 0,
           json.dumps(st.get("depends_on") or st.get("depends_on_json") or [], ensure_ascii=False)))

    run_dir = os.path.join(RUN_DIR, job_id)
    os.makedirs(run_dir, exist_ok=True)
    with open(os.path.join(run_dir, "task.md"), "w", encoding="utf-8") as fh:
        fh.write("# %s\n\n创建时间：%s\n\n## 输入\n\n%s\n\n## 步骤\n\n" % (name, ts_str(), prompt or "（空）"))
        for i, (st, agent, mode) in enumerate(resolved):
            label = (agent or {}).get("name") or ACTION_LABEL.get(st.get("action") or "", "内置动作")
            fh.write("%d. %s（%s）\n" % (i + 1, label, mode))

    prep = prepare_env_for_job(job_id, resolved)
    if prep is None:
        JOB_QUEUE.put((priority, time.time(), job_id))
    return job_detail(job_id)


def job_detail(job_id: str) -> dict | None:
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        return None
    job["steps"] = q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    for st in job["steps"]:
        if st.get("output"):
            st["output"] = st["output"][-3000:]
    job["duration"] = (job.get("ended_at") or now()) - (job.get("started_at") or job.get("created_at") or now())
    job["events"] = q("SELECT at, kind, message, step_idx FROM job_events WHERE job_id=? ORDER BY id", (job_id,))[-40:]
    return job


STATUS_CN = {"queued": "排队", "preparing": "准备", "running": "运行中", "success": "成功",
             "failed": "失败", "stopped": "已停止", "timeout": "超时", "canceled": "已停止",
             "skipped": "已跳过", "pending": "等待"}


def job_markdown(job: dict) -> str:
    """把一次任务导出成可直接贴进文档的 Markdown（凭证已脱敏）。"""
    lines = ["# %s" % job.get("name"), "",
             "- 任务编号：`%s`" % job.get("id"),
             "- 状态：**%s**（%s）" % (job.get("status"), STATUS_CN.get(job.get("status"), "")),
             "- 创建：%s" % ts_str(job.get("created_at")),
             "- 结束：%s" % (ts_str(job.get("ended_at")) if job.get("ended_at") else "—"),
             "- 耗时：%.1f 秒" % (job.get("duration") or 0)]
    if job.get("error_type"):
        lines.append("- 失败类型：`%s`" % job["error_type"])
    if job.get("error"):
        lines.append("- 结论：%s" % redact(job["error"]))
    if job.get("parent_job_id"):
        lines.append("- 重跑自：`%s`" % job["parent_job_id"])
    lines += ["", "## 输入", "", "```text", (job.get("prompt") or "（空）"), "```", "", "## 步骤", ""]
    for st in job.get("steps") or []:
        lines.append("### %d. %s（%s / %s）" % ((st.get("idx") or 0) + 1, st.get("agent_name"),
                                               st.get("mode"), STATUS_CN.get(st.get("status"), st.get("status"))))
        if st.get("url"):
            lines.append("- 地址：%s" % st["url"])
        if st.get("exit_code") is not None:
            lines.append("- 退出码：%s" % st["exit_code"])
        if st.get("error"):
            lines.append("- 结论：%s" % redact(st["error"]))
        out = (st.get("output") or "").strip()
        if out:
            lines += ["", "```text", out[-2500:], "```"]
        lines.append("")
    return redact("\n".join(lines))


# --------------------------------------------------------------------------- #
# 任务工作区：命名 / 保留 / 归档 / 聚合
# --------------------------------------------------------------------------- #
JOB_NAME_MAX = 120
JOB_PATCH_FIELDS = ("name", "pinned", "archived")

# 轻量摘要：列表、侧栏、总览都用它，避免把 prompt / output 拖出来
_JOB_SUMMARY_SQL = """
SELECT j.id, j.name, j.status, j.created_at, j.started_at, j.ended_at,
       COALESCE(j.pinned,0) AS pinned, j.pinned_at, j.archived_at, j.error_type,
       COALESCE(j.is_test,0) AS is_test,
       COALESCE(j.template_id,'') AS template_id, COALESCE(j.batch_id,'') AS batch_id,
       (SELECT GROUP_CONCAT(agent_name,' → ') FROM
          (SELECT agent_name FROM steps s WHERE s.job_id=j.id ORDER BY s.idx)) AS agents
FROM jobs j
"""


def default_job_name(agent: dict | None) -> str:
    """默认名：首步代理名 · MM-DD HH:mm（可读、可区分、不依赖任务 id）。"""
    label = (agent or {}).get("name") or (agent or {}).get("id") or "任务"
    return "%s · %s" % (label, datetime.now().strftime("%m-%d %H:%M"))


def _job_summary(row: dict) -> dict:
    created = row.get("created_at")
    ended = row.get("ended_at")
    return {
        "id": row.get("id"),
        "name": row.get("name") or "",
        "status": row.get("status"),
        "agents": row.get("agents") or "",
        "created_at": created,
        "ended_at": ended,
        "duration": (ended or now()) - (row.get("started_at") or created or now()),
        "pinned": int(row.get("pinned") or 0),
        "pinned_at": row.get("pinned_at"),
        "archived_at": row.get("archived_at"),
        "error_type": row.get("error_type"),
        "is_test": int(row.get("is_test") or 0),
        "template_id": row.get("template_id") or "",
        "batch_id": row.get("batch_id") or "",
    }


def job_summary(job_id: str) -> dict | None:
    row = q(_JOB_SUMMARY_SQL + " WHERE j.id=?", (job_id,), one=True)
    return _job_summary(row) if row else None


def protected_job_ids() -> set[str]:
    """保留（pinned）的任务：清理、日志轮转、运行目录维护都必须绕开。"""
    rows = q("SELECT id FROM jobs WHERE COALESCE(pinned,0)=1")
    return {r["id"] for r in rows}


def _as_bool(value, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ValueError("字段 %s 只能是 true/false" % field)


def update_job(job_id: str, patch: dict) -> dict:
    """PATCH 语义：改名 / 固定 / 归档，互斥关系在这里收口，执行状态一律不动。"""
    if not isinstance(patch, dict) or not patch:
        raise ValueError("没有要修改的字段")
    unknown = sorted(k for k in patch if k not in JOB_PATCH_FIELDS)
    if unknown:
        raise ValueError("不支持修改字段：%s" % "、".join(unknown))
    row = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not row:
        raise LookupError("任务不存在")

    sets, args, changed = [], [], []

    if "name" in patch:
        raw = patch.get("name")
        if not isinstance(raw, str):
            raise ValueError("任务名必须是字符串")
        name = raw.strip()
        if not name:
            raise ValueError("任务名不能为空")
        if len(name) > JOB_NAME_MAX:
            raise ValueError("任务名过长（最多 %d 字）" % JOB_NAME_MAX)
        if name != (row.get("name") or ""):
            sets.append("name=?")
            args.append(name)
            changed.append(("renamed", "重命名：%s → %s" % (row.get("name") or "—", name)))

    if "pinned" in patch:
        want = _as_bool(patch["pinned"], "pinned")
        if want:
            if not int(row.get("pinned") or 0):
                sets += ["pinned=?", "pinned_at=?", "archived_at=?"]
                args += [1, ts_str(), None]
                changed.append(("pinned", "保留任务：%s" % (row.get("name") or job_id)))
        elif int(row.get("pinned") or 0):
            sets += ["pinned=?", "pinned_at=?"]
            args += [0, None]
            changed.append(("unpinned", "取消保留"))

    if "archived" in patch:
        want = _as_bool(patch["archived"], "archived")
        if want:
            if not row.get("archived_at"):
                # 归档与固定互斥：归档即解除保留
                sets += ["archived_at=?", "pinned=?", "pinned_at=?"]
                args += [ts_str(), 0, None]
                changed.append(("archived", "归档任务：%s" % (row.get("name") or job_id)))
        elif row.get("archived_at"):
            sets += ["archived_at=?"]
            args += [None]
            changed.append(("unarchived", "取消归档：%s" % (row.get("name") or job_id)))

    if sets:
        q("UPDATE jobs SET %s WHERE id=?" % ",".join(sets), tuple(args) + (job_id,))
        for kind, message in changed:
            log_event(job_id, kind, message)
    return {"job": job_summary(job_id), "changed": [k for k, _ in changed]}


LEGACY_TEST_JOB_RE = re.compile(
    r"^(?:P71自动准备|P7-3\s*未定义变量|验收自动准备|P8\d*|P6\d*|P7-3.*验收)")


def cleanup_legacy_test_jobs(apply: bool = True, tag: str = "pre-v204-noise") -> dict:
    """历史遗留测试/验收任务批量标记 is_test=1 并软归档（先备份 DB）。

    只匹配明确的测试/验收入口名称；`[模板]` 开头的真实业务任务一律跳过不误伤。
    活动中的任务不处理，避免打断运行。
    """
    rows = q("SELECT id,name,status,is_test,archived_at FROM jobs ORDER BY created_at DESC")
    matched = []
    for r in rows:
        name = str(r.get("name") or "").strip()
        if not name or name.startswith("[模板]"):
            continue
        if not LEGACY_TEST_JOB_RE.match(name):
            continue
        if r.get("status") in ("queued", "preparing", "running", "waiting_approval"):
            continue
        matched.append(r)
    todo = [r for r in matched
            if int(r.get("is_test") or 0) != 1 or not r.get("archived_at")]
    backup_path = ""
    if apply and todo:
        try:
            backup_path = store_mod.backup(DB_PATH, BACKUP_DIR, tag=tag) or ""
        except Exception as exc:
            raise RuntimeError("清理前备份失败，已中止：%s" % exc) from exc
        if not backup_path:
            raise RuntimeError("清理前备份失败，已中止")
        stamp = ts_str()
        for r in todo:
            sets, args = ["is_test=?", "archived_at=?"], [1, r.get("archived_at") or stamp]
            if int(r.get("is_test") or 0) != 1:
                sets.append("pinned=?")
                args.append(0)
            q("UPDATE jobs SET %s WHERE id=?" % ",".join(sets), tuple(args) + (r["id"],))
    log_decision("legacy_test_cleanup", payload={
        "apply": bool(apply), "matched": len(matched), "updated": len(todo),
        "backup": os.path.basename(backup_path) if backup_path else "",
        "regex": LEGACY_TEST_JOB_RE.pattern})
    return {"ok": True, "apply": bool(apply), "matched": len(matched), "updated": len(todo),
            "backup": backup_path, "skipped_template_jobs": sum(
                1 for r in rows if str(r.get("name") or "").strip().startswith("[模板]")),
            "sample": [{"id": r["id"], "name": r.get("name")} for r in todo[:10]],
            "rule": LEGACY_TEST_JOB_RE.pattern,
            "note": "仅标记 is_test=1 并软归档；不删除数据、不误伤 [模板] 业务任务"}


def jobs_sidebar(pinned_limit: int = 5, recent_limit: int = 8) -> dict:
    """左侧动态区：只给摘要，且严格限流，绝不把全量任务塞进导航。"""
    pl = max(0, min(20, int(pinned_limit)))
    rl = max(0, min(50, int(recent_limit)))
    pinned = q(_JOB_SUMMARY_SQL +
               " WHERE COALESCE(j.pinned,0)=1 AND j.archived_at IS NULL"
               " ORDER BY COALESCE(j.pinned_at,'') DESC, j.created_at DESC LIMIT ?",
               (pl,)) if pl else []
    recent = q(_JOB_SUMMARY_SQL +
               " WHERE j.archived_at IS NULL AND COALESCE(j.pinned,0)=0"
               " ORDER BY j.created_at DESC LIMIT ?",
               (rl,)) if rl else []
    total = q("SELECT COUNT(*) c FROM jobs WHERE archived_at IS NULL", one=True)["c"]
    archived = q("SELECT COUNT(*) c FROM jobs WHERE archived_at IS NOT NULL", one=True)["c"]
    return {
        "pinned": [_job_summary(r) for r in pinned],
        "recent": [_job_summary(r) for r in recent],
        "total": total,
        "archived_count": archived,
        "limits": {"pinned": pl, "recent": rl},
    }


def _step_log_meta(job_id: str, st: dict) -> dict:
    path = st.get("log_path") or ""
    size, mtime = 0, None
    if path:
        try:
            if os.path.exists(path):
                size = os.path.getsize(path)
                mtime = os.path.getmtime(path)
        except OSError:
            size, mtime = 0, None
    return {"path": path, "bytes": size, "updated_at": mtime}


def job_workspace(job_id: str, events_limit: int = 20) -> dict | None:
    """工作区聚合：一次给全结构化事实，但绝不给完整大日志。"""
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        return None
    steps = q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    step_rows, artifacts = [], []
    dag_nodes, dag_edges = [], []
    for st in steps:
        meta = _step_log_meta(job_id, st)
        deps_raw = st.get("depends_on") if st.get("depends_on") is not None else st.get("depends_on_json")
        if isinstance(deps_raw, str):
            try:
                deps = json.loads(deps_raw or "[]")
            except (TypeError, ValueError):
                deps = []
        elif isinstance(deps_raw, list):
            deps = deps_raw
        else:
            deps = []
        deps = [d for d in deps if isinstance(d, int) and d >= 0 and d != st.get("idx")]
        step_rows.append({
            "idx": st.get("idx"),
            "depends_on": deps,
            "agent_id": st.get("agent_id"),
            "agent_name": st.get("agent_name"),
            "mode": st.get("mode"),
            "step_type": st.get("step_type") or "agent",
            "action": st.get("action") or "",
            "action_args_json": st.get("action_args_json") or "{}",
            "alias": st.get("alias") or "",
            "pause_for_approval": bool(st.get("pause_for_approval")),
            "approved_at": st.get("approved_at"),
            "approval_note": st.get("approval_note") or "",
            "output": redact(st.get("output") or ""),
            "role_id": st.get("role_id"),
            "status": st.get("status"),
            "timeout_sec": st.get("timeout_sec") or job.get("timeout"),
            "started_at": st.get("started_at"),
            "ended_at": st.get("ended_at"),
            "duration": ((st.get("ended_at") or now()) - st["started_at"]) if st.get("started_at") else None,
            "exit_code": st.get("exit_code"),
            "error_type": st.get("error_type"),
            "error": redact(st.get("error") or ""),
            "artifact_path": st.get("artifact_path"),
            "port": st.get("port"),
            "url": st.get("url"),
            "log": meta,
        })
        ap = st.get("artifact_path")
        if ap and os.path.exists(ap):
            artifacts.append({"step": st.get("idx"), "path": ap, "name": os.path.basename(ap),
                              "filename": os.path.basename(ap), "bytes": os.path.getsize(ap)})
        dag_nodes.append({"id": "s%d" % (st.get("idx") if st.get("idx") is not None else 0),
                          "idx": st.get("idx"), "label": st.get("alias") or st.get("agent_name") or st.get("action")
                          or ("步骤 %d" % ((st.get("idx") or 0) + 1)),
                          "status": st.get("status") or "queued",
                          "step_type": "builtin" if (st.get("step_type") or "agent") == "builtin" else "agent",
                          "depends_on": deps})
        for d in deps:
            dag_edges.append({"from": "s%d" % d, "to": "s%d" % st.get("idx")})

    plan = None
    if job.get("plan_id"):
        prow = _plan_row(job["plan_id"])
        if prow:
            payload = {}
            try:
                payload = json.loads(prow.get("payload_json") or "{}")
            except (TypeError, ValueError):
                payload = {}
            plan = {
                "id": prow.get("id"),
                "status": prow.get("status"),
                "source": prow.get("source"),
                "confidence": prow.get("confidence"),
                "requirement_id": prow.get("requirement_id"),
                "summary": payload.get("requirement_summary") or "",
                "roles": payload.get("roles") or [],
                "risk_count": len(payload.get("risks") or []),
            }

    events = q("SELECT at, kind, message, step_idx FROM job_events WHERE job_id=?"
               " ORDER BY id DESC LIMIT ?", (job_id, max(1, min(200, int(events_limit)))))
    events_tail = []
    for e in reversed(events):
        events_tail.append({"at": e["at"], "kind": e["kind"], "message": redact(e.get("message") or ""),
                            "step_idx": e.get("step_idx")})

    # 产物中心同源列表（包含内置动作写出的 step-1.md / report.md 等）
    seen_art = {a.get("filename") for a in artifacts}
    try:
        for it in list_artifacts(job_id=job_id, limit=100):
            if it.get("filename") in seen_art:
                continue
            seen_art.add(it.get("filename"))
            artifacts.append({"step": None, "path": artifact_path(job_id, it["filename"]),
                              "name": it["filename"], "filename": it["filename"],
                              "bytes": it.get("size") or 0, "mtime": it.get("mtime")})
    except Exception:
        pass
    logs = [s["log"] for s in step_rows if s["log"]["path"]]
    prereq_notes = []
    try:
        _ov = load_overrides()
        for st in steps:
            ov = _ov.get(st.get("agent_id") or "") or {}
            if ov.get("required_services"):
                note = "需本地 Qdrant + Ollama + 模型；非一次性脚本/常驻 AgentOS（先手工启动 Qdrant 6333、Ollama 11434 并拉取模型）"
                if note not in prereq_notes:
                    prereq_notes.append(note)
    except Exception:
        pass
    return {
        "prereq_note": "；".join(prereq_notes),
        "job": {
            "id": job["id"],
            "name": job.get("name"),
            "status": job.get("status"),
            "created_at": job.get("created_at"),
            "started_at": job.get("started_at"),
            "ended_at": job.get("ended_at"),
            "duration": (job.get("ended_at") or now()) - (job.get("started_at") or job.get("created_at") or now()),
            "pinned": int(job.get("pinned") or 0),
            "pinned_at": job.get("pinned_at"),
            "archived_at": job.get("archived_at"),
            "plan_id": job.get("plan_id"),
            "schedule_id": job.get("schedule_id"),
            "parent_job_id": job.get("parent_job_id"),
            "error_type": job.get("error_type"),
            "error": redact(job.get("error") or ""),
            "prompt": redact(job.get("prompt") or ""),
            "agents": " → ".join([s["agent_name"] or s["agent_id"] for s in step_rows]),
            "env_task_id": job.get("env_task_id") or "",
            "retry_env_task": job.get("retry_env_task") or "",
            "waiting_env_agent_id": job.get("waiting_env_agent_id") or "",
            "preparing_at": job.get("preparing_at"),
            "template_id": job.get("template_id") or "",
            "batch_id": job.get("batch_id") or "",
            "is_test": int(job.get("is_test") or 0),
            "inputs": _job_inputs(job),
        },
        "env_task": env_task_public(env_task_row(job["env_task_id"])) if job.get("env_task_id") else None,
        "steps": step_rows,
        "dag": {"nodes": dag_nodes, "edges": dag_edges},
        "plan": plan,
        "artifacts": artifacts,
        "events_tail": events_tail,
        "log_meta": {
            "files": logs,
            "bytes": sum(x["bytes"] for x in logs),
            "note": "完整日志走 /api/jobs/<id>/log?step=&offset= 增量拉取",
        },
    }


# --------------------------------------------------------------------------- #
# 人工覆盖层：不改原仓库，只在中台里修正入口/形态/说明
# --------------------------------------------------------------------------- #
OVERRIDE_FIELDS = ("entry", "kind", "mode", "name", "category", "note", "timeout")
OVERRIDE_ENVS = ("env_required", "env_optional")
OVERRIDE_KINDS = ("streamlit", "script", "web", "gradio", "skill", "unknown")
AUDIT_LOG = os.path.join(LOG_DIR, "overrides.log")


def load_overrides() -> dict:
    try:
        with open(OVERRIDES_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _audit_override(aid: str, changes: list[str]) -> None:
    """覆盖层变更审计：只记字段与路径，不记任何凭证值。"""
    if not changes:
        return
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(AUDIT_LOG, "a", encoding="utf-8") as fh:
            for c in changes:
                fh.write("%s\t%s\t%s\n" % (ts_str(), aid, redact(str(c))))
    except OSError:
        pass


def save_overrides(patch: dict, delete=None) -> dict:
    data = load_overrides()
    audit: list[str] = []
    for aid, val in (patch or {}).items():
        aid = str(aid).strip()
        if not aid:
            continue
        if not isinstance(val, dict):
            if not val and aid in data:
                data.pop(aid, None)
                audit.append("删除覆盖 %s" % aid)
            continue
        agent = agent_by_id(aid)
        if not agent:
            raise LookupError("未知代理：%s" % aid)
        cur = dict(data.get(aid) or {})
        # 1) 入口与形态先校验，任一不合法整体不落盘
        if "entry" in val:
            entry = str(val.get("entry") or "").strip().replace("\\", "/")
            if entry:
                if os.path.isabs(entry) or ".." in entry.split("/"):
                    raise ValueError("entry 必须是代理目录内的相对路径")
                full = os.path.join(agent["path"], entry.replace("/", os.sep))
                if not os.path.isfile(full):
                    raise ValueError("入口文件不存在：%s" % entry)
                cur["entry"] = entry
                audit.append("%s entry→%s" % (aid, entry))
            else:
                cur.pop("entry", None)
                audit.append("%s 清除 entry" % aid)
        if "kind" in val:
            kind = str(val.get("kind") or "").strip().lower()
            if kind:
                if kind not in OVERRIDE_KINDS:
                    raise ValueError("kind 只能是：%s" % "、".join(OVERRIDE_KINDS))
                cur["kind"] = kind
                audit.append("%s kind→%s" % (aid, kind))
            else:
                cur.pop("kind", None)
                audit.append("%s 清除 kind" % aid)
        # 1.5) 超时必须是数字，避免写成字符串后下游比较报错
        if "timeout" in val:
            raw_t = val.get("timeout")
            if raw_t in (None, ""):
                cur.pop("timeout", None)
                audit.append("%s 清除 timeout" % aid)
            else:
                try:
                    t = int(str(raw_t).strip())
                except (TypeError, ValueError):
                    raise ValueError("timeout 必须是整数秒")
                if not 30 <= t <= 86400:
                    raise ValueError("timeout 需在 30–86400 秒之间")
                cur["timeout"] = t
                audit.append("%s timeout=%d" % (aid, t))
        # 2) 其余文本字段
        for f in OVERRIDE_FIELDS:
            if f in ("entry", "kind", "timeout") or f not in val:
                continue
            if val[f] in (None, ""):
                cur.pop(f, None)
                audit.append("%s 清除 %s" % (aid, f))
            else:
                cur[f] = str(val[f]).strip()
                audit.append("%s %s=%s" % (aid, f, cur[f]))
        # 3) 环境变量名列表（只存键名，不含值）
        for f in OVERRIDE_ENVS:
            if f not in val:
                continue
            raw = val[f]
            if isinstance(raw, str):
                names = [x.strip().upper() for x in re.split(r"[,，\s]+", raw) if x.strip()]
            elif isinstance(raw, list):
                names = [str(x).strip().upper() for x in raw if str(x).strip()]
            else:
                raise ValueError("%s 需要是字符串或数组" % f)
            if names:
                cur[f] = names
                audit.append("%s %s=%s" % (aid, f, ",".join(names)))
            else:
                cur.pop(f, None)
                audit.append("%s 清除 %s" % (aid, f))
        if cur:
            cur["updated_at"] = ts_str()
            data[aid] = cur
        else:
            data.pop(aid, None)
    for aid in delete or []:
        if str(aid) in data:
            data.pop(str(aid), None)
            audit.append("%s 删除覆盖" % aid)
    tmp = OVERRIDES_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, OVERRIDES_PATH)
    registry_mod.load_overrides = lambda: data  # 让后续扫描立刻看到
    _audit_override("overrides", audit)
    return data



# --------------------------------------------------------------------------- #
# cron 定时调度（真实触发）
# --------------------------------------------------------------------------- #
CRON_ALIASES = cron_mod.CRON_ALIASES
_field_match = cron_mod._field_match
cron_next = cron_mod.cron_next

_SCHED_STATE = {"last_tick": 0.0, "last_fired": [], "last_errors": [], "ticks": 0}


def tick_once(now_ts: float | None = None) -> dict:
    """跑一轮定时检查：到点的建任务、推进 next_run_at、写回收支。"""
    now_ts = now_ts or now()
    rows = q("SELECT * FROM schedules WHERE enabled=1")
    catchup_default = bool(load_settings().get("cron_catchup", True))
    for r in rows:
        if "catchup" not in r or r.get("catchup") is None:
            r["catchup"] = 1 if catchup_default else 0
        r["spec"] = json.loads(r["spec"]) if isinstance(r.get("spec"), str) else (r.get("spec") or {})

    def update(sid: str, patch: dict) -> None:
        if not patch:
            return
        sets = ", ".join("%s=?" % k for k in patch)
        q("UPDATE schedules SET %s WHERE id=?" % sets, tuple(patch.values()) + (sid,))

    res = cron_mod.tick(rows, create_job, update, now=now_ts)
    # preparing 兜底扫描：处理环境任务已完成但唤醒丢失、重启后遗留、超时未收敛
    try:
        res["preparing"] = scan_preparing_jobs()
    except Exception as exc:
        res.setdefault("errors", []).append({"id": "preparing", "error": str(exc)})
    # 到点的失败重试（与 cron 到点相互独立）
    try:
        retries = process_retries(now_ts)
        res["fired"] = list(res.get("fired") or []) + retries
    except Exception as exc:
        res.setdefault("errors", []).append({"id": "retry", "error": str(exc)})
    # last_status 跟任务真实状态同步
    for sc in q("SELECT id,last_job_id FROM schedules WHERE last_job_id IS NOT NULL AND enabled=1"):
        job = q("SELECT status FROM jobs WHERE id=?", (sc["last_job_id"],), one=True)
        if job:
            q("UPDATE schedules SET last_status=?, last_error=(SELECT error FROM jobs WHERE id=?) WHERE id=?",
              (job["status"], sc["last_job_id"], sc["id"]))
    _SCHED_STATE.update({"last_tick": now_ts, "last_fired": res["fired"],
                         "last_errors": res["errors"], "ticks": _SCHED_STATE["ticks"] + 1})
    for f in res["fired"]:
        print("[定时] 触发 %s -> 任务 %s" % (f["id"], f.get("job_id")))
    for e in res["errors"]:
        print("[定时] 失败 %s：%s" % (e["id"], e["error"]), file=sys.stderr)
    return res


def scheduler_loop() -> None:
    time.sleep(2)
    while True:
        try:
            tick_once()
        except Exception:
            traceback.print_exc()
        time.sleep(cron_mod.TICK_SECONDS)


def schedule_after_job(job_id: str, status: str, error: str | None = None) -> None:
    """定时任务跑完后记账：成功清零，失败累计并在允许次数内安排重试，超限写告警。"""
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job or not job.get("schedule_id"):
        return
    sid = job["schedule_id"]
    sc = q("SELECT * FROM schedules WHERE id=?", (sid,), one=True)
    if not sc:
        return
    if status == "success":
        q("UPDATE schedules SET consecutive_failures=0, retry_count=0, alerted=0,"
          " last_status='success', last_error=NULL WHERE id=?", (sid,))
        log_event(job_id, "schedule.recovered", "定时任务成功，失败计数清零")
        return
    if status in ("stopped", "canceled"):
        q("UPDATE schedules SET last_status=?, last_error=? WHERE id=?",
          (status, "任务被手动停止", sid))
        return
    cf = int(sc.get("consecutive_failures") or 0) + 1
    rc = int(sc.get("retry_count") or 0)
    rmax = int(sc.get("retry_max") or 0)
    delay = max(5, int(sc.get("retry_delay_sec") or 60))
    patch = {"consecutive_failures": cf, "last_status": status,
             "last_error": (error or "")[:500]}
    if rc < rmax:
        patch["retry_at"] = now() + delay
        log_event(job_id, "schedule.retry_plan", "第 %d 次失败，%d 秒后重试（上限 %d）"
                  % (cf, delay, rmax))
    if cf >= ALERT_THRESHOLD and not int(sc.get("alerted") or 0):
        patch["alerted"] = 1
        _write_alert(sid, sc.get("name") or sid, cf, status, error or "")
        log_event(job_id, "schedule.alert", "连续失败 %d 次，已写告警" % cf)
    sets = ", ".join("%s=?" % k for k in patch)
    q("UPDATE schedules SET %s WHERE id=?" % sets, tuple(patch.values()) + (sid,))


def _write_alert(sid: str, name: str, failures: int, status: str, error: str) -> None:
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(ALERT_LOG, "a", encoding="utf-8") as fh:
            fh.write("%s\t%s\t%s\t连续失败 %d 次\t%s\t%s\n"
                     % (ts_str(), sid, name, failures, status, redact(error)[:300]))
    except OSError:
        pass


def process_retries(now_ts: float | None = None) -> list[dict]:
    """到点的重试：按原 spec 再建一条任务，记 retry_of 与 schedule_id。"""
    now_ts = now_ts or now()
    fired = []
    rows = q("SELECT * FROM schedules WHERE enabled=1 AND retry_at>0 AND retry_at<=?", (now_ts,))
    for sc in rows:
        sid = sc["id"]
        spec = json.loads(sc["spec"]) if isinstance(sc.get("spec"), str) else (sc.get("spec") or {})
        rc = int(sc.get("retry_count") or 0) + 1
        try:
            job = create_job({"name": "[重试 %d] %s" % (rc, sc.get("name") or "定时任务"),
                              "prompt": spec.get("prompt", ""),
                              "steps": spec.get("steps") or [],
                              "timeout": spec.get("timeout"),
                              "template_id": spec.get("template_id", ""),
                              "batch_id": spec.get("batch_id", ""),
                              "inputs": spec.get("inputs") or {},
                              "created_by": "定时重试",
                              "schedule_id": sid,
                              "parent_job_id": sc.get("last_job_id")})
        except Exception as exc:
            q("UPDATE schedules SET retry_at=0, last_error=? WHERE id=?",
              ("重试建任务失败：%s" % exc, sid))
            continue
        if sc.get("last_job_id"):
            q("UPDATE jobs SET retry_of=? WHERE id=?", (sc["last_job_id"], job["id"]))
        q("UPDATE schedules SET retry_at=0, retry_count=?, last_job_id=?, last_status='queued',"
          " last_run_at=? WHERE id=?", (rc, job["id"], now_ts, sid))
        fired.append({"id": sid, "job_id": job["id"], "retry": rc})
        print("[定时] 重试 %s -> 任务 %s（第 %d 次）" % (sid, job["id"], rc))
    return fired


def reset_schedule_failures(sid: str) -> dict:
    sc = q("SELECT * FROM schedules WHERE id=?", (sid,), one=True)
    if not sc:
        raise LookupError("定时任务不存在")
    q("UPDATE schedules SET consecutive_failures=0, retry_count=0, alerted=0, retry_at=0,"
      " last_error=NULL WHERE id=?", (sid,))
    return q("SELECT * FROM schedules WHERE id=?", (sid,), one=True)


def run_schedule_now(sid: str) -> dict:
    """立即触发一次，用于验收；不改变 cron 的下次触发时间。"""
    sc = q("SELECT * FROM schedules WHERE id=?", (sid,), one=True)
    if not sc:
        raise LookupError("定时任务不存在")
    spec = json.loads(sc["spec"]) if isinstance(sc.get("spec"), str) else (sc.get("spec") or {})
    job = create_job({"name": "[手动] " + (sc["name"] or "任务"),
                      "prompt": spec.get("prompt", ""),
                      "steps": spec.get("steps") or [],
                      "timeout": spec.get("timeout"),
                      "template_id": spec.get("template_id", ""),
                      "batch_id": spec.get("batch_id", ""),
                      "inputs": spec.get("inputs") or {},
                      "created_by": "定时调度·手动",
                      "schedule_id": sid})
    q("UPDATE schedules SET last_run_at=?, last_run=?, last_status='queued', last_job_id=?,"
      " run_count=COALESCE(run_count,0)+1 WHERE id=?",
      (now(), now(), job["id"], sid))
    return job


# --------------------------------------------------------------------------- #
# P4：能力卡、候选召回、PM 计划、只读视图、决策事件
# --------------------------------------------------------------------------- #
PLANNER_LOG = os.path.join(LOG_DIR, "planner.log")
_PLANNER_CALLS: list[float] = []


def log_decision(kind: str, requirement_id: str | None = None, plan_id: str | None = None,
                 job_id: str | None = None, payload: dict | None = None, actor: str = "本机") -> None:
    """决策事件：只记结构化事实，写库前统一脱敏，绝不落凭证。"""
    body = redact(json.dumps(payload or {}, ensure_ascii=False))[:4000]
    q("INSERT INTO decision_events(requirement_id,plan_id,job_id,at,kind,actor,payload_json)"
      " VALUES(?,?,?,?,?,?,?)",
      (requirement_id, plan_id, job_id, now(), kind, actor, body))


def decision_events(requirement_id: str = "", plan_id: str = "", job_id: str = "",
                    limit: int = 100) -> list[dict]:
    sql, args = "SELECT * FROM decision_events", []
    where = []
    for col, val in (("requirement_id", requirement_id), ("plan_id", plan_id), ("job_id", job_id)):
        if val:
            where.append("%s=?" % col)
            args.append(val)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(int(limit or 100), 500)))
    rows = q(sql, tuple(args))
    for r in rows:
        try:
            r["payload"] = json.loads(r.pop("payload_json") or "{}")
        except json.JSONDecodeError:
            r["payload"] = {}
    return rows


def capability_cards() -> dict:
    """全量能力卡：registry + 覆盖层 + 历史统计 + 凭证是否齐。"""
    overrides = load_overrides()
    have = {k.upper() for k, v in (load_settings().get("api_keys") or {}).items() if v}
    out = {}
    for aid, agent in _AGENTS.items():
        try:
            ready = preflight(agent)["ready"]
        except Exception:
            ready = False
        need = [k.upper() for k in (agent.get("env_required") or [])]
        cred_ok = all((k in have) or os.environ.get(k) for k in need)
        card = cap_mod.build_card(agent, overrides.get(aid) or {},
                                  cap_mod._stats(q, aid), ready, cred_ok)
        card["preflight"] = preflight(agent)
        if card.get("required_services"):
            card["prereq_note"] = "需本地 Qdrant + Ollama + 模型；非一次性脚本/常驻 AgentOS"
        out[aid] = card
    return out


def capability_card(aid: str) -> dict | None:
    agent = agent_by_id(aid)
    if not agent:
        return None
    have = {k.upper() for k, v in (load_settings().get("api_keys") or {}).items() if v}
    need = [k.upper() for k in (agent.get("env_required") or [])]
    card = cap_mod.build_card(agent, load_overrides().get(aid) or {}, cap_mod._stats(q, aid),
                              preflight(agent)["ready"],
                              all((k in have) or os.environ.get(k) for k in need))
    card["preflight"] = preflight(agent)
    if card.get("required_services"):
        card["prereq_note"] = "需本地 Qdrant + Ollama + 模型；非一次性脚本/常驻 AgentOS"
    return card


def _port_open(port: int) -> bool:
    """只探测本机端口是否监听，不发起任何服务启动或外部请求。"""
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.25):
            return True
    except (OSError, ValueError):
        return False


def _prerequisite_missing(cards: dict, steps: list[dict]) -> dict:
    """按覆盖层的 required_services 检查本地端口，返回 {agent_id: ["Qdrant(6333)"]}。"""
    out: dict[str, list[str]] = {}
    seen = set()
    for st in steps or []:
        aid = str((st or {}).get("agent_id") or "")
        if not aid or aid in seen:
            continue
        seen.add(aid)
        card = cards.get(aid) or {}
        miss = []
        for svc in card.get("required_services") or []:
            if isinstance(svc, dict):
                name = str(svc.get("name") or svc.get("service") or "服务")
                try:
                    port = int(svc.get("port") or 0)
                except (TypeError, ValueError):
                    port = 0
            else:
                name, port = str(svc), 0
            if port and not _port_open(port):
                miss.append("%s(%d)" % (name, port))
        if miss:
            out[aid] = miss
    return out


def _is_test_fixture_agent(aid: str, card: dict | None = None, agent: dict | None = None) -> bool:
    """候选召回排除测试/夹具/demo 代理（名称/id/目录命中）。

    口径：验收、acc_p*、P6/P7/P8、自动准备、data/custom_agents/demo。
    用户显式手工选择不经过候选召回，不受此过滤影响。
    """
    agent = agent or _AGENTS.get(aid) or {}
    card = card or {}
    parts = [str(aid or ""), str(card.get("agent_name") or ""),
             str(agent.get("id") or ""), str(agent.get("name") or ""), str(agent.get("slug") or "")]
    for k in ("path", "rel"):
        v = str(agent.get(k) or "").replace("\\", "/")
        parts.append(v)
    blob = " ".join(parts)
    low = blob.lower()
    if "验收" in blob or "自动准备" in blob or "示例回执" in blob:
        return True
    if "acc_p" in low:
        return True
    if re.search(r"(?:^|[^a-z0-9])p[678](?:[^a-z0-9]|$)", low):
        return True
    if "custom_agents/demo" in low or "/demo/" in low or low.startswith("demo/"):
        return True
    return False


def recall_candidates(requirement: str, limit: int = 20) -> list[dict]:
    cards = capability_cards()
    eligible = {}
    for aid, card in cards.items():
        if _is_test_fixture_agent(aid, card):
            continue
        eligible[aid] = card
    items = cap_mod.recall(list(eligible.values()), requirement, limit)
    for it in items:
        card = cards.get(it["agent_id"]) or {}
        it["agent_name"] = card.get("agent_name") or it["agent_id"]
        it["success_rate"] = card.get("success_rate", 0.0)
        it["interactive"] = card.get("interactive")
    return items


def create_requirement(text: str) -> dict:
    text = (text or "").strip()
    if len(text) < 4:
        raise ValueError("需求至少 4 个字")
    if len(text) > 2000:
        raise ValueError("需求不超过 2000 字")
    rid = uuid.uuid4().hex[:12]
    q("INSERT INTO requirements(id,text,status,created_at,updated_at) VALUES(?,?,?,?,?)",
      (rid, redact(text), "open", now(), now()))
    log_decision("requirement_created", requirement_id=rid, payload={"chars": len(text)})
    return q("SELECT * FROM requirements WHERE id=?", (rid,), one=True)


def _plan_row(plan_id: str) -> dict | None:
    row = q("SELECT * FROM plans WHERE id=?", (plan_id,), one=True)
    if row:
        try:
            row["payload"] = json.loads(row.pop("payload_json") or "{}")
        except json.JSONDecodeError:
            row["payload"] = {}
        row["payload"] = planner_mod.normalize_plan(
            row["payload"], load_settings().get("default_timeout"))
        job = q("SELECT id,status FROM jobs WHERE plan_id=? ORDER BY created_at DESC LIMIT 1",
                (plan_id,), one=True)
        row["job_id"] = job["id"] if job else ""
        row["job_status"] = job["status"] if job else ""
    return row


# ---------- 规划调用的小时级限流（v10：per-profile，落库） ---------- #
_PLANNER_CALLS: "list[float]" = []      # 仅用于「没有 profile 的旧字段」全局上限
_RATE_LOCK = threading.Lock()


def planner_rate_window(pid: str, seconds: int = 3600) -> int:
    """某接口最近一小时已发出的规划请求数。"""
    if not pid:
        return 0
    try:
        row = q("SELECT COUNT(*) c FROM planner_call_log WHERE profile_id=? AND at>=?",
                (pid, now() - seconds), one=True)
        return int((row or {}).get("c") or 0)
    except sqlite3.Error:
        return 0


def planner_rate_check(prof: dict) -> tuple[bool, int, int]:
    """返回 (是否放行, 已用, 上限)；上限 0 表示不限。"""
    limit = int((prof or {}).get("rate_limit_per_hour") or 0)
    if limit <= 0 or not (prof or {}).get("id"):
        return True, 0, 0
    used = planner_rate_window(prof["id"])
    return used < limit, used, limit


def planner_rate_commit(pid: str, ok: bool, error_type: str = "") -> None:
    """记一次真实发出的请求；顺手清掉 24 小时前的行，表不会长胖。"""
    if not pid:
        return
    stamp = now()
    with _RATE_LOCK:
        try:
            q("INSERT INTO planner_call_log(profile_id,at,ok,error_type) VALUES(?,?,?,?)",
              (pid, stamp, 1 if ok else 0, (error_type or "")[:40]))
            q("DELETE FROM planner_call_log WHERE at<?", (stamp - 86400,))
        except sqlite3.Error:
            pass


def make_plan(requirement_id: str, mode: str = "auto") -> dict:
    """生成计划：优先模型，失败或未启用则规则降级，两种情况都落库。"""
    req = q("SELECT * FROM requirements WHERE id=?", (requirement_id,), one=True)
    if not req:
        raise LookupError("需求不存在")
    candidates = recall_candidates(req["text"], 20)
    log_decision("recall", requirement_id=requirement_id,
                 payload={"count": len(candidates), "top": [c["agent_id"] for c in candidates[:5]]})
    s = load_settings()
    cfg, profile = planner_runtime(s)
    plan, source, model_name, note = None, "rule", "", ""
    degrade_type = ""
    if mode != "rule" and cfg.get("enabled"):
        env_name = (cfg.get("credential_env") or "").upper()
        key = (s.get("api_keys") or {}).get(env_name) or "" if env_name else ""
        will_send = bool(key) or (cfg.get("provider") == "ollama")
        if profile:
            allowed, used, limit = planner_rate_check(profile)
            if not allowed:
                note = "rate_limit：本小时已用 %d/%d，降级为规则" % (used, limit)
                degrade_type = "rate_limit"
            elif not will_send:
                note = "config：没有可用的凭证 %s" % (env_name or "")
                degrade_type = "config"
            else:
                res = planner_mod.call_model(cfg, req["text"], candidates, key, redact=redact)
                # 限额 0 = 不限流，也不写计数（避免无意义的行增长）
                if limit != 0:
                    planner_rate_commit(profile["id"], bool(res.get("ok")), res.get("error_type") or "")
                _plog("profile=%s provider=%s model=%s ok=%s err=%s"
                      % (profile["id"], cfg.get("provider") or "-",
                         cfg.get("model"), res.get("ok"), res.get("error_type") or "-"))
                if res.get("ok"):
                    plan, source, model_name = res["plan"], "model", cfg.get("model") or ""
                else:
                    note = "%s：%s" % (res.get("error_type"), res.get("message"))
                    degrade_type = str(res.get("error_type") or "")
        else:
            # 没有任何接口时沿用旧字段：仍用内存里的全局小时上限
            window = [t for t in _PLANNER_CALLS if now() - t < 3600]
            _PLANNER_CALLS[:] = window
            limit = int(cfg.get("max_calls_per_hour") or 30)
            if limit > 0 and len(window) >= limit:
                note = "rate_limit：旧版规划本小时已用 %d/%d，降级为规则" % (len(window), limit)
                degrade_type = "rate_limit"
            elif not will_send:
                note = "config：没有可用的凭证 %s" % (env_name or "")
                degrade_type = "config"
            else:
                res = planner_mod.call_model(cfg, req["text"], candidates, key, redact=redact)
                _PLANNER_CALLS.append(now())
                _plog("profile=- provider=%s model=%s ok=%s err=%s"
                      % (cfg.get("provider") or "-", cfg.get("model"),
                         res.get("ok"), res.get("error_type") or "-"))
                if res.get("ok"):
                    plan, source, model_name = res["plan"], "model", cfg.get("model") or ""
                else:
                    note = "%s：%s" % (res.get("error_type"), res.get("message"))
                    degrade_type = str(res.get("error_type") or "")
    if plan is None:
        plan = planner_mod.rule_plan(req["text"], candidates)
        source = "rule"
        log_decision("degraded", requirement_id=requirement_id,
                     payload={"reason": note or "模型未启用", "error_type": degrade_type,
                              "fallback": "规则召回 + 人工选择"})
    # 无论模型还是规则，都按能力卡补一遍风险标注（不合并会漏掉缺凭证/需交互）
    cards = capability_cards()
    have = {k.upper() for k, v in (s.get("api_keys") or {}).items() if v}
    extra = planner_mod.plan_risks(cards, plan.get("steps") or [], have)
    # 动态检查覆盖层声明的本地前置服务端口（如 Qdrant/Ollama），缺失时写进计划风险
    prereq_miss = _prerequisite_missing(cards, plan.get("steps") or [])
    if prereq_miss:
        for r in extra:
            if r.get("type") == "service_prerequisite" and r.get("agent_id") in prereq_miss:
                r["detail"] = (r.get("detail") or "") + "；当前前置服务未监听：" + "、".join(prereq_miss[r["agent_id"]])
        for aid, miss in prereq_miss.items():
            if not any(r.get("type") == "service_prerequisite" and r.get("agent_id") == aid for r in extra):
                card = cards.get(aid) or {}
                detail = "当前前置服务未监听：" + "、".join(miss)
                if card.get("risk_notes"):
                    detail = "；".join(str(x) for x in card["risk_notes"])[:300] + "；" + detail
                extra.append({"type": "service_prerequisite", "agent_id": aid,
                              "detail": detail,
                              "suggestion": "先手工启动本地前置服务并拉取模型，再执行该代理；需本地 Qdrant + Ollama + 模型，非一次性脚本/常驻 AgentOS"})
    have_types = {(r.get("type"), r.get("agent_id")) for r in (plan.get("risks") or [])}
    for r in extra:
        if (r["type"], r["agent_id"]) not in have_types:
            plan.setdefault("risks", []).append(r)
    plan = planner_mod.normalize_plan(plan, load_settings().get("default_timeout"))
    plan_id = uuid.uuid4().hex[:12]
    conf = float(plan.get("confidence") or 0)
    q("INSERT INTO plans(id,requirement_id,source,model,schema_version,status,confidence,"
      "payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
      (plan_id, requirement_id, source, model_name, planner_mod.SCHEMA_VERSION, "draft",
       conf, redact(json.dumps(plan, ensure_ascii=False)), now()))
    q("UPDATE requirements SET status='planned', updated_at=? WHERE id=?", (now(), requirement_id))
    log_decision("pm_plan", requirement_id=requirement_id, plan_id=plan_id,
                 payload={"source": source, "steps": len(plan.get("steps") or []),
                          "confidence": conf, "note": note})
    row = _plan_row(plan_id)
    row["note"] = note
    row["candidates"] = candidates
    return row


def _plog(line: str) -> None:
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(PLANNER_LOG, "a", encoding="utf-8") as fh:
            fh.write("%s\t%s\n" % (ts_str(), redact(line)))
    except OSError:
        pass


def validate_plan(plan_id: str) -> dict:
    row = _plan_row(plan_id)
    if not row:
        raise LookupError("计划不存在")
    cards = capability_cards()
    cands = recall_candidates(
        (q("SELECT text FROM requirements WHERE id=?", (row["requirement_id"],), one=True) or {}).get("text") or "", 20)
    candidate_ids = {c["agent_id"] for c in cands}
    res = planner_mod.validate(row["payload"], _AGENTS, cards, candidate_ids, secrets_now(),
                               default_timeout=load_settings().get("default_timeout"))
    deep_ok, deep_msg = planner_mod.depth_ok(row["payload"])
    if not deep_ok:
        res["errors"].append(deep_msg)
        res["ok"] = False
    res["candidate_count"] = len(cands)
    res["top_candidates"] = [{"agent_id": c["agent_id"], "agent_name": c["agent_name"],
                              "reason": c["reason"]} for c in cands[:5]]
    if not res["ok"]:
        log_decision("validation_failed", requirement_id=row["requirement_id"], plan_id=plan_id,
                     payload={"errors": res["errors"][:6]})
    return res


def confirm_plan(plan_id: str, patch: dict | None = None) -> dict:
    """人工确认：校验 → 转任务。任何校验失败都不建任务。"""
    row = _plan_row(plan_id)
    if not row:
        raise LookupError("计划不存在")
    if row["status"] == "confirmed":
        raise Conflict("该计划已确认，请重新生成计划再改")
    if row["status"] == "rejected":
        raise Conflict("该计划已被拒绝，不能再确认")
    plan = row["payload"]
    if plan.get("required_credentials"):
        missing = _wf_missing_creds({"required_credentials": plan.get("required_credentials")})
        if missing:
            return {"ok": False, "code": 400,
                    "errors": ["缺少凭证：%s（请先到凭证页配置键名）" % "、".join(missing)],
                    "plan_id": plan_id}
    if patch:
        for key in ("steps", "roles", "confidence"):
            if key in patch:
                plan[key] = patch[key]
        # 确认前统一归一化 step_id / depends_on（含前端补丁），避免字符串 step_id 落盘后反复 400
        plan = planner_mod.normalize_plan(plan, load_settings().get("default_timeout"))
        row["payload"] = plan
        # 必须先落盘再校验，否则 validate_plan 读到的还是旧 payload，改坏的计划也能过
        q("UPDATE plans SET payload_json=? WHERE id=?", (json.dumps(plan, ensure_ascii=False), plan_id))
        log_decision("human_modified", requirement_id=row["requirement_id"], plan_id=plan_id,
                     payload={"fields": sorted(patch.keys())})
    check = validate_plan(plan_id)
    if not check["ok"]:
        return {"ok": False, "code": 400, "errors": check["errors"], "plan_id": plan_id}
    steps_in = []
    for st in plan.get("steps") or []:
        stype = str(st.get("step_type") or "agent")
        if stype == "builtin":
            steps_in.append({
                "step_type": "builtin",
                "action": st.get("action") or "",
                "action_args": st.get("action_args") or {},
                "prompt": st.get("prompt") or "",
                "role_id": st.get("role_id"),
                "timeout_sec": st.get("timeout_sec"),
                "pause_for_approval": bool(st.get("pause_for_approval")),
                "alias": st.get("alias") or "",
                "depends_on": st.get("depends_on") or [],
            })
        else:
            steps_in.append({
                "step_type": "agent",
                "agent_id": st["agent_id"],
                "prompt": (st.get("prompt") or "").strip() or plan.get("requirement_summary") or "",
                "role_id": st.get("role_id"),
                "timeout_sec": st.get("timeout_sec"),
                "pause_for_approval": bool(st.get("pause_for_approval")),
                "depends_on": st.get("depends_on") or [],
            })
    req = q("SELECT * FROM requirements WHERE id=?", (row["requirement_id"],), one=True) or {}
    job = create_job({
        "name": (plan.get("requirement_summary") or req.get("text") or "编排任务")[:60],
        "prompt": req.get("text") or "",
        "steps": steps_in,
        "plan_id": plan_id,
        "template_id": plan.get("template_id") or "",
        "inputs": plan.get("inputs") or {},
        "created_by": "工作计划确认",
        **({"is_test": 1 if plan.get("is_test") else 0} if "is_test" in plan else {}),
    })
    q("UPDATE plans SET status='confirmed', confirmed_at=? WHERE id=?", (now(), plan_id))
    q("UPDATE requirements SET status='confirmed', updated_at=? WHERE id=?",
      (now(), row["requirement_id"]))
    log_decision("confirmed", requirement_id=row["requirement_id"], plan_id=plan_id,
                 job_id=job["id"], payload={"steps": len(steps_in)})
    return {"ok": True, "plan_id": plan_id, "job": job}


def reject_plan(plan_id: str, reason: str = "") -> dict:
    row = _plan_row(plan_id)
    if not row:
        raise LookupError("计划不存在")
    if row["status"] == "confirmed":
        raise Conflict("计划已确认并建单，不能拒绝；如需中止请取消任务")
    q("UPDATE plans SET status='rejected', rejected_at=? WHERE id=?", (now(), plan_id))
    q("UPDATE requirements SET status='rejected', updated_at=? WHERE id=?", (now(), row["requirement_id"]))
    log_decision("rejected", requirement_id=row["requirement_id"], plan_id=plan_id,
                 payload={"reason": reason[:300]})
    return {"ok": True, "plan_id": plan_id, "status": "rejected"}


def clone_plan(plan_id: str, data: dict | None = None) -> dict:
    """把计划复制/重开为新 draft（原计划与原任务全部保留，不删除）。"""
    data = data or {}
    orig = _plan_row(plan_id)
    if not orig:
        raise LookupError("计划不存在")
    req = q("SELECT * FROM requirements WHERE id=?", (orig["requirement_id"],), one=True) or {}
    orig_text = (req.get("text") or "").strip()
    text = str(data.get("text") or data.get("requirement") or orig_text).strip()
    new_req = bool(data.get("new_requirement"))
    if new_req or (text and text != orig_text):
        if len(text) < 4:
            raise ValueError("需求至少 4 个字")
        nr = create_requirement(text[:2000])
        rid = nr["id"]
    else:
        rid = orig["requirement_id"]
    payload = json.loads(json.dumps(orig.get("payload") or {}, ensure_ascii=False))
    payload["cloned_from"] = plan_id
    payload["draft_note"] = "复制自计划 %s；原计划与原任务保留" % plan_id
    new_id = uuid.uuid4().hex[:12]
    q("INSERT INTO plans(id,requirement_id,source,model,schema_version,status,confidence,"
      "payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
      (new_id, rid, orig.get("source") or "rule", orig.get("model") or "", 1, "draft",
       float(orig.get("confidence") or 0), json.dumps(payload, ensure_ascii=False), now()))
    log_decision("plan_cloned", requirement_id=rid, plan_id=new_id,
                 payload={"cloned_from": plan_id, "original_job_id": orig.get("job_id") or "",
                          "new_requirement": new_req})
    row = _plan_row(new_id)
    row["note"] = "已复制为新草稿，原计划/原任务保留；可继续修改后再确认"
    row["requirement_text"] = text
    return {"ok": True, "plan": row, "cloned_from": plan_id,
            "original_job_id": orig.get("job_id") or "",
            "original_status": orig.get("status") or "",
            "original_kept": True,
            "note": "已复制为新草稿，原计划与原任务保留，不会删除原任务"}


def void_plan(plan_id: str, reason: str = "") -> dict:
    """作废当前计划（仅改计划状态，不删除原计划关联任务）。"""
    row = _plan_row(plan_id)
    if not row:
        raise LookupError("计划不存在")
    if row["status"] != "voided":
        q("UPDATE plans SET status='voided', rejected_at=? WHERE id=?", (now(), plan_id))
    log_decision("plan_voided", requirement_id=row["requirement_id"], plan_id=plan_id,
                 payload={"reason": reason[:300], "original_job_id": row.get("job_id") or "",
                          "job_kept": True})
    return {"ok": True, "plan_id": plan_id, "status": "voided",
            "job_id": row.get("job_id") or "", "job_kept": True,
            "note": "当前计划已作废；原任务保留不删除"}


def ensure_views() -> None:
    """默认视图只播种一次；已存在的不覆盖用户改动（仅给旧 failure_reasons 补窗口）。"""
    for v in views_mod.DEFAULT_VIEWS:
        if q("SELECT view_id FROM views WHERE view_id=?", (v["view_id"],), one=True):
            continue
        q("INSERT INTO views(view_id,agent_id,type,title,data_source,query_json,refresh_json,"
          "permissions_json,fallback_text,enabled,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
          (v["view_id"], v["agent_id"], v["type"], v["title"], v["data_source"],
           json.dumps(v["query"], ensure_ascii=False), json.dumps(v["refresh"], ensure_ascii=False),
           json.dumps(v["permissions"], ensure_ascii=False), v["fallback_text"], v.get("enabled", 1), now()))
    # 旧库迁移：failure_reasons 早期没有 days 字段，统一补默认 7 天窗口
    row = q("SELECT query_json FROM views WHERE view_id='failure_reasons'", one=True)
    if row:
        try:
            qj = json.loads(row.get("query_json") or "{}")
        except (TypeError, ValueError):
            qj = {}
        if isinstance(qj, dict) and "days" not in qj:
            qj["days"] = 7
            q("UPDATE views SET query_json=? WHERE view_id='failure_reasons'",
              (json.dumps(qj, ensure_ascii=False),))


def list_views() -> list[dict]:
    ensure_views()
    rows = q("SELECT * FROM views ORDER BY agent_id, view_id")
    for r in rows:
        for f, key in (("query_json", "query"), ("refresh_json", "refresh"),
                       ("permissions_json", "permissions")):
            try:
                r[key] = json.loads(r.get(f) or "{}")
            except json.JSONDecodeError:
                r[key] = {}
        snap = q("SELECT id,generated_at,status,job_id FROM view_snapshots WHERE view_id=?"
                 " ORDER BY id DESC LIMIT 1", (r["view_id"],), one=True)
        r["last_snapshot"] = snap
    return rows


def _daily_trend(days: int = 7) -> list[dict]:
    days = max(1, min(int(days or 7), 30))
    out = []
    base = time.mktime(time.strptime(time.strftime("%Y-%m-%d"), "%Y-%m-%d"))
    for i in range(days - 1, -1, -1):
        start = base - i * 86400
        row = q("SELECT COUNT(*) c, SUM(CASE WHEN status='success' THEN 1 ELSE 0 END) ok"
                " FROM jobs WHERE created_at>=? AND created_at<?", (start, start + 86400), one=True)
        out.append({"date": time.strftime("%m-%d", time.localtime(start)),
                    "total": int((row or {}).get("c") or 0),
                    "success": int((row or {}).get("ok") or 0)})
    return out


def view_payload(view: dict) -> dict:
    """按白名单数据源算快照。只调用中台已有的只读函数，不拼 SQL 给外部。"""
    ds = view["data_source"]
    query = view.get("query") or {}
    if ds == "report_summary":
        metric = query.get("metric") or "overview"
        if metric == "error_type":
            # 与 analyze_failures / export_report 同一口径：
            # 最近 N 天（默认 7）+ 排除 is_test=1/归档 + canceled/stopped 不计入失败
            try:
                days = max(1, min(int(query.get("days") or 7), 30))
            except (TypeError, ValueError):
                days = 7
            fc = reports_mod.failure_counts(q, days)
            return {"kind": "table", "columns": ["错误类型", "次数"],
                    "rows": [[r["error_type"], r["c"]] for r in fc["by_error_type"][:int(query.get("limit") or 5)]],
                    "meta": {"window_days": days, "since": fc["since"],
                             "since_str": fc["since_str"], "generated_at": fc["generated_at"],
                             "failed_count": fc["failed_count"],
                             "canceled_stopped": fc["canceled_stopped"],
                             "exclude_rule": fc["exclude_rule"],
                             "snapshot_note": "生成时快照"}}
        s = reports_mod.summary(q)
        if metric == "agent":
            return {"kind": "distribution",
                    "items": [{"label": r.get("agent_name") or r["agent_id"], "value": r["c"]}
                              for r in s["by_agent"][:int(query.get("limit") or 6)]]}
        return {"kind": "metric", "metrics": [
            {"label": "任务总数", "value": s["total"]},
            {"label": "成功", "value": s["success"]},
            {"label": "失败", "value": s["failed"]},
            {"label": "成功率", "value": "%.1f%%" % s["success_rate"]},
        ]}
    if ds == "job_events":
        return {"kind": "trend", "points": _daily_trend(int(query.get("days") or 7))}
    if ds == "health":
        h = health()
        items = [{"label": "数据库", "ok": bool(h["db"]["ok"]),
                  "detail": "schema v%s" % h["db"]["schema_version"]},
                 {"label": "迁移", "ok": h["migration"]["to"] == h["db"]["schema_version"],
                  "detail": "from %s → to %s" % (h["migration"]["from"], h["migration"]["to"])},
                 {"label": "worker", "ok": h["workers"]["count"] > 0,
                  "detail": "%d 个，队列 %d" % (h["workers"]["count"], h["workers"]["queue"])},
                 {"label": "端口池", "ok": True,
                  "detail": "%s-%s 占用 %d" % (h["ports"]["start"], h["ports"]["end"],
                                               len(h["ports"]["in_use"]))},
                 {"label": "运行时句柄", "ok": h["runtime_handles"] == [],
                  "detail": "%d 条" % len(h["runtime_handles"])},
                 {"label": "调度器", "ok": not h["scheduler"]["last_errors"],
                  "detail": "tick %d" % h["scheduler"]["ticks"]}]
        return {"kind": "status_list", "items": items}
    if ds == "ports":
        used = rt.POOL.in_use()
        rows = [[str(p), (v or {}).get("job_id") or (v or {}).get("agent") or "—"]
                for p, v in list(used.items())[:int(query.get("limit") or 10)]]
        return {"kind": "table", "columns": ["端口", "占用方"], "rows": rows}
    if ds == "schedules":
        rows = q("SELECT name,cron,enabled,last_status,consecutive_failures,alerted,retry_at"
                 " FROM schedules ORDER BY name LIMIT ?", (int(query.get("limit") or 10),))
        if (query.get("metric") or "") == "alerts":
            items = [{"label": r["name"], "ok": False,
                      "detail": "连续失败 %d 次%s" % (r["consecutive_failures"] or 0,
                                                     "，已告警" if r["alerted"] else "，等待重试")}
                     for r in rows if (r["alerted"] or r["retry_at"] or (r["consecutive_failures"] or 0) > 0)]
            if not items:
                items = [{"label": "没有告警", "ok": True, "detail": "所有定时任务正常"}]
            return {"kind": "status_list", "items": items}
        return {"kind": "table", "columns": ["名称", "cron", "启用", "上次结果", "连续失败"],
                "rows": [[r["name"], r["cron"], "是" if r["enabled"] else "否",
                          r["last_status"] or "—", r["consecutive_failures"] or 0] for r in rows]}
    if ds == "workflow_kpi":
        days = max(1, min(365, int(query.get("days") or 30)))
        cutoff = now() - days * 86400
        rows = q("SELECT COALESCE(NULLIF(template_id,''),'manual') AS tid, status, started_at, ended_at"
                 " FROM jobs WHERE created_at >= ?", (cutoff,))
        valid_wf = {t.get("id") for t in list_workflows() if t.get("id")}
        agg: dict[str, dict] = {}
        for r in rows:
            tid = r.get("tid") or "manual"
            if tid != "manual" and tid not in valid_wf:
                continue
            g = agg.setdefault(tid, {"total": 0, "success": 0, "failed": 0, "waiting": 0,
                                     "running": 0, "dur": 0.0, "dur_n": 0})
            g["total"] += 1
            stt = r.get("status") or ""
            if stt in ("done", "success"):
                g["success"] += 1
            elif stt in ("failed", "stopped", "timeout"):
                g["failed"] += 1
            elif stt == "waiting_approval":
                g["waiting"] += 1
            elif stt in ("queued", "preparing", "running"):
                g["running"] += 1
            if r.get("started_at") and r.get("ended_at"):
                g["dur"] += max(0.0, r["ended_at"] - r["started_at"])
                g["dur_n"] += 1

        def _kpi_line(label: str, g: dict) -> list:
            rate = ("%.1f%%" % (100.0 * g["success"] / g["total"])) if g["total"] else "0.0%"
            avg = ("%.1f" % (g["dur"] / g["dur_n"])) if g["dur_n"] else "—"
            return [label, g["total"], g["success"], g["failed"], g["waiting"], rate, avg]

        totals = {"total": 0, "success": 0, "failed": 0, "waiting": 0,
                  "running": 0, "dur": 0.0, "dur_n": 0}
        trs = []
        for tid, g in agg.items():
            trs.append({"template_id": tid, **g})
            for k in ("total", "success", "failed", "waiting", "running", "dur", "dur_n"):
                totals[k] += g[k]
        trs.sort(key=lambda x: (-x["total"], x["template_id"]))
        table = [_kpi_line(r["template_id"] or "manual", r) for r in trs[:int(query.get("limit") or 20)]]
        return {"kind": "table",
                "columns": ["模板/来源", "任务数", "成功", "失败", "等待审批", "成功率", "平均耗时(s)"],
                "rows": table,
                "summary": {"template_count": len(agg), "job_count": totals["total"],
                            "success_rate": (100.0 * totals["success"] / totals["total"]) if totals["total"] else 0.0,
                            "avg_duration_sec": (totals["dur"] / totals["dur_n"]) if totals["dur_n"] else None,
                            "waiting_approval": totals["waiting"]}}
    if ds == "artifact_summary":
        lim = max(1, min(500, int(query.get("limit") or 10)))
        arts = list_artifacts(limit=lim)
        rows = [[a.get("job_id") or "—", a.get("filename") or "—",
                 ("%.1f" % ((a.get("size") or 0) / 1024.0)),
                 time.strftime("%Y-%m-%d %H:%M", time.localtime(a["mtime"])) if a.get("mtime") else "—"]
                for a in arts]
        total_bytes = sum(int(a.get("size") or 0) for a in arts)
        return {"kind": "table", "columns": ["任务", "产物", "大小(KB)", "时间"], "rows": rows,
                "summary": {"artifact_count": len(arts), "total_bytes": total_bytes}}
    if ds == "runtime_handles":
        items = []
        try:
            names = sorted(os.listdir(RUNTIME_DIR))[:int(query.get("limit") or 10)]
        except OSError:
            names = []
        for fn in names:
            try:
                with open(os.path.join(RUNTIME_DIR, fn), encoding="utf-8") as fh:
                    h = json.load(fh)
            except (OSError, json.JSONDecodeError):
                continue
            items.append({"label": fn, "ok": False,
                          "detail": "pid %s 端口 %s" % (h.get("pid"), h.get("port"))})
        if not items:
            items = [{"label": "没有残留句柄", "ok": True, "detail": "上次退出很干净"}]
        return {"kind": "status_list", "items": items}
    if ds == "credentials_bool":
        s = load_settings()
        keys = sorted((s.get("api_keys") or {}).keys())
        return {"kind": "table", "columns": ["凭证", "已配置"],
                "rows": [[k, "是" if (s.get("api_keys") or {}).get(k) else "否"] for k in keys]}
    return {"kind": "text", "text": view.get("fallback_text") or "暂无数据"}


def refresh_view(view_id: str) -> dict:
    """刷新视图：建一条只读任务（可在任务列表看到），算快照并落库。"""
    ensure_views()
    view = q("SELECT * FROM views WHERE view_id=?", (view_id,), one=True)
    if not view:
        raise LookupError("视图不存在")
    if not view.get("enabled"):
        raise Conflict("视图已停用")
    for f in ("query_json", "refresh_json", "permissions_json"):
        view[f.replace("_json", "")] = json.loads(view.get(f) or "{}")
    job_id = uuid.uuid4().hex[:12]
    agent = agent_by_id(view["agent_id"]) or {"name": "内置视图代理"}
    name = "[视图] %s" % view["title"]
    q("INSERT INTO jobs(id,name,status,priority,created_at,started_at,ended_at,prompt,timeout,"
      "created_by,finished_at,is_test) VALUES(?,?,?,?,?,?,?,?,?,?,?,1)",
      (job_id, name, "running", 5, now(), now(), now(), "刷新视图 %s" % view_id, 30, "视图刷新", now()))
    q("INSERT INTO steps(job_id,idx,agent_id,agent_name,mode,status,started_at,ended_at,role_id)"
      " VALUES(?,?,?,?,?,?,?,?,?)",
      (job_id, 0, view["agent_id"], agent.get("name") or view["agent_id"], "view",
       "running", now(), now(), None))
    try:
        payload = view_payload(view)
        status = "success"
    except Exception as exc:                        # 视图失败不能拖垮页面
        payload = {"kind": "text", "text": view.get("fallback_text") or "视图暂不可用"}
        status = "failed"
        log_decision("view_render_failed", job_id=job_id, payload={"view_id": view_id, "error": str(exc)[:300]})
    body = redact(json.dumps(payload, ensure_ascii=False))
    q("INSERT INTO view_snapshots(view_id,job_id,generated_at,status,payload_json)"
      " VALUES(?,?,?,?,?)", (view_id, job_id, now(), status, body))
    q("UPDATE steps SET status=?, output=? WHERE job_id=? AND idx=0", (status, body[:2000], job_id))
    q("UPDATE jobs SET status=?, error_type=? WHERE id=?",
      (status, None if status == "success" else "view_failed", job_id))
    log_event(job_id, "view.refresh", "视图 %s 刷新完成（%s）" % (view_id, status))
    log_decision("view_refresh", job_id=job_id, payload={"view_id": view_id, "status": status})
    snap = q("SELECT * FROM view_snapshots WHERE view_id=? ORDER BY id DESC LIMIT 1", (view_id,), one=True)
    snap["payload"] = json.loads(snap.pop("payload_json") or "{}")
    return {"view_id": view_id, "job_id": job_id, "status": status, "snapshot": snap}


def view_data(view_id: str) -> dict:
    ensure_views()
    view = q("SELECT * FROM views WHERE view_id=?", (view_id,), one=True)
    if not view:
        raise LookupError("视图不存在")
    snap = q("SELECT * FROM view_snapshots WHERE view_id=? ORDER BY id DESC LIMIT 1", (view_id,), one=True)
    if not snap:
        return {"view_id": view_id, "status": "empty", "payload": {"kind": "text",
                "text": view.get("fallback_text") or "还没有快照，点刷新生成"},
                "generated_at": None, "job_id": None}
    try:
        payload = json.loads(snap.pop("payload_json") or "{}")
    except json.JSONDecodeError:
        payload = {"kind": "text", "text": view.get("fallback_text") or "快照损坏"}
    snap["payload"] = payload
    snap["view_id"] = view_id
    return snap


# --------------------------------------------------------------------------- #
# 提示词库
# --------------------------------------------------------------------------- #
BUILTIN_TEMPLATES = [
    {
        "title": "通用任务下发",
        "tags": "内置",
        "body": "角色：你是{{agent}}。\n目标：\n约束：不要臆造数据；不确定的地方标出来。\n输出：结论 + 依据 + 下一步建议。\n\n任务：\n",
    },
    {
        "title": "链式编排·交接说明",
        "tags": "内置",
        "body": "上一步产出如下，请在此基础上继续，不要重复已完成的工作：\n\n{{prev}}\n\n本次需要你完成：\n",
    },
    {
        "title": "代码审查",
        "tags": "内置",
        "body": "审查以下改动，按严重级别列出问题（阻断/建议/可选），每条给出文件行号、原因、修改方式。不要重写整个文件。\n\n",
    },
    {
        "title": "数据分析",
        "tags": "内置",
        "body": "用给定数据回答业务问题。先说明口径与假设，再给数字，最后给可执行结论。数据里没有的不要推测。\n\n",
    },
]


def prompt_library() -> list[dict]:
    out = []
    lib = load_settings().get("prompt_lib_dir") or ""
    if lib and os.path.isdir(lib):
        for fn in sorted(os.listdir(lib)):
            if not fn.lower().endswith((".md", ".txt")):
                continue
            path = os.path.join(lib, fn)
            try:
                body = open(path, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            title = os.path.splitext(fn)[0]
            m = re.search(r"^name:\s*(.+)$", body, re.M)
            if m:
                title = m.group(1).strip()
            body = re.sub(r"^---\n.*?\n---\n", "", body, flags=re.S).strip()
            out.append({"title": title, "tags": "本地文件", "body": body[:6000], "path": path})
    return out


# --------------------------------------------------------------------------- #
# 概览
# --------------------------------------------------------------------------- #
def overview() -> dict:
    s = load_settings()
    agents = list(_AGENTS.values())
    ready = sum(1 for a in agents if preflight(a)["ready"])
    needs_key = sum(1 for a in agents if preflight(a)["missing_env"])
    runnable = sum(1 for a in agents if modes_for(a))
    today0 = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    stat = q("""SELECT status, COUNT(*) c FROM jobs GROUP BY status""")
    by_status = {r["status"]: r["c"] for r in stat}
    # 今日计数与软归档语义一致：归档任务不进首屏今日完成（与左侧/列表默认排除同口径）
    today = q("""SELECT status, COUNT(*) c FROM jobs
                  WHERE created_at>=? AND archived_at IS NULL GROUP BY status""", (today0,))
    today_map = {r["status"]: r["c"] for r in today}
    active = q("""SELECT j.id,j.name,j.status,j.created_at,j.started_at,
                         (SELECT COUNT(*) FROM steps s WHERE s.job_id=j.id) n
                  FROM jobs j WHERE j.status IN ('queued','running','preparing')
                    AND j.archived_at IS NULL
                  ORDER BY j.created_at DESC LIMIT 8""")
    recent = q("""SELECT j.id,j.name,j.status,j.created_at,j.ended_at,j.error,
                         COALESCE(j.is_test,0) AS is_test,
                         (SELECT GROUP_CONCAT(agent_name,' → ') FROM steps s WHERE s.job_id=j.id) agents
                  FROM jobs j WHERE j.archived_at IS NULL
                  ORDER BY j.created_at DESC LIMIT 10""")
    return {
        "agents_total": len(agents),
        "agents_ready": ready,
        "agents_runnable": runnable,
        "agents_needs_key": needs_key,
        "categories": _AGENT_META.get("categories", []),
        "jobs": {
            "queued": by_status.get("queued", 0),
            "running": by_status.get("running", 0),
            "success": by_status.get("success", 0),
            "failed": by_status.get("failed", 0),
            "stopped": by_status.get("stopped", 0) + by_status.get("canceled", 0),
            "timeout": by_status.get("timeout", 0),
            "canceled": by_status.get("canceled", 0),
            "today_total": sum(today_map.values()),
            "today_success": today_map.get("success", 0),
            "today_failed": today_map.get("failed", 0),
        },
        "active": active,
        "recent": recent,
        "schedules": q("SELECT COUNT(*) c FROM schedules WHERE enabled=1", one=True)["c"],
        "schedules_due": q("SELECT COUNT(*) c FROM schedules WHERE enabled=1 AND next_run_at IS NOT NULL"
                           " AND next_run_at<=?", (now(),), one=True)["c"],
        "alerts": q("SELECT COUNT(*) c FROM schedules WHERE alerted=1", one=True)["c"],
        "retrying": q("SELECT COUNT(*) c FROM schedules WHERE retry_at>0", one=True)["c"],
        "concurrency": _workers or s["concurrency"],
        "workers": _workers,
        "week": reports_mod.recent_days(q, 7),
        "registry_root": _AGENT_META.get("root"),
        "registry_at": _AGENT_META.get("generated_at"),
        "env": env_status(),
        "now": now(),
    }


def health() -> dict:
    """自检：读一次库、看一次迁移版本、数一下端口占用与残留句柄。"""
    out = {"ok": True, "time": now(), "time_str": ts_str()}
    try:
        row = q("SELECT 1 AS x", one=True)
        out["db"] = {"ok": bool(row), "schema_version": store_mod.current_version(db()),
                     "path": DB_PATH}
    except Exception as exc:
        out["ok"] = False
        out["db"] = {"ok": False, "error": str(exc)}
    out["migration"] = _MIGRATION_INFO
    out["workers"] = {"count": _workers, "running_jobs": len(RUNNING), "queue": JOB_QUEUE.qsize()}
    out["ports"] = {"start": rt.POOL.start, "end": rt.POOL.end, "in_use": rt.POOL.in_use()}
    try:
        handles = [n for n in os.listdir(RUNTIME_DIR) if n.endswith(".json")] if os.path.isdir(RUNTIME_DIR) else []
    except OSError:
        handles = []
    out["runtime_handles"] = handles
    out["scheduler"] = {"ticks": _SCHED_STATE["ticks"], "last_tick": _SCHED_STATE["last_tick"],
                        "last_fired": _SCHED_STATE["last_fired"], "last_errors": _SCHED_STATE["last_errors"],
                        "alerts": q("SELECT COUNT(*) c FROM schedules WHERE alerted=1", one=True)["c"],
                        "retrying": q("SELECT COUNT(*) c FROM schedules WHERE retry_at>0", one=True)["c"]}
    _s = load_settings()
    out["credentials"] = {"encrypted": "DPAPI" if sec.platform_supports_encryption() else "unavailable",
                          "count": len(_s.get("api_keys") or {}),
                          # 解密失败时这里给出可读原因；正常为 None。只放原因，不放密文/明文
                          "error": _s.get("_credential_error") or None}
    out["jobs"] = {"pinned": q("SELECT COUNT(*) c FROM jobs WHERE COALESCE(pinned,0)=1", one=True)["c"],
                   "archived": q("SELECT COUNT(*) c FROM jobs WHERE archived_at IS NOT NULL", one=True)["c"]}
    try:
        out["custom_agents"] = {
            "total": q("SELECT COUNT(*) c FROM custom_agents", one=True)["c"],
            "enabled": q("SELECT COUNT(*) c FROM custom_agents WHERE enabled=1", one=True)["c"],
        }
    except sqlite3.Error:
        out["custom_agents"] = {"total": 0, "enabled": 0}
    try:
        profs = model_profiles()
        out["model_profiles"] = {"total": len(profs),
                                 "enabled": sum(1 for p in profs if p["enabled"]),
                                 "default": next((p["id"] for p in profs if p["is_default"]), "")}
        out["credential_defs"] = {"total": q("SELECT COUNT(*) c FROM credential_defs", one=True)["c"]}
    except sqlite3.Error:
        out["model_profiles"] = {"total": 0, "enabled": 0, "default": ""}
        out["credential_defs"] = {"total": 0}
    out["version"] = HUB_VERSION
    # 解释器一致性：一键安装走 settings.python_exe，服务运行走 sys.executable。
    # 只暴露布尔值，不暴露路径；不一致不阻止启动，但会影响 streamlit 就绪判断。
    configured_py = str(_s.get("python_exe") or "")
    try:
        py_mismatch = bool(configured_py) and (
            os.path.normcase(os.path.abspath(configured_py))
            != os.path.normcase(os.path.abspath(sys.executable))
        )
    except (OSError, ValueError):
        py_mismatch = True
    out["env"] = {"python_exe_mismatch": py_mismatch}
    try:
        out["env_tasks"] = env_task_summary()
    except Exception:
        out["env_tasks"] = {"queued": 0, "running": 0, "success": 0, "failed": 0,
                            "interrupted": 0, "stopped": 0, "active": 0, "total": 0}
    try:
        out["workflow_templates"] = {
            "builtin": len(_wf_builtin_map()),
            "custom": q("SELECT COUNT(*) c FROM workflow_templates", one=True)["c"],
        }
    except Exception:
        out["workflow_templates"] = {"builtin": 0, "custom": 0}
    return out


# --------------------------------------------------------------------------- #
# 代理独立 venv
# --------------------------------------------------------------------------- #
# --------------------------------------------------------------------------- #
# 代理独立环境任务（v11：傻瓜式环境 / 依赖管理）
# --------------------------------------------------------------------------- #
ENV_TASK_STATES = ("queued", "preparing_venv", "installing", "verifying",
                   "success", "failed", "stopped", "interrupted")
ENV_TASK_ACTIVE = ("queued", "preparing_venv", "installing", "verifying")
ENV_TASK_RUNNING = ("preparing_venv", "installing", "verifying")
ENV_TASK_TERMINAL = ("success", "failed", "stopped", "interrupted")
ENV_STAGE_CN = {"queued": "排队", "create_venv": "创建独立环境", "upgrade_pip": "升级 pip",
                "install_requirements": "安装依赖", "verify": "校验依赖",
                "done": "完成", "failed": "失败", "stopped": "已停止", "interrupted": "已中断"}
ENV_ERROR_TYPES = ("network", "requirements_missing", "pip_failed", "python_missing",
                   "timeout", "interrupted", "verify_failed", "canceled", "internal_error")
ENV_MAX_REQUIREMENTS = 40
ENV_VERIFY_SCRIPT = r'''
import importlib, importlib.metadata as md, json, re, sys
need = json.loads(sys.argv[1] if len(sys.argv) > 1 else '[]')
probe = json.loads(sys.argv[2] if len(sys.argv) > 2 else '[]')
norm = lambda n: re.sub(r'[-_.]+', '-', str(n)).lower()
have = {}
for d in md.distributions():
    try:
        n = d.metadata.get('Name')
    except Exception:
        n = None
    if n:
        have.setdefault(norm(n), d)
missing = []
for n in need:
    if norm(n) not in have:
        missing.append(n)
def top_mods(d):
    mods = []
    try:
        t = d.read_text('top_level.txt') or ''
        mods = [x.strip() for x in t.split() if x.strip()]
    except Exception:
        pass
    if not mods:
        try:
            for f in (d.files or []):
                parts = str(f).replace('\\', '/').split('/')
                if not parts:
                    continue
                p0 = parts[0]
                if not p0 or p0.endswith('.dist-info') or p0 in ('bin', 'Scripts', '..'):
                    continue
                base = p0.split('.')[0]
                if base and base not in mods and re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', base):
                    mods.append(base)
        except Exception:
            pass
    if not mods:
        mods = [norm(d.metadata.get('Name') or 'x').replace('-', '_')]
    return mods
def missing_from_exc(exc):
    if isinstance(exc, ModuleNotFoundError) and getattr(exc, 'name', None):
        return str(exc.name).split('.')[0]
    msg = str(exc)
    m = re.search(r'No module named .([A-Za-z0-9_]+)', msg)
    if m:
        return m.group(1)
    m = re.search(r'`([A-Za-z0-9_.-]+)`\s+not installed', msg)
    if m:
        return m.group(1).split('.')[0]
    return ''
missing_mods = []
for n in need:
    d = have.get(norm(n))
    if not d:
        continue
    for mod in top_mods(d):
        try:
            importlib.import_module(mod)
        except ModuleNotFoundError as exc:
            mm = missing_from_exc(exc)
            if mm and mm not in missing_mods:
                missing_mods.append(mm)
        except ImportError as exc:
            mm = missing_from_exc(exc)
            if mm and mm not in missing_mods:
                missing_mods.append(mm)
        except Exception:
            pass
for mod in probe:
    if not re.match(r'^[A-Za-z_][A-Za-z0-9_.]*$', str(mod or '')):
        continue
    try:
        importlib.import_module(mod)
    except ModuleNotFoundError as exc:
        mm = missing_from_exc(exc)
        if mm and mm not in missing_mods:
            missing_mods.append(mm)
    except ImportError as exc:
        mm = missing_from_exc(exc)
        if mm and mm not in missing_mods:
            missing_mods.append(mm)
    except Exception:
        pass
if missing:
    print('ENV_VERIFY_MISSING=' + ','.join(missing))
if missing_mods:
    print('ENV_VERIFY_MISSING_MODULE=' + ','.join(missing_mods))
ok = not missing and not missing_mods
print('ENV_VERIFY_OK=1' if ok else 'ENV_VERIFY_FAILED=1')
print('ENV_VERIFY_PY=' + sys.version.split()[0])
sys.exit(0 if ok else 1)
'''

# 少数 import 名与 pip 包名不同，自动补装时做保守映射；未知的直接用模块名
ENV_MODULE_PIP_NAMES = {
    "yaml": "PyYAML", "bs4": "beautifulsoup4", "pil": "Pillow", "cv2": "opencv-python",
    "sklearn": "scikit-learn", "dotenv": "python-dotenv", "dateutil": "python-dateutil",
    "docx": "python-docx", "fitz": "PyMuPDF", "jwt": "PyJWT", "google": "protobuf",
}


def _entry_import_probes(agent: dict) -> list[str]:
    """用 AST 读取入口文件的顶层 import 模块名，只做 import 冒烟，不执行入口脚本。"""
    path = str(agent.get("path") or "")
    entry = str(agent.get("entry") or "").strip()
    if not path or not entry:
        return []
    fp = entry if os.path.isabs(entry) else os.path.join(path, entry)
    if not os.path.isfile(fp):
        return []
    try:
        with open(fp, encoding="utf-8", errors="ignore") as fh:
            tree = ast.parse(fh.read(300000))
    except (OSError, SyntaxError, ValueError):
        return []
    local = set()
    try:
        for name in os.listdir(path):
            base = name.rsplit(".", 1)[0] if name.endswith(".py") else name
            if base:
                local.add(base)
    except OSError:
        pass
    std = set(getattr(sys, "stdlib_module_names", set())) | set(sys.builtin_module_names) | {"__future__"}
    out: list[str] = []
    for node in tree.body:
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names = [node.module]
        for name in names:
            root = str(name).split(".")[0]
            if not root or root in std or root in local or root.startswith("_"):
                continue
            if name not in out:
                out.append(name)
    return out[:24]


def _parse_env_verify(tail: str) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    missing_mods: list[str] = []
    for ln in (tail or "").splitlines():
        if ln.startswith("ENV_VERIFY_MISSING="):
            missing = [x.strip() for x in ln.split("=", 1)[1].split(",") if x.strip()]
        elif ln.startswith("ENV_VERIFY_MISSING_MODULE="):
            missing_mods = [x.strip() for x in ln.split("=", 1)[1].split(",") if x.strip()]
    return missing, missing_mods

_ENV_LOCK = threading.RLock()
_ENV_RUNNING: dict[str, subprocess.Popen | None] = {}
_ENV_CANCEL: dict[str, threading.Event] = {}
_ENV_LOG_LOCK = threading.Lock()
_PREP_LOCK = threading.RLock()
_MAIN_DIST_CACHE: dict = {"at": 0.0, "names": set()}


class _EnvFail(RuntimeError):
    def __init__(self, error_type: str, message: str):
        super().__init__(message)
        self.error_type = error_type
        self.message = message


class _EnvCanceled(RuntimeError):
    pass


def _norm_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", str(name or "")).lower()


def _req_name(line: str) -> str:
    """从 requirements 行里取分发包名；本地 wheel 取文件名前缀；其它返回空。"""
    s = str(line or "").strip()
    if not s or s.startswith("#") or s.startswith("-"):
        return ""
    if "#" in s:
        s = s.split("#", 1)[0].strip()
    if ";" in s:
        s = s.split(";", 1)[0].strip()
    low = s.lower()
    if "://" in s:
        return ""
    if os.path.isabs(s) or "/" in s or "\\" in s or low.endswith((".whl", ".zip", ".tar.gz")):
        base = os.path.basename(s.replace("\\", "/").rstrip("/"))
        if base.lower().endswith(".whl"):
            return _norm_name(base.split("-")[0])
        return ""
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", s)
    return _norm_name(m.group(1)) if m else ""


def agent_requirement_lines(agent: dict) -> tuple[list[str], str]:
    """读代理目录的 requirements.txt（最多 40 行，不读大文件），并补齐内置框架依赖。"""
    req_file = os.path.join(agent.get("path") or "", "requirements.txt")
    lines: list[str] = []
    source = ""
    if os.path.isfile(req_file):
        source = req_file
        try:
            with open(req_file, encoding="utf-8", errors="ignore") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    lines.append(line[:200])
                    if len(lines) >= ENV_MAX_REQUIREMENTS:
                        break
        except OSError:
            source = ""
            lines = []
    if not lines:
        lines = [str(x).strip()[:200] for x in (agent.get("requirements") or []) if str(x).strip()][:ENV_MAX_REQUIREMENTS]
    kind = agent.get("kind")
    names = {_req_name(x) for x in lines}
    if kind == "streamlit" and "streamlit" not in names:
        lines.insert(0, "streamlit")
    elif kind == "gradio" and "gradio" not in names:
        lines.insert(0, "gradio")
    return lines, source


def _main_has(name: str) -> bool:
    """当前服务解释器是否已满足某个包（streamlit/gradio 用 importlib，其余查 dist 元数据）。"""
    norm = _norm_name(name)
    if not norm:
        return False
    if norm in ("streamlit", "gradio"):
        return _mod_ok(norm)
    global _MAIN_DIST_CACHE
    t = time.time()
    if t - float(_MAIN_DIST_CACHE.get("at") or 0) > 30:
        names = set()
        try:
            import importlib.metadata as md
            for d in md.distributions():
                try:
                    n = d.metadata.get("Name")
                except Exception:
                    n = None
                if n:
                    names.add(_norm_name(n))
        except Exception:
            pass
        _MAIN_DIST_CACHE = {"at": t, "names": names}
    return norm in (_MAIN_DIST_CACHE.get("names") or set())


def agent_env_state(agent: dict) -> dict:
    """代理依赖就绪度：独立 venv 已就绪 / 当前解释器已满足 / 缺依赖。"""
    lines, req_file = agent_requirement_lines(agent)
    aid = agent["id"]
    meta = rt.venv_meta(VENV_DIR, aid)
    paths = rt.venv_paths(VENV_DIR, aid)
    has_venv = os.path.isfile(paths["python"])
    venv_ok = has_venv and meta.get("status") == "success"
    names: list[str] = []
    for ln in lines:
        nm = _req_name(ln)
        if nm and nm not in names:
            names.append(nm)
    unknown = any(not _req_name(ln) for ln in lines)
    main_missing = [] if not lines else [nm for nm in names if not _main_has(nm)]
    main_ok = bool(lines) and not unknown and not main_missing
    if not lines:
        ready, mode = True, "none"
    elif venv_ok:
        ready, mode = True, "venv"
    elif main_ok:
        ready, mode = True, "main"
    else:
        ready, mode = False, "missing"
    return {
        "agent_id": aid,
        "agent_name": agent.get("name"),
        "requirements": lines[:ENV_MAX_REQUIREMENTS],
        "requirement_count": len(lines),
        "requirement_names": names,
        "requirement_file": req_file,
        "has_requirements": bool(lines),
        "has_venv": has_venv,
        "venv_status": meta.get("status") or ("none" if not has_venv else "unknown"),
        "venv_error": redact(meta.get("error") or "")[:300],
        "venv_ready": venv_ok,
        "main_ready": main_ok,
        "main_missing": main_missing,
        "ready": ready,
        "mode": mode,
        "needs_env": bool(lines) and mode == "missing",
    }


def env_log_path(task_id: str) -> str:
    return os.path.join(LOG_DIR, "env-%s.log" % task_id)


def _env_log(task_id: str, line: str) -> None:
    ensure_dirs()
    text = redact(str(line))[:2000]
    with _ENV_LOG_LOCK:
        with open(env_log_path(task_id), "a", encoding="utf-8") as fh:
            fh.write(text + "\n")


def env_task_row(task_id: str) -> dict | None:
    return q("SELECT * FROM env_tasks WHERE id=?", (task_id,), one=True)


def env_task_public(row: dict | None, with_agent: bool = True) -> dict | None:
    if not row:
        return None
    d = dict(row)
    if with_agent:
        a = agent_by_id(d.get("agent_id") or "")
        d["agent_name"] = (a or {}).get("name") or d.get("agent_id")
    d["live"] = d.get("status") in ENV_TASK_ACTIVE
    d["stage_cn"] = ENV_STAGE_CN.get(d.get("stage") or "", d.get("stage") or "")
    if d.get("error_message"):
        d["error_message"] = redact(d["error_message"])[:500]
    total = int(d.get("progress_total") or 0)
    cur = int(d.get("progress_current") or 0)
    d["percent"] = int(min(100, round((cur / total) * 100))) if total else (100 if d.get("status") == "success" else 0)
    if d.get("status") == "success":
        d["percent"] = 100
    elif d.get("status") in ("failed", "stopped", "interrupted"):
        d["percent"] = min(100, max(0, d["percent"]))
    started = d.get("started_at") or d.get("created_at") or now()
    ended = d.get("finished_at") or now()
    try:
        d["elapsed_sec"] = round(max(0.0, float(ended) - float(started)), 1)
    except (TypeError, ValueError):
        d["elapsed_sec"] = 0.0
    order = ["queued", "create_venv", "install_requirements", "verify", "done"]
    cur_stage = d.get("stage") or "queued"
    if d.get("status") == "failed":
        cur_stage = "failed"
    elif d.get("status") in ("stopped", "interrupted"):
        cur_stage = d.get("status")
    idx = order.index(cur_stage) if cur_stage in order else (len(order) if d.get("status") == "success" else 0)
    d["stage_index"] = idx
    d["stage_order"] = order
    d["stages"] = [{"key": k, "label": ENV_STAGE_CN.get(k, k),
                    "state": ("done" if (i < idx or d.get("status") == "success") else
                              ("current" if i == idx else "pending"))}
                   for i, k in enumerate(order)]
    d["progress_detail"] = redact(str(d.get("progress_detail") or ""))[:200]
    d["is_test"] = int(d.get("is_test") or 0)
    return d


def env_task_detail(task_id: str) -> dict:
    row = env_task_row(task_id)
    if not row:
        raise LookupError("环境任务不存在")
    out = env_task_public(row)
    agent = agent_by_id(row.get("agent_id") or "")
    s = load_settings()
    base_py = s.get("python_exe") or sys.executable
    root, py, req_file, lines = "", "", None, []
    if agent:
        try:
            paths = rt.venv_paths(VENV_DIR, agent["id"])
            root, py = paths.get("root") or "", paths.get("python") or ""
        except Exception:
            pass
        try:
            lines, req_file = agent_requirement_lines(agent)
        except Exception:
            lines, req_file = [], None
    cmds = []
    if agent:
        cmds.append({"stage": "create_venv", "label": "创建 / 复用独立环境",
                     "cmd": '"%s" -m venv "%s"' % (base_py, root)})
        install = '"%s" -m pip install --disable-pip-version-check --no-input --progress-bar off' % py
        if lines:
            if req_file:
                install += ' -r "%s"' % req_file
            else:
                install += " " + " ".join(lines)
            idx_url = str(s.get("pip_index_url") or "").strip()
            if idx_url:
                safe_idx = re.sub(r"://[^/@]+@", "://***@", idx_url)
                install += " --index-url %s" % safe_idx
        cmds.append({"stage": "install_requirements", "label": "安装依赖（pip）", "cmd": install})
        names = []
        for ln in lines:
            nm = _req_name(ln)
            if nm and nm not in names:
                names.append(nm)
        verify = '"%s" -c <真实 import 校验脚本> %s' % (
            py, json.dumps([names, _entry_import_probes(agent) if lines else []], ensure_ascii=False))
        cmds.append({"stage": "verify", "label": "校验依赖（真实 import 冒烟）", "cmd": verify})
    cmds = [{"stage": c["stage"], "label": c["label"], "cmd": redact(c["cmd"])} for c in cmds]
    out["detail"] = {
        "venv_path": root,
        "python_path": py,
        "base_python": base_py,
        "agent_path": (agent or {}).get("path") or "",
        "open_path": root or ((agent or {}).get("path") or ""),
        "requirements_file": req_file or "",
        "required_packages": lines,
        "commands": cmds,
        "log_path": row.get("log_path") or env_log_path(task_id),
        "log_url": "/api/env/tasks/%s/log" % task_id,
        "log_offset": 0,
        "can_retry": row.get("status") not in ENV_TASK_ACTIVE,
        "can_cancel": row.get("status") in ENV_TASK_ACTIVE,
        "stages": out.get("stages") or [],
        "percent": out.get("percent"),
        "progress_current": out.get("progress_current"),
        "progress_total": out.get("progress_total"),
        "progress_detail": out.get("progress_detail") or "",
        "elapsed_sec": out.get("elapsed_sec"),
        "error_type": out.get("error_type") or "",
        "error_message": redact(row.get("error_message") or "")[:500],
    }
    return out


def env_task_summary(include_test: bool = False) -> dict:
    where, args = [], []
    if not include_test:
        where.append("COALESCE(is_test,0)=0")
    where.append("archived_at IS NULL")
    rows = q("SELECT status, COUNT(*) c FROM env_tasks WHERE " + " AND ".join(where) + " GROUP BY status", tuple(args))
    m = {r["status"]: r["c"] for r in rows}
    running = sum(m.get(k, 0) for k in ENV_TASK_RUNNING)
    return {"queued": m.get("queued", 0), "running": running, "success": m.get("success", 0),
            "failed": m.get("failed", 0), "interrupted": m.get("interrupted", 0),
            "stopped": m.get("stopped", 0), "active": m.get("queued", 0) + running,
            "total": sum(m.values())}


def env_tasks_list(status: str = "", agent_id: str = "", batch_id: str = "", limit: int = 50,
                   include_test: bool = False, include_archived: bool = False) -> list[dict]:
    clauses, args = [], []
    if not include_test:
        clauses.append("COALESCE(is_test,0)=0")
    if not include_archived:
        clauses.append("archived_at IS NULL")
    if status:
        if status == "active":
            clauses.append("status IN ('queued','preparing_venv','installing','verifying')")
        elif status == "running":
            clauses.append("status IN ('preparing_venv','installing','verifying')")
        elif status in ENV_TASK_STATES:
            clauses.append("status=?")
            args.append(status)
        else:
            raise ValueError("未知环境任务状态：%s" % status)
    if agent_id:
        clauses.append("agent_id=?")
        args.append(agent_id)
    if batch_id:
        clauses.append("batch_id=?")
        args.append(batch_id)
    sql = "SELECT * FROM env_tasks" + (" WHERE " + " AND ".join(clauses) if clauses else "") + \
        " ORDER BY created_at DESC LIMIT ?"
    rows = q(sql, tuple(args) + (max(1, min(200, int(limit or 50))),))
    return [env_task_public(r) for r in rows]


def agent_env_detail(agent: dict) -> dict:
    st = agent_env_state(agent)
    active = q("SELECT * FROM env_tasks WHERE agent_id=? AND status IN ('queued','preparing_venv','installing','verifying')"
               " ORDER BY created_at DESC LIMIT 1", (agent["id"],), one=True)
    last = q("SELECT * FROM env_tasks WHERE agent_id=? ORDER BY created_at DESC LIMIT 1", (agent["id"],), one=True)
    st["active_task"] = env_task_public(active) if active else None
    st["last_task"] = env_task_public(last) if last else None
    return st


def agent_venv_status(agent_id: str) -> dict:
    meta = rt.venv_meta(VENV_DIR, agent_id)
    row = q("SELECT * FROM env_tasks WHERE agent_id=? ORDER BY created_at DESC LIMIT 1", (agent_id,), one=True)
    meta["task"] = env_task_public(row) if row else None
    return meta


def _env_update(task_id: str, **fields) -> None:
    cols = ("status", "stage", "progress_current", "progress_total", "pid", "error_type",
            "error_message", "started_at", "finished_at", "progress_detail", "is_test",
            "archived_at")
    sets, args = [], []
    for k, v in fields.items():
        if k in cols:
            sets.append("%s=?" % k)
            args.append(v)
    if not sets:
        return
    args.append(task_id)
    q("UPDATE env_tasks SET %s WHERE id=?" % ", ".join(sets), tuple(args))


def _env_progress(task_id: str, current: int, detail: str | None = None) -> None:
    try:
        if detail is None:
            q("UPDATE env_tasks SET progress_current=? WHERE id=?", (max(0, int(current)), task_id))
        else:
            q("UPDATE env_tasks SET progress_current=?, progress_detail=? WHERE id=?",
              (max(0, int(current)), redact(str(detail))[:200], task_id))
    except Exception:
        pass


def _env_pump() -> None:
    """按 env_concurrency 从 queued 里认领任务并启动 worker。"""
    with _ENV_LOCK:
        try:
            limit = max(1, min(4, int(load_settings().get("env_concurrency") or 2)))
        except Exception:
            limit = 2
        while len(_ENV_RUNNING) < limit:
            row = q("SELECT * FROM env_tasks WHERE status='queued' ORDER BY created_at ASC, id ASC LIMIT 1", one=True)
            if not row:
                break
            tid = row["id"]
            q("UPDATE env_tasks SET status='preparing_venv', stage='create_venv',"
              " started_at=COALESCE(started_at, ?), pid=NULL WHERE id=? AND status='queued'", (now(), tid))
            _ENV_RUNNING[tid] = None
            _ENV_CANCEL[tid] = threading.Event()
            threading.Thread(target=_run_env_task, args=(tid,), daemon=True,
                             name="hub-env-task-%s" % tid[:6]).start()


def _env_exec(task_id: str, cmd: list[str], deadline: float, on_line=None):
    """执行外部命令：逐行写脱敏日志、可取消、可超时；返回 (code, tail, timed_out, canceled)。"""
    ev = _ENV_CANCEL.setdefault(task_id, threading.Event())
    if ev.is_set():
        return None, "", False, True
    creation = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=creation)
    with _ENV_LOCK:
        _ENV_RUNNING[task_id] = proc
    _env_update(task_id, pid=proc.pid)
    tail: collections.deque = collections.deque(maxlen=50)

    def reader():
        try:
            for raw in iter(proc.stdout.readline, b""):
                line = redact(raw.decode("utf-8", "replace").rstrip("\r\n"))
                tail.append(line)
                _env_log(task_id, line)
                if on_line:
                    try:
                        on_line(line)
                    except Exception:
                        pass
        except Exception:
            pass

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    timed_out, canceled = False, False
    while proc.poll() is None:
        if ev.is_set():
            canceled = True
            try:
                kill_tree(proc)
            except Exception:
                pass
            break
        if deadline and now() > deadline:
            timed_out = True
            try:
                kill_tree(proc)
            except Exception:
                pass
            break
        time.sleep(0.15)
    try:
        th.join(timeout=3)
    except Exception:
        pass
    if proc.poll() is None:
        try:
            proc.wait(timeout=3)
        except Exception:
            pass
    return proc.poll(), "\n".join(tail), timed_out, canceled


def _run_env_task(task_id: str) -> None:
    row = env_task_row(task_id)
    ev = _ENV_CANCEL.setdefault(task_id, threading.Event())
    try:
        if not row:
            return
        agent = agent_by_id(row["agent_id"])
        s = load_settings()
        deadline = now() + max(30, int(s.get("env_timeout_sec") or 1800))
        status, stage, etype, emsg = "failed", "failed", "internal_error", ""
        if not agent:
            etype, emsg = "internal_error", "代理不在注册表中：%s" % row["agent_id"]
        else:
            lines, req_file = agent_requirement_lines(agent)
            declared = [str(x).strip() for x in (agent.get("requirements") or []) if str(x).strip()]
            total = len(lines)
            _env_update(task_id, progress_total=total, progress_current=0)
            paths = rt.venv_paths(VENV_DIR, agent["id"])
            root, py = paths["root"], paths["python"]
            try:
                if declared and not req_file and any(x not in ("streamlit", "gradio") for x in declared):
                    raise _EnvFail("requirements_missing",
                                   "requirements.txt 不存在：%s" % os.path.join(agent.get("path") or "", "requirements.txt"))
                rt.write_venv_meta(VENV_DIR, agent["id"],
                                   {"status": "running", "started": now(), "packages": lines[:40], "last_task": task_id})
                # 1) 创建 / 复用独立环境
                if not os.path.isfile(py):
                    _env_log(task_id, "== 创建独立环境 ==")
                    _env_update(task_id, status="preparing_venv", stage="create_venv",
                                progress_detail="创建独立环境")
                    _env_log(task_id, "$ %s -m venv %s" % (s["python_exe"], root))
                    base_py = s.get("python_exe") or sys.executable
                    if not os.path.exists(base_py):
                        raise _EnvFail("python_missing", "配置的 Python 解释器不存在，请到设置页检查")
                    code, tail, timed_out, canceled = _env_exec(task_id, [base_py, "-m", "venv", root], deadline)
                    if canceled or ev.is_set():
                        raise _EnvCanceled()
                    if timed_out:
                        raise _EnvFail("timeout", "创建独立环境超时，已终止")
                    if code != 0 or not os.path.isfile(py):
                        low = tail.lower()
                        if any(n in low for n in ("no module named venv", "ensurepip", "not recognized", "系统找不到", "找不到")):
                            raise _EnvFail("python_missing",
                                           "Python 缺少 venv/ensurepip 模块，无法创建独立环境（退出码 %s）" % code)
                        raise _EnvFail("python_missing", "创建独立环境失败（退出码 %s）" % code)
                else:
                    _env_log(task_id, "== 复用已有独立环境（仅安装缺失依赖）==")
                    _env_update(task_id, status="preparing_venv", stage="create_venv",
                                progress_detail="复用已有独立环境")
                if ev.is_set():
                    raise _EnvCanceled()
                # 2) 安装依赖
                if lines:
                    cmd = [py, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
                           "--progress-bar", "off"]
                    if req_file:
                        cmd += ["-r", req_file]
                    else:
                        cmd += [re.sub(r"\s+#.*$", "", x).strip() for x in lines]
                    if s.get("pip_index_url"):
                        cmd += ["--index-url", s["pip_index_url"]]
                    _env_update(task_id, status="installing", stage="install_requirements",
                                progress_detail="安装依赖 %d/%d" % (0, total))
                    _env_log(task_id, "== 安装依赖 ==")
                    _env_log(task_id, "$ " + " ".join(cmd))
                    seen: list[str] = []
                    progress = {"n": 0}

                    def on_line(line: str):
                        lowline = line.strip()
                        if lowline.startswith("Successfully installed "):
                            progress["n"] = total
                            _env_progress(task_id, total, "安装完成：" + lowline[:120])
                            return
                        if lowline.startswith("Collecting "):
                            pkg = lowline[len("Collecting "):].strip().split(" ")[0].lower()
                            key = pkg
                            _env_progress(task_id, progress["n"], "正在安装：" + pkg)
                        elif lowline.startswith("Requirement already satisfied:"):
                            pkg = lowline.split(":", 1)[1].strip().split(" ")[0].lower()
                            key = "__satisfied__:" + pkg
                            _env_progress(task_id, progress["n"], "已满足：" + pkg)
                        elif lowline.startswith("Downloading "):
                            _env_progress(task_id, progress["n"], "下载：" + lowline[len("Downloading "):].strip()[:100])
                            return
                        elif lowline.lower().startswith("error") or "failed" in lowline.lower():
                            _env_progress(task_id, progress["n"], "pip 错误：" + lowline[:120])
                            return
                        else:
                            return
                        if key not in seen:
                            seen.append(key)
                            progress["n"] = min(total, len(seen))
                            _env_progress(task_id, progress["n"],
                                          "安装依赖 %d/%d · %s" % (progress["n"], total, pkg))

                    code, tail, timed_out, canceled = _env_exec(task_id, cmd, deadline, on_line=on_line)
                    if canceled or ev.is_set():
                        raise _EnvCanceled()
                    if timed_out:
                        raise _EnvFail("timeout", "安装依赖超时（%d 秒），已终止" % int(s.get("env_timeout_sec") or 1800))
                    if code != 0:
                        low = tail.lower()
                        if any(n in low for n in ("could not find a version", "name or service not known", "getaddrinfo",
                                                   "read timed out", "connectionerror", "max retries exceeded", "proxyerror",
                                                   "failed to establish a new connection", "newconnectionerror",
                                                   "temporary failure in name resolution", "sslerror")):
                            raise _EnvFail("network", "无法连接依赖源或网络超时（pip 退出码 %s）" % code)
                        if "no matching distribution" in low:
                            raise _EnvFail("pip_failed", "找不到匹配的依赖版本（pip 退出码 %s）" % code)
                        raise _EnvFail("pip_failed", "pip 安装失败（退出码 %s）" % code)
                else:
                    _env_log(task_id, "== 无依赖清单，仅建空环境 ==")
                # 3) 真实 import 校验 + 缺失模块自动补装（仅该 venv，最多一次/最多 3 个）
                _env_update(task_id, status="verifying", stage="verify", progress_detail="校验依赖（真实 import）")
                _env_log(task_id, "== 校验依赖（真实 import 冒烟）==")
                names: list[str] = []
                for ln in lines:
                    nm = _req_name(ln)
                    if nm and nm not in names:
                        names.append(nm)
                entry_probes = _entry_import_probes(agent) if lines else []
                if entry_probes:
                    _env_log(task_id, "入口 import 探测：" + "、".join(entry_probes))
                verify_args = [json.dumps(names, ensure_ascii=False),
                               json.dumps(entry_probes, ensure_ascii=False)]

                def run_verify():
                    return _env_exec(task_id, [py, "-c", ENV_VERIFY_SCRIPT] + verify_args, deadline + 30)

                vcode, vtail, vtimed, vcancel = run_verify()
                if vcancel or ev.is_set():
                    raise _EnvCanceled()
                if vtimed:
                    raise _EnvFail("timeout", "依赖校验超时")
                missing, missing_mods = _parse_env_verify(vtail)
                extra_installed: list[str] = []
                if (vcode != 0 or missing or missing_mods) and not missing and missing_mods:
                    mods = [m for m in missing_mods if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", m)][:3]
                    if mods:
                        pip_names = []
                        for m in mods:
                            nm = ENV_MODULE_PIP_NAMES.get(m.lower(), m)
                            if nm not in pip_names:
                                pip_names.append(nm)
                        _env_log(task_id, "== 真实 import 校验发现缺失模块：%s；尝试自动补装一次（最多 3 个）=="
                                 % "、".join(missing_mods[:6]))
                        cmd2 = [py, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
                                "--progress-bar", "off", "--retries", "0", "--timeout", "15"]
                        agent_dir = agent.get("path") or ""
                        local_wheels = []
                        if agent_dir and os.path.isdir(agent_dir):
                            try:
                                local_wheels = [f for f in os.listdir(agent_dir) if f.lower().endswith(".whl")]
                            except OSError:
                                local_wheels = []
                        if local_wheels:
                            # 先离线使用代理目录内本地 wheel（验收夹具/离线补包），无网络也能验证补装链路
                            cmd2 += ["--no-index", "--find-links", agent_dir]
                        elif s.get("pip_index_url"):
                            cmd2 += ["--index-url", s["pip_index_url"]]
                        cmd2 += pip_names
                        _env_log(task_id, "$ " + " ".join(cmd2))
                        local_only = bool(local_wheels)
                        c2, t2, timed2, cancel2 = _env_exec(task_id, cmd2, deadline)
                        if cancel2 or ev.is_set():
                            raise _EnvCanceled()
                        if timed2:
                            raise _EnvFail("timeout", "自动补装缺失模块超时")
                        if c2 != 0:
                            low2 = t2.lower()
                            if (not local_only) and any(n in low2 for n in ("could not find a version", "no matching distribution",
                                                       "name or service not known", "getaddrinfo", "read timed out",
                                                       "connectionerror", "max retries exceeded", "proxyerror")):
                                raise _EnvFail("network", "自动补装缺失模块失败：%s（pip 退出码 %s）"
                                               % ("、".join(pip_names), c2))
                            raise _EnvFail("pip_failed", "自动补装缺失模块失败：%s（pip 退出码 %s）"
                                           % ("、".join(pip_names), c2))
                        extra_installed = pip_names
                        _env_log(task_id, "ENV_EXTRA_INSTALLED=" + json.dumps(extra_installed, ensure_ascii=False))
                        vcode, vtail, vtimed, vcancel = run_verify()
                        if vcancel or ev.is_set():
                            raise _EnvCanceled()
                        if vtimed:
                            raise _EnvFail("timeout", "依赖校验超时")
                        missing, missing_mods = _parse_env_verify(vtail)
                if vcode != 0 or missing or missing_mods:
                    detail = []
                    if missing:
                        detail.append("缺少依赖：%s" % ",".join(missing))
                    if missing_mods:
                        detail.append("import 缺少模块：%s" % ",".join(missing_mods))
                    raise _EnvFail("verify_failed", "依赖真实 import 校验未通过：%s"
                                   % ("；".join(detail) or "独立环境无法运行 Python"))
                status, stage = "success", "done"
                _env_update(task_id, status="success", stage="done", progress_current=total,
                            error_type="", error_message="", pid=None, finished_at=now(),
                            progress_detail="已就绪：%d 项依赖校验通过" % total)
                rt.write_venv_meta(VENV_DIR, agent["id"],
                                   {"status": "success", "ended": now(), "finished_at": now(),
                                    "python": py, "verified": True, "extra_installed": extra_installed,
                                    "packages": lines[:40], "last_task": task_id})
                _env_log(task_id, "# 已就绪：%d 项依赖（真实 import 校验通过%s）"
                         % (total, ("，自动补装 " + "、".join(extra_installed)) if extra_installed else ""))
            except _EnvCanceled:
                status, stage, etype, emsg = "stopped", "stopped", "canceled", "已被手动停止"
            except _EnvFail as exc:
                status, stage, etype, emsg = "failed", "failed", exc.error_type, exc.message
            except Exception as exc:
                status, stage, etype, emsg = "failed", "failed", "internal_error", "内部异常：%s" % exc
        if status != "success":
            _env_update(task_id, status=status, stage=stage, error_type=etype,
                        error_message=redact(emsg)[:500], finished_at=now(), pid=None,
                        progress_detail=redact(emsg)[:200])
            _env_log(task_id, "# 结束：%s%s%s" % (status, (" · " + etype) if etype else "",
                                                 (" · " + emsg) if emsg else ""))
            if agent:
                try:
                    rt.write_venv_meta(VENV_DIR, agent["id"],
                                       {"status": "failed", "ended": now(),
                                        "error": redact(emsg)[:500] or etype, "last_task": task_id})
                except Exception:
                    pass
    finally:
        with _ENV_LOCK:
            _ENV_RUNNING.pop(task_id, None)
            _ENV_CANCEL.pop(task_id, None)
        try:
            row2 = env_task_row(task_id)
            if row2 and row2["status"] == "success":
                _env_on_success(row2)
            elif row2 and row2["status"] in ("failed", "stopped", "interrupted"):
                _env_on_failure(row2)
        except Exception:
            print("[环境] 收尾回调异常：%s" % traceback.format_exc()[-400:], file=sys.stderr)
        try:
            _env_pump()
        except Exception:
            pass


def start_env_task(agent_id: str, created_by: str = "手动", retry_of: str | None = None,
                   batch_id: str | None = None, is_test: int | bool | None = None,
                   defer_start: bool = False) -> dict:
    agent = agent_by_id(agent_id)
    if not agent:
        raise LookupError("未知代理：%s" % agent_id)
    lines, _req_file = agent_requirement_lines(agent)
    if is_test is None:
        is_test = 1 if str(created_by or "").strip() in ("测试", "验收") else 0
    is_test = 1 if is_test is True or str(is_test).strip().lower() in ("1", "true", "yes") else 0
    with _ENV_LOCK:
        active = q("SELECT * FROM env_tasks WHERE agent_id=? AND status IN ('queued','preparing_venv','installing','verifying')"
                   " ORDER BY created_at DESC LIMIT 1", (agent_id,), one=True)
        if active:
            if is_test and not int(active.get("is_test") or 0):
                q("UPDATE env_tasks SET is_test=1 WHERE id=?", (active["id"],))
                active["is_test"] = 1
            out = env_task_public(active)
            out["reused"] = True
            out["notice"] = ""
            return out
        tid = uuid.uuid4().hex[:12]
        lp = env_log_path(tid)
        q("INSERT INTO env_tasks(id,agent_id,status,stage,progress_current,progress_total,progress_detail,"
          "log_path,pid,error_type,error_message,created_by,created_at,started_at,finished_at,"
          "retry_of,batch_id,is_test) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (tid, agent_id, "queued", "queued", 0, len(lines), "排队中", lp, None, "", "",
           created_by or "", now(), None, None, retry_of, batch_id, is_test))
        _env_log(tid, "# %s 环境任务 %s：%s" % (ts_str(), tid, agent.get("name") or agent_id))
        _env_log(tid, "# 依赖 %d 项：%s" % (len(lines), "、".join(lines) if lines else "无（无依赖清单，仅建空环境）"))
    if not defer_start:
        _env_pump()
    out = env_task_public(env_task_row(tid))
    out["reused"] = False
    out["notice"] = "" if lines else "无依赖清单，仅建空环境"
    return out


def start_agent_venv(agent_id: str) -> dict:
    """兼容旧接口：/api/agents/<id>/venv 与 /env 都走统一环境任务。"""
    return start_env_task(agent_id, created_by="手动")


def retry_env_task(task_id: str, created_by: str = "重试") -> dict:
    row = env_task_row(task_id)
    if not row:
        raise LookupError("环境任务不存在")
    if row["status"] in ENV_TASK_ACTIVE:
        out = env_task_public(row)
        out["reused"] = True
        out["notice"] = "已有环境任务在运行，已复用"
        return out
    return start_env_task(row["agent_id"], created_by=created_by or "重试", retry_of=task_id,
                          batch_id=row.get("batch_id"), is_test=int(row.get("is_test") or 0))


def env_batch_create(agent_ids, created_by: str = "批量安装", is_test: int | bool | None = None) -> dict:
    if not isinstance(agent_ids, list):
        raise ValueError("agent_ids 需要是数组")
    ids: list[str] = []
    for x in agent_ids:
        s = str(x or "").strip()
        if s and s not in ids:
            ids.append(s)
    if not ids:
        raise ValueError("至少选择一个代理")
    if len(ids) > 60:
        raise ValueError("一次最多批量处理 60 个代理")
    batch_id = uuid.uuid4().hex[:10]
    out = {"batch_id": batch_id, "items": [], "tasks": [],
           "created": 0, "reused": 0, "skipped": 0, "errors": 0}
    for aid in ids:
        agent = agent_by_id(aid)
        if not agent:
            out["items"].append({"agent_id": aid, "agent_name": aid, "action": "error", "reason": "未知代理"})
            out["errors"] += 1
            continue
        st = agent_env_state(agent)
        if not st["has_requirements"]:
            out["items"].append({"agent_id": aid, "agent_name": agent.get("name"), "action": "skipped", "reason": "无依赖清单"})
            out["skipped"] += 1
            continue
        if st["venv_ready"]:
            out["items"].append({"agent_id": aid, "agent_name": agent.get("name"), "action": "skipped", "reason": "独立环境已就绪"})
            out["skipped"] += 1
            continue
        if st["main_ready"]:
            out["items"].append({"agent_id": aid, "agent_name": agent.get("name"), "action": "skipped", "reason": "当前解释器已满足依赖"})
            out["skipped"] += 1
            continue
        try:
            task = start_env_task(aid, created_by=created_by, batch_id=batch_id, is_test=is_test)
        except Exception as exc:
            out["items"].append({"agent_id": aid, "agent_name": agent.get("name"), "action": "error",
                                 "reason": redact(str(exc))[:200]})
            out["errors"] += 1
            continue
        action = "reused" if task.get("reused") else "created"
        out[action] += 1
        out["items"].append({"agent_id": aid, "agent_name": agent.get("name"), "action": action, "task": task})
        out["tasks"].append(task)
    return out


def retry_interrupted_env_tasks() -> dict:
    rows = q("SELECT * FROM env_tasks WHERE status='interrupted' ORDER BY created_at DESC")
    seen, items = set(), []
    for r in rows:
        if r["agent_id"] in seen:
            continue
        seen.add(r["agent_id"])
        try:
            t = start_env_task(r["agent_id"], created_by="重试中断", retry_of=r["id"])
            items.append({"agent_id": r["agent_id"], "agent_name": t.get("agent_name"), "task": t})
        except Exception as exc:
            items.append({"agent_id": r["agent_id"], "error": redact(str(exc))[:200]})
    return {"count": len(items), "items": items}


def cancel_env_task(task_id: str, wait: float = 6.0) -> dict:
    row = env_task_row(task_id)
    if not row:
        raise LookupError("环境任务不存在")
    if row["status"] in ENV_TASK_TERMINAL:
        raise Conflict("环境任务已结束，无需取消")
    if row["status"] == "queued":
        _env_update(task_id, status="stopped", stage="stopped", error_type="canceled",
                    error_message="排队阶段被取消", finished_at=now(), pid=None)
        _env_log(task_id, "# 结束：stopped · canceled · 排队阶段被取消")
        try:
            _env_on_failure(env_task_row(task_id))
        except Exception:
            pass
        _env_pump()
        return env_task_public(env_task_row(task_id))
    ev = _ENV_CANCEL.setdefault(task_id, threading.Event())
    ev.set()
    with _ENV_LOCK:
        proc = _ENV_RUNNING.get(task_id)
    if proc is not None:
        try:
            kill_tree(proc)
        except Exception:
            pass
    elif row.get("pid"):
        try:
            kill_tree(None, pid=int(row["pid"]))
        except Exception:
            pass
    deadline = now() + max(1.0, wait)
    while now() < deadline:
        cur = env_task_row(task_id)
        if cur and cur["status"] in ENV_TASK_TERMINAL:
            return env_task_public(cur)
        time.sleep(0.2)
    return env_task_public(env_task_row(task_id))


def env_task_log(task_id: str, offset: int = 0) -> dict:
    row = env_task_row(task_id)
    if not row:
        raise LookupError("环境任务不存在")
    lp = row.get("log_path") or env_log_path(task_id)
    size, text = 0, ""
    offset = max(0, int(offset or 0))
    if lp and os.path.isfile(lp):
        size = os.path.getsize(lp)
        with open(lp, "rb") as fh:
            fh.seek(min(offset, size))
            raw = fh.read()
        text = redact(raw.decode("utf-8", "replace"))
        offset = min(offset, size) + len(raw)
    return {"task": env_task_public(row), "text": text, "offset": offset, "size": size,
            "live": row.get("status") in ENV_TASK_ACTIVE}


def _job_test_flag(job: dict) -> int:
    return 1 if int(job.get("is_test") or 0) else 0


def _first_env_agent_for_job(job_id: str) -> dict | None:
    steps = q("SELECT agent_id FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    for st in steps:
        a = agent_by_id(st.get("agent_id") or "")
        if a and agent_env_state(a)["needs_env"]:
            return a
    return None


def _cas_job_status(job_id: str, expected: tuple[str, ...], new_status: str, **fields) -> bool:
    """原子状态迁移：只有当前状态在 expected 中才更新，返回是否抢到。"""
    sets, args = ["status=?"], [new_status]
    for k, v in fields.items():
        sets.append("%s=?" % k)
        args.append(v)
    args.append(job_id)
    args.extend(expected)
    marks = ",".join("?" for _ in expected)
    with _db_lock:
        cur = db().execute("UPDATE jobs SET %s WHERE id=? AND status IN (%s)" % (", ".join(sets), marks),
                           tuple(args))
        db().commit()
        return cur.rowcount > 0


def _fail_preparing_job(job: dict, etype: str, message: str) -> bool:
    msg = redact(message)[:500]
    if not _cas_job_status(job["id"], ("preparing",), "failed", ended_at=now(), finished_at=now(),
                           error=msg, error_type=etype, error_message=msg,
                           waiting_env_agent_id=None, preparing_at=None):
        return False
    q("UPDATE steps SET status='failed', ended_at=?, error_type=?, error=? "
      "WHERE job_id=? AND status IN ('queued','pending')", (now(), etype, msg, job["id"]))
    log_event(job["id"], "job.env_failed", "环境准备失败（%s）：%s" % (etype, msg))
    return True


def _bind_preparing_job(job: dict, task: dict, agent: dict, reason: str = "") -> None:
    q("UPDATE jobs SET status='preparing', env_task_id=?, waiting_env_agent_id=?, preparing_at=COALESCE(preparing_at, ?)"
      " WHERE id=? AND status IN ('queued','preparing')",
      (task["id"], agent["id"], now(), job["id"]))
    log_event(job["id"], "job.env_wait",
              "%s环境任务 %s：%s" % ((reason + " ") if reason else "", task["id"], agent.get("name") or agent["id"]))


def _reconcile_preparing_job(job: dict) -> bool:
    """推进单个 preparing 任务：环境成功 -> 下一步/重新排队；失败 -> 收敛 failed；超时 -> env_timeout。"""
    fresh = q("SELECT * FROM jobs WHERE id=?", (job["id"],), one=True)
    if not fresh or fresh.get("status") != "preparing":
        return False
    tid = fresh.get("env_task_id")
    task = env_task_row(tid) if tid else None
    if task and task.get("status") in ENV_TASK_ACTIVE:
        return False
    if task and task.get("status") == "success":
        nxt = _first_env_agent_for_job(fresh["id"])
        if nxt:
            nt = start_env_task(nxt["id"], created_by="自动准备", batch_id=fresh["id"],
                                is_test=_job_test_flag(fresh), defer_start=True)
            _bind_preparing_job(fresh, nt, nxt, "继续等待")
            return True
        if _cas_job_status(fresh["id"], ("preparing",), "queued",
                           waiting_env_agent_id=None, preparing_at=None):
            log_event(fresh["id"], "job.env_ready", "环境已就绪，任务自动重新排队")
            JOB_QUEUE.put((int(fresh.get("priority") or 5), time.time(), fresh["id"]))
            return True
        return False
    if task and task.get("status") in ("failed", "stopped", "interrupted"):
        etype = task.get("error_type") or "failed"
        msg = redact(task.get("error_message") or "")[:300]
        full = "环境准备失败（%s）：%s · 环境任务 %s" % (etype, msg or "未知原因", tid)
        # 保留 env_task_id，便于工作区展示失败环境任务与日志入口
        return _fail_preparing_job(fresh, "env_install_failed", full)
    # 无任务记录或已无法追踪：先看是否还有缺依赖代理，必要时重建；否则超时收敛
    agent = _first_env_agent_for_job(fresh["id"])
    if not agent:
        if _cas_job_status(fresh["id"], ("preparing",), "queued",
                           waiting_env_agent_id=None, preparing_at=None):
            log_event(fresh["id"], "job.env_ready", "依赖已满足，任务自动重新排队")
            JOB_QUEUE.put((int(fresh.get("priority") or 5), time.time(), fresh["id"]))
            return True
        return False
    try:
        timeout_sec = max(60, int(load_settings().get("env_prepare_timeout_sec") or 600))
    except Exception:
        timeout_sec = 600
    started = float(fresh.get("preparing_at") or fresh.get("created_at") or now())
    if now() - started > timeout_sec:
        return _fail_preparing_job(
            fresh, "env_timeout",
            "准备环境超时（>%d 秒）：等待代理 %s" % (timeout_sec, agent.get("name") or agent["id"]))
    try:
        nt = start_env_task(agent["id"], created_by="自动准备", batch_id=fresh["id"],
                            is_test=_job_test_flag(fresh), defer_start=True)
    except Exception as exc:
        return _fail_preparing_job(fresh, "env_install_failed",
                                   "重建环境任务失败：%s" % redact(str(exc))[:300])
    _bind_preparing_job(fresh, nt, agent, "重建")
    return True


def scan_preparing_jobs(only_job: str | None = None) -> dict:
    """兜底扫描：推进所有 preparing 任务（自动唤醒 + 失败/超时收敛 + 手动重试共用）。"""
    advanced = 0
    with _PREP_LOCK:
        if only_job:
            rows = [q("SELECT * FROM jobs WHERE id=? AND status='preparing'", (only_job,), one=True)]
            rows = [r for r in rows if r]
        else:
            rows = q("SELECT * FROM jobs WHERE status='preparing'")
        for job in rows:
            try:
                if _reconcile_preparing_job(job):
                    advanced += 1
            except Exception as exc:
                print("[准备环境] 推进任务 %s 异常：%s" % (job["id"], redact(str(exc))[:300]), file=sys.stderr)
    try:
        _env_pump()
    except Exception:
        pass
    return {"checked": len(rows), "advanced": advanced}


def retry_preparing_job_env(job_id: str) -> dict:
    """preparing 任务：「立即重试环境」——复用进行中任务或重建/重试环境任务后继续等待。"""
    with _PREP_LOCK:
        job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
        if not job:
            raise LookupError("任务不存在")
        if job.get("status") != "preparing":
            if job.get("status") == "queued":
                return {"job_id": job_id, "task": None, "resumed": True, "job": job_detail(job_id)}
            raise Conflict("只有 preparing 中的任务才能立即重试环境")
        tid = job.get("env_task_id")
        task = env_task_row(tid) if tid else None
        if task and task.get("status") in ENV_TASK_ACTIVE:
            out = env_task_public(task)
            out["reused"] = True
            _bind_preparing_job(job, out, {"id": out.get("agent_id"), "name": out.get("agent_name") or out.get("agent_id")})
            return {"job_id": job_id, "task": out, "reused": True}
        agent = None
        if job.get("waiting_env_agent_id"):
            agent = agent_by_id(job["waiting_env_agent_id"])
        if not agent:
            agent = _first_env_agent_for_job(job_id)
        if not agent:
            scan_preparing_jobs(only_job=job_id)
            return {"job_id": job_id, "task": None, "resumed": True, "job": job_detail(job_id)}
        if task and task.get("status") in ("failed", "stopped", "interrupted"):
            nt = retry_env_task(task["id"], created_by="立即重试环境")
        else:
            nt = start_env_task(agent["id"], created_by="立即重试环境", batch_id=job_id,
                                is_test=_job_test_flag(job), defer_start=True)
        q("UPDATE jobs SET env_task_id=?, waiting_env_agent_id=?, preparing_at=? WHERE id=? AND status='preparing'",
          (nt["id"], agent["id"], now(), job_id))
        log_event(job_id, "job.env_retry_env", "立即重试环境任务 %s：%s"
                  % (nt["id"], agent.get("name") or agent["id"]))
    try:
        _env_pump()
    except Exception:
        pass
    return {"job_id": job_id, "task": env_task_public(env_task_row(nt["id"])), "reused": bool(nt.get("reused"))}


def continue_preparing_job(job_id: str) -> dict:
    """preparing 任务：「手动继续」——环境已满足时推进，否则返回冲突说明。"""
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        raise LookupError("任务不存在")
    if job.get("status") == "queued":
        return {"ok": True, "job": job_detail(job_id), "detail": "任务已在队列中"}
    if job.get("status") != "preparing":
        raise Conflict("任务当前状态为 %s，无需继续" % job.get("status"))
    scan_preparing_jobs(only_job=job_id)
    after = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if after and after.get("status") == "queued":
        return {"ok": True, "job": job_detail(job_id), "detail": "环境就绪，已重新排队"}
    if after and after.get("status") == "failed":
        raise Conflict("环境准备失败：%s" % (after.get("error_message") or after.get("error_type") or "未知"))
    task = env_task_public(env_task_row(after.get("env_task_id"))) if after and after.get("env_task_id") else None
    raise Conflict("环境仍在准备中（%s），请等待完成或立即重试环境" %
                   ((task or {}).get("stage_cn") or (task or {}).get("status") or "preparing"))


def _env_on_success(task: dict) -> None:
    """环境任务成功：唤醒等待中的 preparing 任务；执行“补建环境并重跑”。"""
    tid = task["id"]
    with _PREP_LOCK:
        jobs = q("SELECT * FROM jobs WHERE status='preparing' AND (env_task_id=? OR waiting_env_agent_id=?)",
                 (tid, task.get("agent_id") or ""))
        for job in jobs:
            try:
                _reconcile_preparing_job(job)
            except Exception as exc:
                print("[环境] 唤醒任务 %s 异常：%s" % (job["id"], redact(str(exc))[:300]), file=sys.stderr)
        rows = q("SELECT id FROM jobs WHERE retry_env_task=?", (tid,))
        for r in rows:
            q("UPDATE jobs SET retry_env_task=NULL WHERE id=?", (r["id"],))
            try:
                new = retry_job(r["id"])
                log_event(r["id"], "job.env_retry", "补建环境完成，已重跑：%s" % new["id"])
            except Exception as exc:
                log_event(r["id"], "job.env_retry_failed", "补建环境完成但重跑失败：%s" % exc)
    try:
        _env_pump()
    except Exception:
        pass


def _env_on_failure(task: dict) -> None:
    """环境任务失败/停止/中断：等待中的 preparing 任务标 failed(env_install_failed)。"""
    tid = task["id"]
    etype = task.get("error_type") or "failed"
    msg = redact(task.get("error_message") or "")[:300]
    full = "环境准备失败（%s）：%s · 环境任务 %s" % (etype, msg or "未知原因", tid)
    with _PREP_LOCK:
        jobs = q("SELECT * FROM jobs WHERE status='preparing' AND (env_task_id=? OR waiting_env_agent_id=?)",
                 (tid, task.get("agent_id") or ""))
        for job in jobs:
            _fail_preparing_job(job, "env_install_failed", full)
        rows = q("SELECT id FROM jobs WHERE retry_env_task=?", (tid,))
        for r in rows:
            q("UPDATE jobs SET retry_env_task=NULL WHERE id=?", (r["id"],))
            log_event(r["id"], "job.env_fix_failed", "补建环境失败（%s）：%s" % (etype, msg or "未知原因"))


def prepare_env_for_job(job_id: str, resolved: list) -> dict | None:
    """建任务时自动准备环境：先绑定任务到环境任务再启动，避免快速环境任务先完成造成竞态死锁。"""
    s = load_settings()
    if not s.get("auto_prepare_env", True):
        return None
    need_agent = None
    for _st, agent, _mode in resolved:
        if not agent:
            continue
        st = agent_env_state(agent)
        if st["needs_env"]:
            need_agent = agent
            break
    if not need_agent:
        return None
    with _PREP_LOCK:
        job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
        if not job:
            return None
        task = start_env_task(need_agent["id"], created_by="自动准备", batch_id=job_id,
                              is_test=_job_test_flag(job), defer_start=True)
        q("UPDATE jobs SET status='preparing', env_task_id=?, waiting_env_agent_id=?, preparing_at=? WHERE id=?",
          (task["id"], need_agent["id"], now(), job_id))
        log_event(job_id, "job.preparing", "环境未就绪，已绑定环境任务 %s：%s"
                  % (task["id"], need_agent.get("name") or need_agent["id"]))
    try:
        _env_pump()
    except Exception:
        pass
    # 若复用了已接近完成的任务，立刻对账一次（新任务会在这里保持 preparing 直到回调/扫描）
    try:
        scan_preparing_jobs(only_job=job_id)
    except Exception:
        pass
    return task


def fix_env_and_retry_job(job_id: str) -> dict:
    """缺包/环境失败任务的「补建环境并重跑」：创建或复用 env 任务，成功后自动 retry 原任务。"""
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        raise LookupError("任务不存在")
    if job["status"] not in JOB_TERMINAL:
        raise Conflict("任务尚未结束，不能补建环境重跑")
    if job.get("retry_env_task"):
        existing = env_task_row(job["retry_env_task"])
        if existing and existing.get("status") in ENV_TASK_ACTIVE:
            out = env_task_public(existing)
            out["reused"] = True
            return {"job_id": job_id, "agent_id": existing.get("agent_id"),
                    "task": out, "reused": True}
    steps = q("SELECT * FROM steps WHERE job_id=? ORDER BY idx", (job_id,))
    cand = [s for s in steps if (s.get("error_type") or "") == "missing_package"] or \
           [s for s in steps if s.get("status") != "success"]
    if not cand:
        raise ValueError("该任务没有失败的步骤，无需补建环境")
    agent = agent_by_id(cand[0]["agent_id"])
    if not agent:
        raise LookupError("代理不在注册表中：%s" % cand[0]["agent_id"])
    lines, _req = agent_requirement_lines(agent)
    if not lines:
        raise ValueError("该代理没有 requirements.txt，无法通过补建环境解决")
    task = start_env_task(agent["id"], created_by="补建环境并重跑", batch_id=job_id,
                          is_test=_job_test_flag(job))
    q("UPDATE jobs SET retry_env_task=? WHERE id=?", (task["id"], job_id))
    log_event(job_id, "job.env_fix", "补建环境任务 %s：%s" % (task["id"], agent.get("name") or agent["id"]))
    return {"job_id": job_id, "agent_id": agent["id"], "task": task, "reused": bool(task.get("reused"))}


def recover_env_tasks() -> None:
    """服务启动时：运行中的环境任务标 interrupted 并清理孤儿进程；queued 重新调度。"""
    rows = q("SELECT * FROM env_tasks WHERE status IN ('preparing_venv','installing','verifying')")
    for r in rows:
        pid = r.get("pid")
        if pid:
            try:
                kill_tree(None, pid=int(pid))
            except Exception:
                pass
        _env_update(r["id"], status="interrupted", stage="interrupted", error_type="interrupted",
                    error_message="服务重启，安装中断", finished_at=now(), pid=None)
        _env_log(r["id"], "# %s 服务重启，标记为 interrupted" % ts_str())
        try:
            rt.write_venv_meta(VENV_DIR, r["agent_id"],
                               {"status": "failed", "ended": now(), "error": "服务重启，安装中断",
                                "last_task": r["id"]})
        except Exception:
            pass
        try:
            _env_on_failure(env_task_row(r["id"]))
        except Exception:
            pass
    _env_pump()


# --------------------------------------------------------------------------- #
# v12：工作流模板库与内置动作实例化
# --------------------------------------------------------------------------- #
def _wf_builtin_map() -> dict:
    return wf_mod.load_builtin_templates()


def _wf_row(row: dict) -> dict:
    out = dict(row)
    for col, key, default in (("tags_json", "tags", []), ("inputs_json", "inputs", []),
                              ("steps_json", "steps", []),
                              ("required_credentials_json", "required_credentials", []),
                              ("risk_notes_json", "risk_notes", []), ("outputs_json", "outputs", [])):
        try:
            out[key] = json.loads(out.get(col) or json.dumps(default, ensure_ascii=False))
        except (TypeError, ValueError):
            out[key] = default
        out.pop(col, None)
    out["enabled"] = bool(out.get("enabled", 1))
    out["builtin"] = False
    out.setdefault("env_hint", "")
    out.setdefault("schedule_hint", "")
    return out


def _wf_custom_rows() -> list[dict]:
    rows = q("SELECT * FROM workflow_templates ORDER BY updated_at DESC, name")
    return [_wf_row(r) for r in rows]


def get_workflow(wid: str) -> dict | None:
    wid = str(wid or "").strip()
    builtin = _wf_builtin_map().get(wid)
    if builtin:
        builtin["builtin"] = True
        return builtin
    row = q("SELECT * FROM workflow_templates WHERE id=?", (wid,), one=True)
    return _wf_row(row) if row else None


def list_workflows(category: str = "", kw: str = "") -> list[dict]:
    items = list(_wf_builtin_map().values()) + _wf_custom_rows()
    out = []
    kw = (kw or "").strip().lower()
    for tpl in items:
        if category and (tpl.get("category") or "") != category:
            continue
        if kw:
            hay = " ".join([tpl.get("name") or "", tpl.get("description") or "",
                            tpl.get("category") or "", " ".join(tpl.get("tags") or [])]).lower()
            if kw not in hay:
                continue
        out.append(wf_mod.template_summary(tpl))
    return out


def _wf_store(tpl: dict, wid: str, created: bool = False) -> dict:
    now_ts = ts_str()
    existing = None if created else q("SELECT created_at FROM workflow_templates WHERE id=?", (wid,), one=True)
    created_at = (existing or {}).get("created_at") or now_ts
    q("""INSERT INTO workflow_templates(id,name,category,description,tags_json,inputs_json,steps_json,
         required_credentials_json,env_hint,risk_notes_json,outputs_json,schedule_hint,enabled,
         created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
         ON CONFLICT(id) DO UPDATE SET name=excluded.name, category=excluded.category,
         description=excluded.description, tags_json=excluded.tags_json,
         inputs_json=excluded.inputs_json, steps_json=excluded.steps_json,
         required_credentials_json=excluded.required_credentials_json,
         env_hint=excluded.env_hint, risk_notes_json=excluded.risk_notes_json,
         outputs_json=excluded.outputs_json, schedule_hint=excluded.schedule_hint,
         enabled=excluded.enabled, updated_at=excluded.updated_at""",
      (wid, tpl["name"], tpl["category"], tpl["description"],
       json.dumps(tpl["tags"], ensure_ascii=False), json.dumps(tpl["inputs"], ensure_ascii=False),
       json.dumps(tpl["steps"], ensure_ascii=False),
       json.dumps(tpl["required_credentials"], ensure_ascii=False), tpl["env_hint"],
       json.dumps(tpl["risk_notes"], ensure_ascii=False), json.dumps(tpl["outputs"], ensure_ascii=False),
       tpl["schedule_hint"], 1 if tpl.get("enabled", True) else 0,
       created_at, now_ts))
    return get_workflow(wid)


def create_workflow(data: dict) -> dict:
    raw = dict(data or {})
    if not str(raw.get("id") or "").strip():
        raw["id"] = "wf-" + uuid.uuid4().hex[:8]
    wid = str(raw.get("id")).strip()
    if wid in _wf_builtin_map():
        raise Conflict("不能覆盖内置模板：%s" % wid)
    if q("SELECT id FROM workflow_templates WHERE id=?", (wid,), one=True):
        raise Conflict("模板 id 已存在：%s" % wid)
    tpl = wf_mod.normalize_template(raw, agents=_AGENTS)
    return _wf_store(tpl, wid, created=True)


def update_workflow(wid: str, patch: dict) -> dict:
    wid = str(wid or "").strip()
    if wid in _wf_builtin_map():
        raise Conflict("内置模板只读，请先复制为自定义模板")
    cur = get_workflow(wid)
    if not cur:
        raise LookupError("模板不存在：%s" % wid)
    merged = dict(cur)
    merged.update(patch or {})
    merged["id"] = wid
    tpl = wf_mod.normalize_template(merged, agents=_AGENTS)
    return _wf_store(tpl, wid)


def delete_workflow(wid: str) -> dict:
    wid = str(wid or "").strip()
    if wid in _wf_builtin_map():
        raise Conflict("内置模板不可删除")
    cur = get_workflow(wid)
    if not cur:
        raise LookupError("模板不存在：%s" % wid)
    q("DELETE FROM workflow_templates WHERE id=?", (wid,))
    return {"id": wid}


def copy_workflow(wid: str) -> dict:
    src = get_workflow(wid)
    if not src:
        raise LookupError("模板不存在：%s" % wid)
    raw = {k: v for k, v in src.items() if k not in ("builtin", "created_at", "updated_at")}
    raw["id"] = "wf-" + uuid.uuid4().hex[:8]
    raw["name"] = (raw.get("name") or "模板")[:68] + "（副本）"
    raw["steps"] = wf_mod.normalize_steps(raw.get("steps") or [], agents=_AGENTS)
    tpl = wf_mod.normalize_template(raw, agents=_AGENTS)
    return _wf_store(tpl, raw["id"], created=True)


def export_workflows() -> dict:
    items = []
    for tpl in _wf_custom_rows():
        item = dict(tpl)
        item.pop("builtin", None)
        items.append(item)
    return {"version": HUB_VERSION, "exported_at": ts_str(), "templates": items}


def import_workflows(data: dict) -> dict:
    items = (data or {}).get("templates")
    if not isinstance(items, list):
        raise ValueError("templates 需要是数组")
    if len(items) > 50:
        raise ValueError("一次最多导入 50 个模板")
    force = bool((data or {}).get("force"))
    imported, skipped, errors = [], [], []
    for raw in items:
        try:
            if not isinstance(raw, dict):
                raise ValueError("模板项必须是对象")
            wid = str(raw.get("id") or "").strip() or ("wf-" + uuid.uuid4().hex[:8])
            if wid in _wf_builtin_map():
                raise ValueError("id 与内置模板冲突：%s" % wid)
            exists = bool(q("SELECT id FROM workflow_templates WHERE id=?", (wid,), one=True))
            if exists and not force:
                skipped.append(wid)
                continue
            tpl = wf_mod.normalize_template(dict(raw, id=wid), agents=_AGENTS)
            _wf_store(tpl, wid, created=not exists)
            imported.append(wid)
        except Exception as exc:
            errors.append({"id": (raw or {}).get("id") if isinstance(raw, dict) else "",
                           "error": str(exc)[:200]})
    return {"imported": imported, "skipped": skipped, "errors": errors}


def _wf_missing_creds(tpl: dict) -> list[str]:
    need = [str(k).upper() for k in (tpl.get("required_credentials") or []) if str(k).strip()]
    if not need:
        return []
    s = load_settings()
    have = {str(k).upper() for k, v in (s.get("api_keys") or {}).items() if v}
    have |= {str(k).upper() for k in os.environ if os.environ.get(k)}
    return [k for k in need if k not in have]


def _wf_render_steps(tpl: dict, inputs: dict, agents: dict | None = None) -> list[dict]:
    steps = wf_mod.normalize_steps(tpl.get("steps") or [], agents=agents)
    rendered = []
    for st in steps:
        st = dict(st)
        st["action_args"] = wf_mod.render_value(st.get("action_args") or {}, inputs)
        st["prompt"] = wf_mod.render_value(st.get("prompt") or "", inputs)
        rendered.append(st)
    wf_mod.validate_var_refs(rendered, inputs)
    return rendered


def _wf_preview(tpl: dict, inputs: dict) -> dict:
    rendered = _wf_render_steps(tpl, inputs, agents=_AGENTS)
    missing = _wf_missing_creds(tpl)
    return {
        "template_id": tpl.get("id"),
        "template_name": tpl.get("name"),
        "builtin": bool(tpl.get("builtin")),
        "inputs": inputs,
        "steps": rendered,
        "step_count": len(rendered),
        "missing_credentials": missing,
        "env_hint": tpl.get("env_hint") or "",
        "risk_notes": tpl.get("risk_notes") or [],
        "outputs": tpl.get("outputs") or [],
        "schedule_hint": tpl.get("schedule_hint") or "",
        "needs_human_confirm": True,
    }


def _wf_plan_payload(tpl: dict, rendered: list[dict], inputs: dict, missing: list[str],
                     is_test: int = 0) -> dict:
    steps = []
    for i, st in enumerate(rendered):
        stype = st.get("step_type") or "builtin"
        item = {
            "step_id": i + 1,
            "role_id": "wf",
            "step_type": stype,
            "prompt": st.get("prompt") or "",
            "depends_on": [i] if i else [],
            "timeout_sec": st.get("timeout_sec") or 60,
            "handoff": st.get("handoff") or "text",
            "human_confirm": True,
            "pause_for_approval": bool(st.get("pause_for_approval")),
            "alias": st.get("alias") or "",
        }
        if stype == "builtin":
            item["agent_id"] = ""
            item["action"] = st.get("action") or ""
            item["action_args"] = st.get("action_args") or {}
        else:
            item["agent_id"] = st.get("agent_id") or ""
        steps.append(item)
    roles = [{"role_id": "wf", "name": "工作流步骤", "responsibility": "按模板顺序执行内置动作/代理步骤",
              "inputs": ["text"], "outputs": ["artifact"], "allowed_credentials": [],
              "allowed_agent_ids": [], "failure_policy": "human", "human_confirm": True}]
    risks = []
    if missing:
        risks.append({"type": "missing_credential", "agent_id": "",
                      "detail": "缺少凭证：%s" % "、".join(missing),
                      "suggestion": "先到凭证页配置键名，或改用零凭证模板"})
    for note in (tpl.get("risk_notes") or []):
        risks.append({"type": "low_confidence", "agent_id": "", "detail": note,
                      "suggestion": "确认前请人工阅读"})
    return {
        "requirement_summary": ("工作流模板：%s" % tpl.get("name"))[:200],
        "acceptance_criteria": tpl.get("outputs") or [],
        "roles": roles,
        "steps": steps,
        "candidates": {},
        "risks": risks,
        "confidence": 0.85,
        "human_confirm_points": ["确认计划后创建任务"],
        "fallback": "模板内置步骤，不走模型规划",
        "degraded": False,
        "source": "template",
        "model": "workflow-template",
        "template_id": tpl.get("id"),
        "template_name": tpl.get("name"),
        "required_credentials": tpl.get("required_credentials") or [],
        "inputs": inputs,
        "is_test": 1 if is_test else 0,
    }


def _wf_create_plan(tpl: dict, rendered: list[dict], inputs: dict, missing: list[str],
                    is_test: int = 0) -> dict:
    text = "工作流模板：%s；输入：%s" % (
        tpl.get("name"), json.dumps(inputs, ensure_ascii=False)[:600])
    if len(text) < 4:
        text = "工作流模板任务"
    req = create_requirement(text[:2000])
    payload = _wf_plan_payload(tpl, rendered, inputs, missing, is_test=is_test)
    plan_id = uuid.uuid4().hex[:12]
    q("INSERT INTO plans(id,requirement_id,source,model,schema_version,status,confidence,"
      "payload_json,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
      (plan_id, req["id"], "template", "workflow-template", 1, "draft", 0.85,
       json.dumps(payload, ensure_ascii=False), now()))
    log_decision("template_plan", requirement_id=req["id"], plan_id=plan_id,
                 payload={"template_id": tpl.get("id"), "steps": len(rendered),
                          "missing_credentials": missing})
    row = _plan_row(plan_id)
    row["note"] = "模板实例化生成，需人工确认后建任务"
    row["missing_credentials"] = missing
    return row


def _wf_job_steps(rendered: list[dict]) -> list[dict]:
    out = []
    depends = wf_mod.step_depends(rendered)
    for i, st in enumerate(rendered):
        out.append({
            "step_type": st.get("step_type") or "agent",
            "action": st.get("action") or "",
            "action_args": st.get("action_args") or {},
            "agent_id": st.get("agent_id") or "",
            "prompt": st.get("prompt") or "",
            "role_id": st.get("role_id") or "wf",
            "timeout_sec": st.get("timeout_sec") or 60,
            "pause_for_approval": bool(st.get("pause_for_approval")),
            "alias": st.get("alias") or "",
            "depends_on": depends[i] if i < len(depends) else [],
        })
    return out


def _wf_instantiate_one(tpl: dict, inputs: dict, mode: str, opts: dict, batch_id: str = "") -> dict:
    inputs = wf_mod.resolve_inputs(tpl, inputs)
    # 模板步骤解析失败直接抛 ValueError（HTTP 400），绝不静默替换为候选/单步
    raw_steps = wf_mod.normalize_steps(tpl.get("steps") or [], agents=_AGENTS)
    if not raw_steps:
        raise ValueError("模板没有可执行步骤")
    rendered = _wf_render_steps(tpl, inputs, agents=_AGENTS)
    for r0, r1 in zip(raw_steps, rendered):
        if (r0.get("step_type") or "builtin") != (r1.get("step_type") or "builtin"):
            raise ValueError("模板步骤类型解析不一致，已拒绝实例化")
        if r1.get("step_type") == "builtin":
            if (r1.get("step_type") or "") != "builtin" or (r1.get("action") or "") != (r0.get("action") or ""):
                raise ValueError("模板内置步骤解析失败，已拒绝实例化（不静默替换）")
            if not wf_mod.is_builtin_action(r1.get("action") or ""):
                raise ValueError("内置动作不在白名单：%s" % (r1.get("action") or ""))
        elif not r1.get("agent_id") or r1.get("agent_id") not in _AGENTS:
            raise ValueError("模板代理步骤引用了不存在的代理：%s" % (r1.get("agent_id") or ""))
    missing = _wf_missing_creds(tpl)
    preview = _wf_preview(tpl, inputs)
    if mode == "plan":
        plan = _wf_create_plan(tpl, rendered, inputs, missing, is_test=1 if opts.get("is_test") else 0)
        return {"ok": True, "mode": "plan", "plan": plan, "preview": preview,
                "missing_credentials": missing, "template_id": tpl.get("id")}
    if missing:
        raise ValueError("缺少凭证：%s（请先到凭证页配置键名）" % "、".join(missing))
    if mode == "job":
        if not (opts.get("confirm") is True or opts.get("human_confirmed") is True):
            raise ValueError("直接建任务需要显式人工确认：confirm=true")
        job = create_job({
            "name": opts.get("name") or ("[模板] %s" % tpl.get("name"))[:120],
            "prompt": opts.get("prompt") or json.dumps(inputs, ensure_ascii=False)[:800],
            "steps": _wf_job_steps(rendered),
            "template_id": tpl.get("id"),
            "batch_id": batch_id,
            "inputs": inputs,
            "created_by": "工作流模板",
            **({"is_test": opts.get("is_test")} if "is_test" in opts else {}),
        })
        return {"ok": True, "mode": "job", "job": job, "preview": preview,
                "missing_credentials": missing, "template_id": tpl.get("id")}
    if mode == "schedule":
        sched = opts.get("schedule") if isinstance(opts.get("schedule"), dict) else opts
        cron = str(sched.get("cron") or "").strip()
        nxt = cron_next(cron) if cron else None
        if not nxt:
            raise ValueError("cron 表达式无法解析，示例：0 9 * * *")
        sid = uuid.uuid4().hex[:10]
        name = str(sched.get("name") or ("[模板] %s" % tpl.get("name")))[:80]
        spec = {"steps": _wf_job_steps(rendered), "prompt": json.dumps(inputs, ensure_ascii=False)[:800],
                "timeout": 900, "template_id": tpl.get("id"), "inputs": inputs}
        q("INSERT INTO schedules(id,name,cron,spec,enabled,last_run,next_run,next_run_at,last_run_at,"
          "run_count,catchup,locked_until,retry_max,retry_delay_sec,retry_count,consecutive_failures,"
          "retry_at,alerted) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (sid, name, cron, json.dumps(spec, ensure_ascii=False), 1, None, nxt, nxt, None, 0,
           1 if load_settings().get("cron_catchup", True) else 0, 0, 0, 60, 0, 0, 0, 0))
        return {"ok": True, "mode": "schedule", "schedule": q("SELECT * FROM schedules WHERE id=?", (sid,), one=True),
                "preview": preview, "missing_credentials": missing, "template_id": tpl.get("id")}
    raise ValueError("mode 只能是 plan / job / schedule")


def instantiate_workflow(wid: str, data: dict) -> dict:
    tpl = get_workflow(wid)
    if not tpl:
        raise LookupError("模板不存在：%s" % wid)
    if not tpl.get("enabled", True):
        raise Conflict("模板已停用：%s" % wid)
    data = data or {}
    mode = str(data.get("mode") or "plan").strip().lower()
    if mode not in ("plan", "job", "schedule"):
        raise ValueError("mode 只能是 plan / job / schedule")
    inputs = data.get("inputs") if isinstance(data.get("inputs"), dict) else {}
    opts = {"confirm": data.get("confirm") is True or data.get("human_confirmed") is True,
            "name": data.get("name") or "", "schedule": data.get("schedule") or data,
            "prompt": data.get("prompt") or ""}
    if "is_test" in data:
        opts["is_test"] = data.get("is_test")
    if mode == "job" and not opts["confirm"]:
        raise ValueError("直接建任务需要显式人工确认：confirm=true")
    batch_text = data.get("batch_text")
    if batch_text is not None and str(batch_text).strip():
        lines = [ln.strip() for ln in str(batch_text).replace("\r", "\n").split("\n") if ln.strip()]
        if not lines:
            raise ValueError("批量输入为空")
        if len(lines) > wf_mod.MAX_BATCH_LINES:
            raise ValueError("批量最多 %d 条，请分批" % wf_mod.MAX_BATCH_LINES)
        batch_id = "b-" + uuid.uuid4().hex[:10]
        results = []
        first_required = next((i["name"] for i in (tpl.get("inputs") or [])
                               if i.get("required") and not inputs.get(i["name"])), None)
        first_any = next((i["name"] for i in (tpl.get("inputs") or [])), None)
        for idx, line in enumerate(lines):
            row_inputs = dict(inputs)
            row_inputs["line"] = line
            target = first_required or first_any
            if target and not row_inputs.get(target):
                row_inputs[target] = line
            try:
                one = _wf_instantiate_one(tpl, row_inputs, mode, opts, batch_id=batch_id)
                one["line"] = line[:200]
                one["index"] = idx
                results.append(one)
            except Exception as exc:
                results.append({"ok": False, "index": idx, "line": line[:200], "error": str(exc)[:300]})
        ok_count = sum(1 for r in results if r.get("ok"))
        log_decision("template_batch", payload={"template_id": wid, "batch_id": batch_id,
                                                "count": len(results), "ok": ok_count})
        return {"ok": True, "batch_id": batch_id, "template_id": wid, "count": len(results),
                "succeeded": ok_count, "failed": len(results) - ok_count, "results": results}
    one = _wf_instantiate_one(tpl, inputs, mode, opts)
    log_decision("template_instantiate", payload={"template_id": wid, "mode": mode})
    return one


# --------------------------------------------------------------------------- #
# v13：人工审批关卡与产物中心
# --------------------------------------------------------------------------- #
def _waiting_step(job_id: str) -> dict | None:
    return q("SELECT * FROM steps WHERE job_id=? AND status='waiting_approval' ORDER BY idx LIMIT 1",
             (job_id,), one=True)


def approve_job(job_id: str, data: dict | None = None) -> dict:
    data = data or {}
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        raise LookupError("任务不存在：%s" % job_id)
    if job["status"] != "waiting_approval":
        raise Conflict("任务不在待审批状态：%s" % job["status"])
    step = _waiting_step(job_id)
    if not step:
        raise Conflict("没有待审批步骤")
    note = str(data.get("note") or "").strip()[:300]
    set_step_status(step, "queued", approved_at=now(), approval_note=note)
    log_event(job_id, "job.approved", "人工审批通过：第 %d 步%s"
              % (int(step.get("idx") or 0) + 1, ("（备注：%s）" % redact(note)) if note else ""),
              step.get("idx"))
    log_decision("job_approve", job_id=job_id, payload={"step_idx": step.get("idx"), "note": note})
    set_job_status(job_id, "queued", error_type=None, error_message="")
    JOB_QUEUE.put((int(job.get("priority") or 5), time.time(), job_id))
    return {"ok": True, "job": job_detail(job_id), "step_idx": step.get("idx")}


def reject_job(job_id: str, data: dict | None = None) -> dict:
    data = data or {}
    job = q("SELECT * FROM jobs WHERE id=?", (job_id,), one=True)
    if not job:
        raise LookupError("任务不存在：%s" % job_id)
    if job["status"] != "waiting_approval":
        raise Conflict("任务不在待审批状态：%s" % job["status"])
    step = _waiting_step(job_id)
    note = str(data.get("note") or "").strip()[:300]
    if step:
        set_step_status(step, "skipped", ended_at=now(), error="人工审批拒绝",
                        error_type="approval_rejected", error_message="人工审批拒绝",
                        approved_at=now(), approval_note=note)
        for rest in q("SELECT * FROM steps WHERE job_id=? AND idx>? ORDER BY idx",
                      (job_id, step.get("idx"))):
            if rest.get("status") in ("queued", "pending"):
                set_step_status(rest, "skipped", ended_at=now(), error="人工审批拒绝，已跳过")
    msg = "人工审批拒绝" + ("（%s）" % redact(note) if note else "")
    log_event(job_id, "job.rejected", msg, step.get("idx") if step else None)
    log_decision("job_reject", job_id=job_id, payload={"step_idx": step.get("idx") if step else None, "note": note})
    set_job_status(job_id, "stopped", ended_at=now(), finished_at=now(),
                   error=msg, error_type="approval_rejected", error_message=msg)
    _CANCEL.pop(job_id, None)
    return {"ok": True, "job": job_detail(job_id), "error_type": "approval_rejected"}


ARTIFACT_EXTS = (".md", ".json", ".csv", ".txt")
ARTIFACT_PREVIEW_LIMIT = 200 * 1024


def _artifact_jobs_map() -> dict:
    rows = q("SELECT id,name,status,template_id,created_at FROM jobs")
    return {r["id"]: r for r in rows}


def list_artifacts(job_id: str = "", template_id: str = "", kw: str = "", limit: int = 100) -> list[dict]:
    limit = max(1, min(int(limit or 100), 500))
    kw = (kw or "").strip().lower()
    jobs_map = _artifact_jobs_map()
    if job_id:
        candidates = [job_id]
    else:
        try:
            candidates = [d for d in os.listdir(RUN_DIR)
                          if os.path.isdir(os.path.join(RUN_DIR, d)) and _inside_run(os.path.join(RUN_DIR, d), RUN_DIR)]
        except OSError:
            candidates = []
    out = []
    for jid in candidates:
        jrow = jobs_map.get(jid) or {}
        if template_id and (jrow.get("template_id") or "") != template_id:
            continue
        jdir = os.path.join(RUN_DIR, jid)
        if not os.path.isdir(jdir):
            continue
        for root, _dirs, files in os.walk(jdir):
            if not _inside_run(root, jdir):
                continue
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext not in ARTIFACT_EXTS:
                    continue
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, jdir).replace("\\", "/")
                if "/" in rel or rel.startswith("."):
                    continue
                if kw and kw not in fn.lower() and kw not in jid.lower() and kw not in (jrow.get("name") or "").lower():
                    continue
                try:
                    stt = os.stat(full)
                except OSError:
                    continue
                out.append({
                    "job_id": jid,
                    "filename": fn,
                    "rel": rel,
                    "size": stt.st_size,
                    "mtime": stt.st_mtime,
                    "job_name": jrow.get("name") or "",
                    "job_status": jrow.get("status") or "",
                    "template_id": jrow.get("template_id") or "",
                    "created_at": jrow.get("created_at"),
                })
    out.sort(key=lambda x: (-(x.get("mtime") or 0), x["job_id"], x["filename"]))
    return out[:limit]


def artifact_path(job_id: str, filename: str) -> str | None:
    jid = str(job_id or "").strip()
    fn = os.path.basename(str(filename or "").strip())
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,100}$", jid):
        return None
    if not re.match(r"^[A-Za-z0-9_.-]{1,100}$", fn) or fn in (".", "..") or "/" in fn or "\\" in fn:
        return None
    if os.path.splitext(fn)[1].lower() not in ARTIFACT_EXTS:
        return None
    full = os.path.normpath(os.path.join(RUN_DIR, jid, fn))
    jdir = os.path.join(RUN_DIR, jid)
    if not _inside_run(full, jdir) or not os.path.isfile(full):
        return None
    return full


def artifact_preview(job_id: str, filename: str) -> dict:
    full = artifact_path(job_id, filename)
    if not full:
        raise LookupError("产物不存在或文件名不合法")
    size = os.path.getsize(full)
    with open(full, "rb") as fh:
        raw = fh.read(ARTIFACT_PREVIEW_LIMIT + 1)
    truncated = len(raw) > ARTIFACT_PREVIEW_LIMIT or size > ARTIFACT_PREVIEW_LIMIT
    text = raw[:ARTIFACT_PREVIEW_LIMIT].decode("utf-8", "replace")
    return {"job_id": job_id, "filename": os.path.basename(full), "size": size,
            "mtime": os.path.getmtime(full), "truncated": truncated,
            "text": redact(text)}


def read_artifact_raw(job_id: str, filename: str) -> tuple[bytes, str] | None:
    full = artifact_path(job_id, filename)
    if not full:
        return None
    ctype = {
        ".md": "text/markdown; charset=utf-8", ".json": "application/json; charset=utf-8",
        ".csv": "text/csv; charset=utf-8", ".txt": "text/plain; charset=utf-8",
    }.get(os.path.splitext(full)[1].lower(), "application/octet-stream")
    with open(full, "rb") as fh:
        return fh.read(), ctype


def export_artifacts_zip(job_id: str = "", template_id: str = "", kw: str = "") -> bytes:
    import io
    import zipfile
    items = list_artifacts(job_id=job_id, template_id=template_id, kw=kw, limit=500)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for it in items:
            full = artifact_path(it["job_id"], it["filename"])
            if not full:
                continue
            arc = "%s/%s" % (it["job_id"], it["filename"])
            try:
                zf.write(full, arc)
            except OSError:
                continue
    return buf.getvalue()


def export_artifacts_to_dir(job_id: str = "", template_id: str = "", kw: str = "") -> dict:
    """把产物复制到设置中的本地目录（artifact_export_dir），返回文件清单并记日志。"""
    s = load_settings()
    root = str(s.get("artifact_export_dir") or "").strip()
    if not root:
        raise ValueError("请先在设置中配置产物导出目录（artifact_export_dir）")
    root = os.path.abspath(os.path.expanduser(root))
    if os.path.exists(root) and not os.path.isdir(root):
        raise ValueError("artifact_export_dir 不是目录：%s" % root)
    os.makedirs(root, exist_ok=True)
    items = list_artifacts(job_id=job_id, template_id=template_id, kw=kw, limit=500)
    files, skipped = [], []
    root_norm = os.path.normcase(root)
    for it in items:
        full = artifact_path(it["job_id"], it["filename"])
        if not full:
            skipped.append({"job_id": it["job_id"], "filename": it["filename"], "reason": "路径不合法"})
            continue
        dest_dir = os.path.abspath(os.path.join(root, it["job_id"]))
        dest = os.path.abspath(os.path.join(dest_dir, it["filename"]))
        try:
            ok_common = os.path.commonpath([root, dest_dir, dest]) == root
        except ValueError:
            ok_common = False
        if not ok_common or os.path.normcase(dest)[:len(root_norm)] != root_norm:
            skipped.append({"job_id": it["job_id"], "filename": it["filename"], "reason": "越界路径已拒绝"})
            continue
        try:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copy2(full, dest)
            files.append({"job_id": it["job_id"], "filename": it["filename"], "path": dest,
                          "bytes": os.path.getsize(dest)})
        except OSError as exc:
            skipped.append({"job_id": it["job_id"], "filename": it["filename"],
                            "reason": redact(str(exc))[:160]})
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "artifacts-export.log"), "a", encoding="utf-8") as fh:
            fh.write("%s\tcount=%d\tskipped=%d\troot=%s\n" % (ts_str(), len(files), len(skipped), root))
    except OSError:
        pass
    return {"ok": True, "export_dir": root, "count": len(files), "files": files,
            "skipped": skipped, "job_ids": sorted({f["job_id"] for f in files})}


def env_retry_failed_tasks() -> dict:
    """批量重试失败的环境任务：同一代理只创建一个新任务。"""
    rows = q("SELECT * FROM env_tasks WHERE status='failed' AND archived_at IS NULL"
             " ORDER BY created_at DESC")
    seen, items = set(), []
    for r in rows:
        if r["agent_id"] in seen:
            continue
        seen.add(r["agent_id"])
        try:
            t = start_env_task(r["agent_id"], created_by="批量重试失败", retry_of=r["id"],
                               is_test=int(r.get("is_test") or 0))
            items.append({"agent_id": r["agent_id"], "agent_name": t.get("agent_name"),
                          "task": t, "reused": bool(t.get("reused"))})
        except Exception as exc:
            items.append({"agent_id": r["agent_id"], "error": redact(str(exc))[:200]})
    return {"count": len(items), "items": items}


def env_archive_test_tasks() -> dict:
    """软归档测试环境任务：先备份数据库，仅写 archived_at，不硬删除。"""
    ensure_dirs()
    backup = store_mod.backup(DB_PATH, BACKUP_DIR, tag="pre-env-archive-v202")
    cnt = q("SELECT COUNT(*) c FROM env_tasks WHERE COALESCE(is_test,0)=1 AND archived_at IS NULL", one=True)
    q("UPDATE env_tasks SET archived_at=? WHERE COALESCE(is_test,0)=1 AND archived_at IS NULL", (now(),))
    return {"archived": int((cnt or {}).get("c") or 0), "backup": backup, "hard_deleted": 0}


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    server_version = "AgentHub/" + HUB_VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if "--verbose" in sys.argv:
            sys.stderr.write("%s %s\n" % (ts_str(), fmt % args))

    # ---------- helpers ----------
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def json(self, data, code: int = 200):
        self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"))

    def fail(self, msg: str, code: int = 400):
        self.json({"ok": False, "error": redact(str(msg))}, code)

    def error(self, exc: Exception):
        """把异常翻译成 400/404/409/500，且响应里不含任何明文凭证。"""
        import errno
        if isinstance(exc, Conflict):
            code = 409
        elif isinstance(exc, (ValueError, TypeError)):
            code = 400
        elif isinstance(exc, LookupError):
            code = 404
        elif isinstance(exc, sec.SecurityError):
            code = 409
        elif isinstance(exc, OSError) and exc.errno == errno.EADDRINUSE:
            code = 409
        else:
            code = 500
        msg = str(exc) if code < 500 else "服务端异常：%s" % exc
        self.json({"ok": False, "error": redact(msg), "error_type": type(exc).__name__}, code)

    def body(self) -> dict:
        """读 JSON 请求体：空 body 视为无参数；非空但解析失败直接 400，不静默吞掉。"""
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        raw = self.rfile.read(n)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("请求体不是合法 JSON（Content-Length=%d，首字符=%r）：%s"
                             % (n, raw[:1].decode("utf-8", "replace"), exc)) from exc
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象，收到 %s" % type(data).__name__)
        return data

    # ---------- routes ----------
    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query)
        try:
            if path.startswith("/api/"):
                return self.api_get(path, qs)
            return self.static(path)
        except Exception as exc:
            traceback.print_exc()
            return self.error(exc)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if path == "/api/import/bundle" and "application/json" not in (
                    (self.headers.get("Content-Type") or "").lower()):
                try:
                    clen = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    clen = 0
                if clen <= 0 or clen > BUNDLE_MAX_BYTES:
                    raise ValueError("配置包为空或超过 5MB 上限")
                raw = self.rfile.read(clen)
                qs = parse_qs(parsed.query)
                force = (qs.get("force") or [""])[0] in ("1", "true", "yes")
                res = import_bundle_zip(raw, force=force)
                return self.json(dict({"ok": True}, **res))
            return self.api_post(path, self.body())
        except Exception as exc:
            traceback.print_exc()
            return self.error(exc)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        qs = parse_qs(parsed.query)
        try:
            return self.api_delete(path, qs)
        except Exception as exc:
            return self.error(exc)

    def do_PUT(self):
        """PUT 只用于配置类接口；业务动作仍走 POST，避免语义混乱。"""
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if path in ("/api/planner/config", "/api/planner"):
                return self.api_post(path, self.body())
            if path == "/api/settings":
                return self.api_post(path, self.body())
            if path.startswith("/api/views/"):
                return self.api_post(path, self.body())
            return self.fail("PUT 不支持该接口：%s" % path, 404)
        except Exception as exc:
            return self.error(exc)

    def do_PATCH(self):
        """PATCH 只用于对象属性（任务改名/保留/归档），不做业务动作。"""
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            return self.api_patch(path, self.body())
        except Exception as exc:
            traceback.print_exc()
            return self.error(exc)

    def api_patch(self, path: str, data: dict):
        path = self._alias(path)
        if path.startswith("/api/workflows/"):
            wid = path[len("/api/workflows/"):].strip("/")
            if "/" in wid:
                return self.fail("PATCH 不支持子路径：%s" % wid, 404)
            return self.json({"ok": True, "workflow": update_workflow(wid, data)})
        if path.startswith("/api/model-profiles/"):
            pid = path[len("/api/model-profiles/"):].strip("/")
            if "/" in pid:
                return self.fail("PATCH 不支持子路径：%s" % pid, 404)
            return self.json({"ok": True, "profile": update_model_profile(pid, data)})
        if path.startswith("/api/credential-defs/"):
            name = path[len("/api/credential-defs/"):].strip("/")
            if "/" in name:
                return self.fail("PATCH 不支持子路径：%s" % name, 404)
            return self.json({"ok": True, "def": update_credential_def(name, data)})
        if path.startswith("/api/custom-agents/"):
            cid = path.split("/api/custom-agents/", 1)[1].strip("/")
            if "/" in cid:
                return self.fail("PATCH 不支持子路径：%s" % cid, 404)
            agent = update_custom_agent(cid, data)
            reload_agents()
            return self.json({"ok": True, "agent": agent})
        if path.startswith("/api/jobs/"):
            rest = path.split("/api/jobs/", 1)[1]
            jid, _, action = rest.partition("/")
            if action:
                return self.fail("PATCH 不支持子路径：%s" % action, 404)
            res = update_job(jid, data)
            return self.json({"ok": True, "job": res["job"], "changed": res["changed"]})
        return self.fail("PATCH 不支持该接口：%s" % path, 404)

    # ---------- static ----------
    def static(self, path: str):
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.normpath(os.path.join(WEB_DIR, rel))
        # 用 commonpath 判断归属，避免 "web" 与 "web_backup" 这类同前缀目录被误放行
        try:
            inside = os.path.commonpath([os.path.abspath(full), os.path.abspath(WEB_DIR)]) == os.path.abspath(WEB_DIR)
        except ValueError:          # 不同盘符等无法比较的情况，一律拒绝
            inside = False
        if not inside or not os.path.isfile(full):
            return self.fail("未找到：%s" % path, 404)
        ext = os.path.splitext(full)[1].lower()
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
        }.get(ext, "application/octet-stream")
        with open(full, "rb") as fh:
            self._send(200, fh.read(), ctype)

    # ---------- API ----------
    @staticmethod
    def _alias(path: str) -> str:
        """/api/tasks 与 /api/jobs 等价，老前端不用改。"""
        if path == "/api/tasks":
            return "/api/jobs"
        if path.startswith("/api/tasks/"):
            return "/api/jobs/" + path[len("/api/tasks/"):]
        return path

    def api_get(self, path: str, qs: dict):
        path = self._alias(path)
        if path == "/api/health":
            data = health()
            return self.json(data, 200 if data.get("ok") else 503)
        if path == "/api/overrides":
            return self.json({"ok": True, "overrides": load_overrides(),
                              "path": OVERRIDES_PATH})
        if path == "/api/bootstrap":
            s = load_settings()
            return self.json({
                "ok": True,
                "settings": public_settings(s),
                "overview": overview(),
                "categories": _AGENT_META.get("categories", []),
                "templates": BUILTIN_TEMPLATES,
                "builtin_prompts": prompt_library(),
            })
        if path == "/api/overview":
            return self.json({"ok": True, "overview": overview()})
        if path == "/api/workflows/export":
            return self.json(dict({"ok": True}, **export_workflows()))
        if path == "/api/workflows":
            items = list_workflows(category=(qs.get("category") or [""])[0].strip(),
                                   kw=(qs.get("q") or [""])[0].strip())
            cats = sorted({i.get("category") or "通用" for i in items})
            return self.json({"ok": True, "count": len(items), "workflows": items, "categories": cats})
        if path.startswith("/api/workflows/"):
            wid = path[len("/api/workflows/"):].strip("/")
            if "/" in wid:
                return self.fail("未知接口：%s" % path, 404)
            tpl = get_workflow(wid)
            if not tpl:
                return self.fail("模板不存在：%s" % wid, 404)
            return self.json({"ok": True, "workflow": tpl})
        if path == "/api/custom-agents/export":
            data = export_custom_agents()
            return self.json({"ok": True, **data})
        if path == "/api/custom-agents":
            enabled_raw = (qs.get("enabled") or [""])[0]
            enabled = None if enabled_raw == "" else enabled_raw in ("1", "true", "yes")
            items = list_custom_agents(enabled=enabled, kw=(qs.get("q") or [""])[0])
            return self.json({"ok": True, "count": len(items), "agents": items,
                              "roots": custom_allowed_roots()})
        if path.startswith("/api/custom-agents/"):
            cid = path.split("/api/custom-agents/", 1)[1].strip("/")
            if "/" in cid:
                return self.fail("未知接口：%s" % path, 404)
            row = custom_agent_row(cid)
            if not row:
                return self.fail("自定义代理不存在：%s" % cid, 404)
            data = custom_public(row)
            data["preview"] = preview_custom_agent(cid)
            return self.json({"ok": True, "agent": data})
        if path == "/api/agents":
            cat = (qs.get("category") or [""])[0]
            kw = (qs.get("q") or [""])[0].lower()
            tag = (qs.get("tag") or [""])[0]
            only_ready = (qs.get("ready") or [""])[0] == "1"
            source = (qs.get("source") or ["all"])[0] or "all"
            items = []
            for a in _AGENTS.values():
                if source == "custom" and a.get("source") != "custom":
                    continue
                if source == "repo" and a.get("source") == "custom":
                    continue
                if cat and a.get("category_key") != cat:
                    continue
                if tag and tag not in (a.get("tags") or []):
                    continue
                if only_ready and not preflight(a)["ready"]:
                    continue
                if kw:
                    hay = " ".join([a["name"], a["rel"], a.get("desc") or "", a.get("zh") or "",
                                    " ".join(a.get("tags") or []), a.get("category") or ""]).lower()
                    if kw not in hay:
                        continue
                items.append(agent_public(a))
            return self.json({"ok": True, "count": len(items), "agents": items})
        if path.startswith("/api/agents/") and path.endswith("/capability"):
            aid = path[len("/api/agents/"):-len("/capability")]
            card = capability_card(aid)
            if not card:
                return self.fail("未知代理：%s" % aid, 404)
            return self.json({"ok": True, "capability": card})
        if path.startswith("/api/agents/") and path.endswith("/env"):
            aid = path[len("/api/agents/"):-len("/env")].strip("/")
            a = agent_by_id(aid)
            if not a:
                return self.fail("未知代理：%s" % aid, 404)
            env_detail = agent_env_detail(a)
            return self.json({"ok": True, "env": env_detail,
                              "venv": {"status": env_detail["venv_status"],
                                       "error": env_detail["venv_error"],
                                       "task": env_detail["active_task"] or env_detail["last_task"]}})
        if path.startswith("/api/agents/"):
            aid = path.split("/api/agents/", 1)[1]
            if aid == "refresh":
                return self.fail("请使用 POST /api/agents/refresh", 405)
            a = agent_by_id(aid)
            if not a:
                return self.fail("未知代理：%s" % aid, 404)
            data = agent_public(a)
            try:
                data["readme"] = open(os.path.join(a["path"], "README.md"), encoding="utf-8", errors="ignore").read()[:9000]
            except OSError:
                data["readme"] = ""
            data["venv"] = agent_venv_status(aid)
            data["env"] = agent_env_detail(a)
            data["override"] = load_overrides().get(aid) or {}
            data["override_of"] = a.get("override_of")
            return self.json({"ok": True, "agent": data})
        if path == "/api/requirements":
            limit = int((qs.get("limit") or ["20"])[0])
            return self.json({"ok": True,
                              "requirements": q("SELECT * FROM requirements ORDER BY created_at DESC LIMIT ?",
                                                (max(1, min(limit, 200)),))})
        if path.startswith("/api/plans/"):
            pid = path.split("/api/plans/", 1)[1].strip("/")
            plan = _plan_row(pid)
            if not plan:
                return self.fail("计划不存在", 404)
            req = q("SELECT text FROM requirements WHERE id=?", (plan["requirement_id"],), one=True) or {}
            plan["requirement_text"] = req.get("text") or ""
            plan["candidates"] = recall_candidates(req.get("text") or "", 20)
            return self.json({"ok": True, "plan": plan})
        if path == "/api/views":
            return self.json({"ok": True, "views": list_views()})
        if path.startswith("/api/views/"):
            rest = path.split("/api/views/", 1)[1].strip("/")
            vid, _, tail = rest.partition("/")
            if tail and tail != "data":
                return self.fail("未知接口：%s" % path, 404)
            try:
                data = view_data(vid)
            except LookupError as exc:
                return self.fail(str(exc), 404)
            return self.json({"ok": True, "view": data})
        if path == "/api/decision-events":
            def one(k):
                return (qs.get(k) or [""])[0].strip()
            return self.json({"ok": True, "events": decision_events(
                one("requirement_id"), one("plan_id"), one("job_id"),
                int(one("limit") or 100))})
        if path == "/api/planner/config":
            return self.json({"ok": True, "planner": planner_config_public()})
        if path == "/api/model-profiles":
            s = load_settings()
            items = [public_profile(p, s) for p in model_profiles()]
            return self.json({"ok": True, "count": len(items), "profiles": items,
                              "default_id": next((p["id"] for p in items if p["is_default"]), ""),
                              "providers": [{"key": k, "name": MODEL_PROVIDER_CN[k]} for k in MODEL_PROVIDERS]})
        if path.startswith("/api/model-profiles/"):
            pid = path[len("/api/model-profiles/"):].strip("/")
            if "/" in pid:
                return self.fail("未知接口：%s" % path, 404)
            prof = model_profile(pid)
            if not prof:
                return self.fail("模型接口不存在：%s" % pid, 404)
            s = load_settings()
            return self.json({"ok": True, "profile": public_profile(prof, s),
                              "planner": planner_config_public()})
        if path == "/api/credential-defs":
            s = load_settings()
            keys = {k.upper() for k, v in (s.get("api_keys") or {}).items() if v}
            defs = []
            for d in credential_def_rows():
                item = credential_item(d["name"])
                item["defined"] = True
                defs.append(item)
            agents = [{"id": a["id"], "name": a.get("name"), "custom": a.get("source") == "custom"}
                      for a in _AGENTS.values()]
            return self.json({"ok": True, "count": len(defs), "defs": defs,
                              "configured_keys": sorted(keys),
                              "agents": agents,
                              "name_rule": "大写字母开头，仅 A-Z 0-9 _，2–48 位"})
        if path == "/api/credentials":
            return self.json({"ok": True, "credentials": credentials_catalog()})
        if path == "/api/jobs":
            limit = int((qs.get("limit") or ["50"])[0])
            status = (qs.get("status") or [""])[0]
            archived = (qs.get("archived") or ["exclude"])[0]
            pinned = (qs.get("pinned") or [""])[0]
            include_test = (qs.get("include_test") or [""])[0].strip().lower()
            exclude_test = (qs.get("exclude_test") or [""])[0].strip().lower()
            if archived not in ("exclude", "include", "only"):
                raise ValueError("archived 只能是 exclude / include / only")
            clauses, args = [], []
            if exclude_test in ("1", "true", "yes") or include_test in ("0", "false", "no"):
                clauses.append("COALESCE(j.is_test,0)=0")
            if status:
                clauses.append("j.status=?")
                args.append(status)
            if archived == "exclude":
                clauses.append("j.archived_at IS NULL")
            elif archived == "only":
                clauses.append("j.archived_at IS NOT NULL")
            if pinned in ("1", "true"):
                clauses.append("COALESCE(j.pinned,0)=1")
            sql = _JOB_SUMMARY_SQL + (" WHERE " + " AND ".join(clauses) if clauses else "") + \
                " ORDER BY j.created_at DESC LIMIT ?"
            rows = q(sql, tuple(args) + (limit,))
            return self.json({"ok": True, "jobs": [_job_summary(r) for r in rows]})
        # 必须排在 /api/jobs/<id> 之前：否则 sidebar 会被当成任务 id
        if path == "/api/jobs/sidebar":
            try:
                pl = int((qs.get("pinned_limit") or ["5"])[0])
                rl = int((qs.get("recent_limit") or ["8"])[0])
            except ValueError:
                raise ValueError("pinned_limit / recent_limit 需要是整数")
            return self.json(dict({"ok": True}, **jobs_sidebar(pl, rl)))
        if path == "/api/export/bundle":
            raw = export_bundle_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition",
                             'attachment; filename="agent-hub-bundle-%s.zip"' % time.strftime("%Y%m%d-%H%M%S"))
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return self.wfile.write(raw)
        if path == "/api/artifacts":
            try:
                lim = int((qs.get("limit") or ["100"])[0])
            except ValueError:
                raise ValueError("limit 需要是整数")
            items = list_artifacts(job_id=(qs.get("job_id") or [""])[0].strip(),
                                   template_id=(qs.get("template_id") or [""])[0].strip(),
                                   kw=(qs.get("q") or [""])[0].strip(), limit=lim)
            return self.json({"ok": True, "count": len(items), "artifacts": items})
        if path == "/api/artifacts/export.zip":
            raw = export_artifacts_zip(job_id=(qs.get("job_id") or [""])[0].strip(),
                                       template_id=(qs.get("template_id") or [""])[0].strip(),
                                       kw=(qs.get("q") or [""])[0].strip())
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="artifacts.zip"')
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return self.wfile.write(raw)
        if path.startswith("/api/artifacts/"):
            rest = path[len("/api/artifacts/"):]
            jid, _, fn = rest.partition("/")
            if not jid or not fn or "/" in fn:
                return self.fail("产物路径不合法", 400)
            if (qs.get("download") or [""])[0] == "1":
                got = read_artifact_raw(jid, fn)
                if not got:
                    return self.fail("产物不存在或文件名不合法", 404)
                raw, ctype = got
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(fn))
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return self.wfile.write(raw)
            return self.json(dict({"ok": True}, **artifact_preview(jid, fn)))
        if path.startswith("/api/jobs/"):
            rest = path.split("/api/jobs/", 1)[1]
            parts = rest.split("/")
            jid = parts[0]
            if len(parts) > 1 and parts[1] == "workspace":
                try:
                    lim = int((qs.get("events") or ["20"])[0])
                except ValueError:
                    raise ValueError("events 需要是整数")
                ws = job_workspace(jid, lim)
                if not ws:
                    return self.fail("任务不存在", 404)
                return self.json({"ok": True, "workspace": ws})
            if len(parts) > 1 and parts[1] == "log":
                step_idx = int((qs.get("step") or ["0"])[0])
                offset = int((qs.get("offset") or ["0"])[0])
                st = q("SELECT * FROM steps WHERE job_id=? AND idx=?", (jid, step_idx), one=True)
                if not st:
                    return self.fail("该任务没有第 %d 步" % (step_idx + 1), 404)
                lp = st.get("log_path") or ""
                text, size = "", 0
                if lp and os.path.isfile(lp):
                    size = os.path.getsize(lp)
                    with open(lp, "rb") as fh:
                        fh.seek(min(offset, size))
                        text = fh.read().decode("utf-8", "replace")
                return self.json({"ok": True, "text": text, "offset": offset + len(text.encode("utf-8")),
                                  "size": size, "live": st["status"] in ("running", ""),
                                  "step": {k: st.get(k) for k in ("status", "url", "port", "exit_code",
                                                                  "error", "error_type", "error_message")}})
            if len(parts) > 1 and parts[1] in ("events", "events.json"):
                rows = q("SELECT at, kind, message, step_idx FROM job_events WHERE job_id=? ORDER BY id", (jid,))
                return self.json({"ok": True, "events": rows})
            if len(parts) > 1 and parts[1] == "result":
                job = job_detail(jid)
                if not job:
                    return self.fail("任务不存在", 404)
                md = job_markdown(job)
                if (qs.get("download") or [""])[0] == "1":
                    body = md.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_header("Content-Disposition",
                                     "attachment; filename=\"job-%s.md\"" % jid)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return self.wfile.write(body)
                return self.json({"ok": True, "markdown": md})
            job = job_detail(jid)
            if not job:
                return self.fail("任务不存在", 404)
            return self.json({"ok": True, "job": job})
        if path.startswith("/api/reports/"):
            def one(key):
                return (qs.get(key) or [""])[0].strip()
            since = one("since") or None
            until = one("until") or None
            status = one("status") or None
            agent_id = one("agent_id") or None
            try:
                since_f = float(since) if since else None
                until_f = float(until) if until else None
            except ValueError:
                raise ValueError("since/until 需要是秒级时间戳")
            if status and status not in JOB_STATES:
                raise ValueError("status 不合法：%s" % status)
            if path == "/api/reports/tasks":
                limit = int(one("limit") or 50)
                rows = reports_mod.list_tasks(q, since_f, until_f, status, agent_id, limit)
                return self.json({"ok": True, "count": len(rows), "tasks": rows})
            if path == "/api/reports/tasks/export":
                fmt = (one("format") or "md").lower()
                if fmt != "md":
                    raise ValueError("目前只支持 format=md")
                rows = reports_mod.list_tasks(q, since_f, until_f, status, agent_id, int(one("limit") or 200))
                md = reports_mod.tasks_markdown(rows, {"since": since, "until": until,
                                                       "status": status, "agent_id": agent_id})
                if one("download") == "1":
                    body = md.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_header("Content-Disposition",
                                     "attachment; filename=\"tasks-report-%s.md\""
                                     % time.strftime("%Y%m%d-%H%M"))
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return self.wfile.write(body)
                return self.json({"ok": True, "markdown": md, "count": len(rows)})
            if path == "/api/reports/summary":
                return self.json({"ok": True, "summary": reports_mod.summary(q)})
            return self.fail("未知接口：%s" % path, 404)
        if path == "/api/prompts":
            rows = q("SELECT * FROM prompts ORDER BY created_at DESC")
            return self.json({"ok": True, "prompts": rows, "library": prompt_library(),
                              "templates": BUILTIN_TEMPLATES})
        if path == "/api/schedules":
            rows = q("SELECT * FROM schedules ORDER BY name")
            for r in rows:
                r["spec"] = json.loads(r["spec"]) if r.get("spec") else {}
            return self.json({"ok": True, "schedules": rows})
        if path == "/api/settings":
            return self.json({"ok": True, "settings": public_settings(load_settings())})
        if path == "/api/env":
            return self.json({"ok": True, "env": env_status()})
        if path == "/api/env/log":
            tid = (qs.get("id") or [""])[0]
            task = ENV_TASKS.get(tid)
            if not task:
                # 兼容 v11+ 落库的环境任务（与 /api/env/tasks/<id>/log 同源）
                row = env_task_row(tid)
                if row:
                    lp = row.get("log_path") or env_log_path(tid)
                    text = read_log_tail(lp, 12000) if (lp and os.path.isfile(lp)) else ""
                    pub = env_task_public(row)
                    return self.json({"ok": True, "task": {
                        "id": row["id"], "pkg": row.get("agent_id") or "", "status": row.get("status"),
                        "error": redact(row.get("error_message") or "")[:500],
                        "error_type": row.get("error_type") or "",
                        "started": row.get("started_at"), "ended": row.get("finished_at"),
                        "agent_id": row.get("agent_id"), "task": pub}, "text": text})
                return self.fail("安装任务不存在", 404)
            text = ""
            if os.path.isfile(task["log_path"]):
                text = read_log_tail(task["log_path"], 12000)
            return self.json({"ok": True, "task": {k: task[k] for k in ("id", "pkg", "status", "error", "started", "ended")},
                              "text": text})
        if path == "/api/env/summary":
            inc = (qs.get("include_test") or ["0"])[0] in ("1", "true", "yes")
            return self.json({"ok": True, "summary": env_task_summary(include_test=inc)})
        if path == "/api/env/tasks":
            inc = (qs.get("include_test") or ["0"])[0] in ("1", "true", "yes")
            inc_arch = (qs.get("include_archived") or ["0"])[0] in ("1", "true", "yes")
            items = env_tasks_list(
                status=(qs.get("status") or [""])[0].strip(),
                agent_id=(qs.get("agent_id") or [""])[0].strip(),
                batch_id=(qs.get("batch_id") or [""])[0].strip(),
                limit=int((qs.get("limit") or ["50"])[0] or 50),
                include_test=inc, include_archived=inc_arch,
            )
            return self.json({"ok": True, "count": len(items), "tasks": items,
                              "summary": env_task_summary(include_test=inc)})
        if path.startswith("/api/env/tasks/"):
            rest = path[len("/api/env/tasks/"):].strip("/")
            if rest.endswith("/log"):
                tid = rest[:-len("/log")].strip("/")
                if "/" in tid:
                    return self.fail("未知接口：%s" % path, 404)
                try:
                    res = env_task_log(tid, int((qs.get("offset") or ["0"])[0] or 0))
                except ValueError:
                    raise ValueError("offset 需要是整数")
                return self.json(dict({"ok": True}, **res))
            if "/" in rest:
                return self.fail("未知接口：%s" % path, 404)
            try:
                task = env_task_detail(rest)
            except LookupError as exc:
                return self.fail(str(exc), 404)
            return self.json({"ok": True, "task": task})
        return self.fail("未知接口：%s" % path, 404)

    def api_post(self, path: str, data: dict):
        path = self._alias(path)
        if path == "/api/import/bundle":
            import base64
            b64 = str(data.get("bundle_base64") or data.get("data_base64")
                      or data.get("zip_base64") or data.get("base64") or "").strip()
            if not b64:
                raise ValueError("需要提供 bundle_base64（zip 的 base64）或直接 POST zip 二进制")
            if b64.startswith("data:") and "," in b64:
                b64 = b64.split(",", 1)[1]
            try:
                raw = base64.b64decode(b64, validate=False)
            except Exception:
                raise ValueError("bundle_base64 不是合法 base64")
            res = import_bundle_zip(raw, force=bool(data.get("force")))
            return self.json(dict({"ok": True}, **res))
        if path == "/api/custom-agents/preview":
            return self.json({"ok": True, "preview": preview_custom_payload(data)})
        if path == "/api/custom-agents/import":
            res = import_custom_agents(data)
            return self.json({"ok": True, **res})
        if path == "/api/custom-agents":
            agent = create_custom_agent(data)
            reload_agents()
            return self.json({"ok": True, "agent": agent})
        if path.startswith("/api/custom-agents/") and path.endswith("/preview"):
            cid = path[len("/api/custom-agents/"):-len("/preview")].strip("/")
            return self.json({"ok": True, "preview": preview_custom_agent(cid)})
        if path == "/api/workflows/import":
            res = import_workflows(data)
            return self.json(dict({"ok": True}, **res))
        if path == "/api/workflows":
            tpl = create_workflow(data)
            return self.json({"ok": True, "workflow": tpl})
        if path.startswith("/api/workflows/"):
            rest = path[len("/api/workflows/"):].strip("/")
            wid, _, action = rest.partition("/")
            if action == "copy":
                tpl = copy_workflow(wid)
                return self.json({"ok": True, "workflow": tpl})
            if action == "instantiate":
                res = instantiate_workflow(wid, data)
                return self.json(res)
            return self.fail("未知动作：%s" % action, 404)
        if path == "/api/requirements":
            req = create_requirement(data.get("text") or data.get("requirement") or "")
            return self.json({"ok": True, "requirement": req})
        if path.startswith("/api/requirements/") and path.endswith("/plan"):
            rid = path[len("/api/requirements/"):-len("/plan")].strip("/")
            row = q("SELECT * FROM requirements WHERE id=?", (rid,), one=True)
            if not row:
                return self.fail("需求不存在", 404)
            mode = (data.get("mode") or "auto").strip().lower()
            plan = make_plan(rid, mode)
            return self.json({"ok": True, "plan": plan})
        if path.startswith("/api/plans/"):
            rest = path.split("/api/plans/", 1)[1]
            pid, _, action = rest.partition("/")
            pid = pid.strip("/")
            if not _plan_row(pid):
                return self.fail("计划不存在", 404)
            if action == "validate":
                res = validate_plan(pid)
                return self.json(dict(res, plan_id=pid), 200 if res["ok"] else 400)
            if action == "confirm":
                res = confirm_plan(pid, data.get("patch") or {})
                code = 200 if res.get("ok") else int(res.get("code") or 400)
                return self.json(res, code)
            if action == "reject":
                return self.json(reject_plan(pid, data.get("reason") or ""))
            if action in ("clone", "reopen", "fork"):
                return self.json(clone_plan(pid, data))
            if action in ("void", "abandon"):
                return self.json(void_plan(pid, data.get("reason") or ""))
            if action == "regenerate":
                # 以当前需求文本重新走规划器生成新计划（旧计划/旧任务保留）
                orig = _plan_row(pid)
                req = q("SELECT * FROM requirements WHERE id=?", (orig["requirement_id"],), one=True) or {}
                text = str(data.get("text") or req.get("text") or "").strip()
                if len(text) < 4:
                    raise ValueError("需求至少 4 个字")
                nr = create_requirement(text[:2000])
                np = make_plan(nr["id"], str(data.get("mode") or "auto"))
                np["original_plan_id"] = pid
                np["original_job_id"] = orig.get("job_id") or ""
                np["note"] = "已重新生成计划；旧计划/原任务保留"
                return self.json({"ok": True, "plan": np, "original_plan_id": pid,
                                  "original_job_id": orig.get("job_id") or "",
                                  "original_kept": True})
            return self.fail("未知动作：%s" % action, 404)
        if path.startswith("/api/views/") and path.endswith("/refresh"):
            vid = path[len("/api/views/"):-len("/refresh")].strip("/")
            try:
                res = refresh_view(vid)
            except LookupError as exc:
                return self.fail(str(exc), 404)
            return self.json({"ok": True, "view": res})
        if path in ("/api/planner/config", "/api/planner"):
            cfg_patch = data.get("planner") if isinstance(data.get("planner"), dict) else data
            cfg_patch = dict(cfg_patch or {})
            pid = cfg_patch.get("profile_id")
            if pid not in (None, ""):
                pid = str(pid).strip()
                if not model_profile(pid):
                    raise LookupError("模型接口不存在：%s" % pid)
                cfg_patch["profile_id"] = pid
            save_settings({"planner": cfg_patch})
            return self.json({"ok": True, "planner": planner_config_public()})
        if path == "/api/agents/refresh":
            meta = load_registry(force=True)
            return self.json({"ok": True, "count": meta.get("count"),
                              "categories": _AGENT_META.get("categories", [])})
        if path == "/api/overrides":
            saved = save_overrides(data.get("overrides") or data.get("patch") or {}, delete=data.get("delete") or [])
            load_registry(force=True)
            return self.json({"ok": True, "overrides": saved, "count": len(_AGENTS)})
        if path == "/api/backup":
            dest = store_mod.backup(DB_PATH, BACKUP_DIR, tag=data.get("tag") or "manual")
            if not dest:
                return self.fail("备份失败：数据库文件不存在或不可读", 500)
            return self.json({"ok": True, "path": dest})
        if path == "/api/maintenance/cleanup-legacy-tests":
            apply = data.get("apply", True) not in (False, 0, "0", "false", "no")
            res = cleanup_legacy_test_jobs(apply=apply, tag=str(data.get("tag") or "pre-v204-noise"))
            return self.json(res)
        if path == "/api/maintenance/cleanup":
            # 保留（pinned）任务受保护：进程、运行目录、日志都不动；活动/待审批任务也不动
            keep = protected_job_ids()
            keep |= set(RUNNING.keys())
            for r in q("SELECT id FROM jobs WHERE status IN ('queued','preparing','running','waiting_approval')"):
                keep.add(r["id"])
            apply = bool(data.get("apply")) or bool(data.get("prune_runs"))
            dry_run = not apply
            max_age_days = max(1, min(3650, int(data.get("max_age_days") or 30)))
            now_ts = now()
            cutoff = now_ts - max_age_days * 86400
            res = rt.cleanup_orphans(RUNTIME_DIR, rt.POOL, protected=keep)
            prune = rt.prune_runs(RUN_DIR, protected=keep,
                                  max_age_days=max_age_days,
                                  dry_run=dry_run)
            # 已归档任务：仅非保留、非活动、已归档且早于阈值 -> 可清理候选
            arch_rows = q("SELECT id,name,status,archived_at FROM jobs"
                          " WHERE archived_at IS NOT NULL AND archived_at != ''"
                          " AND status IN ('done','success','failed','stopped','timeout') ORDER BY archived_at")
            arch_candidates, arch_deleted = [], []
            for r in arch_rows:
                if r["id"] in keep:
                    continue
                try:
                    archived_ts = float(r.get("archived_at"))
                except (TypeError, ValueError):
                    try:
                        archived_ts = datetime.fromisoformat(str(r.get("archived_at")).replace("Z", "+00:00")).timestamp()
                    except ValueError:
                        archived_ts = None
                if archived_ts is not None and archived_ts > cutoff:
                    continue
                arch_candidates.append({"id": r["id"], "name": r.get("name"),
                                        "status": r.get("status"), "archived_at": r.get("archived_at")})
                if apply:
                    q("DELETE FROM job_events WHERE job_id=?", (r["id"],))
                    q("DELETE FROM steps WHERE job_id=?", (r["id"],))
                    q("DELETE FROM jobs WHERE id=?", (r["id"],))
                    rdir = os.path.join(RUN_DIR, r["id"])
                    if os.path.isdir(rdir) and _inside_run(rdir, RUN_DIR):
                        shutil.rmtree(rdir, ignore_errors=True)
                    arch_deleted.append(r["id"])
            # 旧产物：data/runs/<job>/*.{md,json,csv,txt} 超龄且非保留任务
            art_candidates, art_deleted = [], []
            if os.path.isdir(RUN_DIR):
                for jid in sorted(os.listdir(RUN_DIR)):
                    if jid in keep:
                        continue
                    jdir = os.path.join(RUN_DIR, jid)
                    if not os.path.isdir(jdir) or not _inside_run(jdir, RUN_DIR):
                        continue
                    for root, _dirs, files in os.walk(jdir):
                        if not _inside_run(root, jdir):
                            continue
                        for fn in files:
                            if os.path.splitext(fn)[1].lower() not in ARTIFACT_EXTS:
                                continue
                            full = os.path.join(root, fn)
                            try:
                                mt = os.path.getmtime(full)
                            except OSError:
                                continue
                            if mt > cutoff:
                                continue
                            rel = os.path.relpath(full, RUN_DIR).replace("\\", "/")
                            art_candidates.append({"path": rel, "age_days": round((now_ts - mt) / 86400, 1)})
                            if apply:
                                try:
                                    os.remove(full)
                                    art_deleted.append(rel)
                                except OSError:
                                    pass
            # 旧日志：data/logs 下超龄文件（永远跳过当前服务标准输出日志）
            log_candidates, log_deleted = [], []
            if os.path.isdir(LOG_DIR):
                active_logs = {"server.out.log", "server.err.log"}
                for fn in sorted(os.listdir(LOG_DIR)):
                    if fn in active_logs:
                        continue
                    full = os.path.join(LOG_DIR, fn)
                    if not os.path.isfile(full):
                        continue
                    try:
                        mt = os.path.getmtime(full)
                    except OSError:
                        continue
                    if mt > cutoff:
                        continue
                    log_candidates.append({"file": fn, "age_days": round((now_ts - mt) / 86400, 1)})
                    if apply:
                        try:
                            os.remove(full)
                            log_deleted.append(fn)
                        except OSError:
                            pass
            return self.json({"ok": True, "cleanup": res, "prune": prune,
                              "dry_run": dry_run,
                              "policy": {"max_age_days": max_age_days,
                                         "protect_statuses": ["queued", "preparing", "running", "waiting_approval", "pinned"],
                                         "apply_requires": "apply=true"},
                              "archived_jobs": {"candidates": arch_candidates, "deleted": arch_deleted},
                              "artifacts": {"candidates": art_candidates, "deleted": art_deleted},
                              "logs": {"candidates": log_candidates, "deleted": log_deleted},
                              "protected": sorted(keep), "ports": rt.POOL.in_use()})
        if path == "/api/credentials/test":
            name = (data.get("name") or data.get("key") or "").strip().upper()
            value = (data.get("value") or "").strip()
            if not name:
                raise ValueError("需要提供凭证名 name")
            if not value:
                value = (load_settings().get("api_keys") or {}).get(name, "")
                if not value:
                    return self.fail("该凭证尚未配置，也没有传入待测值", 400)
            res = sec.test_credential(name, value, probe=bool(data.get("probe", True)))
            return self.json({"ok": True, "name": name, "result": res})
        for suffix in ("/env", "/venv"):
            if path.startswith("/api/agents/") and path.endswith(suffix):
                aid = path[len("/api/agents/"):-len(suffix)].strip("/")
                if not agent_by_id(aid):
                    return self.fail("未知代理：%s" % aid, 404)
                task = start_env_task(aid, created_by=str(data.get("created_by") or "手动"),
                                      is_test=data.get("is_test") if "is_test" in data else None)
                return self.json({"ok": True, "task": task, "venv": task})
        if path == "/api/artifacts/export-dir":
            res = export_artifacts_to_dir(job_id=str(data.get("job_id") or "").strip(),
                                          template_id=str(data.get("template_id") or "").strip(),
                                          kw=str(data.get("kw") or data.get("q") or "").strip())
            return self.json(dict({"ok": True}, **res))
        if path in ("/api/env/tasks/batch",):
            ids = data.get("agent_ids")
            if ids is None:
                ids = data.get("ids")
            it_override = data.get("is_test") if "is_test" in data else None
            res = env_batch_create(ids, created_by=str(data.get("created_by") or (("验收" if it_override else "批量安装"))),
                                   is_test=it_override)
            return self.json(dict({"ok": True}, **res))
        if path == "/api/env/tasks/retry-interrupted":
            return self.json(dict({"ok": True}, **retry_interrupted_env_tasks()))
        if path == "/api/env/tasks/retry-failed":
            return self.json(dict({"ok": True}, **env_retry_failed_tasks()))
        if path in ("/api/env/tasks/archive-test", "/api/env/tasks/clean-test"):
            return self.json(dict({"ok": True}, **env_archive_test_tasks()))
        if path.startswith("/api/env/tasks/"):
            rest = path[len("/api/env/tasks/"):].strip("/")
            tid, _, action = rest.partition("/")
            if tid in ("batch", "retry-interrupted", "retry-failed", "archive-test", "clean-test"):
                return self.fail("未知接口：%s" % path, 404)
            if action == "retry":
                task = retry_env_task(tid)
                return self.json({"ok": True, "task": task})
            if action == "cancel":
                task = cancel_env_task(tid)
                return self.json({"ok": True, "task": task})
            return self.fail("未知动作：%s" % action, 404)
        if path == "/api/jobs":
            job = create_job(data)
            return self.json({"ok": True, "job": job})
        if path.startswith("/api/jobs/"):
            rest = path.split("/api/jobs/", 1)[1]
            jid, _, action = rest.partition("/")
            job = q("SELECT * FROM jobs WHERE id=?", (jid,), one=True)
            if not job:
                return self.fail("任务不存在", 404)
            if action == "approve":
                return self.json(approve_job(jid, data))
            if action == "reject":
                return self.json(reject_job(jid, data))
            if action == "cancel":
                res = cancel_job(jid)
                return self.json(dict(res, job=q("SELECT * FROM jobs WHERE id=?", (jid,), one=True)),
                                 res.pop("code", 200))
            if action == "retry":
                return self.json({"ok": True, "job": retry_job(jid)})
            if action == "fix-env":
                res = fix_env_and_retry_job(jid)
                return self.json(dict({"ok": True}, **res))
            if action in ("retry-env", "retry-preparing"):
                res = retry_preparing_job_env(jid)
                return self.json(dict({"ok": True}, **res))
            if action in ("continue", "continue-preparing"):
                res = continue_preparing_job(jid)
                return self.json(dict({"ok": True}, **res))
            return self.fail("未知动作：%s" % action, 404)
        if path == "/api/prompts":
            pid = uuid.uuid4().hex[:10]
            q("INSERT INTO prompts(id,title,body,tags,created_at) VALUES(?,?,?,?,?)",
              (pid, (data.get("title") or "未命名提示词")[:60], data.get("body") or "",
               data.get("tags") or "", now()))
            return self.json({"ok": True, "id": pid})
        if path == "/api/schedules":
            spec = data.get("spec") or {"steps": data.get("steps") or [], "prompt": data.get("prompt") or ""}
            cron = (data.get("cron") or "").strip()
            nxt = cron_next(cron)
            if not nxt:
                return self.fail("cron 表达式无法解析，示例：0 9 * * 1-5")
            sid = uuid.uuid4().hex[:10]
            catchup = 1 if data.get("catchup", load_settings().get("cron_catchup", True)) else 0
            try:
                retry_max = max(0, min(int(data.get("retry_max") or 0), 5))
                retry_delay = max(5, min(int(data.get("retry_delay_sec") or 60), 3600))
            except (TypeError, ValueError):
                raise ValueError("retry_max / retry_delay_sec 需要是整数")
            q("INSERT INTO schedules(id,name,cron,spec,enabled,last_run,next_run,"
              "next_run_at,last_run_at,run_count,catchup,locked_until,retry_max,retry_delay_sec,"
              "retry_count,consecutive_failures,retry_at,alerted)"
              " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (sid, data.get("name") or "定时任务", cron, json.dumps(spec, ensure_ascii=False), 1,
               None, nxt, nxt, None, 0, catchup, 0, retry_max, retry_delay, 0, 0, 0, 0))
            return self.json({"ok": True, "id": sid, "next_run": nxt, "next_run_at": nxt,
                              "next_run_str": cron_mod.human_next(nxt),
                              "retry_max": retry_max, "retry_delay_sec": retry_delay})
        if path.startswith("/api/schedules/"):
            rest = path.split("/api/schedules/", 1)[1]
            sid, _, action = rest.partition("/")
            sc = q("SELECT * FROM schedules WHERE id=?", (sid,), one=True)
            if not sc:
                return self.fail("定时任务不存在", 404)
            if action == "run-now":
                return self.json({"ok": True, "job": run_schedule_now(sid)})
            if action == "reset-failures":
                return self.json({"ok": True, "schedule": reset_schedule_failures(sid)})
            patch = {}
            if "retry_max" in data:
                patch["retry_max"] = max(0, min(int(data["retry_max"]), 5))
            if "retry_delay_sec" in data:
                patch["retry_delay_sec"] = max(5, min(int(data["retry_delay_sec"]), 3600))
            if "enabled" in data:
                patch["enabled"] = 1 if data.get("enabled") else 0
            if "cron" in data:
                nxt = cron_next((data.get("cron") or "").strip())
                if not nxt:
                    return self.fail("cron 表达式无法解析", 400)
                patch["cron"] = data["cron"].strip()
                patch["next_run_at"] = nxt
                patch["next_run"] = nxt
            if "catchup" in data:
                patch["catchup"] = 1 if data["catchup"] else 0
            if patch:
                sets = ", ".join("%s=?" % k for k in patch)
                q("UPDATE schedules SET %s WHERE id=?" % sets, tuple(patch.values()) + (sid,))
            return self.json({"ok": True, "schedule": q("SELECT * FROM schedules WHERE id=?", (sid,), one=True)})
        if path == "/api/model-profiles":
            return self.json({"ok": True, "profile": create_model_profile(data)})
        if path.startswith("/api/model-profiles/") and path.endswith("/test"):
            pid = path[len("/api/model-profiles/"):-len("/test")].strip("/")
            probe = data.get("probe") is not False
            res = test_model_profile(pid, probe=probe)
            # 外层 ok 只表示“接口调用成功”；连通性看 reachable / error_type
            return self.json({"ok": True, "id": pid, "reachable": bool(res.get("ok")),
                              "error_type": res.get("error_type"), "message": res.get("message"),
                              "latency_ms": res.get("latency_ms"), "status": res.get("status", 0),
                              "result": res})
        if path.startswith("/api/model-profiles/") and path.endswith("/default"):
            pid = path[len("/api/model-profiles/"):-len("/default")].strip("/")
            return self.json({"ok": True, "profile": set_default_model_profile(pid)})
        if path == "/api/credential-defs":
            return self.json({"ok": True, "def": create_credential_def(data)})
        if path == "/api/credentials":
            cat = save_credentials(data.get("values") or {}, data.get("remove") or [])
            return self.json({"ok": True, "credentials": cat,
                              "settings": public_settings(load_settings())})
        if path == "/api/settings":
            res = save_settings(data)
            scale_workers()
            return self.json({"ok": True, "settings": public_settings(res), "workers": _workers})
        if path == "/api/env/install":
            task = start_env_install(data.get("pkg") or "")
            return self.json({"ok": True, "task": {k: task[k] for k in ("id", "pkg", "status")}})
        if path == "/api/open":
            url = data.get("url") or ""
            if data.get("path"):
                p = data["path"]
                if os.name == "nt":
                    os.startfile(p)  # noqa: S606
                else:
                    subprocess.Popen(["xdg-open", p])
                return self.json({"ok": True})
            if url.startswith("http"):
                webbrowser.open(url)
                return self.json({"ok": True})
            return self.fail("无效地址")
        return self.fail("未知接口：%s" % path, 404)

    def api_delete(self, path: str, qs: dict | None = None):
        qs = qs or {}
        if path.startswith("/api/workflows/"):
            wid = path[len("/api/workflows/"):].strip("/")
            if "/" in wid:
                return self.fail("未知接口：%s" % path, 404)
            return self.json({"ok": True, "deleted": delete_workflow(wid)})
        if path.startswith("/api/model-profiles/"):
            pid = path[len("/api/model-profiles/"):].strip("/")
            if "/" in pid:
                return self.fail("未知接口：%s" % path, 404)
            return self.json({"ok": True, "deleted": delete_model_profile(pid)})
        if path.startswith("/api/credential-defs/"):
            name = path[len("/api/credential-defs/"):].strip("/")
            if "/" in name:
                return self.fail("未知接口：%s" % path, 404)
            force = (qs.get("force") or [""])[0] in ("1", "true", "yes")
            return self.json({"ok": True, "deleted": delete_credential_def(name, force=force)})
        if path.startswith("/api/custom-agents/"):
            cid = path.split("/api/custom-agents/", 1)[1].strip("/")
            if "/" in cid:
                return self.fail("未知接口：%s" % path, 404)
            res = delete_custom_agent(cid)
            reload_agents()
            return self.json({"ok": True, "deleted": res})
        if path.startswith("/api/prompts/"):
            q("DELETE FROM prompts WHERE id=?", (path.rsplit("/", 1)[1],))
            return self.json({"ok": True})
        if path.startswith("/api/schedules/"):
            q("DELETE FROM schedules WHERE id=?", (path.rsplit("/", 1)[1],))
            return self.json({"ok": True})
        return self.fail("未知接口：%s" % path, 404)


def main() -> None:
    ap = argparse.ArgumentParser(description="Agent Dock（代理坞）")
    ap.add_argument("--port", type=int, default=8720)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    ensure_dirs()
    try:
        mig = migrate_plaintext_keys()
        if mig.get("migrated"):
            print("[凭证] 已把 %d 个明文 Key 加密回写（备份：%s）" % (mig["migrated"], mig.get("backup")))
    except sec.SecurityError as exc:
        print("\n[凭证] 启动中止：%s\n" % exc, file=sys.stderr)
        raise SystemExit(2)
    secrets_now()
    db()
    if _MIGRATION_INFO.get("added"):
        print("[存储] 迁移补列 %d 个：%s" % (len(_MIGRATION_INFO["added"]), "、".join(_MIGRATION_INFO["added"])))
    if _MIGRATION_INFO.get("backups"):
        print("[存储] 迁移前备份：%s" % _MIGRATION_INFO["backups"][-1])
    meta = load_registry()
    print("代理注册表：%d 个代理 / %d 个分类" % (len(_AGENTS), len(_AGENT_META.get("categories", []))))
    try:
        legacy = ensure_legacy_profile()
        if legacy.get("created"):
            print("[模型接口] 已把旧版 planner 配置迁移成 legacy profile")
    except Exception as exc:
        print("[模型接口] 旧配置迁移跳过：%s" % exc, file=sys.stderr)
    ensure_workers()
    threading.Thread(target=scheduler_loop, daemon=True, name="hub-scheduler").start()

    port = args.port
    for attempt in range(20):
        try:
            httpd = ThreadingHTTPServer((args.host, port), Handler)
            break
        except OSError:
            port += 1
    else:
        raise SystemExit("端口不可用")
    url = "http://%s:%d" % ("127.0.0.1" if args.host in ("0.0.0.0", "") else args.host, port)
    print("Agent Dock 已启动：%s" % url)
    print("按 Ctrl+C 停止")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
        httpd.server_close()


if __name__ == "__main__":
    main()
