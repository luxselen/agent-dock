# docs/cognition · 项目认知资产（v2.0.4 公开快照版）

本目录是对 **Agent Dock / agent-hub** 的当前版本做全量静态分析后产出的「项目全貌认知资产」。目标不是写一份漂亮介绍，而是让下一个接手的人（或 Agent）在 30 分钟内知道：**它是什么、怎么跑、边界在哪、改哪里会炸、哪些结论已经过期**。

| 项 | 内容 |
| --- | --- |
| 分析对象 | `<PROJECT_ROOT>`（项目根 = Git 仓库根） |
| 版本口径 | 当前服务 `2.0.4` / schema 16（v16） / 前端 `?v=37`；历史链 v1.5.1 → v1.5.5 → v1.6.0 → v1.7.0 → v1.8.0 → v1.9.0 → v2.0.0 → v2.0.1 → v2.0.2 → v2.0.3 → v2.0.4；公开快照从 v2.0.4 开始，旧版本与旧 tag 仅在私有归档保留 |
| 生成时间 | 2026-12-17 |
| 分析方式 | 基线做全量静态阅读 + 只读运行时抽样（SQLite `mode=ro`、`git` 只读命令）；v1.5.5 收口后启动服务复跑 521 项自动验收 |
| 文档数量 | 10 份正文 + 本 README |
| 图表数量 | 15 个 Mermaid（架构/依赖/时序/状态/ER/流程） |
| 证据格式 | 文内 `[文件:行号]`；行号以 v1.5.5 当前文件为准（P6-6/P6-8/v1.5.4/v1.5.5 均有实现改动，不得沿用旧行号） |
| 语言 | 中文 |

> 说明：正文主体生成于 v1.5.5–v2.0.3 基线，文中旧的版本号、行号、计数与“无远端”均为历史记录；当前口径以本页顶部、README 与文末 v2.0.4 同步为准。

---

## 1. 文档索引

| 文档 | 回答什么问题 | 适合谁 |
| --- | --- | --- |
| [00-project-overview.md](./00-project-overview.md) | 项目是什么、技术栈、目录、启动、配置、外部服务、当前数据与 Git 状态 | 所有人，先读这份 |
| [01-architecture.md](./01-architecture.md) | 分几层、模块职责、内部依赖、5 条调用链、架构风险 | 要改结构/拆模块的人 |
| [02-dependencies.md](./02-dependencies.md) | 用了哪些标准库、外部 API、可执行文件、版本与平台风险 | 要换环境/加依赖的人 |
| [03-api-contracts.md](./03-api-contracts.md) | 全部 HTTP 路由、参数、响应、错误码、CLI 与外部契约 | 前端/集成/写验收的人 |
| [04-data-models.md](./04-data-models.md) | 15 张表、字段、索引、迁移、备份、数据风险与当前快照 | 要改表/统计口径的人 |
| [05-flows-and-risks.md](./05-flows-and-risks.md) | 执行/定时/规划/凭证/视图 5 条流程、爆炸半径、R1–R20 风险 | 要动主链路的人 |
| [06-decisions.md](./06-decisions.md) | D01–D24 决策、代价、历史包袱 | 想推翻旧设计的人 |
| [07-readme-gaps.md](./07-readme-gaps.md) | README 还缺什么（P0/P1/P2）、哪些已补 | 要改对外文档的人 |
| [08-delta-vs-existing.md](./08-delta-vs-existing.md) | 与旧基线 `项目认知资产/` 的逐项差异、已修复项、废弃表述 | 读过旧文档的人 |
| [AGENTS.md](./AGENTS.md) | 加载顺序、修改前清单、禁止事项、增量维护协议、自检命令 | 接手的 Agent/维护者 |

## 2. 覆盖范围

**已覆盖**

- 入口与启动：`hub.py` 全量结构、`main()` 启动序列、CLI 参数、端口重试、迁移触发、legacy profile 迁移。
- 模块：`hub.py`（4520 行）、`registry.py`（507 行）、`hubkit/*`（8 个能力模块 + `__init__`）、`builtins/*`（3 个）、`web/*`（3 个文件）、`tests/*`（13 个文件）。
- 接口：GET/POST/PUT/PATCH/DELETE 全部路由（含别名、动态路由、静态资源）。
- 数据：15 张表的 DDL、增量列、12 个索引、迁移与备份、当前库只读计数。
- 流程：任务执行、定时调度、需求→计划→确认、凭证加密与注入、视图刷新。
- 工程：`.gitignore`/`.gitattributes`/`启动中台.cmd`、Git 历史与跟踪范围、依赖清单缺失、平台绑定。

**未覆盖 / 只做了抽样**

1. `web/app.js` 约 2815 行只抽读导航、`api()` 封装、关键视图与轮询；拖拽排序、弹层焦点、键盘快捷键未逐行核实。
2. `tests/*` 未逐条读断言；「521 项全绿」为 v1.5.5 收口后现场复跑结果（见 `docs/最终验收汇总.md` 第 8–13 节）。
3. 真实模型联调已完成 DeepSeek Flash 单次规划（计划 （ID 已脱敏），`source=model`、`degraded=false`）；模型质量分布与本地 Ollama 起服务后的效果未验证。
4. `streamlit` 已装到服务解释器并验证 1 个 serve 代理；`gradio` 未安装，其余代理依赖未逐项检查。
5. 多 worker 并发、取消竞态、断电恢复未做故障注入与压测。
6. `data/settings.json` 只确认结构（键名/是否加密），**未读取任何值**；`data/logs/`、`data/runs/` 未展开。
7. 历史界面预览图已因品牌统一和脱敏下线；保留 `docs/screenshots/v2.0.2-env-{dark,light}.png` 两张环境页截图。
8. 外部代理仓库 `awesome-llm-apps` 的 143 个代理只按注册表元信息理解，未逐个读源码。

## 3. 方法与证据

| 步骤 | 做法 |
| --- | --- |
| 1. 盘点 | `Get-ChildItem`、`Get-Content` 行数、`Test-Path` 检查依赖清单/CI/Docker |
| 2. 读源码 | 逐段 Read：常量、配置、注册表、执行器、调度、规划、路由、`main()`；`hubkit` 全文；`registry.py` 关键段 |
| 3. 抽数据 | `sqlite3.connect('file:data/hub.db?mode=ro', uri=True)`，只取表名/计数/状态分布；`data/registry.json` 只取 `count/categories/generated_at` |
| 4. 查 Git | `git log/tag/status/remote/ls-files/check-ignore/show`，全部只读 |
| 5. 对照 | 与 `项目认知资产/` 旧基线逐份比对，差异写入 `08` |
| 6. 自检 | 文件完整性、H1、代码围栏配对、相对链接、敏感串扫描、Git 状态 |

## 4. 自检结果（2026-12-17，v1.5.5 收口后）

| 检查项 | 结果 | 说明 |
| --- | --- | --- |
| 文档数量 | **11**（10 正文 + README） | 与计划一致 |
| 首行 H1 | 通过 | 每份均以 `# ` 开头 |
| 代码围栏配对 | 通过 | 所有三反引号代码围栏均成对 |
| Mermaid 代码块 | **15** | 覆盖架构、依赖、时序、状态/流程、ER 与维护流程 |
| 相对链接 | 通过 | 所有 `./*.md` 均存在（README 写入后复检） |
| 敏感串扫描 | 通过 | 未出现真实凭证；只出现键名与规则描述 |
| 行号基准 | v1.5.5 当前文件 | `hub.py` 约 4524 行、`planner.py` 约 501 行、`app.js` 约 2815 行；改代码后必须重锚，不得假设不变 |
| v1.5.5 文档同步 | 通过 | 版本 1.5.5、主操作 `withBusy` / `inFlight`、治理非目标（MCP/熔断/分布式锁/异步框架/跨客户端幂等）已写入 |
| Git 工作区 | v1.5.5 提交后 clean | 11 份资产已跟踪；未 push、未建远端 |

> 自检脚本只读仓库与文档，不写业务文件；脚本本身放在 Agent 工作区，不进入仓库。

## 5. Git 状态（v1.5.5 收口后）

| 项 | 事实 |
| --- | --- |
| 仓库根 | `<PROJECT_ROOT>` |
| 分支 / HEAD | `main` / v1.5.5 提交 |
| 提交 | v1.5.5 提交、`850c634`（v1.5.4）、`a915565`、`3c470bf`、`7b47cbb`、`70cb642`、`53a48f0`、`c319773`、`ff42ea7` |
| tag | `v1.5.0` → `c319773`；`v1.5.1` → `53a48f0`；`v1.5.2` → `70cb642`；`v1.5.3` → `a915565`；`v1.5.4` → `850c634`；`v1.5.5` → 本轮提交 |
| 工作区 | clean（v1.5.5 提交后） |
| 跟踪文件 | 74 个；`docs/cognition` 11 个 |
| 远端 | 无（`git remote -v` 空） |
| 本轮是否提交 | **是**（仅本地，未 push；提交信息见 `git log`） |

## 6. 不泄密声明

- 本目录所有文档**不含**任何凭证明文、密文、指纹、Token、Cookie、私钥、连接串。
- 只出现「键名」（如 `DEEPSEEK_API_KEY`、`MY_AGENT_TOKEN`）与「加密方式」（DPAPI）等结构性信息。
- 未读取或摘录 `data/settings.json` 的值、`data/logs/` 日志正文、`data/runs/` 业务输出、`data/venvs/` 内容。
- 数据快照只含表名、行数、状态计数，不含任务提示词、需求文本、计划 payload。
- 若需在外部分享，建议先确认「库内计数」是否属于敏感运营数据。

## 7. 待确认问题（需作者/维护者回答）

| # | 问题 | 影响 | 当前处理 |
| --- | --- | --- | --- |
| Q1 | 目标平台是否**只**支持 Windows？是否计划适配 Linux/macOS？ | 决定 DPAPI/taskkill 是否要抽象 | 文档按「仅 Windows」写，标注为设计选择 |
| Q2 | Python 最低版本是否明确为 3.10？是否允许 3.9？ | 决定是否要改类型标注 | 按代码事实写「3.10+」，README 尚未声明 |
| Q3 | 「最多 400 个代理」与「147/399」哪个是权威口径？ | 文档/验收断言不一致 | **P6-6 已定**：147 当前、399 端口容量；README 已改 399 |
| Q4 | 数据库是否需要 `PRAGMA integrity_check` 与自动备份轮转？ | 灾难恢复强度 | 04/05/06 标为遗留缺口 |
| Q5 | `data/` 白名单未来是否还会增加人工资产？ | Git 边界维护 | 08/AGENTS 写了维护规则 |
| Q6 | 是否计划把 `hub.py` 拆分或引入框架？ | 决定 D01/D02 是否仍成立 | 06 写了「何时应推翻」 |
| Q7 | `docs/` 是否需要补 P3/P6-4/P6-5 独立验收报告？ | 验收证据链完整性 | 07 标为残留旧口径 |
| Q8 | `启动中台.cmd` 首行 `bat` 是否为笔误？ | 双击体验 | **P6-6 已修**：删除首行 |
| Q9 | 本地仓库是否需要异地备份（bundle/另一块盘）？ | 历史丢失风险 | 05 R18 记录 |
| Q10 | 真实模型接口是否已实际联调？用的哪家端点？ | 规划器可用性 | **P6-8 已验证**：DeepSeek Flash，计划 （ID 已脱敏） 为 `source=model`、`degraded=false` |

## 8. 维护约定

1. **唯一事实源**：本目录是当前认知资产；`<OLD_BASELINE_DIR>/` 是历史快照，不再追加。
2. **先改 08，再改正文**：任何结论变化先在 `08-delta-vs-existing.md` 记「旧 → 新 → 证据」。
3. **行号随 commit 重锚**：重构后不要沿用旧行号；引用统一 `[文件:行号]`。
4. **数据快照带时间**：计数只放「快照」小节，标注采集时间与只读方式。
5. **版本三处同步**：`hubkit.__version__`（health 与 `Server` 头读它）、`README.md`、`web/index.html` 的 `?v=`。
6. **不把运行数据写进文档**：不摘日志、不抄提示词、不贴凭证。

## 9. 本轮交付边界（P6-6 + P6-7 + P6-8 + v1.5.4 + v1.5.5）

- **新增** `docs/cognition/` 下 11 个 Markdown，并全部纳入本地 Git 跟踪。
- **P6-6 只修 5 项一致性**：README 端口 399、`启动中台.cmd` 首行、GET refresh 405、`Server` 头版本、`load_settings` 注释；版本统一 1.5.2、前端 `?v=26`。
- **P6-7 只同步文档**：修正 00/01/07/08/README/AGENTS 六处口径；不改代码、schema、版本、根 README、测试，不新打 tag。
- **P6-8 收口真实联调**：`bad_plan` 截断修复入库、`max_tokens` 下限 8192、`finish_reason=length` 明确语义、`/api/health.env.python_exe_mismatch`、版本 1.5.3；真实计划 （ID 已脱敏） 与 serve （ID 已脱敏） 已留痕。
- **v1.5.4 修计划空值**：`timeout_sec=null` 回退 `settings.default_timeout`、`confidence=null` 归零、`depth_ok()` 先判空再比较、前端 `??` 回退；版本 1.5.4、前端 `?v=27`。
- **v1.5.5 主操作防重**：`inFlight Set` + `withBusy()`、`aria-busy`、`finally` 恢复、页面重绘同 key 仍拦截；治理非目标（MCP / 熔断 / 分布式锁 / 异步框架 / 跨客户端幂等）写入 README、05、06；版本 1.5.5、前端 `?v=28`。
- **未改** schema（仍 v10）、第三方运行时依赖、启动参数、外部代理仓库、`data/` 入库白名单。
- **未** push、未创建远端、未覆盖 `v1.5.0`~`v1.5.4` tag。
- 提交信息：P6-6 `docs: add cognition assets and P6-6 consistency fixes (v1.5.2)`；P6-7 `docs: sync cognition assets with v1.5.2 (P6-7)`；P6-8 `fix: handle truncated model plan output (bad_plan) and raise max_tokens floor` + 文档收口；v1.5.4 `fix: guard plan null numeric fields (v1.5.4)`；v1.5.5 `fix: guard primary actions against double click (v1.5.5)` + 附注 tag `v1.5.5`。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

