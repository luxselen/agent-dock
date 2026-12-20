# 04 · 数据模型（Data Models）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 版本口径 | 基线 v1.5.1（HEAD `53a48f0`）→ P6-6 v1.5.2 → P6-8 v1.5.3 → v1.5.4 → v1.5.5 → v1.6.0 → v1.7.0 → v1.8.0；schema `13`（新增 `workflow_templates`，`steps` 增内置动作列，`jobs` 增 `template_id`/`batch_id`） |
| 生成时间 | 2026-12-16 |
| 覆盖范围 | `hubkit/store.py` 全部 DDL、增量列、索引、迁移与备份；各表读写点（建单/执行/定时/计划/视图/凭证）；`data/hub.db` 只读计数 |
| 未覆盖项 | 线上库历史脏数据分布（仅计数/状态抽样，未逐表校验）；`data/settings.json` 与 `overrides.json` 的完整 JSON 结构（文件配置，不属数据库） |
| 证据级别 | **高**（DDL 与迁移逐行核对，字段来自源码定义 + 只读计数） |

---

## 1. 存储概览

| 项 | 内容 | 证据 |
| --- | --- | --- |
| 引擎 | SQLite 单文件 `data/hub.db` | `[hub.py:60]` |
| 连接 | 单连接（进程级），`check_same_thread=False`，`timeout=15` | `[hubkit/store.py:250-252]` |
| PRAGMA | `journal_mode=WAL`、`synchronous=NORMAL`、`busy_timeout=5000`、`foreign_keys=ON` | `[hubkit/store.py:254-259]` |
| 并发 | 所有 SQL 经 `q()`，用全局 `threading.RLock` 串行化并自动 commit | `[hub.py:99-100]`、`[hub.py:132-139]` |
| 版本表 | `schema_version(version, applied_at)`，历史行保留（当前库可见 4→10 共 7 行） | `[hubkit/store.py:71-74]`、`[hubkit/store.py:323-325]` |
| 当前版本 | `SCHEMA_VERSION = 10` | `[hubkit/store.py:17]` |
| 入 Git 策略 | `data/` 整体忽略，仅白名单放行 `descriptions_zh.json`、`overrides.json`、`custom_agents/demo/`；库文件不入库 | `.gitignore:3-25` 实测 |

## 2. 实体清单（15 张表）

| # | 表 | 语义 | 主要写入方 | 主要读取方 |
| --- | --- | --- | --- | --- |
| 1 | `jobs` | 任务主表（一任务一行） | `create_job` / `set_job_status` / `update_job` | 总览、列表、报告、工作区 |
| 2 | `steps` | 任务步骤（一任务 N 步） | `create_job` / `run_step` / `set_step_status` | 工作区、日志、报告 |
| 3 | `schedules` | 定时定义与运行记账 | `POST /api/schedules` / `cron.tick` / `schedule_after_job` | 定时页、总览、视图 |
| 4 | `prompts` | 用户自建提示词 | `POST /api/prompts` | 提示词页 |
| 5 | `schema_version` | 迁移版本历史 | `store.migrate` | `/api/health` |
| 6 | `job_events` | 任务事件流（创建/步骤/取消/定时） | `log_event` | 工作区、事件接口 |
| 7 | `requirements` | 原始需求文本与状态 | `create_requirement` / 计划流转 | 编排页 |
| 8 | `plans` | PM 计划（payload JSON） | `make_plan` / `confirm_plan` / `reject_plan` | 编排页、校验 |
| 9 | `views` | 只读视图定义 | `ensure_views`（仅首次播种） | 治理视图页、总览 |
| 10 | `view_snapshots` | 视图快照（含 payload） | `refresh_view` | 视图渲染 |
| 11 | `decision_events` | 决策复盘事件 | `log_decision` | 编排页「决策事件」 |
| 12 | `custom_agents` | 用户登记的自定义代理 | 自定义代理 CRUD | 注册表合并、agent 列表 |
| 13 | `model_profiles` | 模型接口（多套 API） | 模型接口 CRUD | 规划器、设置页 |
| 14 | `credential_defs` | 自定义凭证定义（只存键名） | 凭证定义 CRUD | 凭证页 |
| 15 | `planner_call_log` | 规划调用日志（限流计数） | `planner_rate_commit` | 限流检查、接口展示 |

依据：`[hubkit/store.py:19-192]`。

> **注意**：凭证**值**不在数据库里，而在 `data/settings.json`（DPAPI 密文）。`credential_defs` 与 `custom_agents.env_required_json` 只存键名。`[hub.py:205-244]`、`[hub.py:628-646]`

## 3. 字段表（核心表）

### 3.1 `jobs`

| 字段 | 类型 | 约束/默认 | 敏感 | 全局影响 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | PK | 否 | 是 | `uuid4().hex[:12]` `[hub.py:2366]` |
| `name` | TEXT | — | 否 | 否 | 最长 120 `[hub.py:2359-2362]` |
| `status` | TEXT | — | 否 | **是** | 合法值 `queued/preparing/running/success/failed/stopped/timeout/canceled` `[hub.py:1795]` |
| `priority` | INTEGER | 默认 5 | 否 | 是 | 队列排序键 `[hub.py:2378]`、`[hub.py:2401]` |
| `created_at` | REAL | — | 否 | 是 | 报告/概览/7 天统计均按它分桶 `[hubkit/reports.py:93-136]` |
| `started_at` / `ended_at` / `finished_at` | REAL | — | 否 | 否 | 终态自动补 `finished_at` `[hub.py:1884-1900]` |
| `prompt` | TEXT | — | **可能含用户输入** | 否 | 会写进 `task.md` 与子进程 stdin |
| `timeout` | INTEGER | — | 否 | 是 | 秒；缺省取步骤/代理/全局 |
| `error` / `error_message` / `error_type` | TEXT | — | 否 | 是 | `error_type` 用于失败归因统计 |
| `created_by` | TEXT | 默认「本机」 | 否 | 否 | 来源标记（本机/重跑/定时调度/编排确认） |
| `pinned` / `pinned_at` | INTEGER/TEXT | 默认 0 | 否 | **是** | 保留任务受清理保护 `[hubkit/runtime.py:193-223]` |
| `archived_at` | TEXT | — | 否 | **是** | 软隐藏；`archived=exclude` 默认过滤 `[hub.py:4076-4079]` |
| `cancel_requested` | INTEGER | 默认 0 | 否 | 是 | 取消位 `[hub.py:2249]` |
| `parent_job_id` / `retry_of` | TEXT | — | 否 | 否 | 链式来源 / 重跑来源 |
| `schedule_id` / `plan_id` | TEXT | — | 否 | 否 | 反查定时与计划 |

### 3.2 `steps`

| 字段 | 类型 | 约束/默认 | 敏感 | 全局影响 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | PK AUTOINCREMENT | 否 | 否 | 无 `UNIQUE(job_id,idx)` |
| `job_id` | TEXT | 索引 `idx_steps_job` | 否 | 是 | 无外键约束 |
| `idx` | INTEGER | — | 否 | 是 | 从 0 开始 |
| `agent_id` / `agent_name` | TEXT | — | 否 | 否 | 代理名冗余，防注册表变更后失真 |
| `mode` | TEXT | — | 否 | 是 | `run` / `serve` |
| `status` | TEXT | — | 否 | **是** | 含 `skipped/stopped/pending` 等 `[hubkit/reports.py:14-18]` |
| `log_path` | TEXT | — | 否 | 否 | `data/logs/<job8>-<idx>.log` |
| `port` / `url` | INTEGER/TEXT | — | 否 | 否 | 服务型步骤的就绪地址 |
| `output` | TEXT | — | **可能含业务数据** | 否 | 只存日志尾部（≤6000 字符） `[hub.py:2123]`、`[hub.py:2146-2147]` |
| `error` / `error_type` / `error_message` | TEXT | — | 否 | 是 | 诊断规则产出 `[hub.py:1920-1938]` |
| `artifact_path` | TEXT | — | 否 | 否 | 产物文件路径 `[hub.py:2142-2145]` |
| `pid` / `agent_python` | INTEGER/TEXT | — | 否 | 否 | 运行时可观测性 |
| `prompt` / `role_id` | TEXT | — | 否 | 否 | 步骤级提示词与角色 |

### 3.3 `schedules`

| 字段 | 类型 | 约束/默认 | 敏感 | 全局影响 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | PK | 否 | 否 | `uuid4().hex[:10]` |
| `name` / `cron` | TEXT | — | 否 | 是 | cron 5 段 + 别名 |
| `spec` | TEXT | JSON | **可能含提示词** | 是 | `{steps,prompt,timeout}` `[hub.py:4332]` |
| `enabled` | INTEGER | 默认 1 | 否 | **是** | 停用即不参与 tick |
| `next_run` / `next_run_at` | REAL | — | 否 | **是** | 双字段并存（新旧），迁移回填 `[hubkit/store.py:321]` |
| `last_run` / `last_run_at` | REAL | — | 否 | 否 | 同上 |
| `locked_until` | REAL | — | 否 | **是** | 单实例锁，默认锁 120s `[hubkit/cron.py:103-125]` |
| `catchup` | INTEGER | 默认 1 | 否 | 是 | 补跑开关；迟到 >1h 不补 `[hubkit/cron.py:97-98]` |
| `run_count` / `missed` | INTEGER | 默认 0 | 否 | 否 | 运行计数 / 是否补跑 |
| `retry_max` / `retry_delay_sec` | INTEGER | 0 / 60 | 否 | 是 | 夹在 0–5 与 5–3600 `[hub.py:4339-4343]` |
| `retry_count` / `consecutive_failures` | INTEGER | 默认 0 | 否 | 是 | 重试与告警判定 |
| `retry_at` | REAL | 默认 0 | 否 | **是** | >0 表示待重试 |
| `alerted` | INTEGER | 默认 0 | 否 | 是 | 连续失败 ≥3 置 1 并写告警日志 `[hub.py:2919-2922]` |
| `last_job_id` / `last_status` / `last_error` | TEXT | — | 否 | 否 | 最近一次结果回填 |

### 3.4 `plans` / `requirements`

| 表 | 字段 | 类型 | 备注 |
| --- | --- | --- | --- |
| `requirements` | `id`(PK)、`text`、`status`(默认 draft)、`created_at`、`updated_at` | TEXT/REAL | `text` 是用户原始需求，属潜在敏感文本 |
| `plans` | `id`(PK)、`requirement_id`、`source`(rule/model)、`model`、`schema_version`(默认 1)、`status`(draft/confirmed/rejected)、`confidence`、`payload_json`、`created_at`、`confirmed_at`、`rejected_at` | TEXT/REAL | `payload_json` 落库前经 `redact` `[hub.py:3210-3213]` |

`plans.schema_version` 是**计划结构版本**（`planner.SCHEMA_VERSION = 1`），与数据库 `schema_version=10` 是两套概念，勿混。`[hubkit/planner.py:20]`

### 3.5 `custom_agents`

| 字段 | 类型 | 约束/默认 | 敏感 | 全局影响 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `id` | TEXT | PK | 否 | 是 | `custom-<sha1(name\|root\|entry)[:8]>`，冲突加 `-N` `[hub.py:682-691]` |
| `name` | TEXT | NOT NULL | 否 | 否 | — |
| `description_zh` | TEXT | 默认 '' | 否 | 否 | 卡片中文说明 |
| `tags_json` | TEXT | 默认 '[]' | 否 | 否 | JSON 数组 |
| `category` | TEXT | 默认 '自定义' | 否 | 否 | — |
| `root_dir` | TEXT | NOT NULL | 否 | 是 | 必须是允许根（仓库根或 `data/custom_agents`）`[hub.py:591-605]` |
| `entry` | TEXT | NOT NULL | 否 | 是 | 相对路径，禁 `..`/绝对路径 `[hub.py:608-625]` |
| `kind` | TEXT | NOT NULL | 否 | **是** | 决定可执行形态 |
| `env_required_json` / `env_optional_json` | TEXT | 默认 '[]' | 否 | 是 | 只存键名，带值即拒 `[hub.py:628-646]` |
| `timeout_sec` | INTEGER | 默认 300 | 否 | 是 | 夹在 10–7200 `[hub.py:565-566]` |
| `unattended` / `side_effect` | INTEGER/TEXT | 0 / local_write | 否 | 是 | 影响规划风险与召回打分 |
| `enabled` / `acknowledged` | INTEGER | 1 / 0 | 否 | **是** | 未确认/禁用不可调度 `[hub.py:428-442]` |

### 3.6 `model_profiles` / `credential_defs` / `planner_call_log`

| 表 | 字段 | 类型 | 默认 | 备注 |
| --- | --- | --- | --- | --- |
| `model_profiles` | `id`(PK)、`name`、`provider`、`base_url`、`model`、`credential_env`、`timeout_sec`、`temperature`、`max_tokens`、`rate_limit_per_hour`、`enabled`、`is_default`、`created_at`、`updated_at` | TEXT/INT/REAL | 30 / 0.2 / 0 / 0 / 1 / 0 | `rate_limit_per_hour=0` 表示不限 `[hubkit/store.py:159-174]` |
| `credential_defs` | `name`(PK)、`kind`、`agents_json`、`note`、`is_custom`、`created_at`、`updated_at` | TEXT/INT | 1 | 只存键名与关联代理，不存值 `[hubkit/store.py:176-184]` |
| `planner_call_log` | `id`(PK AUTOINCREMENT)、`profile_id`、`at`、`ok`、`error_type` | INT/REAL/TEXT | 0 / '' | 每次真实请求一行；写时清 24h 前数据 `[hubkit/store.py:186-192]`、`[hub.py:3121-3132]` |

### 3.7 其余表简表

| 表 | 关键字段 | 说明 |
| --- | --- | --- |
| `job_events` | `id`、`job_id`、`step_idx`、`at`、`kind`、`message` | 事件种类含 `job.created/step.start/step.success/step.kill/job.cancel/schedule.retry_plan` 等 `[hub.py:1985-2251]` |
| `views` | `view_id`(PK)、`agent_id`、`type`、`title`、`data_source`、`query_json`、`refresh_json`、`permissions_json`、`fallback_text`、`enabled`、`created_at` | 默认 8 张，只播种一次不覆盖用户改动 `[hub.py:3314-3323]` |
| `view_snapshots` | `id`、`view_id`、`job_id`、`generated_at`、`status`、`payload_json` | 每次刷新一行；列表取最新一条 `[hub.py:3336-3338]` |
| `decision_events` | `id`、`requirement_id`、`plan_id`、`job_id`、`at`、`kind`、`actor`、`payload_json` | 种类：`recall/degraded/pm_plan/human_modified/validation_failed/confirmed/rejected/view_refresh` 等 `[hub.py:3001-3030]` |
| `prompts` | `id`(PK)、`title`、`body`、`tags`、`created_at` | 用户自建提示词，与外部提示词库是两套来源 |

## 4. 关系图（逻辑关系，物理无外键）

```mermaid
erDiagram
    REQUIREMENTS ||--o{ PLANS : "1 需求 N 计划"
    PLANS ||--o| JOBS : "确认后建 1 任务"
    SCHEDULES ||--o{ JOBS : "定时/重试产生任务"
    JOBS ||--|{ STEPS : "1 任务 N 步"
    JOBS ||--o{ JOB_EVENTS : "事件流"
    JOBS ||--o{ VIEW_SNAPSHOTS : "视图刷新任务"
    VIEWS ||--o{ VIEW_SNAPSHOTS : "1 视图 N 快照"
    JOBS ||--o{ JOBS : "retry_of / parent_job_id"
    REQUIREMENTS ||--o{ DECISION_EVENTS : "决策复盘"
    PLANS ||--o{ DECISION_EVENTS : "决策复盘"
    MODEL_PROFILES ||--o{ PLANNER_CALL_LOG : "限流计数"
    CUSTOM_AGENTS }o--|| STEPS : "按 agent_id 逻辑关联"
```

> 图中 `CUSTOM_AGENTS → STEPS` 只是 `agent_id` 字符串关联；数据库层面**没有任何 FOREIGN KEY 声明**，即使连接开了 `PRAGMA foreign_keys=ON` 也不会生效。`[hubkit/store.py:19-192]`、`[hubkit/store.py:254-255]`

## 5. 索引

| 索引 | 表(字段) | 建立时机 | 用途 | 证据 |
| --- | --- | --- | --- | --- |
| `idx_steps_job` | `steps(job_id)` | BASE_SCHEMA | 按任务取步骤 | `[hubkit/store.py:69]` |
| `idx_jobs_status` | `jobs(status)` | BASE_SCHEMA | 状态聚合 | `[hubkit/store.py:70]` |
| `idx_events_job` | `job_events(job_id)` | BASE_SCHEMA | 任务事件 | `[hubkit/store.py:83]` |
| `idx_decision_req` | `decision_events(requirement_id)` | BASE_SCHEMA | 需求复盘 | `[hubkit/store.py:135]` |
| `idx_decision_plan` | `decision_events(plan_id)` | BASE_SCHEMA | 计划复盘 | `[hubkit/store.py:136]` |
| `idx_snap_view` | `view_snapshots(view_id)` | BASE_SCHEMA | 取最新快照 | `[hubkit/store.py:137]` |
| `idx_jobs_pinned` | `jobs(pinned)` | POST_SCHEMA（补列后） | 侧栏保留任务 | `[hubkit/store.py:197]` |
| `idx_jobs_archived` | `jobs(archived_at)` | POST_SCHEMA | 归档过滤 | `[hubkit/store.py:198]` |
| `idx_custom_agents_enabled` | `custom_agents(enabled)` | POST_SCHEMA | 自定义代理列表 | `[hubkit/store.py:199]` |
| `idx_model_profiles_default` | `model_profiles(is_default)` | POST_SCHEMA | 取默认接口 | `[hubkit/store.py:200]` |
| `idx_model_profiles_enabled` | `model_profiles(enabled)` | POST_SCHEMA | 启用过滤 | `[hubkit/store.py:201]` |
| `idx_planner_calls_window` | `planner_call_log(profile_id, at)` | POST_SCHEMA | 小时窗口计数 | `[hubkit/store.py:202]` |

**缺失索引（性能风险）**：`jobs(created_at)`（列表/报告/7 天全部按它排序过滤）、`steps(agent_id)`（按代理统计与 `EXISTS` 子查询）、`schedules(enabled, next_run_at)`（每 15s 全表扫）。当前 535 条任务不构成问题，但属于结构性缺口。

## 6. 迁移与备份策略

| 环节 | 行为 | 证据 |
| --- | --- | --- |
| 触发时机 | `db()` 首次调用时执行 `store.migrate(DB_PATH, BACKUP_DIR)`（服务启动即触发） | `[hub.py:122-129]` |
| 版本判断 | 读 `MAX(version)`，`before < SCHEMA_VERSION(10)` 才视为需要迁移 | `[hubkit/store.py:298-306]` |
| 迁移前备份 | `backup(db_path, backup_dir, tag="pre-v10")`，文件名 `hub-<ts>-pre-v10.db` | `[hubkit/store.py:303-307]` |
| 备份实现 | `sqlite3.Connection.backup()` 在线备份，方向 `src.backup(dst)`；失败回退 `shutil.copy2` | `[hubkit/store.py:275-296]` |
| 建表 | `executescript(BASE_SCHEMA)`（全部 `IF NOT EXISTS`） | `[hubkit/store.py:310]` |
| 补列 | 遍历 `COLUMNS`，`ALTER TABLE ADD COLUMN` 幂等补 | `[hubkit/store.py:311-316]`、`[hubkit/store.py:206-247]` |
| 建索引 | `executescript(POST_SCHEMA)`（必须在补列之后） | `[hubkit/store.py:317]`、`[hubkit/store.py:195-203]` |
| 数据回填 | `ended_at→finished_at`、`error→error_message`、`next_run→next_run_at`、`last_run→last_run_at` | `[hubkit/store.py:318-322]` |
| 版本落库 | `INSERT OR REPLACE INTO schema_version` | `[hubkit/store.py:323-325]` |
| 幂等性证明 | 单元测试覆盖「v6→v10 升级保留行」「重复迁移不重复补列」「迁移必留备份」 | `[tests/test_hubkit.py:127-204]`、`[tests/test_hubkit.py:348-360]` |
| 手工备份 | `POST /api/backup`，tag 默认 `manual`；失败返回 500 | `[hub.py:4277-4281]` |
| 备份后校验 | **未内置** `PRAGMA integrity_check`；目前靠人工流程（D17 遗留缺口） | `[hubkit/store.py:275-296]` |

## 7. 数据流

```mermaid
flowchart LR
    A["用户输入需求/任务"] --> B["requirements / jobs"]
    B --> C["steps 逐步落状态"]
    C --> D["job_events 事件流"]
    C --> E["data/logs/*.log 全量日志"]
    C --> F["steps.output 尾部 6k"]
    C --> G["data/runs/<job_id>/step-N.md 产物"]
    B --> H["jobs 终态 + error_type"]
    H --> I["reports.summary / recent_days"]
    H --> J["view_snapshots"]
    K["plans.payload_json"] --> B
    L["planner_call_log"] --> M["限流判定"]
    M --> K
```

关键点：

- 日志是**主证据**，`steps.output` 只是尾部快照；产物文件只在 `exit=0` 且日志非空时生成 `[hub.py:2139-2148]`。
- 概览与报告的「7 天成功率」按 `jobs.created_at` 的自然日分桶，跨零点长任务只算创建日 `[hubkit/reports.py:93-136]`。
- 验收/压测任务通过 `archived_at` 软隐藏，不硬删 `[hub.py:4076-4079]`、`[README.md:251]`。
- 今日计数已排除归档（P6-5），与侧栏/列表同口径 `[hub.py:3557-3560]`。

## 8. 保留 / 删除策略

| 对象 | 策略 | 证据 |
| --- | --- | --- |
| 任务 | 不自动删除；可归档（`archived_at`）软隐藏 | `[hub.py:3872-3878]` |
| 保留（pinned）任务 | 进程、运行目录、日志都受保护，`cleanup_orphans`/`prune_runs` 跳过 | `[hubkit/runtime.py:193-223]`、`[hubkit/runtime.py:243-280]` |
| 运行目录 | `/api/maintenance/cleanup` 默认 **dry-run**，需 `prune_runs:true` 才真删；默认 30 天 | `[hub.py:4282-4291]` |
| 定时定义 | DELETE 只删 `schedules` 行，已生成任务保留 | `[hub.py:4448-4450]` |
| 规划调用日志 | 每次写入顺带删除 24h 前数据 | `[hub.py:3121-3132]` |
| 模型接口 | 删除时级联清 `planner_call_log` | `[hub.py:1323]` |
| 自定义代理 | 删除仅删登记行，不删用户目录 | `[hub.py:4438-4444]`、`[hub.py:963]` |
| 数据库备份 | 迁移前自动、手工可触发；无自动清理 | `[hubkit/store.py:275-296]`、`[hub.py:4277-4281]` |

## 9. 当前库快照（只读，2026-12-16 P6-8 验收后）

| 表 | 行数 | 备注 |
| --- | --- | --- |
| `jobs` | 557 | success 465、stopped 41、failed 39、timeout 11、canceled 1；`archived_at` 非空 389 |
| `steps` | 568 | 平均 1.02 步/任务 |
| `job_events` | 4041 | 平均 7.3 条/任务 |
| `requirements` | 215 | — |
| `plans` | 237 | 计划数多于需求数（同需求可多次出计划） |
| `decision_events` | 1067 | — |
| `views` | 8 | 默认视图 |
| `view_snapshots` | 53 | — |
| `custom_agents` | 1 | 示例回执脚本 |
| `model_profiles` | 3 | 不含任何 Key 值 |
| `credential_defs` | 2 | 含示例键；只存键名，未读取值 |
| `schedules` | 0 | 验收噪音已清理 |
| `prompts` | 0 | — |
| `planner_call_log` | 16 | P6-8 真实 DeepSeek 联调与验收调用 |

> 这些数字是**易变快照**，只用于理解规模；不要写进契约或断言。

## 10. 数据风险

| 风险 | 说明 | 证据 | 严重度 |
| --- | --- | --- | --- |
| 无外键约束 | DDL 未声明任何 FK；删任务不会级联删 `steps/job_events`，孤儿行靠代码不产生 | `[hubkit/store.py:19-192]` | 中 |
| 无唯一约束 `(job_id, idx)` | 并发/重试下理论上可写出重复步骤序号 | `[hubkit/store.py:36-52]` | 低 |
| `payload_json` 明文存业务文本 | 计划里含需求摘要与提示词，落库前仅做密钥脱敏，不脱业务敏感信息 | `[hub.py:3210-3213]` | 中 |
| `steps.output` 尾部截断 | 工作区接口再截到 3000 字符，长输出必须看日志/产物 | `[hub.py:2410-2412]`、`[hub.py:2123]` | 低 |
| 备份曾出事故 | 历史版本 `backup()` 方向写反导致空库覆盖（已修复为 `src.backup(dst)` 并加 `copy2` 兜底） | `[hubkit/store.py:275-296]`；事故记录见 06 D17 | 高（历史） |
| 时间字段类型混用 | 业务表用 REAL 秒级时间戳，`custom_agents/model_profiles/credential_defs` 用 TEXT 字符串 | `[hubkit/store.py:138-184]` | 低（比较时不可混用） |
| `schema_version` 多行 | 只 `MAX(version)` 判定当前版本，旧行不清 | `[hubkit/store.py:267-272]` | 低 |
| 单连接 + 全局锁 | 长事务/慢查询会阻塞所有 API 线程 | `[hub.py:99-139]` | 中 |
| 数据目录未加密 | 日志、产物、`task.md` 均为明文；仅凭证值加密 | `[hubkit/security.py:41-113]` | 中（本机信任模型） |
| 库文件可被外部工具直改 | 无应用层校验；改 `jobs.status` 会直接改变统计口径 | 结构事实 | 中 |
| 库文件未入 Git | 属有意设计（避免提交运行数据与凭证），但也意味着**没有数据库级历史版本** | `.gitignore:17-25` | 低（有备份机制） |

## v1.9.0 补充（P7-4）

- 数据模型：schema 升 `14`，`steps` 新增 `depends_on_json`（默认 `[]`）；迁移前备份 `pre-v14`。
- 只读视图：数据源白名单新增 `workflow_kpi`、`artifact_summary`，默认视图扩为 10 个。
- 接口：`GET /api/export/bundle`、`POST /api/import/bundle`；扩展 `POST /api/maintenance/cleanup`（`apply=true` 真删、默认 dry-run）。
- 前端：任务工作区新增步骤 DAG；设置页新增配置包导出/导入；缓存键 `?v=32`。

## v2.0.1 补充（P8-1）

- 数据模型：schema 升 `15`，`jobs` 新增 `is_test INTEGER NOT NULL DEFAULT 0`；迁移前自动备份 `pre-v15`。
- 历史成功 `env_tasks.finished_at` 为空的记录在迁移时按 `COALESCE(finished_at, started_at, created_at)` 回填（含 `（ID 已脱敏）`）。
- 数据治理：21 条未归档历史验收噪音先备份 `data/backup/hub-before-noise-archive-v201.db`，再标记 `is_test=1` 并软归档（`archived_at`），未硬删除。


## v2.0.2 数据模型补充（schema 16）

- `SCHEMA_VERSION=16`，迁移前备份 `pre-v16` 并幂等升级。
- `jobs` 新增 `waiting_env_agent_id TEXT`、`preparing_at REAL`。
- `env_tasks` 新增 `is_test INTEGER NOT NULL DEFAULT 0`、`archived_at REAL`、`progress_detail TEXT DEFAULT ''`，并纳入 `COLUMNS` 老库补列。
- 历史验收残留备份 `data/backup/hub-20261218-025506-pre-noise-cleanup-v202.db` 后统一 `is_test=1` + 软归档，不硬删。

## v2.0.3 数据模型口径（保持 schema 16）

- 不新增表、不新增列、不改 schema；`SCHEMA_VERSION` 仍为 `16`。
- 环境详情 `detail` 为接口层推导字段（由 `env_tasks`、代理 requirements、venv 路径与 `settings.python_exe` 组合），不落库；`report.md` 范围/排除规则为报告头文本；`task.md` 终态回写复用 `data/runs/<job_id>/task.md`。
- 测试/验收任务继续以 `jobs.is_test`、`env_tasks.is_test` 与软归档（`archived_at`）标记，不硬删除数据。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

