# Agent Dock（原 Agent Hub）最终交接（v2.0.3 历史阶段 · 当前口径见 README 2.0.4）

> 历史说明：本文件主体定稿于 v2.0.3，v2.0.4 收口见文末；当前版本 2.0.4，953 项为本地历史验收记录（非 GitHub Actions CI）。

定稿时间：2026-12-17
定稿口径（当时）：服务 `2.0.3` / schema 16（v16） / 147 代理（146 固定 + 1 条自定义示例）/ 14 分类
Git：本地仓库 `<PROJECT_ROOT>`，当时附注 tag `v2.0.3`；保留 `v1.5.0`–`v2.0.2` 全部旧 tag（历史阶段当时无远端、未 push；公开快照从 v2.0.4 开始）

## 1. 本轮做了什么（P6-5 + P6-6 + P6-8 + v1.5.4 + v1.5.5 + v1.6.0 + v1.7.0）

### 1.1 P6-5（上一轮，已归档）

只做收口，不加功能、不改 schema、不改外部代理仓库：

| 项 | 处理 |
| --- | --- |
| 版本漂移 | `hub.py` `/api/health.version` 与 `hubkit.__version__` 统一为 `1.5.1`；`__all__` 从 4 个补全为 8 个真实子模块 |
| 归档口径 | `overview()` 今日计数加 `archived_at IS NULL`：归档任务立即从「今日完成」减去，与左侧列表同语义 |
| 死常量 | 删除 `hubkit/reports.py` 的 `ARTIFACT_MIN=1200`；行为不变——步骤有输出就写 `data/runs/<id>/step-N.md` |
| 坏 JSON | `Handler.body()` 不再静默返回 `{}`：空 body 仍是 `{}`，非空坏 JSON / 非对象一律 400，文案含「不是合法 JSON」 |
| 凭证可观测 | `/api/health.credentials.error`：正常 `null`，DPAPI 解密失败给可读原因；不含密文/明文，不阻止启动 |
| 静态路径 | `static()` 改用 `os.path.commonpath` 判定归属，避免同前缀相邻目录绕过；扩展名白名单与 404 JSON 保持不变 |
| LICENSE | 根目录新增 MIT `LICENSE`（2026 / `agent-hub`；公开快照署名更新为 `luxselen`） |

前端静态资源 `?v=24 → ?v=25`；`node --check web/app.js` 通过。

### 1.2 P6-6（本轮：认知资产入库 + 5 项一致性收口）

只修一致性并入库，不加功能、不改 schema、不改外部代理仓库：

| 项 | 处理 |
| --- | --- |
| 端口口径 | README 由旧口径改为「端口池 `8601–8999`，最多 399 个」；端口池代码未动 |
| 启动脚本 | 删除 `启动中台.cmd` 首行孤立 `bat`；保留 `cd /d` 与 `python hub.py --port 8720 --open`，CRLF、UTF-8 无 BOM |
| GET refresh | `GET /api/agents/refresh` 由空壳 `{"ok":true}` 改为 405「请使用 POST /api/agents/refresh」；POST 行为不变 |
| Server 头 | `server_version = "AgentHub/" + HUB_VERSION`；`health.version` 也读 `HUB_VERSION`，服务侧单一版本源 |
| 注释对齐 | `load_settings` 注释改为「解密失败降级为空 map（不阻止启动），原因写入 credentials.error」；行为不变 |
| 版本 | 1.5.2；前端 `?v=25 → ?v=26`；README/汇总/认知资产同步 |
| 认知资产 | `docs/cognition/` 11 份 Markdown 纳入本地 Git，tag `v1.5.2` |

### 1.3 P6-8（本轮：真实联调修复入库 + 解释器一致性）

只收口真实联调发现的问题，不加新功能、不改 schema、不改外部代理仓库：

| 项 | 处理 |
| --- | --- |
| `bad_plan` 根因 | DeepSeek Flash 在 1600/4096 tokens 下输出被截断，`finish_reason=length`；不是 Markdown 围栏或前后说明 |
| 截断修复 | OpenAI 兼容接口 `max_tokens` 下限 8192；`finish_reason=length` 返回明确「截断」错误；日志写脱敏截断样本 |
| JSON 提示词 | system prompt 明确「只输出一个 JSON 对象，不要 Markdown 围栏或前后说明」 |
| 解释器一致性 | `/api/health.env.python_exe_mismatch` 布尔提示；本机把 `python_exe` 对齐到服务解释器后重扫，streamlit ready 65 个 |
| 真实联调（历史记录） | 一次历史计划（ID 已脱敏）：`source=model`、`degraded=false`、3 步、置信度 `0.55` |
| streamlit serve（历史记录） | 一次历史任务（ID 已脱敏），端口 8601，页面 200 + `/_stcore/health=ok`，取消后端口释放 |
| 版本 | 1.5.3；前端未改，`?v=26` 保持不变；README/汇总/认知资产同步 |

### 1.4 v1.5.4（本轮：计划空值修复）

只做空值兜底，不改 schema、不加新功能、不改外部代理仓库：

| 项 | 处理 |
| --- | --- |
| `TypeError` 根因 | 模型返回 `step.timeout_sec=null` / `plan.confidence=null`；`depth_ok()` 直接比较 `None >= None`，`validate()` 把 `null` 当非法超时 |
| 后端防护 | `normalize_plan()` 补齐 `timeout_sec` / `confidence`；`validate()` 接受 `default_timeout` 并回退；`depth_ok()` 先判空再比较 |
| 默认超时 | `timeout_sec=null` 回退 `settings.default_timeout`（默认 900 秒），不再报错 |
| 前端回退 | `timeout_sec` 读取统一改为 `??`；计划步骤回退 `settings.default_timeout`，代理表单回退 300/30 |
| 版本 | 1.5.4；前端有改动，`?v=26 → ?v=27`；README/汇总/认知资产同步 |

### 1.5 v1.5.5（本轮：主操作防重 + 治理非目标）

只做前端主操作防重与文档化，不改 schema、不加后端功能、不改外部代理仓库：

| 项 | 处理 |
| --- | --- |
| 防重根因 | 主操作按钮双击会重复建任务、重复保存、重复装依赖；页面重绘后局部布尔锁会丢 |
| 前端防重 | `web/app.js` 新增 `inFlight Set` + `withBusy()`；点击立即 `disabled` / `aria-busy=true` / loading 文案，`finally` 恢复 |
| 目标隔离 | key 用 `操作:目标 id`，如 `compose:confirm:<plan_id>`、`job:cancel:<job_id>`；页面重绘后同 key 点击仍被拦 |
| 覆盖范围 | 生成/校验/确认/拒绝计划、下发、凭证保存/测试、设置保存、接口保存/测试/默认、代理保存、重跑/停止/取消、链路自检 |
| 治理非目标 | 不做 MCP、不引跨进程熔断、不引分布式锁、不引异步框架、不加服务端幂等键；只保证同一浏览器主操作 |
| 版本 | 1.5.5；前端有改动，`?v=27 → ?v=28`；README/汇总/认知资产同步 |

### 1.6 v1.6.0（本轮：傻瓜式环境 / 依赖管理与批量安装）

只做环境准备与批量安装，不改外部代理仓库、不引入第三方运行时依赖：

| 项 | 处理 |
| --- | --- |
| schema v11 | 新增 `env_tasks` 表（状态/阶段/进度/日志路径/pid/错误/批次/重试来源）与 3 个索引；`jobs` 增加 `env_task_id`、`retry_env_task`；启动自动备份 `pre-v11` 并幂等迁移 |
| 环境任务引擎 | 并发队列（`env_concurrency` 默认 2，1–4）、独立 venv 创建/复用 + pip 安装 + stdlib 校验；进度解析、脱敏日志 `data/logs/env-<id>.log`；取消/超时 kill 进程树；重启把运行中任务标 `interrupted` 并清理孤儿；`retry-interrupted` 一键重试 |
| 自动准备环境 | 建任务时步骤里存在 `needs_env` 代理 → 自动建环境任务，任务进入 `preparing`（带 `env_task_id`），环境就绪后自动 `queued` 并继续检查链上后续代理；环境失败则任务 `failed(env_install_failed)` |
| 批量安装 | `POST /api/env/tasks/batch`：最多 60 个、去重；无依赖 / 独立环境已就绪 / 主解释器已满足 → skipped；未知代理 → error；返回批次 id 与 created/reused/skipped/errors |
| 缺包补建并重跑 | 任务因 `missing_package` 失败时 `POST /api/jobs/<id>/fix-env` 创建环境任务，成功后自动重跑原任务；非终态 409、未知任务/代理 404、无依赖或无失败步骤 400 |
| 设置 4 项 | `auto_prepare_env`（默认 true）、`env_concurrency`（1–4，默认 2）、`pip_index_url`（留空默认源，只接受 http(s)）、`env_timeout_sec`（30–7200，默认 1800）；health/env_status 带 `env_tasks` 摘要 |
| 前端 | 任务页「环境任务」抽屉（计数/进度/取消/重试/日志增量轮询/重试全部中断）；智能体库勾选 +「批量建环境」预检与结果；代理详情运行环境建环境/日志；调度台/编排页环境预检；任务工作区「准备环境」进度与「补建环境并重跑」；设置页 4 项；缓存键 `?v=28 → ?v=29` |
| 解释器一致性 | 一键安装仍用 `settings.python_exe`，服务运行用当前 `sys.executable`；`env.python_exe_mismatch` 提示不一致但不阻止启动；本机两者一致 |
| 版本 | 1.6.0；README/汇总/认知资产同步；新增 `tests/acceptance_p7_1.py` |

## 2. 测试与证据

服务先起：`python hub.py --port 8720`

```bat
python -m unittest discover -s tests -p "test_*.py"
python tests\acceptance_p4.py
python tests\acceptance_p6_1.py
python tests\acceptance_p6_2.py
python tests\acceptance_p6_3.py
python tests\acceptance_p6_4.py
python tests\acceptance_p6_5.py
python tests\acceptance_p6_6.py
python tests\acceptance_p6_8.py
python tests\acceptance_p6_9.py
python tests\acceptance_p7_1.py
node --check web\app.js
```

### 1.7 v1.7.0（工作流模板库与内置场景工作流）
| 项 | 说明 |
| --- | --- |
| schema v12 | 新增 `workflow_templates` 表与分类索引；`steps` 增加 `step_type/action/action_args_json/timeout_sec`，`jobs` 增加 `template_id/batch_id`；启动自动备份 `pre-v12` 并幂等迁移 |
| 模板 | `builtins/workflows/*.json` 6 个内置模板（前 3 个零凭证），`PATCH/DELETE` 内置返回 409，可复制为自定义 |
| 内置动作 | 白名单 `refresh_view/export_report/render_digest/analyze_failures/render_template_text`；直接算并落快照不递归建任务；禁止 send/publish 类动作 |
| 实例化 | 计划/直接任务（强制 `confirm=true`）/定时/批量（≤20 条，`batch_id` 逐条结果）；变量校验、缺凭证仅提示键名 |
| 前端 | 编排页/调度台「工作流模板」抽屉，分类浏览、复制、编辑 JSON、步骤/风险/输出预览；缓存键 `?v=30` |
| 测试 | 新增 `tests/acceptance_p7_2.py`（47 项）；`node --check` 通过 |

结果：单测 50/50、P4 37/37、P6-1 67/67、P6-2 103/103、P6-3 95/95、P6-4 48/48、P6-5 44/44、P6-6 34/34、P6-8 22/22、P6-9 22/22、P7-1 42/42、P7-2 47/47，合计 **611 项全绿**；`node --check` 返回码 0。逐条真实输出见 `docs/最终验收汇总.md` 第 4 节、第 10–14 节。

## 3. 当前状态如何自查

```bat
curl http://127.0.0.1:8720/api/health
```

关注五个字段：

- `version` = `2.0.3`
- `db.schema_version` = `16`
- `migration.from == migration.to == 11`（幂等）
- `env_tasks` 摘要（queued / running / success / failed / interrupted / stopped / active / total）与 `env` 计数
- `credentials.error` = `null`（若非空，说明 DPAPI 解密降级，按提示重填凭证）
- `env.python_exe_mismatch` = `false`（若为 `true`，一键安装与服务解释器不一致，界面型代理可能未就绪）

`GET /api/overview` 的 `jobs.today_total / today_success / today_failed` 只统计当天创建且未归档的任务。

## 4. 手工待办（自动验收无法替代）

1. **真实 Key 联调（P6-8 历史完成）**：DeepSeek Flash 曾跑通 `source=model`、`degraded=false`（计划 ID 已脱敏）；后续换 Key/换模型仍建议重跑一次。
2. **本地 Ollama**：`ollama serve` + `ollama pull qwen2.5:7b` 后，用默认「本地 Ollama」接口再跑一次规划。
3. **web / streamlit 代理实拉（P6-8 历史完成）**：streamlit 曾在 8601 端口验证后取消（任务 ID 已脱敏）；web 类代理仍建议另挑 1 个实拉。
4. **限流真实请求**：真实 Key 下把接口限额设 2，连点 3 次规划，第 3 次应出现「rate_limit：本小时已用 2/2，降级为规则」。
5. **LICENSE 署名**：当前版权行已更新为 `Copyright (c) 2026 luxselen`，如需对外发布可按需替换为真实姓名或组织名。

## 5. 明确不再做的范围

- 多用户 / 鉴权 / 公网部署（当前只监听 `127.0.0.1`）
- 成本统计、账单与配额系统（限流只是进程内轻量拦截）
- RPA、浏览器自动化执行器
- 拆分 `hub.py`（约 4500 行的上帝模块）与 `web/app.js`
- 真实模型质量评测、自动装齐代理依赖
- schema 变更（当前 v11；若未来必须改，需幂等迁移 + 迁移前备份）

## 6. 继续维护看哪里

- 运行与使用：`README.md`
- 阶段结论与测试输出：`docs/最终验收汇总.md`
- 架构、依赖、接口契约、数据模型、流程与风险、决策记录：`docs/cognition/` 下 `00`–`08` 与 `AGENTS.md`
- 历史快照：`docs/项目全景说明.md`（顶部已标注为历史版本）

### 1.8 v1.8.0（变量管道 / 人工审批关卡 / 产物中心）
| 项 | 说明 |
| --- | --- |
| schema v13 | `jobs.inputs_json`、`steps.alias/pause_for_approval/approved_at/approval_note`；备份 `pre-v13` 并幂等迁移 |
| 变量管道 | `{{inputs.x}}` / `{{prev}}` / `{{steps.sN.output|artifact}}` / `{{steps.alias.output|artifact}}`；未来与自身引用 400；运行期未定义 `undefined_variable`；超长变量落 `var-step*.md` 并附路径 |
| 人工审批 | 步骤 `pause_for_approval` 触发 `waiting_approval`（非终态）；`approve/reject` API、备注与事件；后续步骤跳过；待审批可取消；商品/客服模板首步暂停 |
| 产物中心 | `/api/artifacts*` 列表/预览(200KB 截断)/下载/ZIP 导出，路径穿越与非白名单 404；前端抽屉与待审批操作；缓存键 `?v=31` |
| 测试 | 新增 `tests/acceptance_p7_3.py` 46/46；P7-2 兼容审批自动通过 47/47 |

结果：单测 50/50；P7-1 42/42、P7-2 47/47、P7-3 46/46，合计 **657 项全绿**（其余阶段同前）。

### 1.9 v1.9.0（步骤 DAG / KPI 视图 / 配置包 / 清理策略）

| 项 | 内容 |
|---|---|
| schema v14 | `steps.depends_on_json`；幂等迁移并备份 `pre-v14` |
| 步骤 DAG | workspace 返回 `dag.nodes/edges`；前端原生节点/连边/状态着色；缓存键 `?v=32` |
| 只读视图 | `workflow_kpi`、`artifact_summary`，含 summary 指标 |
| 配置包 | `GET /api/export/bundle`、`POST /api/import/bundle`（zip 或 base64，冲突跳过/force 覆盖，白名单与路径穿越校验） |
| 清理策略 | `/api/maintenance/cleanup` 默认 dry-run、`apply=true` 真删，保护 pinned/活动/待审批 |
| 结果 | P7-4 52/52；合计 709 项全绿；tag `v1.9.0` |

### 2.0 v2.0.0（端到端验收与最终收口）

| 项 | 内容 |
|---|---|
| 验收脚本 | 新增 `tests/acceptance_p8_0.py` 43/43，端到端覆盖模板/变量/审批/DAG/产物/视图/bundle/cleanup |
| 总回归 | 全量 752 项全绿，`node --check` 通过 |
| 版本口径 | 服务 `2.0.0` / schema `14` / 前端 `?v=33`；附注 tag `v2.0.0` |

### 2.1 v2.0.1（真实体验断点修复，schema v15）

| 项 | 结果 |
|---|---|
| 计划归一化 | `step_id="s1"/depends_on=["s1"]` 统一归一化为整数；确认补丁落库前归一化；非法/重复仍 400；0812 计划恢复可校验 |
| 环境真校验 | 真实 `importlib.import_module` + 入口 import 探测；缺失模块最多一次/最多 3 个自动补装，日志 `ENV_EXTRA_INSTALLED=`、venv `verified=true`；不可补装如实 failed；成功回写 `finished_at` |
| 前端体验 | 一级导航「工作流」三 Tab；确认后直达结果工作区；工作区展示输入变量/产物文件/步骤输出摘要；规则草稿提示并默认展开；批量实例化含任务链接 |
| 降噪与重跑 | `jobs.is_test`（schema v15）+ `include_test/exclude_test`；21 条历史噪音软归档；重跑名单后缀去重 + 5 秒后端幂等 |
| RAG 风险 | 覆盖层补 Qdrant/Ollama/模型/常驻服务前置；计划风险动态端口探测标注 `service_prerequisite` |
| 验收与版本 | 新增 `tests/acceptance_p8_1.py` 68/68；P8-0 回归 43/43；全量 823 项全绿；版本 `2.0.1` / schema `15` / 前端 `?v=34`；tag `v2.0.1` |


### 2.2 v2.0.2（真实体验断点修复，schema v16）

| 维度 | 本轮落地 |
|---|---|
| preparing 闭环 | 环境成功/失败回调 + `ensure_workers` + `tick_once` 三路扫描对账；`retry-env`/`continue` 手动出口；超时 `env_prepare_timeout_sec` 默认 600；失败保留 `env_task_id` |
| 环境入口与进度 | 新增「环境」一级页；阶段条/百分比/耗时/当前包/`progress_detail`/日志/取消重试；测试/归档默认隐藏；批量重试失败与清理测试环境（先备份后软归档） |
| 模板与结果交付 | 修复实例化抽屉空白与按钮启用逻辑；工作区 preparing/失败闭环；产物中心与工作区导出到目录（`artifact_export_dir`）；设置页新增两个字段 |
| 数据与降噪 | schema v16 自动备份 `pre-v16` 幂等迁移；历史噪音备份后统一 `is_test=1` + 软归档；任务页走后端 `exclude_test=1`；验收任务标记与真实模板保持可区分 |
| 版本与验收 | 新增 `tests/acceptance_p8_2.py`；服务 `2.0.2` / schema `16` / 前端 `?v=35`；tag `v2.0.2`；历史阶段当时无远端、未 push |


### 2.3 v2.0.3（外部服务诊断、环境详情、报告去噪、任务页交互；schema 保持 16）

| 项 | 结果 |
|---|---|
| A 外部服务诊断 | `WinError 10061`/`Connection refused`/`ECONNREFUSED` + Qdrant(6333)、Ollama(11434/model not found)、本地 7777 → `missing_service`；不误判缺包/缺凭证；RAG 能力卡/计划风险/失败卡片展示「需本地 Qdrant + Ollama + 模型；非一次性脚本/常驻 AgentOS」与可执行建议 |
| B 环境详情 | `GET /api/env/tasks/<id>` 返回 `detail`（venv/解释器/实际命令/阶段/进度/耗时/日志/打开目录）；前端详情抽屉支持终端日志增量、可复制命令、重试/取消/打开环境目录；环境页筛选与任务页一致并默认隐藏测试 |
| C 报告去噪与 task.md | `export_report` 默认排除 `is_test=1` 与归档，支持 `job_id/batch_id/template_id` 范围和 `include_test=true`；report.md 标明统计范围与排除规则；任务终态回写 `task.md` 含输入/步骤状态/错误诊断与建议/日志与产物路径 |
| D 任务页交互 | 统一 `.switch.sw`/`.seg-btn` 样式与语义（关闭=隐藏、开启=显示），默认隐藏测试/验收与归档；筛选/开关/轮询局部刷新 `#jtable`、保留滚动、轻量加载态；左侧「我的任务」不受影响 |
| 版本与验收 | 服务 `2.0.3` / schema `16` / 前端 `?v=36`；新增 `tests/acceptance_p8_3.py`；旧 868 项回归全绿；附注 tag `v2.0.3`；历史阶段当时无远端、未 push |

## v2.0.4 合并收口（schema 仍 16 / 前端 ?v=37）

- 版本口径：服务 `2.0.4` / schema `16` / 前端 `?v=37`；新增 P8-4 验收脚本 `tests/acceptance_p8_4.py`；公开快照从 v2.0.4 开始打一个干净 tag，旧历史与旧 tag 仅保留在私有归档。
- 验收口径：953 项自动检查 = 53 项单元测试 + 18 个阶段验收脚本 900 项；属本地历史验收记录，仓库未配置 GitHub Actions CI。
- 统一过滤：`analyze_failures`、只读视图 `failure_reasons`、`export_report` 统一排除 `is_test=1` 与归档任务；失败口径仅 failed/timeout，`canceled/stopped` 单列不计入；视图按 7 天窗口与根因分析对齐并带生成时快照元数据。
- 历史噪音：清理前备份到 `data/backup/`；`P71自动准备*`、`P7-3 未定义变量`、`验收自动准备*`、`P8*`、`P6*` 等统一 `is_test=1` 并软归档；`[模板]` 真实业务任务不误伤；清理接口 `POST /api/maintenance/cleanup-legacy-tests`。
- 报告与产物：`view-failure_reasons.json` 为纯 JSON（含生成时快照与统计窗口）；`report.md` 头部带统计范围、排除规则与生成时快照说明，排除报告自身任务；`task.md` 失败任务完整保留输入、步骤状态、诊断建议与日志路径。
- 模板隔离：模板实例化 `mode=plan` 保留 `step_type=builtin/action/action_args`，解析失败返回 400 不静默替换；需求规划 prompt/requirement 与用户输入一致，前端模板状态与需求输入状态隔离（`resetComposeState` / `S.compose.tpl` / `reqText`）。
- 测试代理排除：候选召回（规则与模型上下文）排除名称/id/目录命中 `验收`、`acc_p*`、`P6/P7/P8`、`自动准备`、`data/custom_agents/demo` 的夹具/demo 代理；需求「盘点零凭证代理，设计自检→汇总报告两步计划」生成 `hub-selfcheck` + `export_report` 两步计划。
- 编排回退：新增 `POST /api/plans/<id>/clone`（返回修改复制新草稿）、`regenerate`（重新生成）、`void`（作废当前计划）；旧计划与原任务保留不删除；前端步骤条可点击回退，确认后按钮不误导并显示「返回修改（复制为新草稿）/重新生成/作废当前计划」。

