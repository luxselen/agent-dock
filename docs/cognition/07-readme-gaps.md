# 07 · README 缺口（README Gaps）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 版本口径 | `README.md` / 基线服务 `1.5.1`（HEAD `53a48f0`）→ P6-6 `1.5.2` → P6-8 `1.5.3` → v1.5.4 `1.5.4` → v1.5.5 `1.5.5` → v1.6.0 `1.6.0`（schema v11 / `?v=29`）→ v1.7.0 `1.7.0`（schema v12 / `?v=30`）→ v1.8.0 `1.8.0`（schema v13 / `?v=31`） |
| 生成时间 | 2026-12-17 |
| 覆盖范围 | 逐节阅读 README，与源码/实测行为对照；只诊断，不修改 README |
| 未覆盖项 | 读者主观可理解性；外部链接可达性（除文内相对路径外未逐个 HTTP 校验） |
| 证据级别 | **高**（每条缺口都指向 README 行与源码行） |

> 约束：本轮**不修改** `README.md`、业务代码与既有验收报告。以下为差距清单与建议补法。

---

## 1. 结论摘要

README 已经是一份可用的「快速开始 + 功能地图 + 验收口径」文档，P6-5 又补了版本号、归档口径、`credentials.error`、LICENSE、P6-5 验收命令。当前主要缺口集中在**运行前提**（Python 版本、仅 Windows）、**灾难恢复**（备份/还原步骤）、**安全边界**（无鉴权）、**排障**与**接口索引完整性**，以及少量数字/目录陈旧。

| 等级 | 数量 | 说明 |
| --- | --- | --- |
| P0（会直接卡住新用户或灾难恢复） | 3 | Python 3.10+、仅 Windows、备份还原步骤 |
| P1（影响可信度/运维效率） | 4 | 无鉴权说明、接口索引不全、排障段缺失、视图数量陈旧（启动脚本已于 P6-6 修复） |
| P2（细节一致性） | 4 | 400 vs 399、143 vs 147 表述、提示词库默认路径、数据入库策略 |

## 2. P0 缺口

### G1 · 未声明 Python 最低版本（3.10+）

- **现状**：README 只写「Python 3 标准库」。`[README.md:10]`
- **代码事实**：使用了 `str | None`、`dict[str, Any]` 等 3.10+ 语法（如 `[hub.py:100]`、`[hub.py:2405]`、`[hubkit/planner.py:238-239]`）。
- **后果**：用户用 3.9 启动会在导入/定义阶段直接报 `TypeError`，且错误不直观。
- **建议补法**：在「快速开始」前置条件写「Python 3.10+（本机验证 3.13.16）；仅标准库」。

### G2 · 未声明「仅 Windows」

- **现状**：全文没有平台限制声明；「零依赖、克隆即跑」容易被理解为跨平台。
- **代码事实**：DPAPI 加密、`taskkill /T /F`、`CREATE_NO_WINDOW`、`os.startfile` 均为 Windows 专用 `[hubkit/security.py:41-113]`、`[hubkit/runtime.py:117-122]`、`[hub.py:4417-4421]`；非 Windows 保存凭证会 `SecurityError`，启动时遇到明文 Key 会 `SystemExit(2)` `[hub.py:184-186]`。
- **后果**：Linux/macOS 用户会认为「项目坏了」，而非「平台不支持」。
- **建议补法**：在开头「一句话介绍」后加一行「运行平台：Windows（DPAPI / taskkill 绑定）；未做跨平台适配」。

### G3 · 没有备份与还原步骤

- **现状**：只在正文提「迁移前自动备份」与「迁移失败可直接换回去」，没有可执行步骤。`[README.md:245]`
- **代码事实**：备份落在 `data/backup/hub-<ts>-<tag>.db` `[hubkit/store.py:275-296]`；手工备份接口 `POST /api/backup` `[hub.py:4277-4281]`。
- **后果**：真出事时用户不知道该停服务、该复制哪个文件、该如何替换、如何验证。
- **建议补法**：新增「备份与恢复」小节，至少写清：
  1. 停服务（避免 WAL 半写）；
  2. 复制 `data/hub.db` 或调用 `POST /api/backup`；
  3. 还原时先备份当前库，再用备份文件覆盖 `data/hub.db`，同时删除 `hub.db-wal`/`hub.db-shm`；
  4. 启动后看 `/api/health` 的 `db.ok` 与 `schema_version`；
  5. 建议先 `PRAGMA integrity_check`（当前产品未内置，属手工步骤）。

## 3. P1 缺口

### G4 · 没有「无鉴权」的安全边界声明

- **现状**：只写「只监听 127.0.0.1」。`[README.md:174]`
- **代码事实**：全部 `/api/*` 无认证；`--host` 可改成 `0.0.0.0` 且代码不拦 `[hub.py:4457]`、`[hub.py:4490-4496]`；`/api/open` 可打开任意本地路径 `[hub.py:4410-4422]`。
- **后果**：用户可能把服务暴露到局域网，误以为「本机工具没人能访问」。
- **建议补法**：安全小节明确「无登录/无鉴权，仅适合本机单用户；不要用 `--host 0.0.0.0` 暴露到不可信网络；`/api/open` 会打开本地路径」。

### G5 · 接口索引仍不完整

- **现状**：README「HTTP 接口」列出了主要接口，但缺多条已实现路由。`[README.md:177-237]`
- **缺失项（对照 `[hub.py:3914-4451]`）**：
  - 健康与总览：`GET /api/health`、`GET /api/overview`、`GET /api/overrides`
  - 自定义代理：`GET/PATCH/DELETE /api/custom-agents/<id>`、`POST /api/custom-agents/preview|import`、`POST /api/custom-agents/<id>/preview`
  - 任务：`GET /api/jobs/sidebar`、`GET /api/jobs/<id>/workspace|events|result`、`PATCH /api/jobs/<id>`
  - 报告：`GET /api/reports/tasks|export|summary`
  - 运维：`POST /api/backup`、`POST /api/maintenance/cleanup`、`POST /api/open`、`GET /api/env/log`
  - 凭证：`POST /api/credentials/test`、`PATCH /api/credential-defs/<name>`
  - 定时：`POST /api/schedules/<id>` 的 `run-now`/`reset-failures`、`DELETE /api/schedules/<id>`
  - 提示词：`DELETE /api/prompts/<id>`
  - 设置：`PUT /api/settings`、`PUT /api/planner/config`
- **后果**：二次开发只能读源码；文档与实现漂移。
- **建议补法**：要么补全表格，要么明确「完整契约见 `docs/cognition/03-api-contracts.md`」。

### G6 · 没有故障排查段

- **现状**：无「起不来/代理全缺凭证/端口被占/日志在哪」的排障指引。
- **可写素材**：启动端口 +1 重试 `[hub.py:4488-4495]`；`/api/health` 的 `credentials.error` `[hub.py:3627-3631]`；`/api/env` 与 `/api/env/log` `[hub.py:4196-4207]`；`error_type` 诊断表 `[hub.py:1920-1938]`；`--verbose` `[hub.py:4455-4499]`。
- **建议补法**：加「常见问题」5 条：端口占用、Python 版本过低、DPAPI 解密失败、缺 Key/缺包、代理目录为空。

### G7 · `启动中台.cmd` 首行是孤立的 `bat`（P6-6 已修）

- **现状**：修复前脚本共 3 行，第 1 行是 `bat`，第 2–3 行才是 `cd /d` 与 `python hub.py`；P6-6 已删首行，当前为 2 行。`[启动中台.cmd:1-2]`
- **后果**：双击时命令行先报「'bat' 不是内部或外部命令」，随后仍会启动；用户会以为脚本坏了。自动化解析也可能被首行干扰。
- **建议补法**：删除首行。
- **状态**：**P6-6 已修**：首行改为 `cd /d <PROJECT_ROOT>`，保留 CRLF、UTF-8 无 BOM。

### G8 · 「八个视图」与当前导航不一致

- **现状**：历史 README 功能表曾写「app.js 2787 行 · 八个视图与交互」；v1.5.5 README 已改为目录树，不再写行数。
- **代码事实**：当前导航为 9 个可见项（总览/智能体库/调度台/任务/定时/提示词/凭证/编排/设置），另有隐藏的任务工作区与治理视图；`app.js` 2815 行 `[web/app.js:28-39]`。
- **建议补法**：README 保持目录树口径，若再加功能表则用「9 个可见导航 + 隐藏工作区/治理视图」，不写死行数。

## 4. P2 缺口

### G9 · 「最多同时跑 400 个」与 399 个端口不一致

- **现状**：README 在「已知限制」写「服务型任务端口从 8601 起自动分配，最多同时跑 400 个」。`[README.md:276]`
- **代码事实**：端口池是 `PortPool(8601, 8999)`，可用端口为 `8999 - 8601 + 1 = 399` 个（`[hubkit/runtime.py:24-56]`、`[hubkit/runtime.py:27]`）。「400 个并发」与「399 个端口」不可能同时成立。
- **建议补法**：把「400 个」改为「399 个（端口池 8601–8999）」，或把端口池扩到 8601–9000；同时把「147 个代理」（`[README.md:7]`）与「399 个端口并发」分开表述，避免读者把代理容量与端口容量混为一谈。
- **状态**：**P6-6 已修**：README 改为「端口池 `8601–8999`，最多同时跑 399 个」，端口池代码未动。

### P6-6 五项一致性收口（已修）

| # | 问题 | 修复 |
| --- | --- | --- |
| 1 | README「最多 400 个」与端口池 399 冲突 | README 改为「端口池 `8601–8999`，最多同时跑 399 个」；端口池代码未动 |
| 2 | `启动中台.cmd` 首行孤立 `bat` | 删除首行；保留 `cd /d` 与 `python hub.py --port 8720 --open`，CRLF、UTF-8 无 BOM |
| 3 | `GET /api/agents/refresh` 空壳返回 `{"ok":true}` | GET 返回 405「请使用 POST /api/agents/refresh」；POST 行为不变 |
| 4 | HTTP `Server` 头仍写 `AgentHub/1.0` | 改为 `"AgentHub/" + hubkit.__version__`，1.5.2 实测一致 |
| 5 | `load_settings` 注释写「直接抛错」但实际降级 | 注释改为「降级为空 map（不阻止启动），原因写入 credentials.error」；行为不变 |

### G10 · 提示词库默认路径未写

- **现状**：功能提到「提示词库」读外部目录，但没写默认值，也没写如何改。`[README.md:58]`
- **代码事实**：默认 `<PROMPT_LIB_DIR>`，可在设置里改 `prompt_lib_dir` `[hub.py:65]`、`[hub.py:74]`。
- **建议补法**：在「提示词」小节加一句默认路径与配置项名。

### G11 · 数据入库策略未写

- **现状**：README 讲目录，但没有独立的「版本管理边界」小节，也未说明仓库仅本地、无远端。`[README.md:24-42]`、`[README.md:174]`
- **事实**：`.gitignore` 采用「`data/*` 全忽略 + 白名单」；入库的只有 `data/descriptions_zh.json`、`data/overrides.json`、`data/custom_agents/demo/hello.py`；`settings.json`、`hub.db*`、日志、备份、venv、runs 全部忽略。`.gitignore:3-25`、`git ls-files data` 实测。
- **建议补法**：加「版本管理边界」小节，明确「运行数据与凭证不入库；人工资产白名单入库；仓库仅本地、无远端」。
- **状态**：**README 已部分补版本管理边界**：`[README.md:174]` 已写清白名单与忽略范围；仍缺独立小节与「无远端」说明。

### G12 · 目录树缺两个内置代理

- **现状**：目录树只列 `builtins/selfcheck.py`。`[README.md:24-42]`
- **事实**：同目录还有 `stats_view.py`、`monitor_view.py`（治理视图的驻留代理），且 `docs/` 下并无 `00~05` 认知文档。
- **建议补法**：补齐 3 个 builtins；`docs/` 树补 `cognition/`。

### G13 · PM 规划 `bad_plan` 诊断未写（P6-8 已补）

- **现状**：README 只写「无 Key 自动降级为规则」，未区分模型输出被截断与模型不可用。
- **事实**：DeepSeek Flash 在低 `max_tokens` 下 `finish_reason=length`，JSON 中途截断；P6-8 已把 OpenAI 兼容接口下限提到 8192，并在 `finish_reason=length` 时返回明确「截断」错误。
- **状态**：**P6-8 已补**：README「已知限制」写明 `max_tokens` 下限与 `bad_plan` 日志语义。

### G14 · 解释器一致性未写（P6-8 已补）

- **现状**：README 的「一键安装」未说明安装目标解释器与服务运行解释器的关系。
- **事实**：`/api/env/install` 使用 `settings.python_exe`，服务使用 `sys.executable`；两者不一致时 streamlit 代理会显示未就绪。P6-8 已在 `/api/health.env.python_exe_mismatch` 暴露布尔值，并把本机两者对齐。
- **状态**：**P6-8 已补**：README 快速开始与「已知限制」已写明对齐方法，健康检查新增布尔字段。

### G15 · 计划空值未写（v1.5.4 已补）

- **事实**：模型可能返回 `step.timeout_sec=null` / `plan.confidence=null`；旧代码在 `depth_ok()` 直接比较 `None >= None`，计划详情页报 `TypeError`。
- **状态**：**v1.5.4 已补**：README「已知限制」写明后端按 `settings.default_timeout` 归一化、前端 `??` 回退；单测覆盖 `timeout_sec=None`。

### G16 · 防重边界与治理非目标未写（v1.5.5 已补）

- **事实**：主操作按钮双击会重复建任务/保存/装依赖；但项目没有 MCP、熔断、分布式锁、异步框架，也没有跨客户端幂等。
- **状态**：**v1.5.5 已补**：README 新增「主操作防重与治理边界」，`docs/cognition/05` 新增「刻意不做的治理项」，`06` 新增 D26；明确只做同一浏览器主操作防重。

## 5. 已由 P6-5 / P6-6 / P6-8 / v1.5.4 / v1.5.5 补齐（此前缺口，现已关闭）

| 原缺口 | 现状 | 证据 |
| --- | --- | --- |
| 版本号仍写 1.5.0 / 与 health 不一致 | 已统一为 1.5.5 | `[README.md:243]`、`[hub.py:3650]` |
| 未说明归档任务不计入今日完成 | 已写明「归档只影响计数，不删数据」 | `[README.md:249-252]` |
| 未说明 `credentials.error` | 已在健康检查相关段落补充 | `[README.md:242]` |
| 缺 LICENSE | 已加 MIT 段 | `[README.md:243]`、`LICENSE` |
| 缺 P6-5 验收命令 | 已加入命令列表 | `[README.md:254-268]` |
| 验收汇总失效链接 | 已指向 `docs/验收报告-P0.md` 等实际文件 | `[docs/最终验收汇总.md:113]` |
| 前端资源 `?v=21` | 已升到 `?v=28` | `[web/index.html:8]`、`[web/index.html:59]` |
| 备份事故未说明 | 已写「迁移前自动备份」与失败回退 | `[README.md:245]` |

## 6. 残留旧口径（低风险，但建议收敛）

| 位置 | 旧表述 | 当前事实 | 建议 |
| --- | --- | --- | --- |
| `docs/最终验收汇总.md:124` | 「静态资源升 `?v=21`」 | 当前 `?v=28` | 属历史阶段记录，保留但加「历史」标注 |
| `docs/项目全景说明.md` 顶部 | 标注为 1.2 口径历史文档 | 当前 1.5.5 | 已加声明，保持不改正文 |
| `README.md:7` | 147 口径 | 运行态 `count` 可能随仓库变化 | 加「以 `/api/agents` 的 `count` 为准」 |
| `README.md:3` | 「140 多个」 | 当前 143 外部 | 可保留模糊表述，但需与 147 区分 |
| `docs/` 缺 P3/P6-4/P6-5 独立报告 | 只有汇总记录 | 验收脚本存在 | 补报告或明确「汇总即报告」 |

## 7. README 建议结构（只给建议，不执行）

1. 一句话定位 + **平台/版本前置条件**（G1/G2）
2. 快速开始（含启动脚本修复说明，G7）
3. 功能地图（9 导航，G8）
4. 目录结构（补 builtins 与 `docs/cognition/`，G12）
5. 配置与凭证（补 `prompt_lib_dir` 默认值，G10）
6. 数据与版本管理边界（G11）
7. **备份与恢复**（G3）
8. **安全边界（无鉴权）**（G4）
9. HTTP 接口（补全或指向 `03-api-contracts.md`，G5）
10. **故障排查**（G6）
11. 测试与验收（现状已较完整）
12. 已知限制与路线图

## v1.6.0 补充说明

- **G13 `bad_plan` 诊断**：P6-8 已补（`max_tokens` 下限 8192、`finish_reason=length` 明确截断语义、脱敏截断样本写 `data/logs/planner.log`）；v1.6.0 保持该语义并纳入 D27 决策记录。
- **解释器一致性**：P6-8 已补 `/api/health.env.python_exe_mismatch` 与 README 说明（一键安装用 `python_exe`，服务运行用当前解释器）；v1.6.0 在 README 与设置页再次写明。
- **G17 环境/依赖管理未写（v1.6.0 已补）**：README 新增「傻瓜式环境与依赖管理（v1.6.0，schema v11）」：`env_tasks` 数据表、环境任务状态机、自动准备、批量安装（created/reused/skipped/error）、缺包补建并重跑、4 个设置项、全部环境接口与前端入口。

## v1.7.0 补充说明

- **G18 工作流模板未写（v1.7.0 已补）**：README 新增「工作流模板库（v1.7.0，schema v12）」，说明 6 个内置模板、白名单动作、实例化模式/校验、全部 `/api/workflows*` 接口与前端模板抽屉入口（`?v=30`）。

## v1.8.0 补充说明

- **G19 变量管道/审批/产物中心（v1.8.0 已补）**：README 新增「变量管道、人工审批与产物中心（v1.8.0，schema v13）」，写明占位符语法、审批状态与 API、产物接口与前端入口（`?v=31`）。

## v1.9.0 补充说明

- **G20 步骤 DAG / KPI 视图 / 配置包 / 清理策略（v1.9.0 已补）**：README 新增「步骤 DAG、KPI 视图、配置包与清理策略（v1.9.0，schema v14）」，写明 DAG 返回结构、`workflow_kpi`/`artifact_summary` summary 字段、bundle 白名单与导入冲突策略、cleanup dry-run/apply 语义与保护范围；缓存键 `?v=32`。

## v2.0.0 补充说明

- `README.md` 已写当前版本 `2.0.0`、P8-0 端到端覆盖与全量 752 项结果，缓存键 `?v=33`；无新增功能缺口。

## v2.0.1 补充说明

- README 已补「v2.0.1 真实体验断点修复」：计划 `s1` 归一化、环境真实 import 校验与缺失模块自动补装（`ENV_EXTRA_INSTALLED=`）、工作流一级入口与结果工作区、`is_test` 降噪与重跑去重、RAG 前置风险；版本口径 `2.0.1` / schema `15` / `?v=34`。
- `bad_plan` 诊断与解释器一致性说明保持有效（G13 与 `env.python_exe_mismatch` 已在 README 与设置页说明）。



## v2.0.2 补充说明

- README 已补「v2.0.2 真实体验断点修复」：preparing 闭环、环境一级页/阶段进度、模板抽屉修复、工作区失败闭环、产物导出目录、`is_test` 降噪与验收残留软归档。
- 版本口径同步为 `2.0.2` / schema `16` / `?v=35`；P8-2 验收覆盖环境过滤、导出目录、准备态接口边界与前端静态契约。

## v2.0.3 补充说明

- README 已补「v2.0.3 真实使用问题修复」：外部服务诊断（`missing_service` / Qdrant 6333 / Ollama 11434 / 7777）、RAG 前置条件、环境详情抽屉、`export_report` 去噪与范围过滤、`task.md` 完整回写、任务页开关/筛选局部刷新。
- `bad_plan` 诊断与解释器一致性已在前期（v1.5.3）补齐并保持有效；本轮版本口径同步 `2.0.3` / schema 保持 `16` / `?v=36`；P8-3 验收覆盖以上各项及旧 868 项回归。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

