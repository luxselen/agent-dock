# 08 · 与既有审计文档的差异（Delta vs Existing）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 本轮基线 | v1.5.1 / schema `10` / HEAD `53a48f0`；P6-6 v1.5.2；P6-8 v1.5.3；v1.5.4 计划空值修复；v1.5.5 主操作防重；v1.6.0 环境/依赖管理；v1.7.0 工作流模板库；v1.8.0 变量管道/人工审批/产物中心（schema v13 / `?v=31`）/ 2026-12-17 |
| 对照对象 | `<OLD_BASELINE_DIR>/` 下 9 份文档（00–07 + `AGENTS.md`，约 130 KB） |
| 生成时间 | 2026-12-17 |
| 覆盖范围 | 逐份对照：事实、结论、行号、已修复项、缺口状态、结构差异 |
| 未覆盖项 | 旧基线中纯主观评价段落（如「架构优雅度」）未逐句比对；旧基线的截图未比对 |
| 证据级别 | **高**（两份文档 + 当前源码三方对照） |

---

## 1. 最重要的差异：旧基线不在仓库里

| 事实 | 说明 |
| --- | --- |
| 任务书写的 `docs/00-project-overview.md` ~ `docs/05-flows-and-risks.md` | **仓库 `docs/` 下不存在**（`Get-ChildItem` 实测只有 06-final-handoff、项目全景说明、8 份阶段验收、最终验收汇总、13 张预览图） |
| 旧基线真实位置 | `<OLD_BASELINE_DIR>/`，共 9 份：`00-project-overview.md`、`01-architecture.md`、`02-dependencies.md`、`03-api-contracts.md`、`04-data-models.md`、`05-flows-and-risks.md`、`06-decisions.md`、`07-readme-gaps.md`、`AGENTS.md` |
| 本轮输出位置 | `<PROJECT_ROOT>/docs\cognition\`，10 份（00–08 + `AGENTS.md`）+ `README.md` |
| 为什么不能直接沿用 | 旧基线是**分析快照**（P6-5 之前），不是产品文档；本轮要把它变成**随仓库演进、可增量维护的认知资产** |

因此本文件不是「新旧两套认知打架」，而是「把旧快照升级为当前版本，并显式记录每一项变化」。

## 2. 事实层差异（旧基线 → 当前）

| 维度 | 旧基线记录 | 当前事实 | 证据 |
| --- | --- | --- | --- |
| 服务版本 | 1.5.0/1.5.1 混合（P6-5 前） | **1.6.0** | `[hub.py]` health、`[README.md]` |
| 包版本 | `hubkit.__version__` 曾为 `1.1.0` | **1.6.0**（health 与 Server 头同源） | `[hubkit/__init__.py:21]` |
| `__all__` | 只列 4 个模块 | **8 个真实子模块** | `[hubkit/__init__.py:20]` |
| `hub.py` 行数 | 约 4072 行 | **约 4524 行** | `Get-Content` 计数 |
| `registry.py` 行数 | 约 449 行 | **507 行** | 同上 |
| `web/app.js` 行数 | 约 2677 行 | **约 2800 行** | 同上 |
| 前端缓存键 | `?v=21`/`?v=24`（历史阶段） | **`?v=29`** | `[web/index.html:8]`、`[web/index.html:59]` |
| LICENSE | 不存在 | **MIT，1066 B** | `LICENSE` |
| Git | 无仓库/无提交 | **本地仓库，本地提交，tag `v1.5.0`/`v1.5.1`/`v1.5.2`/`v1.5.3`/`v1.5.4`/`v1.5.5`/`v1.6.0`，无远端** | `git log`/`git tag`/`git status` |
| 任务量 | 旧快照（数百条，P6-4 时点） | **535 任务 / 546 步骤 / 3895 事件；归档 376**（P6-6 验收后） | `data/hub.db` 只读计数 |
| 视图/快照 | 8 / 较少 | **8 / 44** | 同上 |
| 模型接口/凭证定义 | 3 / 2 | **3 / 2（未变）** | 同上 |
| 定时/提示词/规划日志 | 有验收残留 | **0 / 0 / 0（已清理）** | 同上 |
| `docs/` 内容 | 基线以为有 00–05 六份 | **不存在**，只有阶段验收与汇总 | `Get-ChildItem docs` 实测 |
| `启动中台.cmd` | 未记录瑕疵 | **P6-6 已删首行孤立 `bat`** | `[启动中台.cmd:1-2]` |
| 备份实现 | 记录为「方向写反的事故」 | **已修为 `src.backup(dst)` + `copy2`** | `[hubkit/store.py:275-296]` |
| `ARTIFACT_MIN` | 记录为死常量 | **已删除** | `[hubkit/reports.py:26-40]` |

## 3. 已修复项：旧基线仍当问题，当前已关闭

> 这些项在旧 04/05/06/07 中被列为风险或缺口，**本轮已改为「已修复」**，避免认知资产继续误导后续开发。

| # | 旧基线结论 | 当前事实 | 当前证据 | 影响文档 |
| --- | --- | --- | --- | --- |
| 1 | 版本号三处漂移（包 1.1.0 / 服务 1.5.x / 前端 `?v=…`） | P6-5 统一 1.5.1；P6-6 升 1.5.2、`?v=26` | `[hubkit/__init__.py:21]`、`[hub.py:3650]`、`[web/index.html:8]` | 02/05/06/07 |
| 2 | `ARTIFACT_MIN = 1200` 定义后无引用 | 已删除；产物策略「有输出即落」 | `[hubkit/reports.py:26-40]` | 02/05/06 |
| 3 | `body()` 坏 JSON 静默返回 `{}` | 非空坏 JSON → **400**；非对象 → 400 | `[hub.py:3780-3795]` | 03/05/06 |
| 4 | `/api/health` 无凭证错误字段，解密失败只在 stderr | 新增 `credentials.error`（正常 `null`） | `[hub.py:3627-3631]` | 03/04/05/06/07 |
| 5 | `static()` 用字符串前缀判断，理论越权 | 改用 `os.path.commonpath` 归属校验，异盘符拒绝 | `[hub.py:3885-3891]` | 03/05/06 |
| 6 | 无 LICENSE | 已加 MIT（2026 agent-hub） | `LICENSE`、`[README.md:243]` | 00/02/07 |
| 7 | `overview()` 今日计数未排除归档 | `today_*` 增加 `archived_at IS NULL` | `[hub.py:3557-3560]` | 03/04/05/06/07 |
| 8 | `hubkit.__all__` 只列 4 个模块 | 补齐 8 个真实子模块 | `[hubkit/__init__.py:20]` | 02 |
| 9 | `最终验收汇总` 失效链接、`?v=21` | 链接已指向实际 `验收报告-P0.md`；P6-5 时 `?v=25`，P6-6 起 `?v=26` | `[docs/最终验收汇总.md:113]`、`[docs/最终验收汇总.md:124]` | 07 |
| 10 | `项目全景说明` 旧口径未声明 | 顶部已加「历史版本（1.2 口径）」声明 | `[docs/项目全景说明.md:1-6]` | 07 |
| 11 | 备份方向错误 | 已修为 `src.backup(dst)`，并加 `shutil.copy2` 兜底 | `[hubkit/store.py:275-296]` | 04/05/06 |
| 12 | Git 无仓库/无法回滚 | 已建本地仓库，3 次提交，两个 tag，工作区 clean | `git log`/`git tag`/`git status` | 00/02/05/06/07 |

## 4. 仍成立：旧基线结论本轮确认有效

| 类别 | 结论 | 本轮证据 |
| --- | --- | --- |
| 零第三方运行时依赖 | 仍成立：后端仅标准库，前端无框架无构建 | `[hub.py:19-50]`、`[web/index.html:59]` |
| 上帝模块 | 仍成立，且增长到 4509 行 | `[hub.py:1-4509]` |
| 全局状态 + 单连接 + 全局锁 | 仍成立 | `[hub.py:99-139]`、`[hub.py:389-390]` |
| 路由顺序敏感 | 仍成立：`/api/jobs/sidebar` 必须先于动态路由 | `[hub.py:4086-4087]` |
| 前端单文件 | 仍成立：`app.js` 2815 行，共享 `S` | `[web/app.js:41-70]` |
| 无外键约束 | 仍成立：15 表 0 FK | `[hubkit/store.py:19-192]` |
| 仅 Windows | 仍成立：DPAPI/taskkill/CREATE_NO_WINDOW | `[hubkit/security.py:41-113]`、`[hubkit/runtime.py:117-122]` |
| 无鉴权 | 仍成立；`--host` 可绕过 127.0.0.1 | `[hub.py:4457]`、`[hub.py:4410-4422]` |
| `serve` 无总超时 | 仍成立 | `[hub.py:2072-2083]` |
| 多语句非事务 | 仍成立：建单 job+steps 未包事务 | `[hub.py:2380-2392]` |
| cron 分钟穷举开销 | 仍成立 | `[hubkit/cron.py:66-80]` |
| 视图数据源硬编码 | 仍成立 | `[hub.py:3356-3435]` |
| 外部仓库无版本锁定 | 仍成立 | `[registry.py:325-354]` |

## 5. 本轮新增结论（旧基线没有）

| # | 新结论 | 证据 | 价值 |
| --- | --- | --- | --- |
| 1 | **Git 事实**：仓库根=项目根、4 提交、3 tag、无远端、72 个跟踪文件（P6-6 后） | `git` 实测 | 后续回滚/审计有基线 |
| 2 | **数据入库边界**：`data/` 白名单只放行 3 类人工资产 | `.gitignore:3-25`、`git ls-files data` | 防止误提交凭证/运行数据 |
| 3 | **`启动中台.cmd` 首行孤立 `bat`** | `[启动中台.cmd:1]` | 双击报错但能启动，属可修小瑕疵 |
| 4 | **GET `/api/agents/refresh` 是空壳** | `[hub.py:3984-3987]` | 旧行为会「假成功」；**P6-6 已修**（405 指向 POST） |
| 5 | **`/api/model-profiles/<id>/test` 双层 `ok`** | `[hub.py:4385-4393]` | 前端/脚本易误判连通性 |
| 6 | **两套限流并存**（DB 窗口 + 内存 `_PLANNER_CALLS`） | `[hub.py:3100-3132]` | 解释「重启后限流清零」现象 |
| 7 | **`plans.schema_version` 与 DB `schema_version` 同名不同义** | `[hubkit/planner.py:20]`、`[hubkit/store.py:17]` | 避免迁移时误判 |
| 8 | **`schedules` 双时间字段**（`next_run`/`next_run_at` 等） | `[hubkit/store.py:318-322]` | 读写必须认新字段 |
| 9 | **归档已 376 条**，列表/总览默认排除 | DB 只读计数、`[hub.py:4076-4079]` | 解释「库里 535、界面只看到一部分」 |
| 10 | **`data/` 运行数据不入库导致无数据库历史版本** | `.gitignore` | 恢复只能靠 `data/backup/` |
| 11 | **`README.md` 实际 288 行** | `Get-Content` 计数 | 文档统计以实测为准 |
| 12 | **`docs/` 只有 11 份 md + 13 张图**，无 P3/P6-4/P6-5 独立报告 | `Get-ChildItem docs` | 验收证据链有缺口 |
| 13 | **HTTP `Server` 头仍写 `AgentHub/1.0`**，与 1.5.1 不一致 | `[hub.py:3737]` | 版本口径实际有四处，不止三处；**P6-6 已修**（复用 `hubkit.__version__`） |

## 6. 文档级对应关系

| 旧基线（项目认知资产） | 本轮（docs/cognition） | 变化性质 |
| --- | --- | --- |
| `00-project-overview.md` | `00-project-overview.md` | 重写：更新版本/行数/数据快照/Git 事实/启动脚本瑕疵；新增「覆盖范围与未覆盖项」 |
| `01-architecture.md` | `01-architecture.md` | 重写：模块表补 8 个 hubkit 行数；依赖图只保留项目内部；调用链按当前行号重锚；风险表加「静态路径/路由顺序」 |
| `02-dependencies.md` | `02-dependencies.md` | 更新：LICENSE 存在、`ARTIFACT_MIN` 已删、`__all__` 已修、Python 3.10+/仅 Windows 风险；新增 Git 事实 |
| `03-api-contracts.md` | `03-api-contracts.md` | 重写：全部路由按当前行号重列；补 `health`/`overview`/`sidebar`/`workspace`/`reports`/`backup`/`cleanup`/`open`；补 `body()` 400、双层 `ok`、202 语义 |
| `04-data-models.md` | `04-data-models.md` | 更新：15 表 DDL/索引/迁移/备份现状；新增「当前库快照」（计数见正文，P6-6 后已刷新）与「数据风险」；修正备份事故状态 |
| `05-flows-and-risks.md` | `05-flows-and-risks.md` | 重写：5 条流程重画；R1–R19 风险表加「状态」列；R7/R12/R13/R14/R15 标已修；新增 R16/R17/R18/R19 |
| `06-decisions.md` | `06-decisions.md` | 扩展：保留 D01–D17，新增 D18–D23（版本统一/归档口径/严格 JSON/凭证可观测/静态加固/Git 边界）；新增「历史包袱」表 |
| `07-readme-gaps.md` | `07-readme-gaps.md` | 重评：P6-5 已补项移入「已关闭」；仍缺 G1–G12；新增 G7 启动脚本、G8 视图数量；保留残留旧口径清单 |
| `AGENTS.md` | `AGENTS.md` | 升级：加载顺序加入 `docs/cognition/README.md`；修改前检查清单加入「Git 数据边界」「版本三处」；增量维护协议加入「先改 08 再改正文」 |

## 7. 旧基线中应废弃的表述

| 旧表述 | 为什么不适用 | 处理 |
| --- | --- | --- |
| 「`docs/00~05` 是本项目文档」 | 仓库里不存在，属路径混淆 | 本目录 README 明确「唯一事实源」 |
| 「版本 1.5.0 / 包 1.1.0」 | 已统一 1.5.5 | 以 `/api/health` 与 `hubkit.__version__` 为准 |
| 「无 Git / 无法回滚」 | 已建本地仓库 | 以 `git log` 为准 |
| 「`?v=21`」 | 已到 `?v=28` | 以 `web/index.html` 为准 |
| 「产物有 1200 字下限」 | 常量已删 | 以 `hubkit/reports.py` 为准 |
| 「备份函数方向可能写反」 | 已修 | 以 `hubkit/store.py` 为准，但保留「仍缺 integrity_check」 |
| 「今日完成包含归档」 | 已排除 | 以 `hub.py:3557-3560` 为准 |

## 8. 维护规则（防止再次漂移）

1. **单一事实源**：`docs/cognition/` 是唯一认知资产目录；不再往 `项目认知资产/` 追加新版本（那里冻结为历史快照）。
2. **先改 08，再改正文**：任何结论变化，先在 `08-delta-vs-existing.md` 记一行（旧结论 → 新结论 → 证据），再改对应正文，避免「正文悄悄变、无人知道为什么」。
3. **行号必须来自当次 commit**：引用格式统一 `[文件:行号]`；重构后行号失效的，整段重锚，不做「大概差不多」的估算。
4. **数据快照隔离**：库内计数只放「快照」小节，标注采集时间与只读方式，不写进契约与断言。
5. **Git 卫生**：新增人工资产进 `data/` 白名单前，先问「是不是运行数据/凭证」；新增运行产物一律加忽略规则。
6. **发版三处同步**：`hubkit.__version__`（服务 health 与 `Server` 头读它）、`README.md`、`web/index.html` 的 `?v=`，并在 `08` 记一条。

## 9. P6-6 收口差异（v1.5.2）

> P6-6 只做 5 项低风险一致性修复 + 认知资产入库，不加功能、不改 schema（仍 v10）、不引入依赖、不 push。P6-6 对 `hub.py` 做了 5 处等量替换，总行数仍为 4509，未发生整体偏移；但实现行已改动，不能假设行号不变。行号引用以 P6-5 基线为准，后续任何改动都必须按当前文件重新锚定。

| # | 旧结论（P6-5 基线） | P6-6 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | README 写「最多同时跑 400 个」，端口池实际 399 | README 改「端口池 `8601–8999`，最多 399 个」；端口池代码未动 | `[README.md:276]`、`[hubkit/runtime.py:27]` |
| 2 | `启动中台.cmd` 首行孤立 `bat` | 删除首行，保留 `cd /d` + `python hub.py --port 8720 --open`；CRLF、UTF-8 无 BOM | `[启动中台.cmd:1-2]` |
| 3 | `GET /api/agents/refresh` 空壳，只返回 `{"ok":true}` | GET 返回 405「请使用 POST /api/agents/refresh」；POST 行为不变 | `[hub.py:3986-3987]`、`[hub.py:4269-4272]` |
| 4 | HTTP `Server` 头仍写 `AgentHub/1.0` | `server_version = "AgentHub/" + HUB_VERSION`；`health.version` 同读 `HUB_VERSION` | `[hub.py:43]`、`[hub.py:3650]`、`[hub.py:3737]` |
| 5 | `load_settings` 注释写「直接抛错」但实际降级为空 | 注释改为「降级为空 map（不阻止启动），原因写入 credentials.error」；行为不变 | `[hub.py:156-164]` |
| 6 | 版本 1.5.1、前端 `?v=25` | 升 1.5.2、`?v=26`；README/汇总/交接/认知资产同步 | `[hubkit/__init__.py:21]`、`[web/index.html:8]` |
| 7 | 认知资产未入库 | 11 份 `docs/cognition/*.md` 随 P6-6 提交，tag `v1.5.2` | `git ls-files docs/cognition` |
| 8 | P6-6 文档称「行数不变，旧行号继续有效」 | P6-7 删除该断言：总行数未变但 5 行实现已改，行号不得假设不变 | 本节、00/01/AGENTS |

**P6-7 同步（2026-12-16）**：只改 `docs/cognition/`，同步 6 处文档口径；不改代码、不改 schema、不升版本、不新打 tag，`v1.5.2` 继续指向 `70cb642`。

## 10. P6-8 真实联调修复差异（v1.5.3）

> P6-8 只收口 DeepSeek Flash 真实联调发现的 `bad_plan`、解释器一致性与版本/文档口径；不改 schema（仍 v10）、不加新功能、不引入第三方运行时依赖、不 push。

| # | 旧结论（P6-7 基线） | P6-8 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | `bad_plan` 被笼统归因为「模型输出没有可解析 JSON」 | 定位为 `max_tokens` 截断：1600 时 `raw_len=985`、4096 时 `raw_len=7493`，`finish_reason=length` | `[hubkit/planner.py:212-272]`、`data/logs/planner.log` |
| 2 | OpenAI 兼容接口 `max_tokens` 沿用配置值，可能低于计划所需 | 下限提到 8192；system prompt 明确只输出一个 JSON 对象 | `[hubkit/planner.py:28-29]`、`[hubkit/planner.py:154-169]` |
| 3 | 截断与普通坏 JSON 同文案，排障成本高 | `finish_reason=length` 返回明确「截断」错误；失败样本脱敏截断落日志 | `[hubkit/planner.py:266-272]`、`[hubkit/planner.py:32-68]` |
| 4 | `python_exe` 与服务解释器不一致时无观测 | `/api/health.env.python_exe_mismatch` 布尔值；本机对齐后 streamlit ready 65 | `[hub.py:3627-3648]`、`POST /api/agents/refresh` |
| 5 | 版本 1.5.2 | 升 1.5.3；前端未改，`?v=26` 保持不变 | `[hubkit/__init__.py:21]`、`[web/index.html:8]` |
| 6 | 真实模型联调未入库 | 计划 （ID 已脱敏） 为 `source=model`、`degraded=false`、3 步；serve （ID 已脱敏） 在 8601 验证后取消 | API / `docs/最终验收汇总.md` 第 11 节 |

**未改变**：schema `10`；第三方运行时依赖 0；启动参数；`data/` 入库白名单（仍只有 `descriptions_zh.json`、`overrides.json`、`custom_agents/demo/hello.py`）；`v1.5.0`、`v1.5.1`、`v1.5.2`、`v1.5.3` 四枚 tag 并存。

## 11. v1.5.4 计划空值修复差异

> v1.5.4 只修计划详情页 `NoneType >= NoneType` 崩溃：模型返回 `timeout_sec` / `confidence` 为 `null` 时做后端归一化与前端回退；不改 schema、不加新功能、不改外部代理仓库。

| # | 旧结论（P6-8 基线） | v1.5.4 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | 计划校验假定 `timeout_sec` 必为数字，`null` 直接判非法 | `validate()` 新增 `default_timeout`，`null` 回退默认值并 warning | `[hubkit/planner.py:316-440]` |
| 2 | `depth_ok()` 直接比较 `d >= sid`，两者为 `None` 时抛 `TypeError` | 先判 `step_id` / `depends_on` 是否为有效整数，再进比较 | `[hubkit/planner.py:485-501]` |
| 3 | 计划 payload 可能带 `null` 进入详情/确认链路 | `normalize_plan()` 补齐 `timeout_sec` / `confidence`；`_plan_row()` 与 `make_plan()` 都归一化 | `[hubkit/planner.py:299-313]`、`[hub.py:3085-3095]`、`[hub.py:3210]` |
| 4 | 前端 `timeout_sec || 600/300` 会把 `0` 误当空值，且空值展示不一致 | 改为 `??`；计划步骤回退 `settings.default_timeout`，代理表单回退 300/30 | `[web/app.js:962]`、`[web/app.js:1001]`、`[web/app.js:1056]`、`[web/app.js:1954]`、`[web/app.js:2606]` |
| 5 | 版本 1.5.3、前端 `?v=26` | 升 1.5.4、`?v=27`；新增单测 1 项，合计 499 项 | `[hubkit/__init__.py:21]`、`[web/index.html:8]`、`tests/test_hubkit.py` |

**未改变**：schema `10`；第三方运行时依赖 0；`data/` 入库白名单；`v1.5.0`～`v1.5.3` 四枚 tag 保留，新增 `v1.5.4`。

## 12. v1.5.5 主操作防重差异

> v1.5.5 只做前端主操作防重复点击，并把治理非目标写清楚：不接 MCP、不做跨进程熔断、不引分布式锁、不引异步框架、不加服务端幂等键。schema `10` 不变。

| # | 旧结论 | v1.5.5 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | 主操作按钮没有统一防重，双击会重复建任务/保存/装依赖 | `web/app.js` 新增 `inFlight Set` + `withBusy()`；点击 `disabled` / `aria-busy`，`finally` 恢复 | `[web/app.js:84-130]` |
| 2 | 页面重绘后按钮重建，局部布尔锁容易丢失 | key 统一为 `操作:目标 id`，重绘后同 key 点击仍被 `inFlight` 拦下 | `[web/app.js:84-130]`、`[web/app.js:2010-2044]` |
| 3 | 覆盖范围没有文档化 | 覆盖生成/校验/确认/拒绝计划、下发、凭证保存/测试、设置保存、接口保存/测试/默认、代理保存、重跑/停止/取消、自检 | `[web/app.js]` 20 处 `withBusy(...)` |
| 4 | 治理边界散落在讨论里 | README 新增「主操作防重与治理边界」；05 新增「刻意不做的治理项」；06 新增 D26 | `[README.md]`、`[docs/cognition/05-flows-and-risks.md]`、`[docs/cognition/06-decisions.md]` |
| 5 | 版本 1.5.4、前端 `?v=27` | 升 1.5.5、`?v=28`；新增 P6-9，总计 521 项 | `[hubkit/__init__.py:21]`、`[web/index.html:8]`、`[tests/acceptance_p6_9.py]` |

**未改变**：schema `10`；第三方运行时依赖 0；后端 API 语义；`data/` 入库白名单；`v1.5.0`～`v1.5.4` 五枚 tag 保留，新增 `v1.5.5`。

## 13. v1.6.0 傻瓜式环境 / 依赖管理差异

> v1.6.0 新增 schema v11 `env_tasks` 表与 `jobs.env_task_id` / `jobs.retry_env_task` 两列；只做环境准备与批量安装，不改外部代理仓库、不引入第三方运行时依赖、不加其他新功能。

| # | 旧结论 | v1.6.0 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | 代理缺依赖只能在任务日志里报错，人工逐个处理 | 每个代理独立 venv（`data/venvs/<agent_id>`）+ 全局环境任务队列（`env_concurrency` 默认 2）、进度、脱敏日志、取消/超时/中断恢复 | `[hub.py]` `start_env_task` / `_run_env_task` / `cancel_env_task` / `recover_env_tasks`、`[hubkit/store.py]` v11 |
| 2 | 建任务前不知道依赖是否齐全 | `create_job` 自动准备：缺依赖时代理任务先 `preparing`，环境就绪自动 `queued` 执行；调度台/编排页环境预检 | `[hub.py]` `prepare_env_for_job`、`_env_on_success`、`_env_on_failure`、`[web/app.js]` `envPrecheckHtml` |
| 3 | P6-8 截断诊断保持：`max_tokens` 下限 8192、`finish_reason=length` → `bad_plan` + 脱敏样本写 `planner.log` | v1.6.0 不改变规划器语义，只在 06 D27 中与 `requirements_missing/python_missing/network/pip_failed/verify_failed/timeout` 等环境错误区分 | `[hubkit/planner.py]`、`[docs/cognition/06-decisions.md]` D24/D27 |
| 4 | 无批量依赖处理 | `POST /api/env/tasks/batch`：去重最多 60 个，无依赖/已就绪/主环境已满足跳过，未知代理报错；返回 created/reused/skipped/errors | `[hub.py]` `env_batch_create`、`[web/app.js]` `openBatchConfirm` / `openBatchResult` |
| 5 | 缺包失败任务只能手动重跑 | 工作区「补建环境并重跑」→ `POST /api/jobs/<id>/fix-env`，环境成功后自动 retry 原任务 | `[hub.py]` `fix_env_and_retry_job`、`[web/app.js]` `ws-fixenv` |
| 6 | 解释器一致性只有 health 提示 | 设置页与 README 写明「一键安装用 `python_exe`，服务运行用当前解释器」；`env.python_exe_mismatch` 保持布尔提示不阻止启动 | `[README.md]`、`[web/app.js]` `renderSettings`、`[hub.py]` `health()` |
| 7 | 版本 1.5.5 / schema 10 / `?v=28` | 升 1.6.0 / schema 11 / `?v=29`；新增 `tests/acceptance_p7_1.py`；旧验收 schema 断言放宽 `>= 10`、缓存键 `>= 28` | `[hubkit/__init__.py:21]`、`[web/index.html:8,59]`、`[tests/acceptance_p7_1.py]` |

**未改变**：第三方运行时依赖 0；不改外部代理仓库；不提交 `data/` 运行数据/数据库/日志/凭证；`v1.5.0`～`v1.5.5` 六枚 tag 保留，新增附注 `v1.6.0`；历史阶段当时无远端、未 push。

## 14. v1.7.0 工作流模板库差异

> v1.7.0 新增 schema v12 `workflow_templates` 表；`steps` 增加 `step_type/action/action_args_json/timeout_sec`；`jobs` 增加 `template_id/batch_id`。不改外部代理仓库，不引入第三方运行时依赖。

| # | 旧结论 | v1.7.0 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | 只能从候选代理或手工拼步骤建任务 | 新增工作流模板库：6 个内置场景模板（`builtins/workflows/*.json`），前 3 个零凭证；内置只读，支持复制/自定义 CRUD/导入导出 | `[builtins/workflows/]`、`[hubkit/workflows.py]`、`[hub.py]` |
| 2 | 任务步骤全是代理步骤 | 步骤支持 `step_type=builtin` 白名单动作（`refresh_view/export_report/render_digest/analyze_failures/render_template_text`），不拉起子进程、不递归建任务；计划校验/确认/执行均已兼容 | `[hubkit/planner.py]`、`[hub.py]` `run_builtin_step` |
| 3 | 无模板实例化约束 | `plan/job/schedule/batch` 四种模式；直接建任务必须 `confirm=true`；批量 ≤20 条带 `batch_id`；变量/动作/代理/凭证校验，缺凭证只提示键名 | `[hub.py]` `instantiate_workflow` |
| 4 | 版本 1.6.0 / schema 11 / `?v=29` | 升 1.7.0 / schema 12 / `?v=30`；health 增加 `workflow_templates` 统计；新增 `tests/acceptance_p7_2.py` | `[hubkit/__init__.py]`、`[web/index.html]`、`[tests/acceptance_p7_2.py]` |

## 15. v1.8.0 变量管道 / 人工审批 / 产物中心差异

> v1.8.0 新增 schema v13：`jobs.inputs_json` 与 `steps.alias/pause_for_approval/approved_at/approval_note`。

| # | 旧结论 | v1.8.0 动作 | 证据 |
| --- | --- | --- | --- |
| 1 | 链式仅支持 `{{prev}}` | 支持 `{{inputs.x}}`、`{{steps.sN.output/artifact}}`、`{{steps.alias.output/artifact}}`；未来/自身引用 400；运行期未定义 `undefined_variable`；超长变量落 artifact 并附路径 | `[hub.py]` `resolve_runtime_value` |
| 2 | 任务/步骤无审批态 | 新增 `waiting_approval`（非终态）、`pause_for_approval`、`approve/reject` API 与事件，拒绝为 `approval_rejected`；待审批可取消 | `[hub.py]` `approve_job/reject_job` |
| 3 | 产物只能本地打开 | 产物中心 API（列表/过滤/预览 200KB 截断/下载/ZIP导出）+ 路径穿越与扩展名白名单；前端产物中心抽屉与待审批操作 | `[hub.py]`、`[web/app.js]` |
| 4 | 版本 1.7.0 / schema 12 / `?v=30` | 升 1.8.0 / schema 13 / `?v=31`；新增 `tests/acceptance_p7_3.py` 46/46 | `[hubkit/__init__.py]`、`[tests/acceptance_p7_3.py]` |

## 16. v1.9.0 步骤 DAG / KPI 视图 / 配置包 / 清理策略差异

| # | 旧结论 | v1.9.0 动作 | 证据 |
|---|---|---|---|
| 1 | schema 13 无步骤依赖列 | 升 schema 14：`steps.depends_on_json`，备份 `pre-v14` | `hubkit/store.py` |
| 2 | workspace 只有步骤列表 | 增加 `dag.nodes/edges` 与 `depends_on`；前端可视化 DAG，缓存键 `?v=32` | `hub.py` `job_workspace`、`web/app.js` |
| 3 | 8 个默认只读视图 | 新增 `workflow_kpi` / `artifact_summary` 数据源与默认视图 | `hubkit/views.py`、`hub.py` `view_payload` |
| 4 | 无整体配置包 | 新增 `/api/export/bundle` 与 `/api/import/bundle`（白名单 zip，排除 settings/db/logs/凭证，冲突跳过/force 覆盖） | `hub.py` `export_bundle_bytes/import_bundle_zip` |
| 5 | cleanup 只有 prune_runs | 增加已归档旧任务/旧产物/旧日志清理，默认 dry-run、`apply=true` 真删并保护 pinned/活动/待审批 | `hub.py` `/api/maintenance/cleanup` |
| 6 | 版本 1.8.0 / schema 13 / `?v=31` | 升 1.9.0 / schema 14 / `?v=32`；新增 `tests/acceptance_p7_4.py` 52/52 | `[hubkit/__init__.py]`、`[tests/acceptance_p7_4.py]` |

## 17. v2.0.0 端到端验收与最终收口差异

| # | 旧结论 | v2.0.0 动作 | 证据 |
|---|---|---|---|
| 1 | 版本 1.9.0 / schema 14 / `?v=32` | 升 2.0.0 / `?v=33`；保留 schema 14、无新 schema 变更 | `hubkit/__init__.py`、`web/index.html` |
| 2 | 缺少全链路端到端断言 | 新增 `tests/acceptance_p8_0.py` 43/43：模板→变量→审批→DAG→产物→视图→bundle→cleanup→脱敏与文档 | `tests/acceptance_p8_0.py` |
| 3 | P6-4 版本正则只接受 1.x | 放宽为接受 `1.[5-9].x` 或 `2.x.x` | `tests/acceptance_p6_4.py` |
| 4 | 全量 709 项 | 全量 752 项全绿，tag `v2.0.0` | `docs/最终验收汇总.md` |

## 18. v2.0.1 真实体验断点修复差异

| # | 旧结论 | v2.0.1 动作 | 证据 |
|---|---|---|---|
| 1 | 模型返回 `step_id="s1"` 校验 400（`（ID 已脱敏）`） | `planner.py` 新增 `_normalize_step_refs` 并在 `normalize_plan/validate/depth_ok/confirm_plan` 调用；非法/重复仍 400；SYSTEM_PROMPT 明确整数 | `[hubkit/planner.py]`、`[hub.py]` `confirm_plan`、`[web/app.js]` `collect` |
| 2 | 环境校验只看 metadata，`agno` 缺 `openai` 仍显示就绪 | 真实 `importlib.import_module` + 入口 AST import 探测；最多一次/最多 3 个自动补装；日志 `ENV_EXTRA_INSTALLED=`；venv `verified/extra_installed`；失败 `network/pip_failed/verify_failed`；成功回写 `finished_at` | `[hub.py]` `ENV_VERIFY_SCRIPT` / `_run_env_task`、`[hubkit/store.py]` |
| 3 | `/api/env/log?id=` 对落库环境任务 404 | 旧接口兼容查 DB `env_tasks` 并读同一日志 | `[hub.py]` `/api/env/log` |
| 4 | RAG 代理未提示 Qdrant/Ollama/模型前置 | 覆盖层补 `risk_notes/required_services/note`；能力卡透出；计划风险动态端口探测写 `service_prerequisite` | `[data/overrides.json]`、`[hubkit/capability.py]`、`[hubkit/planner.py]`、`[hub.py]` |
| 5 | 工作流模板入口分散、确认后只开抽屉、工作区不展示产物/输出 | 一级导航「工作流」三 Tab；确认直达 `tasks/<id>`；工作区新增结果面板（输入/产物预览下载/步骤输出摘要）；规则草稿提示并默认展开；批量结果带链接 | `[web/app.js]`、`[web/styles.css]`、`[hub.py]` `job_workspace` |
| 6 | 名称正则漏 21 条验收噪音且可能误伤 `[模板] ...验收` | schema 15 新增 `jobs.is_test`；`include_test/exclude_test`；21 条噪音备份后软归档并标记；前端优先 `is_test`，模板任务不按名称隐藏 | `[hubkit/store.py]`、`[hub.py]`、`[web/app.js]` |
| 7 | 重跑名称 `（重跑）` 无上限、接口无幂等 | 剥离旧后缀只补一个；5 秒内重复重跑复用同一子任务并继承 `is_test` | `[hub.py]` `_retry_name/retry_job` |
| 8 | 版本 `2.0.0` / schema `14` / `?v=33` / 752 项 | 升 `2.0.1` / schema `15` / `?v=34`；新增 `tests/acceptance_p8_1.py` 68 项，全量 823 项全绿，tag `v2.0.1` | `[hubkit/__init__.py]`、`[hubkit/store.py]`、`[tests/acceptance_p8_1.py]` |


## 19. v2.0.2 真实体验断点修复差异

| # | v2.0.1 状况 | v2.0.2 动作 | 证据 |
|---|---|---|---|
| 1 | 环境任务完成后 preparing 可能错过回调死锁 | 回调 + `ensure_workers` + `tick_once` 兜底扫描；获取环境后立即对账；超时 `env_timeout`；手动 `retry-env/continue` | `[hub.py]`（`scan_preparing_jobs`/`retry_preparing_job_env`/`continue_preparing_job`） |
| 2 | 环境任务只在抽屉，进度仅当前/总数 | 新增「环境」一级页与阶段条/百分比/耗时/包名摘要/测试开关/批量重试/清理测试 | `[web/app.js]`（`renderEnvView`/`envStagesHtml`）、`[web/styles.css]` |
| 3 | 模板实例化抽屉空白 | 修复 body 三元优先级，补全字段与按钮启用逻辑 | `[web/app.js]`（`openWorkflowForm`） |
| 4 | preparing/失败运营闭环弱，产物只能单下/ZIP | 工作区 preparing/失败卡片；产物导出到 `artifact_export_dir`（目录校验防越界） | `[hub.py]`（`export_artifacts_to_dir`）、`[web/app.js]` |
| 5 | 环境任务无 `is_test`/归档，历史验收残留 | schema 16 新列；默认排除测试/归档；历史残留备份后统一标记软归档 | `[hubkit/store.py]`、`[hub.py]`、备份 `pre-noise-cleanup-v202.db` |
| 6 | 版本 `2.0.1` / schema `15` / `?v=34` | 升 `2.0.2` / schema `16` / `?v=35`；新增 `tests/acceptance_p8_2.py`；tag `v2.0.2` | `[hubkit/__init__.py]`、`[hubkit/store.py]`、`[tests/acceptance_p8_2.py]` |

## 20. v2.0.3 真实使用问题修复差异

| # | v2.0.2 状况 | v2.0.3 动作 | 证据 |
|---|---|---|---|
| 1 | 外部服务未启动仅落 `exit_nonzero`，RAG 失败提示笼统 | 连接拒绝/模型缺失识别为 `missing_service`（Qdrant 6333/Ollama 11434/7777），RAG 覆盖层/能力卡/计划风险/失败卡片展示前置条件与建议 | `[hub.py]`（`_diagnose_missing_service`/`diagnose`/`capability_cards`）、`[data/overrides.json]`、`[web/app.js]` |
| 2 | 环境任务只有列表/日志，缺少 venv/命令/阶段详情 | `GET /api/env/tasks/<id>` 新增 `detail`；前端新增环境详情抽屉（进度/阶段/命令复制/终端日志/重试/取消/打开目录） | `[hub.py]`（`env_task_detail`）、`[web/app.js]`（`openEnvDetail`）、`[web/styles.css]` |
| 3 | `export_report` 汇总全部任务含测试/归档 | 默认排除 `is_test=1` 与归档，支持 `job_id/batch_id/template_id` 范围与 `include_test=true`，报告头标明范围/排除规则 | `[hub.py]`（`run_builtin_step`）、`[hubkit/reports.py]` |
| 4 | 失败任务 `task.md` 只有基础信息 | 终态回写输入/变量/步骤状态/错误诊断与建议/日志与产物路径 | `[hub.py]`（`write_job_task_md`/`execute_job`） |
| 5 | 任务页开关旧样式、筛选整页重绘 | 统一 `.switch.sw`/`.seg-btn`、局部刷新保留滚动、默认隐藏测试/归档、标签语义明确；环境页筛选对齐 | `[web/app.js]`（`switchHtml`/`syncJobsToolbar`/`loadJobs`）、`[web/styles.css]` |
| 6 | 版本 `2.0.2` / `?v=35` | 升 `2.0.3` / schema 保持 `16` / `?v=36`；新增 `tests/acceptance_p8_3.py`；tag `v2.0.3` | `[hubkit/__init__.py]`、`[web/index.html]`、`[tests/acceptance_p8_3.py]` |

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

