# Agent Dock（代理坞，原 Agent Hub）面试追问速查（诚实版）

> 配套 `agent-hub-resume-brief.md` 与 `agent-hub-facts.json`；所有回答避免夸大，未实测项明确说“代码/验收路径存在，手工待办”。

## 1. 一句话项目介绍

Agent Dock（代理坞，原 Agent Hub）是我独立做的本地多智能体调度平台：把 147 个代理 / 14 分类（146 个固定 = 143 外部扫描 + 1 自检 + 2 只读视图，另有 1 条自定义示例）统一登记成能力卡，用 Python 标准库 + SQLite + 原生 JS 实现任务队列、状态机、链式 DAG、定时、凭证加密脱敏、运行环境自动准备、审批、内置工作流模板、产物导出和 PM 半自动编排；当前 v2.0.4 / schema 16，累计 953 项本地历史验收检查通过（非 CI）。

## 2. 高频追问与回答

- **为什么不用现成 Agent 框架？** 单机个人工具、零第三方运行时依赖、外部代理不改源码是明确约束；标准库够用，能力层放 `hubkit/` 保留边界。代价是 `hub.py` 偏大、前端无构建，这是已知取舍。
- **系统安全吗？没有登录？** 只监听 `127.0.0.1`，前提是单机单用户，不对外。安全重点在本地密钥：Windows DPAPI 加密、四道脱敏（响应/日志/异常栈/前端）、子进程环境白名单、bundle 白名单、产物路径校验。不能直接公网部署。
- **为什么是 Windows 专用？** DPAPI 和 `taskkill /T /F` 绑定 Windows；非 Windows 凭证加密直接报错，不降级明文；跨平台未验证。
- **模型不稳定怎么办？** `max_tokens` 下限 8192，识别 `finish_reason=length` 截断为 `bad_plan`；`normalize_plan` 统一 `step_id`/依赖引用、空值回退；`validate` 校验代理/凭证/超时/步骤数；模型不可用或限流降级规则草稿并标注“内容较薄”，必须人工确认。
- **真实联调过什么？** 历史记录（v1.5.3 阶段，本轮未复跑）：DeepSeek Flash 产出过 `source=model`、`degraded=false`、3 步、置信度 0.55 的计划；单个 Streamlit 代理用 `streamlit run` 实拉到 200 与 `/_stcore/health=ok`（任务/计划 ID 已脱敏，勿写进简历）。本地 Ollama 长周期、npm/web 代理、Gradio 实拉、真实重包联网安装仍属手工/未全量验证。
- **端口竞态怎么处理？** 端口池 8601–8999（399 个），Windows 绑定 `SO_EXCLUSIVEADDRUSE` 独占；停止用 `taskkill /T /F` 杀进程树；启动时清理孤儿 runtime 与残留进程。
- **环境准备怎么避免“pip 有包但 import 失败”？** 在目标 venv 真实 `importlib.import_module` 顶层包 + AST 探测入口 import；缺失模块最多自动补 3 个并记录 `ENV_EXTRA_INSTALLED=`；不可补装如实失败。
- **preparing 卡死怎么修？** 回调 + `ensure_workers` + `tick_once` 三路对账；`scan_preparing_jobs`/`retry_preparing_job_env`/`continue_preparing_job` 处理超时与异常；`fix-env` 补建环境后重跑。注意不是所有重依赖都能自动补齐。
- **为什么 hub.py 不继续拆？** 已知技术债。已拆 `hubkit/` 9 个子模块和 `builtins/`，但路由与调度主流程仍在单体；下一步服务化才值得拆应用层与领域层。
- **953 项是什么？** 53 个单元测试 + 18 个阶段验收脚本的 900 项检查 = 953 项本地历史验收记录；`node --check web/app.js` 另行通过。不是 953 个独立业务需求，不代表覆盖率 100%，也不是 GitHub Actions CI 成果。
- **模板与需求怎么隔离？** 模板 `mode=plan` 保留 `step_type=builtin`/`action`/`action_args`，解析失败 400 不静默替换；前端模板状态与需求输入分开并在切换时清理；规则/模型候选都排除测试夹具代理（`验收`/`acc_p*`/`P6/P7/P8`/`自动准备`/`demo`）。
- **计划确认后还能改吗？** 能：`POST /api/plans/<id>/clone` 生成新 draft、`regenerate`、`void`；旧计划与原任务保留；前端步骤条可回退，确认后的按钮不会误导为重复确认。
- **报告口径怎么避免测试噪音？** `analyze_failures`、`failure_reasons` 视图、`export_report` 统一排除 `is_test=1` 与归档，只统计 `failed/timeout`，`canceled/stopped` 单列；默认 7 天窗口；`.json` 产物写纯 JSON；历史测试任务先备份再标测试并软归档，跳过 `[模板]` 业务任务。

## 3. 简历可用的量化数字

- 版本 `2.0.4` / schema `16` / 前端缓存 `?v=37`；原私有仓库 19 个提交、15 个标签 `v1.5.0`–`v2.0.4`，公开快照从 `v2.0.4` 开始。
- 147 个代理 / 14 分类（146 固定 = 143 外部扫描 + 1 自检 + 2 只读视图，另有 1 条自定义示例）；外部代理 143 条中文文案；6 个内置工作流模板、5 个 builtin 动作、10 张只读视图。
- `hub.py` 8128 行、`hubkit/` 2784 行、`web/` 5137 行、`tests/` 6386 行；API 路由字面量 67 个（30 个前缀组）；SQLite 17 张表（含 `schema_version`）。
- 953 项本地历史自动验收检查：53 项单测 + 18 个阶段验收脚本 900 项检查；`node --check web/app.js` 通过；非 GitHub Actions CI。
- 真实联调（历史记录、v1.5.3 阶段、本轮未复跑；仅证据，勿写进简历）：DeepSeek Flash 计划（`source=model`、`degraded=false`、3 步、confidence 0.55，ID 已脱敏）、Streamlit 代理（端口 8601、200、health ok、取消后释放，ID 已脱敏）。

## 4. 不要说的三句话

1. “企业级多租户/已做权限体系”——实际单机单用户、无鉴权、仅 127.0.0.1。
2. “全量生产验证/所有代理都跑通”——实际仅部分真实联调，Ollama 长周期、npm/web、Gradio、重包联网安装仍手工/未全量验证。
3. “规则计划就是大模型高质量产出”——规则降级草稿低置信、内容较薄，必须在 UI 明示并人工确认。