# -*- coding: utf-8 -*-
"""存储层：SQLite 连接、WAL、busy_timeout、幂等迁移、迁移前备份、事件表。

迁移原则：
* 只用 `CREATE TABLE IF NOT EXISTS` / `ALTER TABLE ADD COLUMN`（先查 PRAGMA），
  任何一次启动都可以安全重复执行；
* 版本号提升前先备份 `hub.db` 到 `data/backup/`，备份失败则不迁移；
* 所有变更记录在 `schema_version` 表，便于排障。
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import time

SCHEMA_VERSION = 16

BASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY,
    name TEXT,
    status TEXT,
    priority INTEGER DEFAULT 5,
    created_at REAL,
    started_at REAL,
    ended_at REAL,
    prompt TEXT,
    timeout INTEGER,
    error TEXT,
    created_by TEXT,
    pinned INTEGER NOT NULL DEFAULT 0,
    pinned_at TEXT,
    archived_at TEXT,
    is_test INTEGER NOT NULL DEFAULT 0,
    waiting_env_agent_id TEXT,
    preparing_at REAL
);
CREATE TABLE IF NOT EXISTS steps(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT,
    idx INTEGER,
    agent_id TEXT,
    agent_name TEXT,
    mode TEXT,
    status TEXT,
    exit_code INTEGER,
    started_at REAL,
    ended_at REAL,
    log_path TEXT,
    port INTEGER,
    url TEXT,
    output TEXT,
    error TEXT
);
CREATE TABLE IF NOT EXISTS schedules(
    id TEXT PRIMARY KEY,
    name TEXT,
    cron TEXT,
    spec TEXT,
    enabled INTEGER DEFAULT 1,
    last_run REAL,
    next_run REAL
);
CREATE TABLE IF NOT EXISTS prompts(
    id TEXT PRIMARY KEY,
    title TEXT,
    body TEXT,
    tags TEXT,
    created_at REAL
);
CREATE INDEX IF NOT EXISTS idx_steps_job ON steps(job_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS schema_version(
    version INTEGER PRIMARY KEY,
    applied_at REAL
);
CREATE TABLE IF NOT EXISTS job_events(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT,
    step_idx INTEGER,
    at REAL,
    kind TEXT,
    message TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_job ON job_events(job_id);
CREATE TABLE IF NOT EXISTS requirements(
    id TEXT PRIMARY KEY,
    text TEXT,
    status TEXT DEFAULT 'draft',
    created_at REAL,
    updated_at REAL
);
CREATE TABLE IF NOT EXISTS plans(
    id TEXT PRIMARY KEY,
    requirement_id TEXT,
    source TEXT,
    model TEXT,
    schema_version INTEGER DEFAULT 1,
    status TEXT DEFAULT 'draft',
    confidence REAL DEFAULT 0,
    payload_json TEXT,
    created_at REAL,
    confirmed_at REAL,
    rejected_at REAL
);
CREATE TABLE IF NOT EXISTS views(
    view_id TEXT PRIMARY KEY,
    agent_id TEXT,
    type TEXT,
    title TEXT,
    data_source TEXT,
    query_json TEXT,
    refresh_json TEXT,
    permissions_json TEXT,
    fallback_text TEXT,
    enabled INTEGER DEFAULT 1,
    created_at REAL
);
CREATE TABLE IF NOT EXISTS view_snapshots(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    view_id TEXT,
    job_id TEXT,
    generated_at REAL,
    status TEXT,
    payload_json TEXT
);
CREATE TABLE IF NOT EXISTS decision_events(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requirement_id TEXT,
    plan_id TEXT,
    job_id TEXT,
    at REAL,
    kind TEXT,
    actor TEXT,
    payload_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_decision_req ON decision_events(requirement_id);
CREATE INDEX IF NOT EXISTS idx_decision_plan ON decision_events(plan_id);
CREATE INDEX IF NOT EXISTS idx_snap_view ON view_snapshots(view_id);
CREATE TABLE IF NOT EXISTS custom_agents(
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description_zh TEXT DEFAULT '',
    tags_json TEXT DEFAULT '[]',
    category TEXT DEFAULT '自定义',
    root_dir TEXT NOT NULL,
    entry TEXT NOT NULL,
    kind TEXT NOT NULL,
    env_required_json TEXT DEFAULT '[]',
    env_optional_json TEXT DEFAULT '[]',
    timeout_sec INTEGER DEFAULT 300,
    unattended INTEGER DEFAULT 0,
    side_effect TEXT DEFAULT 'local_write',
    enabled INTEGER DEFAULT 1,
    acknowledged INTEGER DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_profiles(
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    provider TEXT NOT NULL,
    base_url TEXT NOT NULL,
    model TEXT NOT NULL,
    credential_env TEXT DEFAULT '',
    timeout_sec INTEGER DEFAULT 30,
    temperature REAL DEFAULT 0.2,
    max_tokens INTEGER DEFAULT 0,
    rate_limit_per_hour INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    is_default INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS credential_defs(
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    agents_json TEXT DEFAULT '[]',
    note TEXT DEFAULT '',
    is_custom INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS planner_call_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id TEXT NOT NULL,
    at REAL NOT NULL,
    ok INTEGER DEFAULT 0,
    error_type TEXT DEFAULT ''
);

-- v11：代理独立环境安装任务（可排队、可取消、可重试、重启可恢复）
CREATE TABLE IF NOT EXISTS env_tasks(
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    status TEXT DEFAULT 'queued',
    stage TEXT DEFAULT 'queued',
    progress_current INTEGER DEFAULT 0,
    progress_total INTEGER DEFAULT 0,
    log_path TEXT DEFAULT '',
    pid INTEGER,
    error_type TEXT DEFAULT '',
    error_message TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at REAL,
    started_at REAL,
    finished_at REAL,
    retry_of TEXT,
    batch_id TEXT,
    is_test INTEGER NOT NULL DEFAULT 0,
    archived_at REAL,
    progress_detail TEXT DEFAULT ''
);

-- v12：工作流模板（用户自定义；内置模板随代码在 builtins/workflows/*.json）
CREATE TABLE IF NOT EXISTS workflow_templates(
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT DEFAULT '通用',
    description TEXT DEFAULT '',
    tags_json TEXT DEFAULT '[]',
    inputs_json TEXT DEFAULT '[]',
    steps_json TEXT DEFAULT '[]',
    required_credentials_json TEXT DEFAULT '[]',
    env_hint TEXT DEFAULT '',
    risk_notes_json TEXT DEFAULT '[]',
    outputs_json TEXT DEFAULT '[]',
    schedule_hint TEXT DEFAULT '',
    enabled INTEGER DEFAULT 1,
    created_at REAL,
    updated_at REAL
);
"""

# v7/v8/v9/v10 的索引必须等列/表补完再建（老库先 ALTER 再 CREATE INDEX）
POST_SCHEMA = """
CREATE INDEX IF NOT EXISTS idx_jobs_pinned ON jobs(pinned);
CREATE INDEX IF NOT EXISTS idx_jobs_archived ON jobs(archived_at);
CREATE INDEX IF NOT EXISTS idx_custom_agents_enabled ON custom_agents(enabled);
CREATE INDEX IF NOT EXISTS idx_model_profiles_default ON model_profiles(is_default);
CREATE INDEX IF NOT EXISTS idx_model_profiles_enabled ON model_profiles(enabled);
CREATE INDEX IF NOT EXISTS idx_planner_calls_window ON planner_call_log(profile_id, at);
CREATE INDEX IF NOT EXISTS idx_env_tasks_agent ON env_tasks(agent_id);
CREATE INDEX IF NOT EXISTS idx_env_tasks_status ON env_tasks(status);
CREATE INDEX IF NOT EXISTS idx_env_tasks_created ON env_tasks(created_at);
CREATE INDEX IF NOT EXISTS idx_workflow_templates_category ON workflow_templates(category);
"""

# 每次启动补齐缺失列（幂等）
COLUMNS = {
    "jobs": {
        "error_type": "TEXT",
        "error_message": "TEXT",
        "cancel_requested": "INTEGER DEFAULT 0",
        "parent_job_id": "TEXT",
        "finished_at": "REAL",
        "retry_of": "TEXT",
        "schedule_id": "TEXT",
        "plan_id": "TEXT",
        # v7：任务工作区（保留 / 归档）
        "pinned": "INTEGER NOT NULL DEFAULT 0",
        "pinned_at": "TEXT",
        "archived_at": "TEXT",
        # v11：自动准备环境 / 缺包补建后自动重跑
        "env_task_id": "TEXT",
        "retry_env_task": "TEXT",
        # v12：工作流模板实例来源
        "template_id": "TEXT DEFAULT ''",
        "batch_id": "TEXT DEFAULT ''",
        # v13：模板实例化输入，供变量管道解析
        "inputs_json": "TEXT DEFAULT '{}'",
        # v15：测试/验收任务标记（前端默认隐藏，不靠名称正则）
        "is_test": "INTEGER NOT NULL DEFAULT 0",
        # v16：preparing 等待环境闭环（等待代理 / 进入 preparing 时间）
        "waiting_env_agent_id": "TEXT",
        "preparing_at": "REAL",
    },
    "env_tasks": {
        # v16：环境任务噪音统一 is_test / 软归档 / 进度摘要
        "is_test": "INTEGER NOT NULL DEFAULT 0",
        "archived_at": "REAL",
        "progress_detail": "TEXT DEFAULT ''",
    },
    "steps": {
        "error_type": "TEXT",
        "error_message": "TEXT",
        "pid": "INTEGER",
        "prompt": "TEXT",
        "agent_python": "TEXT",
        "artifact_path": "TEXT",
        "role_id": "TEXT",
        # v12：内置动作步骤
        "step_type": "TEXT DEFAULT 'agent'",
        "action": "TEXT DEFAULT ''",
        "action_args_json": "TEXT DEFAULT '{}'",
        "timeout_sec": "INTEGER",
        # v13：人工审批关卡与步骤别名
        "alias": "TEXT DEFAULT ''",
        "pause_for_approval": "INTEGER DEFAULT 0",
        "approved_at": "REAL",
        "approval_note": "TEXT DEFAULT ''",
        # v14：步骤依赖（DAG / 时间线）
        "depends_on_json": "TEXT DEFAULT '[]'",
    },
    "schedules": {
        "last_status": "TEXT",
        "last_error": "TEXT",
        "run_count": "INTEGER DEFAULT 0",
        "locked_until": "REAL",
        "catchup": "INTEGER DEFAULT 1",
        "next_run_at": "REAL",
        "last_run_at": "REAL",
        "last_job_id": "TEXT",
        "missed": "INTEGER DEFAULT 0",
        "retry_max": "INTEGER DEFAULT 0",
        "retry_delay_sec": "INTEGER DEFAULT 60",
        "retry_count": "INTEGER DEFAULT 0",
        "consecutive_failures": "INTEGER DEFAULT 0",
        "retry_at": "REAL DEFAULT 0",
        "alerted": "INTEGER DEFAULT 0",
    },
}


def connect(db_path: str, verbose: bool = False) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=15)
    conn.row_factory = sqlite3.Row
    for pragma in ("PRAGMA journal_mode=WAL", "PRAGMA synchronous=NORMAL",
                   "PRAGMA busy_timeout=5000", "PRAGMA foreign_keys=ON"):
        try:
            conn.execute(pragma)
        except sqlite3.Error:
            pass
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()}


def current_version(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT MAX(version) v FROM schema_version").fetchone()
        return int(row[0] or 0) if row else 0
    except sqlite3.Error:
        return 0


def backup(db_path: str, backup_dir: str, tag: str = "") -> str | None:
    """在线备份（sqlite backup API），返回备份路径；库文件不存在时返回 None。"""
    if not os.path.isfile(db_path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    name = "hub-%s%s.db" % (time.strftime("%Y%m%d-%H%M%S"), ("-" + tag) if tag else "")
    dest = os.path.join(backup_dir, name)
    try:
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(dest)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        return dest
    except sqlite3.Error:
        try:
            shutil.copy2(db_path, dest)
            return dest
        except OSError:
            return None


def migrate(db_path: str, backup_dir: str | None = None) -> dict:
    """建表 + 补列 + 记录版本。返回 {from, to, backed_up, added:[...]}"""
    conn = connect(db_path)
    before = current_version(conn)
    needs_work = before < SCHEMA_VERSION
    backups = []
    if needs_work and backup_dir:
        path = backup(db_path, backup_dir, tag="pre-v%d" % SCHEMA_VERSION)
        if path:
            backups.append(path)
    added = []
    try:
        conn.executescript(BASE_SCHEMA)
        for table, cols in COLUMNS.items():
            have = _columns(conn, table)
            for col, decl in cols.items():
                if col not in have:
                    conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, decl))
                    added.append("%s.%s" % (table, col))
        conn.executescript(POST_SCHEMA)
        # 老库把 ended_at 回填到 finished_at，老定时任务补 next_run_at
        conn.execute("UPDATE jobs SET finished_at=ended_at WHERE finished_at IS NULL AND ended_at IS NOT NULL")
        conn.execute("UPDATE jobs SET error_message=error WHERE error_message IS NULL AND error IS NOT NULL")
        conn.execute("UPDATE schedules SET next_run_at=next_run WHERE next_run_at IS NULL AND next_run IS NOT NULL")
        conn.execute("UPDATE schedules SET last_run_at=last_run WHERE last_run_at IS NULL AND last_run IS NOT NULL")
        # v15：历史成功环境任务补写 finished_at（旧 5ebb0f242a38 等成功记录收尾为空）
        conn.execute("UPDATE env_tasks SET finished_at=COALESCE(finished_at, started_at, created_at)"
                     " WHERE status='success' AND finished_at IS NULL")
        if current_version(conn) < SCHEMA_VERSION:
            conn.execute("INSERT OR REPLACE INTO schema_version(version, applied_at) VALUES(?,?)",
                         (SCHEMA_VERSION, time.time()))
        conn.commit()
    finally:
        conn.close()
    return {"from": before, "to": SCHEMA_VERSION, "backups": backups, "added": added}
