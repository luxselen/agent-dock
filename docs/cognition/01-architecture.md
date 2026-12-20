# 01 · 架构（Architecture）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 版本口径 | 基线 v1.5.1（HEAD `53a48f0`）→ P6-6 v1.5.2 → P6-8 v1.5.3 → v1.5.4 计划空值修复 → v1.5.5 主操作防重 → v1.6.0 环境/依赖管理（schema v11）→ v1.7.0 工作流模板库（schema v12）→ v1.8.0 变量管道/审批/产物中心（schema v13）；schema `13` |
| 生成时间 | 2026-12-16 |
| 覆盖范围 | `hub.py` 全量结构索引与关键函数实体、`hubkit/*` 9 个文件、`registry.py`、`builtins/*`、`web/*`（导航与请求层） |
| 未覆盖项 | 前端视图级渲染细节；`tests/*` 逐条断言；运行时线程真实交错；多进程部署实测 |
| 证据级别 | **高**（分层、依赖、调用链均来自源码）；**中**（并发行为为静态推断） |

---

## 1. 分层架构图

```mermaid
graph TD
    UI["web/app.js + index.html<br/>单页界面：9 个可见导航 + 隐藏治理视图、fetch 封装、轮询"]
    API["hub.Handler<br/>HTTP 路由、统一返回、错误码映射、脱敏"]
    SVC["hub.py 应用服务<br/>任务·定时·规划·视图·凭证·自定义代理·venv"]
    REG["registry.py<br/>扫描代理仓库生成注册表"]
    CAP["hubkit.capability<br/>能力卡与规则召回"]
    PLN["hubkit.planner<br/>PM 规划·校验·风险"]
    CRT["hubkit.cron<br/>cron 解析与到点判定"]
    RPT["hubkit.reports<br/>任务汇总·7 天聚合·产物落盘"]
    VW["hubkit.views<br/>只读视图契约"]
    RUN["hubkit.runtime<br/>端口池·进程树·孤儿清理"]
    SEC["hubkit.security<br/>DPAPI·脱敏·子进程环境"]
    STO["hubkit.store<br/>DDL·迁移·备份·连接"]
    AGT["builtins 与外部代理子进程<br/>被调度的真实业务代码"]
    DB[("SQLite data/hub.db")]
    FS[("本地文件<br/>settings.json / logs / runs / venvs")]

    UI --> API
    API --> SVC
    SVC --> REG
    SVC --> CAP
    SVC --> PLN
    SVC --> CRT
    SVC --> RPT
    SVC --> VW
    SVC --> RUN
    SVC --> SEC
    SVC --> STO
    RUN --> AGT
    STO --> DB
    SEC --> FS
    SVC --> FS
```

节点职责一句话：`Handler` 只做协议与错误映射；`hub.py` 是唯一编排者（composition root）；`hubkit.*` 是可独立单测的能力模块，彼此不互相 import；`registry.py` 只负责「把目录读成记录」；代理子进程是被管理的黑盒。

## 2. 模块清单表

| 模块 | 职责 | 入口 | 规模 | 依赖（内部） | 被依赖 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| `hub.py` | 应用编排：常量/配置、注册表装配、任务与步骤状态机、执行器、cron 驱动、P4 规划、自定义代理、模型接口、凭证、venv、HTTP 路由、`main()` | `main()` `[hub.py:4469]` | 4524 行（v1.5.5 主操作防重未改后端；行号以当前文件为准） | registry + 8 个 hubkit 模块 | 无（顶层） | **上帝模块**：单文件承载 8 个领域；任何改动都可能波及全局 |
| `registry.py` | 扫描仓库：分类、入口、形态、依赖、环境变量、README 摘要、增量复用、覆盖层合并 | `scan()` `[registry.py:325]`、`build()` `[registry.py:460]` | 507 行 | 无 | hub.py | 依赖外部仓库目录结构与 README 约定 |
| `hubkit.security` | DPAPI 加解密、指纹、脱敏、子进程环境白名单、凭证探测 | `encrypt_secret` `[hubkit/security.py:91]`、`build_child_env` `[hubkit/security.py:192]` | 287 行 | 无 | hub.py | **仅 Windows**；非 Windows 直接拒绝写入 |
| `hubkit.runtime` | 端口池 8601–8999、spawn、kill_tree、探活、句柄文件、孤儿清理、prune、venv 路径 | `PortPool` `[hubkit/runtime.py:24]`、`spawn` `[hubkit/runtime.py:89]` | 320 行 | 无 | hub.py | 端口耗尽、`taskkill` 依赖 Windows |
| `hubkit.store` | DDL、增量列、幂等迁移、在线备份、连接 PRAGMA | `migrate()` `[hubkit/store.py:298]`、`connect()` `[hubkit/store.py:250]` | 329 行 | 无 | hub.py | 无外键约束；备份曾出过事故（见 06 D17） |
| `hubkit.cron` | 5 段 cron + 别名、`cron_next` 逐分钟穷举、`due`、`tick` | `tick()` `[hubkit/cron.py:103]` | 162 行 | 无 | hub.py | 最坏 53.28 万次循环（370 天 × 1440 分钟）；无秒级精度 |
| `hubkit.capability` | 能力卡合成（输入/输出/副作用/无人值守）、规则召回打分 | `build_card()` `[hubkit/capability.py:61]`、`recall()` `[hubkit/capability.py:134]` | 183 行 | 无 | hub.py | 关键词匹配无向量，召回靠规则 |
| `hubkit.planner` | 规则降级计划、OpenAI 兼容调用、计划校验、空值归一化、风险标注、深度校验 | `rule_plan()` `[hubkit/planner.py:86]`、`validate()` `[hubkit/planner.py:316]` | 501 行 | 无 | hub.py | 模型输出不可控；`validate()`/`depth_ok()` 已对 `None` 做防护，但仍依赖上游把 payload 归一化 |
| `hubkit.reports` | 任务列表筛选、近 7 天聚合、summary、Markdown 导出、产物落盘 | `summary()` `[hubkit/reports.py:138]`、`recent_days()` `[hubkit/reports.py:93]` | 211 行 | 无 | hub.py | 按 `created_at` 归属自然日，跨零点任务会算到创建日 |
| `hubkit.views` | 视图类型/数据源白名单/查询键/默认 8 张视图/契约校验 | `DEFAULT_VIEWS` `[hubkit/views.py:1-52]`、`validate_view` `[hubkit/views.py:53]` | 103 行 | 无 | hub.py | 数据源是硬编码 if 分支，扩展需改 hub |
| `builtins/*` | 自检代理、统计/监控只读代理 | `selfcheck.py` / `stats_view.py` / `monitor_view.py` | 71 / 34 / 33 行 | 无 | 被 hub 调度 | 自检代理是最小可跑样本，改动即影响验收 |
| `web/*` | 界面：导航、数据加载、渲染、轮询、表单、主操作防重 | `index.html` `[web/index.html:1-62]` | app.js 2815 行 / css 690 行 | 仅通过 HTTP | 无 | 无构建、无类型；`app.js` 单文件承载所有视图 |

> `hubkit/__init__.py` 21 行，仅包说明、`__all__`（8 个真实子模块）与 `__version__="2.0.4"`，不含逻辑。

## 3. 内部模块依赖图（仅项目内部模块）

```mermaid
graph LR
    HUB["hub.py"]
    REG["registry.py"]
    SEC["hubkit.security"]
    RUN["hubkit.runtime"]
    STO["hubkit.store"]
    CRT["hubkit.cron"]
    CAP["hubkit.capability"]
    PLN["hubkit.planner"]
    RPT["hubkit.reports"]
    VW["hubkit.views"]
    WEB["web/app.js"]
    B1["builtins.selfcheck"]
    B2["builtins.stats_view"]
    B3["builtins.monitor_view"]

    WEB -->|HTTP| HUB
    HUB --> REG
    HUB --> SEC
    HUB --> RUN
    HUB --> STO
    HUB --> CRT
    HUB --> CAP
    HUB --> PLN
    HUB --> RPT
    HUB --> VW
    HUB -->|子进程| B1
    HUB -->|子进程| B2
    HUB -->|子进程| B3
```

> 图中不包含 `sqlite3`、`urllib`、`ctypes`、`subprocess` 等标准库，也不包含外部代理仓库与模型 API —— 它们不是项目内部模块。

## 4. 内部依赖矩阵

| ↓依赖 / 被依赖→ | hub | registry | security | runtime | store | cron | capability | planner | reports | views | web |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| hub | — | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | 被调用 |
| registry | — | — | — | — | — | — | — | — | — | — | — |
| security | — | — | — | — | — | — | — | — | — | — | — |
| runtime | — | — | — | — | — | — | — | — | — | — | — |
| store | — | — | — | — | — | — | — | — | — | — | — |
| cron | — | — | — | — | — | — | — | — | — | — | — |
| capability | — | — | — | — | — | — | — | — | — | — | — |
| planner | — | — | — | — | — | — | — | — | — | — | — |
| reports | — | — | — | — | — | — | — | — | — | — | — |
| views | — | — | — | — | — | — | — | — | — | — | — |
| web | 经 HTTP | — | — | — | — | — | — | — | — | — | — |

**循环依赖检查结果：无循环。** 依据：`hubkit` 内 8 个能力模块的 import 段全部只引用标准库，无 `import hub`、无相互引用 `[hubkit/planner.py:12-18]`、`[hubkit/capability.py:11-14]`、`[hubkit/cron.py:7-10]`、`[hubkit/reports.py:9-12]`、`[hubkit/runtime.py:10-19]`、`[hubkit/store.py:10-15]`、`[hubkit/security.py:9-18]`、`[hubkit/views.py:7-9]`。`hub.py` 单向向下依赖，是唯一装配点 `[hub.py:42-50]`。

## 5. 关键调用链

### 5.1 任务下发到执行（同步建单 + 异步执行）

```mermaid
sequenceDiagram
    participant U as 浏览器
    participant H as Handler
    participant J as create_job
    participant Q as JOB_QUEUE
    participant W as worker_loop
    participant E as execute_job
    participant S as run_step
    participant R as runtime.spawn
    U->>H: POST /api/jobs
    H->>J: steps + prompt + timeout
    J->>J: 解析代理/模式、写 jobs+steps、写 task.md
    J->>Q: put(priority, ts, job_id)
    H-->>U: job_detail（含 steps/events）
    W->>Q: get()
    W->>E: execute_job(job_id)
    E->>S: 逐步 run_step
    S->>R: spawn 子进程（cmd/cwd/env/log）
    S->>S: 探活/等待/超时/取消 → 状态机收敛
    S-->>E: step 结果（output/artifact）
    E->>E: 失败即 skipped 剩余步骤，写 job 终态
    E->>E: schedule_after_job 记账/重试/告警
```

- 建单前先解析全部步骤代理，非法代理不留半条脏任务 `[hub.py:2348-2358]`。
- 步骤超时优先取步骤值，其次代理提示值，最后全局默认 `[hub.py:2367-2377]`。
- 入队键为 `(priority, time.time(), job_id)`，优先级小者先出 `[hub.py:2401]`、`[hub.py:2293]`。

### 5.2 单步执行状态机（run / serve 双形态）

```mermaid
flowchart TD
    A["set_step_status running"] --> B{"代理存在?"}
    B -->|否| F1["failed / unknown_agent"]
    B -->|是| C{"mode=serve?"}
    C -->|是| D["free_port 占位"]
    C -->|否| E["run：写 prompt 到 stdin"]
    D --> E2["spawn + 句柄文件落盘"]
    E --> E2
    E2 --> G{"serve?"}
    G -->|是| H["最长 120s 探活 127.0.0.1:port"]
    H -->|就绪| I["记录 url，常驻等待"]
    H -->|超时/退出| J["startup_timeout 诊断"]
    G -->|否| K["等待退出或超时/取消"]
    I --> L["kill_tree 收敛 + 释放端口 + 清句柄"]
    K --> L
    J --> L
    L --> M{"退出判定"}
    M -->|取消| N["stopped / canceled"]
    M -->|超时| O["timeout / timeout"]
    M -->|exit=0| P["success + 落产物 artifact"]
    M -->|其他| Q["diagnose 规则映射 error_type"]
```

- 端口在 `finally` 中释放，句柄文件同步清理，避免崩溃后残留 `[hub.py:2096-2116]`。
- `serve` 就绪后不设总时限（常驻），只受取消控制 `[hub.py:2072-2083]`；`run` 受 `timeout` 约束 `[hub.py:2084-2095]`。
- 产物只在 `exit=0` 且日志非空时写 `data/runs/<job_id>/` `[hub.py:2139-2148]`、`[hubkit/reports.py:26-40]`；P6-5 已删除死常量 `ARTIFACT_MIN`，当前无「最小字数」阈值。

### 5.3 定时触发 → 建任务 → 失败重试 → 告警

```mermaid
sequenceDiagram
    participant T as scheduler_loop
    participant K as cron.tick
    participant C as create_job
    participant J as execute_job
    participant A as schedule_after_job
    T->>K: 每 15s tick_once(schedules)
    K->>K: due() 判到点 + locked_until 抢锁
    K->>C: create_job(spec, schedule_id)
    K->>K: 推进 next_run_at/run_count/missed
    J->>A: 任务结束后按 status 记账
    A->>A: 成功清零；失败累加 consecutive_failures
    A->>A: 未超 retry_max 则写 retry_at
    A->>A: 连续失败 >= 3 写告警日志并置 alerted
    T->>K: 下一轮 tick 同时处理 process_retries
```

- 单实例锁：先写 `locked_until=now+120` 再建单，抢不到则跳过 `[hubkit/cron.py:121-125]`。
- 补跑语义：`catchup=0` 且迟到超过 `GRACE_SECONDS=3600` 则不补 `[hubkit/cron.py:89-100]`、`[hubkit/cron.py:21]`。
- 重试是「按原 spec 再建一条新任务」，`retry_of` 指回上一条 `[hub.py:2891-2924]`、`[hub.py:2937-2964]`。

### 5.4 需求 → 召回 → 计划 → 校验 → 确认建任务

```mermaid
sequenceDiagram
    participant U as 编排页
    participant H as Handler
    participant RC as recall_candidates
    participant MP as make_plan
    participant PL as planner.call_model
    participant V as validate_plan
    participant C as confirm_plan
    U->>H: POST /api/requirements
    U->>H: POST /api/requirements/{id}/plan
    H->>MP: mode=auto|rule
    MP->>RC: 能力卡规则召回 Top20
    MP->>MP: 限流检查 → 凭证检查
    alt 允许且可发
        MP->>PL: 发送候选摘要（只含键名）
        PL-->>MP: JSON 计划或错误
    else 超限/无凭证/失败
        MP->>MP: rule_plan 降级 + degraded 决策事件
    end
    MP->>MP: plan_risks 补风险，plans 落库 draft
    U->>H: POST /api/plans/{id}/validate
    H->>V: 结构/越权/编造/明文 Key/深度
    U->>H: POST /api/plans/{id}/confirm
    H->>C: 再校验 → create_job(plan_id)
```

- 限流按 `planner_call_log` 的 `profile_id + at` 小时窗口计数，超限不发请求 `[hub.py:3100-3132]`、`[hub.py:3135]`。
- 校验把「编造代理、越权凭证、明文 Key、交互型未确认」全部拦在建单前 `[hubkit/planner.py:316-440]`。
- 人工改动必须先落盘再校验，避免校验读到旧 payload `[hub.py:3233]`、`[hub.py:3255]`。

### 5.5 凭证：落盘加密 → 注入子进程 → 全链路脱敏

```mermaid
flowchart LR
    A["前端提交明文 Key"] --> B["save_settings"]
    B --> C["security.encrypt_map → dpapi: 密文"]
    C --> D["data/settings.json"]
    D --> E["load_settings 解密到内存"]
    E --> F["build_child_env 白名单"]
    F --> G["仅注入该代理声明的键"]
    G --> H["子进程 env"]
    E --> I["public_settings 只回布尔+指纹"]
    H --> J["日志 _pump 逐行 redact"]
    J --> K["data/logs/*.log"]
    E -->|解密失败| L["_credential_error → /api/health.credentials.error"]
```

- 子进程只继承系统必需变量，且强制剥掉 `SEED_/BYTED_/AGENT_HUB_` 前缀与 `HUB_TOKEN` `[hubkit/security.py:192-219]`。
- 日志落盘前逐行脱敏，异常栈与接口错误也走 `redact` `[hub.py:3759-3778]`、`[hubkit/security.py:161-190]`。
- P6-5 起 `health()` 暴露 `credentials.error`（正常为 `null`），解密失败不再只留在 stderr `[hub.py:3627-3631]`。

## 6. 分层规则与边界约束

| 规则 | 现状 | 证据 |
| --- | --- | --- |
| 表现层不得直接触达存储 | 满足：前端只走 `/api/*` | `[web/app.js:172-178]` |
| HTTP 层不写业务逻辑 | 基本满足：Handler 主要做参数解析 + 调用服务函数；少数分支内联 SQL（提示词/定时删除、定时创建） | `[hub.py:4325-4330]`、`[hub.py:4445-4450]` |
| hubkit 模块不反向依赖 hub | 满足：hubkit 只 import 标准库 | 见第 4 节 |
| 存储访问统一入口 | 满足：所有 SQL 经 `q()`（全局 RLock + 自动 commit） | `[hub.py:99-100]`、`[hub.py:132-139]` |
| 凭证永不出现在响应/日志 | 设计满足：`public_settings` 只回布尔+指纹；`redact` 覆盖已知明文与 Key 正则 | `[hub.py:247-259]`、`[hubkit/security.py:161-190]` |
| 单机单用户边界 | 满足：无鉴权，默认仅监听 127.0.0.1（`--host` 可改，代码不拦 0.0.0.0） | `[hub.py:4457]`、`[hub.py:4490-4496]` |
| 零第三方运行时依赖 | 满足：后端仅标准库；前端无框架无构建 | `[hub.py:1-50]`、`[web/index.html:59]` |
| 关系数据无外键 | 物理层无 FK，一致性靠代码与单写入口 | `[hubkit/store.py:19-192]` |

## 7. 架构风险

| 风险 | 说明 | 位置 | 严重度 |
| --- | --- | --- | --- |
| 上帝模块 | `hub.py` 4524 行，含路由 + 业务 + SQL + 线程编排；修改一处需理解全文 | `[hub.py:1-4524]` | 高 |
| 全局可变状态 | `_AGENTS`、`_AGENT_META`、`RUNNING`、`_CANCEL`、`JOB_QUEUE`、`_workers`、`_PLANNER_CALLS`、`_SCHED_STATE`、`ENV_TASKS`、`VENV_TASKS` 均为进程级全局，多实例部署会互相打架 | `[hub.py:389-390]`、`[hub.py:1787-1795]`、`[hub.py:2293]` | 中（单机可接受） |
| 单连接 + 全局锁 | 所有 SQL 走一个连接、一把 RLock；长查询会阻塞所有请求线程 | `[hub.py:99-139]` | 中 |
| 绝对路径默认值 | 公开快照已改为环境变量优先、默认 `~/提示词工程` 与 `~/awesome-llm-apps`，仍可在设置/覆盖层修改 | `[hub.py:68]`、`[registry.py:24]` | 低 |
| 平台绑定 | DPAPI 仅 Windows；非 Windows 启动时遇到明文 Key 会 `SystemExit(2)` | `[hubkit/security.py:41-113]`、`[hub.py:184-186]`、`[hub.py:4467-4469]` | 中（定位为 Windows 单机） |
| 无鉴权 | 任何本机进程/浏览器页面都可调 `/api/*`（含 `/api/open` 打开任意本地路径） | `[hub.py:4410-4422]` | 中（本机信任模型） |
| `--host` 可覆盖 | 代码允许 `--host 0.0.0.0`，没有硬性拒绝；安全边界依赖调用者自律 | `[hub.py:4457]`、`[hub.py:4490-4496]` | 中 |
| 路由顺序敏感 | `/api/jobs/sidebar` 必须早于 `/api/jobs/<id>`，否则被当作 job id | `[hub.py:4086-4087]` | 低但易踩 |
| 前端单文件 | `app.js` 2815 行无模块化、无类型；视图间共享 `S` 全局状态 | `[web/app.js:41-70]` | 中 |
| 视图数据源硬编码 | `view_payload` 是 if 分支白名单，新增数据源必须改 hub | `[hub.py:3356-3435]`、`[hubkit/views.py:1-52]` | 低 |
| 静态服务无鉴权 | 只服务 `web/` 内文件；越界已用 `commonpath` 拦截，但同目录任意文件都可被读取（未知扩展名按 octet-stream 返回），且无访问控制 | `[hub.py:3882-3902]` | 低 |

> v1.9.0 更新：服务 `1.9.0` / schema `14` / 前端 `?v=32`；`workflows.py` 新增 `step_depends`，`hub.py` 新增 bundle/cleanup 能力，`views.py` 扩展两个数据源。



## v2.0.2 架构补充

- `hub.py` 新增 `_PREP_LOCK` 与 `scan_preparing_jobs/retry_preparing_job_env/continue_preparing_job`，环境回调、`ensure_workers`、`tick_once` 三路推进 `preparing`；`export_artifacts_to_dir/env_retry_failed_tasks/env_archive_test_tasks` 提供服务层能力。
- 前端新增导航「环境」一级页与 `loadEnvBadge` 徽标；`openWorkflowForm` 重写；工作区新增 preparing/失败卡片；产物中心/工作区新增导出目录入口。

## v2.0.3 架构补充

- `hub.py`：`diagnose()` 前置 `_diagnose_missing_service()`（`SERVICE_PORT_ADVICE` 映射 6333/11434/7777）；`env_task_detail()` 通过已落库任务行 + 代理 requirements/venv 路径推导 `detail`（不改 schema）；`write_job_task_md()` 在 `execute_job` 终态回写 `task.md`；`run_builtin_step(export_report)` 复用扩展后的 `hubkit/reports.list_tasks()` 做范围与去噪过滤。
- `hubkit/reports.py`：`list_tasks()` 新增 `job_id/batch_id/template_id/include_test/include_archived` 可选参数（默认保持旧兼容）；`tasks_markdown()` 输出统计范围与排除规则头。
- 前端 `web/app.js`：任务页 `switchHtml/syncJobsToolbar/loadJobs(showLoading)` 局部刷新与 `jobsReqSeq` 防竞态；环境页 `openEnvDetail` 抽屉及增量日志；工作区失败卡片解析 `｜建议：` 并展示前置条件/服务诊断提示。`web/index.html` 缓存版本 `?v=36`。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

