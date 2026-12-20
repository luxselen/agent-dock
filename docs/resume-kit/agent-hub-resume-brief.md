# Agent Dock（代理坞，原 Agent Hub）简历/面试事实包（只读扫描版）

> 2026-12-20 公开脱敏快照事实包（基于 2026-12-18 只读扫描）；版本 `2.0.4` / schema `16` / 前端 `?v=37`。数字来自文件、`git` 或只读统计；未实测项标“待确认/手工待办”。

## 1. 项目名片

| 项 | 事实 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 定位 | 给本机 `awesome-llm-apps` 代理仓库做统一登记、排队、执行、日志、环境与治理的本地调度壳 |
| 角色 | 独立设计与开发（个人项目；源码已整理为 Agent Dock 脱敏快照仓库，原 Agent Hub 私有归档保留） |
| 时间 | 原私有历史 `v1.5.0` → `v2.0.4` 共 15 个标签、19 个提交；公开快照从 `v2.0.4` 开始（来源：`git log` / `git tag`） |
| 技术栈 | Python 3 标准库 + 原生 JavaScript/CSS/HTML + SQLite；无第三方运行时依赖（来源：README、`hub.py` 导入） |
| 版本/schema | 服务 `2.0.4`；数据库 schema `16`；前端缓存 `?v=37`（来源：`hubkit/__init__.py`、`hubkit/store.py`、`web/index.html`、`git tag v2.0.4`） |
| 运行形态 | 单机单用户，默认只监听 `127.0.0.1`，`python hub.py --port 8720 --open` 启动（来源：README、`hub.py`） |
| 硬约束 | 不改外部代理源码；不自动启动 Qdrant/Ollama；不自动外发/发布；`data/` 运行数据默认不入库 |

## 2. 一句话定位与介绍话术

### 一句话定位
把 147 个本地 LLM 代理（14 分类）收进一个“可登记、可排队、可审计、可恢复”的本地调度中台，用纯标准库做出从任务执行、环境准备到产物交付的完整闭环。

### 30 秒介绍（HR 可懂）
我独立做了一个本地 AI 代理调度平台 Agent Dock（代理坞，原 Agent Hub）。它把散落在开源仓库里的 AI 应用代理统一登记成可调度的“能力卡”（147 个代理 / 14 分类 = 146 个固定 + 1 条自定义示例），在一个网页里完成任务下发、链式编排、定时调度、日志查看、凭证隔离、运行环境准备和结果产物导出。项目完全用 Python 标准库和原生前端实现，不引入第三方运行时依赖，目前版本 2.0.4，配套 953 项本地自动验收检查（历史记录，非 CI）。

### 2 分钟介绍（面试官可懂）
Agent Dock 解决“本地有大量 AI 代理，但启动、配置、排队、排错靠手工”的问题。`registry.py` 扫描代理仓库，识别入口、形态、依赖和所需环境变量，生成能力卡与中文说明；`hub.py` 用 SQLite 状态机、线程队列、cron 与 Windows 进程管理执行任务，支持最多 6 步链式编排、DAG、人工审批和产物中心；`hubkit/` 拆出安全、运行时、存储、规划、报告、视图等模块，实现 DPAPI 凭证加密、子进程环境白名单、四道脱敏、幂等迁移与备份；P4 之后加入 PM 规划器：能力卡召回 → 规则/模型生成计划 → 校验 → 人工确认才建任务，模型失败可降级规则草稿，计划来源、风险和决策事件留痕。

真实难点不是“调通模型”，而是打磨体验断点：Windows 端口竞态与进程树清理、DeepSeek Flash 截断和计划空值、环境假阳性与 preparing 死锁、模板与需求串线、测试夹具污染候选、报告混入验收任务。每个问题都补了自动化验收；原私有仓库保留 v1.5.0 到 v2.0.4 的 15 个 Git 标签，公开快照从 v2.0.4 开始，并带 11 份认知资产。

## 3. 简历要点建议（按方向，动作+技术+量化结果）

> 使用原则：只写实际做过的内容；“953 项验收”是累计检查项，不是 953 个独立业务需求；不要把规则降级草稿写成大模型高质量产出。

### 方向 A：Agent / AI 平台工程
- 独立实现本地多智能体调度中台：登记 147 个代理 / 14 分类（146 固定 = 143 外部扫描 + 1 自检 + 2 只读视图，另有 1 条自定义示例），形成能力卡与规则召回（Top20），支撑任务下发、链式步骤（≤6 步）、DAG 与产物交付。
- 设计“需求→召回→PM 计划（模型/规则降级）→校验→人工确认→建任务”链路，支持计划 clone/regenerate/void 回退并保留旧计划与原任务；模型调用、降级和人工改动写入 `decision_events`。
- 实现模型稳定性防护：`max_tokens` 下限 8192、截断识别 `bad_plan`、`step_id` 归一化、空值兜底、小时限流降级；v1.5.3 阶段历史联调 DeepSeek Flash 规划路径（`source=model`、`degraded=false`）并拉起 Streamlit 服务型代理验证健康检查与端口释放（本轮未复跑）。
- 实现 6 个内置工作流模板 + 5 个白名单 builtin 动作，配套 10 张只读治理视图；模板实例化、批量（≤20 条）、定时与计划模式统一校验与审计。

### 方向 B：FDE / 内部效率平台
- 抽象任务/步骤状态机、审批关卡、cron 调度、产物中心与 bundle 配置包导入导出，把多脚本本地运行收敛为浏览器工作台。
- 解决 Windows 稳定性：端口池 8601–8999（399 个端口）用 `SO_EXCLUSIVEADDRUSE` 防竞态，停止走 `taskkill /T /F` 杀进程树，启动清理孤儿 runtime 与残留进程。
- 建立运行环境任务中心：每个代理独立 venv（并发 2），从 pip metadata 改为真实 `importlib` + 入口 AST import 校验，缺失最多自动补 3 个依赖；preparing 支持三路对账与超时恢复。
- 累计 900+ 项本地历史自动验收检查（53 项单元测试 + 18 个阶段验收脚本共 900 项检查 = 953 项）覆盖安全、状态机、环境、模板、审批、产物、导出与前端契约；`node --check` 纳入验收；非 GitHub Actions CI。

### 方向 C：通用 Python 后端
- 仅用标准库实现 HTTP 服务、SQLite WAL、线程队列/worker、cron 与视图快照；schema 从 v10 迁移到 v16，迁移前自动备份且幂等。
- 凭证安全闭环：DPAPI 加密落盘、响应/日志/异常/前端四道脱敏、子进程环境白名单（系统必需变量 + 代理声明键名）、仅回显键名与指纹；验收确认无 `sk-` 明文。
- 可观测与口径治理：`job_events`、`decision_events`、`view_snapshots`、`planner_call_log` 审计表；失败分析/视图/导出统一排除 `is_test` 与归档，`canceled/stopped` 单列，历史测试噪音先备份再软归档。
- 原生 JS 前端做局部刷新与主操作防重（`inFlight` + `withBusy`，按 `操作:目标 id` 加锁），避免双击重复建任务/保存；筛选只重绘列表并保留滚动。

## 4. 架构与核心能力

```mermaid
flowchart TB
  U["浏览器 / 原生 JS SPA"] --> H["hub.py HTTP Handler + 路由/统一错误"]
  H --> Q["任务队列 / Worker / 状态机"]
  H --> P["PM 规划器 hubkit.planner"]
  H --> E["环境任务中心 env_tasks"]
  H --> A["产物中心 / 报告 / 视图"]
  H --> W["工作流模板 + builtin 动作"]
  Q --> R["runtime: 端口池/进程树/孤儿清理"]
  Q --> S["security: DPAPI/脱敏/子进程 env 白名单"]
  H --> ST["store: SQLite WAL/幂等迁移/备份"]
  P --> C["capability: 能力卡 + 规则召回"]
  H --> RG["registry.py: 代理扫描 + overrides"]
  H --> B["builtins: selfcheck / stats_view / monitor_view"]
```

| 能力域 | 价值 | 关键实现 | 证据 |
| --- | --- | --- | --- |
| 代理登记与能力卡 | 把任意仓库代理变成可搜索/可调度对象 | `registry.py` 扫描入口/形态/依赖/env；中文说明与 overrides 合并；`hubkit/capability.py` 规则召回 | `registry.py`、`hubkit/capability.py`、`data/descriptions_zh.json` |
| 任务状态机与队列 | 统一排队、执行、停止、失败归因 | 状态 `queued/preparing/running/waiting_approval/success/failed/stopped/timeout/canceled/skipped`；线程队列与 worker；`error_type` 归一 | `hub.py`、`docs/cognition/04-data-models.md` |
| 链式步骤与 DAG | 多步代理协作与依赖可视化 | `{{prev}}`、`{{steps.sN.output}}` 变量管道；`depends_on_json`、workspace 返回 `dag.nodes/edges` | `hub.py`、`hubkit/workflows.py`、`web/app.js` |
| 半自动编排 PM | 把一句需求变成可审核计划 | 规则召回 Top20；模型/规则计划；`validate/normalize_plan/depth_ok`；计划 clone/regenerate/void | `hubkit/planner.py`、`hub.py`、`tests/acceptance_p8_4.py` |
| 工作流模板与内置动作 | 场景化一键复用，不引工作流引擎依赖 | 6 个 JSON 模板；5 个白名单动作 `refresh_view/export_report/render_digest/analyze_failures/render_template_text` | `builtins/workflows/*.json`、`hub.py run_builtin_step` |
| 凭证安全 | 防止本地多代理场景泄露密钥 | DPAPI `CryptProtectData`、`dpapi:` 前缀、指纹、四道脱敏、子进程环境白名单 | `hubkit/security.py`、`docs/cognition/01-architecture.md` |
| Windows 运行时 | 稳定拉起/停止/回收本地代理 | 端口池 8601–8999、`SO_EXCLUSIVEADDRUSE`、`taskkill /T /F`、`cleanup_orphans` | `hubkit/runtime.py` |
| 环境任务中心 | 独立 venv 与真实依赖校验 | `env_tasks` 表、并发队列、pip 日志进度、真实 import/AST 校验、自动补装 ≤3、preparing 三路对账 | `hub.py env_*`、`docs/最终验收汇总.md` v1.6/v1.8/v2.0.1/v2.0.2 |
| 审批与产物交付 | 高风险步骤人工把关，结果可查可导出 | `pause_for_approval` → `waiting_approval`；`approve_job/reject_job`；产物预览/下载/ZIP/导出目录 | `hub.py`、`hubkit/reports.py` |
| 视图与报告治理 | 可观测但不执行任意代码 | 白名单视图契约、快照落库、`failure_reasons` 7 天窗口、统一过滤与报告去噪 | `hubkit/views.py`、`hubkit/reports.py`、`hub.py` |
| 审计配置与迁移 | 可复盘、可迁移、可恢复 | `job_events/decision_events/view_snapshots/planner_call_log`；`store.migrate` 备份 + 幂等；bundle 导入导出 | `hubkit/store.py`、`hub.py export_bundle_bytes/import_bundle_zip` |

**模块清单（hubkit）**：`security`(287)、`runtime`(320)、`store`(412)、`cron`(165)、`capability`(185)、`planner`(630)、`reports`(290)、`views`(112)、`workflows`(361)，另 `__init__.py`；共 10 个代码文件 2784 行（来源：行数统计）。

## 5. 真实难点与修复故事（STAR）

### 故事 1：凭证安全——本地多代理也不能裸奔
- **背景/问题**：多代理需要不同 API Key，明文落盘、日志回显、子进程继承全量环境都是真实风险。
- **修复**：`hubkit/security.py` 用 Windows DPAPI `CryptProtectData/CryptUnprotectData` 加密，`dpapi:` 前缀与 `fingerprint` 只回显键名/指纹；`redact_text` 做已知明文替换 + 常见密钥正则（`sk-`、`ghp_`、`AKIA` 等）；响应、日志、异常栈、前端统一脱敏；`build_child_env` 只透传 `PATH/TEMP` 等白名单，只注入该代理声明键名，始终剥离内部 `SEED_/BYTED_/AGENT_HUB_` 令牌。
- **验证**：P0/P6-5/P7/P8 验收检查响应、日志、事件、`task.md` 无 `sk-` 明文；health 暴露 `credentials.error` 语义，不输出密文。

### 故事 2：Windows 进程与端口——竞态和孤儿进程
- **背景/问题**：服务型代理（streamlit/web）需本地端口常驻；先探测再绑定有竞态，只杀父进程会留子进程占用端口。
- **修复**：`hubkit/runtime.py` 端口池 8601–8999（399 个），Windows 绑定设 `SO_EXCLUSIVEADDRUSE` 独占端口；`kill_tree` 用 `taskkill /T /F` 杀进程树；`cleanup_orphans` 结合 runtime handle 与端口池清理残留。
- **验证**：`stress_ports.py`、P6/P7 验收的取消后端口释放、P6-6 端口口径；限制是强绑定 Windows。

### 故事 3：DeepSeek Flash 真实联调——从 bad_plan 到稳定降级
- **背景/问题**：真实调用时 `finish_reason=length` 截断导致 `bad_plan`；模型返回 `step_id="s1"`、`timeout_sec=null`、`confidence=null` 又导致校验 400 或 `None >= None` 的 `TypeError`。
- **修复**：`hubkit/planner.py` 将 `max_tokens` 下限设 8192，识别截断并返回明确错误，脱敏截断样本写 `planner.log`；`normalize_plan/_parse_step_ref` 把 `s1/["s1"]` 归一化为整数，空超时回退默认值，`depth_ok` 先判空；`planner_call_log` + 小时限额在超限时降级规则并记录 `rate_limit`。
- **验证**：P6-8 历史 DeepSeek Flash 联调（v1.5.3 阶段，ID 已脱敏）：`source=model`、`degraded=false`、3 步、置信度 0.55（仅作历史证据，勿写进简历）；P8-1 计划归一化 68/68。

### 故事 4：环境任务中心——假阳性与 preparing 死锁
- **背景/问题**：pip metadata 已装不等于入口可 import；环境快速完成/失败时回调丢失，任务会卡在 `preparing`。
- **修复**：`ENV_VERIFY_SCRIPT` 改为真实 `importlib.import_module` + 入口 AST import 探测，缺失模块最多一次、最多 3 个自动补装到该 venv，记录 `ENV_EXTRA_INSTALLED=`；`hub.py` 用回调 + `ensure_workers` + `tick_once` 三路对账，新增 `scan_preparing_jobs/retry_preparing_job_env/continue_preparing_job`、`env_prepare_timeout_sec`、`fix_env_and_retry_job`。
- **验证**：P7-1 42/42、P8-1 68/68、P8-2 45/45、P8-3 43/43 覆盖真实 import 校验、自动补装、preparing 恢复、失败补建并重跑。

### 故事 5：模板/需求隔离与计划回退
- **背景/问题**：模板实例化、需求规划共用编排页；出现模板抽屉空白、模板步骤被候选覆盖、模板文本污染需求、测试夹具代理混入候选、确认后无法回退修改。
- **修复**：`_wf_instantiate_one` 在 `mode=plan` 保留 `step_type=builtin/action/action_args`，解析失败 400 不静默替换；`resetComposeState`/`S.compose.tpl`/`reqText` 隔离模板与需求输入；`_is_test_fixture_agent` 在规则与模型召回前排除命中 `验收/acc_p*/P6/P7/P8/自动准备/data/custom_agents/demo` 的代理；新增 `/api/plans/<id>/clone|regenerate|void`，旧计划与原任务保留；前端步骤条可回退，确认后按钮禁用并展示回退/重新生成/作废。
- **验证**：P8-4 42/42：`workflow-eval-monitor` 保留 3 个 builtin；零凭证需求生成 `hub-selfcheck` + `export_report` 两步；clone 后原计划仍 confirmed、原任务仍可查；`node --check` 通过。

### 故事 6：报告口径治理——清掉测试噪音
- **背景/问题**：长期验收任务（P6/P7/P8、P71自动准备等）混进业务报告；`analyze_failures` 无数据时回退全量，视图/报告未排除测试/归档，`.json` 视图输出 Markdown 包裹，导出可能计入报告自身任务。
- **修复**：新增 `reports.failure_counts` 统一口径：最近 N 天（默认 7）、只统计 `failed/timeout`、排除 `is_test=1` 与归档、`canceled/stopped` 单列；`.json` 视图写纯 JSON；`export_report` 默认排除测试/归档/自身任务，报告头写统计范围、排除规则与生成时快照；`cleanup_legacy_test_jobs` 先备份再把历史测试任务标 `is_test=1` 并软归档，跳过 `[模板]` 业务任务。
- **验证**：P8-3 43/43、P8-4 42/42；全量回归 953 项通过。

## 6. 工程化与验收证据

- **幂等迁移与备份**：`hubkit/store.py` `SCHEMA_VERSION = 16`；`migrate()` 仅在 `before < 16` 时执行，先 `backup(..., tag="pre-v16")`，再 `CREATE TABLE IF NOT EXISTS` / 查 PRAGMA 后 `ALTER TABLE ADD COLUMN`，最后写 `schema_version`；单测覆盖旧库升级保留行、重复迁移不重复补列、迁移必留备份。
- **测试矩阵（953 项通过，真实记录）**：单测 53；P4 37；P6-1 67、P6-2 103、P6-3 95、P6-4 48、P6-5 44、P6-6 34、P6-8 22、P6-9 22；P7-1 42、P7-2 47、P7-3 46、P7-4 52；P8-0 43、P8-1 68、P8-2 45、P8-3 43、P8-4 42。合计 953；每次前端改动执行 `node --check web/app.js`。
- **Git 与版本**：原私有仓库 19 个提交、15 个附注标签 `v1.5.0`–`v2.0.4`（HEAD `243e0fb`）；公开快照从 `v2.0.4` 开始，旧历史与旧 tag 不进入公开仓库；`data/` 与凭证不入库。
- **认知资产**：`docs/cognition/` 下 11 份 Markdown（00–08 + AGENTS.md + README.md），覆盖架构、依赖、API 契约、数据模型、流程风险、决策记录。
- **规模统计**：`hub.py` 8128 行；`hubkit/` 10 个代码文件 2784 行；`builtins/` 3 个 Python 文件 138 行；`web/` 3 个文件 5137 行；`tests/` 23 个 Python 文件 6386 行。API 路由字面量 67 个（30 个一级 `/api` 前缀组，96 处 path 匹配分支）；SQLite 实际 17 张表（含 `schema_version`，业务表 16 张）；只读视图 10 张。
- **代理口径**：文档口径 147 个代理 / 14 分类 = 146 固定（143 外部代理 + 1 `hub-selfcheck` + 2 只读视图 `builtin-stats`/`builtin-monitor`）+ 1 条自定义示例（`data/custom_agents/demo/`）。扫描复算外部代理 143，均有中文文案；当前 `data/hub.db` 的 `custom_agents` 有 3 条（含 2 条验收遗留登记，属运行数据，不代表产品能力；候选召回已排除夹具代理）。

## 7. 诚实边界与不能吹的点

- **单机单用户**：无登录/鉴权/多租户/权限模型，只监听 `127.0.0.1`；不能写成“企业级多租户平台”或“已做 RBAC”。
- **平台绑定**：凭证加密依赖 Windows DPAPI（非 Windows 直接报错不降级明文）；进程树清理依赖 `taskkill /T /F`；跨平台未验证。
- **模型能力边界**：仅在 v1.5.3 阶段历史联调过 DeepSeek Flash（`source=model`、`degraded=false`、3 步、confidence 0.55，ID 已脱敏，勿写进简历），本轮未复跑；规则草稿低置信、内容较薄，非高质量模型产出。本地 Ollama 长周期、重包联网安装仍是手工/未全量验证；`npm/web` 与 Gradio 实拉未全量验证。
- **不做/不自动做**：不自动启动 Qdrant/Ollama（缺服务诊断给 `missing_service`）；不自动外发/发布；不改外部代理源码；不做 MCP、RPA、浏览器执行器、成本统计、熔断、分布式锁、异步框架、自动批量全局装依赖。
- **技术债**：`hub.py` 8128 行偏大，已拆 `hubkit/` 9 个子模块与 `builtins/`，但路由与调度主流程仍在单体；`web/app.js` 未构建化。
- **文档口径**：README 顶部/文末、`hubkit.__version__ = 2.0.4`、`git tag v2.0.4` 与验收文档已统一为 `2.0.4`；品牌统一为 Agent Dock（代理坞），`README:339` 文案口径已修正为 144 条（143 外部 + 1 自检，2 个视图代理文案在 `hub.py` 内置声明中）。
- **扫描限制**：公开脱敏阶段未启动服务，`/api/health` 未实时取到；此前实测 `version=2.0.4`/`schema=16`/`python_exe_mismatch=false`/`credentials.error=null`。

## 8. 面试高频追问 Q&A

**Q1：为什么不用 LangChain/Airflow/FastAPI？**
A：定位是单机个人效率工具与工程样本，约束是零第三方运行时依赖、外部代理不改源码、Windows 原生可跑。标准库 `http.server` + SQLite + 线程队列足够覆盖单机任务模型，能力层拆在 `hubkit/` 保持可替换边界。零依赖是明确取舍，不是任何场景最优。

**Q2：没有鉴权为什么还算安全？**
A：它只监听本机 `127.0.0.1`，前提是单用户本机工具、不做公网部署。安全投入集中在本地风险：DPAPI 凭证加密、四道脱敏、子进程环境白名单、bundle 白名单、产物路径 `commonpath` 校验。若对外开放，必须先补鉴权、CSRF、TLS 和多用户隔离，我不会说它现在能直接上公网。

**Q3：模型输出不稳定怎么办？**
A：三层：防截断（`max_tokens` 下限 8192，识别 `finish_reason=length`）；归一化与校验（`step_id` 字符串/空值归一、空超时回退、代理/凭证/超时/步骤数校验）；失败降级（模型不可用或限流时走规则召回草稿，明确标 `degraded=true` 与“内容较薄”，必须人工确认）。真实联调过 DeepSeek Flash；本地 Ollama 长周期仍是手工待办。

**Q4：Windows 端口竞态和进程清理怎么解决？**
A：端口从 8601–8999 池分配，Windows 绑定设 `SO_EXCLUSIVEADDRUSE`；停止用 `taskkill /PID <pid> /T /F` 杀进程树；启动时 `cleanup_orphans` 结合 runtime handle 与端口探活清理孤儿；取消后验收端口释放。限制是强绑定 Windows。

**Q5：环境“装好了但跑不起来”怎么避免假阳性？**
A：早期只查 pip metadata 会假阳性，后改为在目标 venv 里真实 `importlib.import_module` 顶层包，并用 AST 探测入口 import，缺失最多补装一次且最多 3 个，写 `ENV_EXTRA_INSTALLED=` 与 `verified=true`；不可补装如实 failed 并保留脱敏日志。这不等于自动装齐所有重依赖。

**Q6：任务卡在 preparing 怎么恢复？**
A：环境任务快速完成/失败可能丢回调。v2.0.2 用回调 + `ensure_workers` + `tick_once` 三路对账，`scan_preparing_jobs/retry_preparing_job_env/continue_preparing_job` 扫描异常与超时，`env_prepare_timeout_sec` 超时失败 `env_timeout`；失败可用 `fix-env` 补建环境后重跑（复用 active 环境任务）。

**Q7：hub.py 8000 多行为什么不继续拆？**
A：这是已知技术债，不是卖点。已把安全、运行时、存储、cron、能力卡、规划器、报告、视图、模板拆到 `hubkit/`（9 个子模块 2700+ 行），但路由、任务执行和 env 状态机仍在 `hub.py`。取舍是单文件启动、零依赖、验收可回归；若要做团队服务化，应拆应用层/领域服务并引入正式测试框架和类型检查。

**Q8：为什么不做多用户、权限、成本统计？**
A：定位是本地个人工作台，显式非目标包括多用户/鉴权/公网、成本账单、MCP、RPA、熔断、分布式锁、异步框架。这些会显著增加复杂度却偏离真实场景。优先补单机体验断点（环境恢复、报告口径、模板隔离），而非堆功能列表。

**Q9：953 项验收是“953 个测试”吗？**
A：不夸大：53 个单元测试 + 18 个阶段验收脚本的 900 项通过检查，合计 953 项；另有 `node --check web/app.js` 通过。验收偏向端到端/契约/静态断言，不等于覆盖率 100%，也不替代真实模型质量评估。

**Q10：哪些东西还没实测或仍需手工？**
A：本地 Ollama 长周期、`npm/web` 代理、Gradio 实拉、真实重包联网安装、跨平台运行未全量验证；DeepSeek Flash 仅一次完整联调样本；本次只读扫描未重启服务取 `/api/health` 实时值。简历中应写“已实现并有代码/验收路径”，不写成“全量生产验证”。

## 9. 证据索引（路径与可复核命令）

| 主题 | 文件/命令 |
| --- | --- |
| 版本与 schema | `hubkit/__init__.py`（`__version__="2.0.4"`）、`hubkit/store.py`（`SCHEMA_VERSION=16`）、`git tag --list` |
| 总览/使用 | `README.md`、`docs/06-final-handoff.md`、`docs/最终验收汇总.md` |
| API 与路由 | `hub.py`（`/api/...` 字面量 67 个；`Handler.api_get/api_post/api_patch/api_delete`） |
| 安全 | `hubkit/security.py`（DPAPI、`redact_text`、`build_child_env`）、`hub.py redact/log_message` |
| 运行时 | `hubkit/runtime.py`（`PortPool`、`SO_EXCLUSIVEADDRUSE`、`kill_tree`、`cleanup_orphans`） |
| 存储迁移 | `hubkit/store.py`（`SCHEMA_VERSION`、`migrate`、`backup`）、`tests/test_hubkit.py` |
| 规划器 | `hubkit/planner.py`（`rule_plan`、`call_model`、`normalize_plan`、`validate`、`depth_ok`） |
| 能力卡 | `hubkit/capability.py`、`registry.py`、`data/descriptions_zh.json` |
| 视图/报告 | `hubkit/views.py`、`hubkit/reports.py`、`hub.py view_payload/failure_counts/export_report` |
| 模板与内置动作 | `hubkit/workflows.py`、`builtins/workflows/*.json`（6 个）、`hub.py run_builtin_step` |
| 环境中心 | `hub.py env_task_detail/start_env_task/scan_preparing_jobs/fix_env_and_retry_job` |
| 编排回退 | `hub.py clone_plan/void_plan`、`/api/plans/<id>/clone|regenerate|void`、`web/app.js` |
| 认知资产 | `docs/cognition/00-project-overview.md` ~ `08-delta-vs-existing.md`、`AGENTS.md`、`README.md` |
| Git 证据 | `git log --oneline -20`、`git tag --list`、`git status --short`（扫描时 clean） |
| 复核命令 | `python hub.py --port 8720 --open`；`node --check web/app.js`；`python tests/acceptance_p8_4.py`（需服务运行） |

## 10. 30 分钟演示脚本

1. **启动总览（3 分）**：`python hub.py --port 8720 --open` → 总览展示代理/分类、在途任务、近 7 天成功率细条、治理视图与左侧我的任务。
2. **智能体库（4 分）**：按分类/标签筛选，打开能力卡，说明入口/依赖/凭证键名/中文说明来源（`registry.py` + overrides）。
3. **模板与确认（6 分）**：工作流页选「工作流评测与监控」，展示 3 个 builtin 步骤 → 实例化为计划 → 展示摘要/风险/步骤原样保留 → 校验 → 确认建任务。
4. **编排回退（4 分）**：对已确认计划点「返回修改（复制为新草稿）」/「重新生成」/「作废当前计划」，强调旧计划与原任务保留；步骤条可点击回退。
5. **任务与产物（5 分）**：打开任务工作区看步骤时间线、DAG、输入变量、产物预览/下载、日志与失败卡片（Qdrant/Ollama 缺失显示 `missing_service`，不自动启动）。
6. **环境页（4 分）**：环境一级页看阶段条/百分比/耗时/详情抽屉（venv、解释器、命令、日志、重试/取消/打开目录），说明真实 import 校验与 preparing 三路对账。
7. **凭证与报告（3 分）**：凭证页只展示键名/指纹，说明 DPAPI 与子进程白名单；运行 `export_report` 展示统计范围/排除规则/生成时快照，说明历史测试噪音已备份并软归档。
8. **收尾（1 分）**：展示 `git tag --list`（v1.5.0–v2.0.4）、`docs/cognition` 11 份文档与验收汇总，诚实说明边界与手工待办（Ollama/web/gradio/重包安装未全量验证）。