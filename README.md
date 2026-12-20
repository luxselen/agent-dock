# Agent Dock（代理坞）

> 原项目名 **Agent Hub / agent-hub**。本仓库是 `v2.0.4` 起的脱敏快照，旧版本提交历史与旧 tag 保存在私有归档中。

给本机 `awesome-llm-apps` 仓库里 140 多个代理做的一个调度壳：统一登记、统一排队、统一看日志。
不用打开十几个终端、记十几个启动命令——在浏览器里选代理、写提示词、下发任务，剩下的交给队列。

- 代理来源：`<AGENT_REPO_ROOT>`（Shubhamsaboo，142k★）；在「设置 → 代理仓库目录」可改成本机路径
- 当前登记：**147 个代理 / 14 个分类** = **146 个固定**（143 个外部代理 + 1 个中台自检代理 + 2 个只读视图代理）+ **1 条自定义示例**（`示例回执脚本`，登记在 `data/custom_agents/demo/`，可删）
- 版本：服务 `2.0.4`，数据库 schema `v16`，前端缓存键 `?v=37`（迁移幂等，迁移前自动备份到 `data/backup/`）
- 中文能力说明：`data/descriptions_zh.json` 共 144 条 = 143 个外部代理 + 1 个中台自检代理；2 个只读视图代理的文案声明在 `hub.py` 内置声明中，可自行改
- 技术栈：Python 3 标准库 + 原生 JS，无第三方依赖，单机运行
- 界面：暗色/亮色双主题，支持切换

![Agent Dock 界面预览](docs/screenshots/v2.0.2-env-dark.png)

> 文档说明：下文按版本保留演进记录；`v2.0.2`/`v2.0.3` 段落中的版本号、旧验收计数和“无远端”均为当时历史口径，当前口径以本页顶部与 `v2.0.4` 章节为准。

## 快速开始

双击 `启动中台.cmd`，或：

```bat
cd /d "<PROJECT_ROOT>"
python hub.py --port 8720 --open
```

浏览器打开 `http://127.0.0.1:8720`。首次进入如果提示 streamlit 未安装，去「设置 → 运行环境」点一键安装（约 1 分钟），之后界面型代理才能启动。

> 解释器一致性：一键安装写入 `settings.python_exe`，服务运行使用当前 `sys.executable`。两者不一致时界面型代理可能显示未就绪，`/api/health.env.python_exe_mismatch=true`；把 `python_exe` 对齐到启动服务的解释器后重扫即可。

## 目录

```
agent-dock/
├─ hub.py              调度服务：队列、worker、链式编排、日志、cron、HTTP API
├─ registry.py         注册表扫描器：把仓库里的代理抽成结构化记录
├─ hubkit/             安全、运行时、存储、规划、报告、视图、模板等工作流子模块
├─ builtins/           自检代理、只读视图代理与 6 个工作流模板
├─ web/
│  ├─ index.html       界面骨架
│  ├─ styles.css       设计系统
│  └─ app.js           前端交互与视图
├─ data/               运行时数据（可随时删，重启自动重建）
│  ├─ registry.json    扫描结果
│  ├─ hub.db           任务、步骤、定时、提示词
│  ├─ settings.json    路径、并发、凭证
│  ├─ logs/            每个步骤一份完整日志
│  └─ runs/<任务id>/   任务说明文件
└─ 启动中台.cmd
```

## 能做什么

| 能力 | 说明 |
| --- | --- |
| 代理登记 | 扫仓库目录，自动识别分类、入口文件、运行形态、依赖清单、所需环境变量、README 摘要 |
| 中文能力说明 | 每个代理一句「能做什么」＋两个能力标签，卡片上直接读得懂；点标签即可横切筛选同类能力 |
| 快速定位 | 顶栏全局搜索（按 `/` 聚焦）同时搜名称、中文说明、标签、分类；深链 `#/agents?a=<代理id>` 可直接打开某个代理 |
| 前置体检 | 每个代理标注「可调度 / 待配置」，并写清缺哪个凭证、缺哪个运行时，不让你点了按钮才发现跑不起来 |
| 单任务下发 | 选代理、选模式、写提示词，进队列按优先级排队 |
| 链式编排 | 一条任务最多 6 步，上一步输出自动喂给下一步（提示词里写 `{{prev}}` 占位）；中间任一步失败即中止并标红 |
| 两种执行形态 | 脚本型（`run`）跑完即结束；服务型（`serve`，streamlit / 前端工程）常驻并给出本地地址，可随时停止 |
| 实时日志 | 按步骤分标签页，1.2 秒增量拉取，错误行标红、就绪行标绿，不整屏闪烁 |
| 定时调度 | 标准 5 段 cron，支持 `*/30`、`1-5`、`@daily`，可以只登录一次让代理自己按点干活 |
| 提示词资产 | 内置模板 + 直接读本机提示词库（默认 `~/提示词工程`，可在设置中修改 `prompt_lib_dir`）里的 markdown + 自建提示词，一键塞进调度台 |
| 凭证中心 | 30 项必需凭证集中配置，按影响面排序、批量粘贴 .env、实时预测解锁多少个代理；注入子进程时不回显明文 |
| 运行环境 | streamlit / gradio 缺失时给一键安装，日志边装边看 |
| 环境任务（v1.6.0） | 每个有 `requirements.txt` 的代理一个独立 venv（`data/venvs/<agent_id>`）：并发队列（默认 2）、进度与脱敏日志、取消/重试/中断重试、批量建环境、任务下发前环境预检；缺依赖的步骤任务先进入「准备环境」，就绪后自动排队执行；缺包失败可「补建环境并重跑」 |
| 半自动编排（P4） | 说一句需求 → 能力卡规则召回 Top20 → PM 出计划（可接 OpenAI 兼容接口，无 Key 自动降级）→ 人工改步骤/角色 → 校验 → 确认才建任务 |
| 计划校验 | 步骤 ≤6、角色 ≤5、代理必须真实且在候选内、凭证子集、handoff/失败策略枚举、超时 10-7200、交互型必须人工确认、明文 Key 直接拦；置信度 <0.5 强制人工 |
| 风险标注 | 缺凭证 / 需交互 / 不可无人值守 / 外部 API 副作用 / 历史缺包五类风险随计划一起给出建议 |
| 决策复盘 | `decision_events` 记录需求、召回、降级、计划、人工改动、校验失败、确认、拒绝、视图刷新，按需求/计划可查 |
| 治理视图（P4） | 内置只读 `builtin-stats` / `builtin-monitor`，默认 10 张视图（任务概览、失败原因、7 天趋势、代理分布、工作流 KPI、产物概览、健康六段、端口、定时、告警），全部是白名单契约 + 快照渲染，不执行任意 HTML/JS |

## 页面

- **总览**：首屏只回答「现在怎么样」——代理总数、可调度数、在途任务、今日完成；今日完成 = 当天创建且**未归档**的任务数（软归档后立刻从首屏减去，与左侧「我的任务」同口径）；四张指标卡下方是**近 7 天成功率细条**（七段，绿=成功、红=失败，右侧写成功率与成功/失败数，纯 CSS 不引图表库；没有数据时空态提示「跑几单后这里会出现逐日成功率」）+ 任务概览、失败原因 Top5 + 最近任务；其余 8 张视图收在「查看全部视图」里
- **左侧「我的任务」**：保留（最多 5）+ 最近（最多 8）+ 全部任务入口，可折叠；悬停「…」改名 / 保留 / 归档
- **智能体库**：分类 chip + 能力标签双行筛选，卡片正面就是中文能力说明；点开看「能做什么」「缺什么」「原项目说明」（README 已做轻量排版）；右上「+ 添加代理」登记自己的本地脚本，分类行固定有「自定义」入口
- **调度台**：左侧拼步骤与提示词（选代理时下方即时显示它的能力），右侧参数与凭证状态，底部直接下发
- **任务**：全部记录，点行看详情抽屉；行内「…」可重命名 / 保留 / 归档，抽屉里可「打开工作区」
- **任务工作区**（`#/tasks/<id>`）：左列步骤时间线，右侧单步详情（增量日志、错误类型、产物、事件折叠），标题可直接改名；已保留的任务受清理策略保护
- **定时调度**：cron + 代理 + 提示词，可启停、可删除，显示下次触发时间
- **提示词**：内置 / 本地文件 / 自建三类入口，支持放入调度台与复制
- **凭证**：30 项必需凭证的集中配置，按影响面排序，支持批量粘贴 .env 与实时解锁预测
- **编排**：左侧写需求 → 生成计划（模型或规则降级），计划里能改代理、角色、超时、是否人工确认；校验/确认才建任务，右侧实时看决策事件。深链 `#/compose?p=<计划id>` 可直接回到某个计划
- **设置**：解释器路径、并发、默认超时、仓库目录、运行环境安装、主题、**模型接口**（多个 API 条目，可增删改、测连通性、设唯一默认、配每小时限额）、PM 规划模型（选哪个接口 + 额度摘要，旧字段收在「高级：旧版字段」）、自定义凭证定义

界面细节：`/` 聚焦搜索，`Esc` 关抽屉；主题在右上角切换（写入 localStorage），也可用 `?theme=light` 强制；数字全部等宽对齐。

## 中文能力说明怎么维护

`data/descriptions_zh.json` 是唯一文案源，格式为 `代理id: ["一句能力说明", ["标签","标签"]]`。

- 改完不用重启：在「智能体库」点「重扫仓库」，或在设置里保存一次，文案即生效
- 新增代理若没有中文条目，会自动按分类 + README 首段拼一句兜底说明，不会留空
- 想调标签体系（决定筛选按钮），改这个文件里的标签即可，界面按出现频次自动排

## 接入你自己的代理

两种方式，任选：

1. 把项目放到当前仓库根目录下（一级目录需在 `registry.py` 的 `CATEGORY_MAP` 里，或把它的中文名补进去），然后在「智能体库」点「重扫仓库」。
2. 改「设置 → 代理仓库目录」指向另一个仓库，重扫即可。

被识别为代理的最少条件：目录内有 `README.md`，且有 `*.py` 或 `requirements.txt` 或 `package.json`。入口文件按 `app.py → streamlit_app.py → main.py → agent.py → run.py` 顺序找，找不到就取最大的那个 `.py`。

## 自定义代理（登记本地目录 / 脚本）

不想改仓库结构、也不想被扫描规则约束时，在「智能体库 → + 添加代理」直接登记一个本地脚本。

- **只登记，不搬运**：中台只记路径、入口、形态、凭证键名，代码留在你自己的目录里，不复制、不修改、不自动装依赖、不自动执行代码
- **目录边界**：目录必须落在「代理仓库根」或其子目录，或 `data/custom_agents/` 下；入口必须是目录内的相对路径，禁绝对路径、盘符、`~`、`..`，且文件必须真实存在
- **形态**：`script` 命令行脚本 / `streamlit` / `web`（Node 服务）/ `gradio` / `skill` 技能包只登记不执行；副作用四档 `read_only` / `local_write` / `external_api` / `destructive`
- **凭证只填键名**：`env_required` 必填、`env_optional` 可选，键名大写字母开头、`A-Z 0-9 _`、2–48 位；带 `=` 或 `:` 直接拒绝，避免把值写进登记表
- **信任确认**：没勾「我确认这段代码是我自己的或我信任的」就不能启用；未启用 / 未确认的登记在库里显示为灰态「待配置」，不出现在可调度集合里，也不会被派单
- **保存前先预览**：表单里「预览将执行什么」会调 `/api/custom-agents/preview` 回显将执行的命令行、工作目录、解释器、注入的凭证键名（不含值），确认无误再保存
- **优先级**：合并顺序是 `custom_agents`（自定义）→ `overrides`（覆盖层）→ 启发式扫描；自定义登记用独立的 `custom-` 前缀 id 并存，不会和仓库代理混叠，分类固定落到「自定义」，chip 计数按登记条数合计（含待配置）
- **删除只删登记**：本地目录、历史任务、日志、产物都不会动，随时可再登记回来
- **导入导出**：`GET /api/custom-agents/export` 出一份 JSON，`POST /api/custom-agents/import` 可逐条导入；重复（同名同目录同入口）自动跳过，`strict=true` 时只要有一条错就整体不写
- 示例登记在 `data/custom_agents/demo/hello.py`（打印环境并写 `receipt.txt`），可作模板

## 任务模型

```json
{
  "name": "周五经营复盘",
  "prompt": "按上周口径复盘，输出结论与建议",
  "timeout": 900,
  "priority": 5,
  "steps": [
    { "agent_id": "ai-data-analysis-agent", "mode": "run" },
    { "agent_id": "hub-selfcheck", "mode": "run" }
  ]
}
```

- `priority` 数字越小越先跑（1 最高，9 最低）
- 队列按优先级 + 入队时间排序，worker 数由「设置 → 并发」控制（调大立即生效，调小需重启）
- 服务型步骤一旦监听端口，任务进入「运行中」并保持，直到你点停止或进程退出

## 定时语法

```
分 时 日 月 周
0 9 * * 1-5     工作日九点
*/30 * * * *    每半小时
0 20 * * *      每天晚八点
```

## 凭证中心（全代理一处配置）

「凭证」页把 143 个代理需要的外部凭证收成一张清单，配一次，全站生效。

- **只列真正需要的**：键名以 `_API_KEY / _KEY / _TOKEN / _SECRET / _CLIENT_ID / _PRIVATE_KEY / _PASSWORD / _ACCESS_KEY` 结尾的算必需（当前 30 项）；`_MODEL / _BASE_URL / _URL / _PROJECT / _REGION / _PORT` 一类有默认值的算可选（13 项），留空不影响调度
- **按影响面排序**：`OPENAI_API_KEY` 影响 35 个代理排最前，其次是 `ANTHROPIC_API_KEY`（8）、`GOOGLE_API_KEY`（5）……每行都能点「看是哪些」跳到智能体库，只看被这项卡住的代理
- **批量粘贴**：右侧「批量粘贴 .env」支持 `KEY=值`、`KEY: 值`、`export KEY=值`，带引号和行尾注释也能解析；解析后先回显识别到几项，确认再保存
- **实时预测**：顶部四张卡会随着输入即时算——配完这几项还能解锁多少个代理，不用存一次看一次
- **只看未配置**开关 + 搜索，30 项里待办的那几项不会淹在列表里
- 已配置的项显示「已配置」且输入框清空，留空保存不会覆盖；要换值就重新粘，要清掉点行尾 ×
- **自定义凭证**：页面底部单独一块，登记固定清单以外的键名（给自定义代理、模型接口用），可设必需/可选、关联代理（影响面）、备注；删除定义只删登记，不删已保存的值，被引用时会要求二次确认
- **影响面**：固定声明、自定义定义、自定义代理声明三处合并成一条；`agent_count` 是合并后的代理数，`custom_agent_count` 是其中自定义代理的条数

凭证存在 `data/settings.json`，接口一律返回布尔值不回显明文；下发任务时按需注入子进程环境变量，并过滤掉中台自身的内部令牌（`SEED_ / BYTED_ / AGENT_HUB_` 前缀与 `HUB_TOKEN`），日志里只会写「已注入凭证：」的键名。

## 模型接口（多个 API，可切换）

「设置 → 模型接口」把 PM 规划用的模型接口做成可增删的条目，不再是一组散字段。

- **两种协议**：`openai_compatible`（Chat Completions，走 `Authorization: Bearer`）与 `ollama`（`/api/chat`，本地不注入 Key）
- **只存键名**：条目里只登记 `credential_env`（如 `DEEPSEEK_API_KEY`），值统一在凭证中心填，保存时加密；接口回包只给 `credential_configured` 布尔值
- **唯一默认**：第一个条目自动成为默认，`设为默认` 会同时把 `planner.profile_id` 指过去；删默认条目会提示重新指定
- **测试只回连通性**：`POST /api/model-profiles/<id>/test` 返回 `reachable` + `error_type`（ok/network/auth/model/timeout/config/skipped）+ 耗时，从不回显 Key，日志只记 `profile / err / ms`
- **PM 规划选接口**：`PM 规划模型` 里直接选一个接口；没选或没配 Key、连不上时自动降级为规则召回，并写一条 `degraded` 决策事件
- **旧字段兼容**：原来的 endpoint / model / credential_env 收进「高级：旧版字段」，只在没有任何接口时兜底；启动时会把老配置迁成一条 `legacy` 接口（幂等，只迁一次）
- **每小时限额真的会拦**：`rate_limit_per_hour` 按接口做小时级计数，存在 SQLite 的 `planner_call_log` 表（schema v10 新增，按 `profile_id + at` 建索引，写入时顺手清 24 小时前的行）。超限时不发请求，直接降级为规则召回，落一条 `degraded` 决策事件并带 `error_type=rate_limit`，计划备注写「rate_limit：本小时已用 n/N，降级为规则」
- **限额口径**：`0` 表示不限流，也不计数；只统计**真实发出**的规划请求（没配 Key 的 `config` 降级、被拦下的请求都不计数）；`POST /api/model-profiles/<id>/test` 是连通性探测，**不计入**规划限流
- **计数位置**：`data/hub.db` 的 `planner_call_log`，重启不清零（按滚动 1 小时窗口算），换机器或删库才会归零；接口与 PM 摘要行都会显示「限额 n/时（本小时已用 m）」或「不限流」

## 安全边界

- 中台只监听 `127.0.0.1`，定位为**单机单用户**工具：**无鉴权**（没有登录、多租户或 RBAC），不能直接部署到公网
- 凭证只存本机 `data/settings.json`（Windows DPAPI 加密），不写日志；运行数据默认不进 git（`data/` 白名单只放行人工撰写的 `descriptions_zh.json`、`overrides.json` 与 `custom_agents/demo/`，`settings.json` / `hub.db*` / 日志 / 备份 / venv / runtime 全部忽略）
- 平台绑定：凭证加密依赖 Windows DPAPI（非 Windows 直接报错，不静默降级明文）；停止服务/进程树清理依赖 `taskkill /T /F`，跨平台未验证
- 不会自动启动本地 Qdrant/Ollama，不会自动对外发送或发布内容；这些外部服务与动作需要用户自行配置或显式执行
- 这些代理本身会直连各家 API，注意各自的用量与计费
- 验收口径：953 项是**本地历史验收记录**（53 项单元测试 + 18 个阶段验收脚本 900 项检查），**非 GitHub Actions CI**（仓库未配置 CI），不应写成 CI 成果

## 接口

```
GET  /api/bootstrap            首屏：设置、概览、分类、模板
GET  /api/agents               代理列表（支持 category / q / ready / source=custom|repo|all）
GET  /api/agents/<id>          单个代理详情（含 README）
POST /api/agents/refresh       重扫仓库
GET  /api/custom-agents        自定义代理列表（enabled=0|1、q；附允许登记的目录）
POST /api/custom-agents        登记自定义代理（acknowledge 后才能 enabled）
GET  /api/custom-agents/<id>   单条详情（附 preview）
PATCH /api/custom-agents/<id>  改字段 / 启停 / 信任确认（部分字段）
DELETE /api/custom-agents/<id> 删登记（目录与历史任务保留）
POST /api/custom-agents/<id>/preview  预览将执行的命令、目录、解释器、凭证键名
POST /api/custom-agents/preview 未保存时的预览（只校验推算，不写库）
GET  /api/custom-agents/export 导出登记（JSON）
POST /api/custom-agents/import 导入登记（逐条结果，strict=true 全成功才写）
GET  /api/jobs                 任务列表（status、limit、archived=exclude|include|only、pinned=1）
POST /api/jobs                 创建任务（name 可选，留空自动命名）
GET  /api/jobs/sidebar         左侧「我的任务」动态区（pinned_limit≤5、recent_limit≤8）
GET  /api/jobs/<id>            任务详情（含步骤）
PATCH /api/jobs/<id>           改名 / 固定 / 归档（name、pinned、archived；/api/tasks/<id> 同义）
GET  /api/jobs/<id>/workspace  任务工作区聚合（steps、plan、artifacts、events_tail、log_meta）
GET  /api/jobs/<id>/log        步骤日志（step、offset 增量）
POST /api/jobs/<id>/cancel     停止
POST /api/jobs/<id>/retry      重跑
GET  /api/schedules            定时列表
POST /api/schedules            新建 / 启停
GET  /api/prompts              提示词（自建 + 本地文件 + 内置）
GET  /api/env                  运行时状态
POST /api/env/install          安装 streamlit / gradio
GET  /api/settings             设置（凭证脱敏）
POST /api/settings             保存设置
GET  /api/credentials          凭证清单（必需 / 可选、影响面、是否已配、自定义凭证统计）
POST /api/credentials          批量保存或删除凭证（values / remove）
GET  /api/credential-defs      自定义凭证定义（含键名规则、可选代理、影响面）
POST /api/credential-defs      新建定义（name / kind / agents / note；撞固定清单 409）
PATCH /api/credential-defs/<name> 改定义（kind / agents / note）
DELETE /api/credential-defs/<name> 删定义（被引用或已有值需 ?force=1，值不删）
GET  /api/model-profiles       模型接口列表（含 default_id、providers）
POST /api/model-profiles       新建接口（provider 白名单、地址 http(s)、非 Ollama 必须有凭证键名）
GET  /api/model-profiles/<id>  单条详情（附 planner 视图）
PATCH /api/model-profiles/<id> 改接口（部分字段）
DELETE /api/model-profiles/<id> 删接口（删默认会提示重新指定）
POST /api/model-profiles/<id>/default 设为唯一默认，并同步 planner
POST /api/model-profiles/<id>/test    测连通性（probe=false 只校验配置）
GET  /api/agents/<id>/capability 能力卡（分类、输入输出、是否可无人值守、副作用、成功率、常见失败）
GET  /api/requirements          需求列表
POST /api/requirements          新建需求（text）
POST /api/requirements/<id>/plan 生成计划（mode=auto|rule；无 Key 自动降级为规则）
GET  /api/plans/<id>            计划详情（附候选 Top20）
POST /api/plans/<id>/validate   校验计划（失败 400）
POST /api/plans/<id>/confirm    人工确认后建任务（可带 patch.steps；重复/已拒绝 409）
POST /api/plans/<id>/reject     拒绝计划
GET  /api/decision-events       决策事件（requirement_id / plan_id / limit）
GET  /api/views                 视图清单（首次自动播种 10 条）
GET  /api/views/<id>            视图声明 + 最近快照
GET  /api/views/<id>/data       只读快照（不重算）
POST /api/views/<id>/refresh    重算并落快照，留一条任务记录
GET  /api/planner/config        PM 模型配置（profile_id / profile / profiles / legacy，不含明文凭证）
PUT  /api/planner/config        保存 PM 模型配置（支持 profile_id；不存在 404；旧字段仍可写）
```

## 傻瓜式环境与依赖管理（v1.6.0，schema v11）

- 数据表 `env_tasks`：记录每次环境任务的 `id / agent_id / status / stage / progress_current / progress_total / log_path / pid / error_type / error_message / created_by / created_at / started_at / finished_at / retry_of / batch_id`；`jobs` 新增 `env_task_id`、`retry_env_task` 两列。状态：`queued → preparing_venv → installing → verifying → success`，另有 `failed / stopped / interrupted`。
- **就绪判定**：代理有 `requirements.txt`（或内置依赖）且独立 venv 已 `success`，或者当前服务解释器已满足全部依赖（`mode=main`）即视为就绪；否则 `needs_env=true`，建任务时若 `auto_prepare_env=true` 先自动建环境任务，任务状态 `preparing`，环境就绪后自动变 `queued` 再执行。
- **自动准备**：`create_job` 发现步骤里有代理 `needs_env` → 创建环境任务并把任务挂到 `preparing`；安装成功自动唤醒（若链上还有缺依赖代理则继续下一个）；失败/停止/中断则任务标 `failed(env_install_failed)` 并写明环境任务 id。并发上限 `env_concurrency`（1–4，默认 2），超时 `env_timeout_sec`（30–7200，默认 1800），可选 `pip_index_url`；服务重启时运行中环境任务标 `interrupted` 并清理孤儿进程，可在「环境任务」面板一键重试全部中断。
- **缺包补建**：任务因 `missing_package` 失败时，工作区显示「补建环境并重跑」→ `POST /api/jobs/<id>/fix-env`，创建环境任务并在成功后自动重跑原任务。
- **前端**：任务页工具栏「环境任务」抽屉（计数、进度、取消/重试/日志增量轮询）；智能体库卡片勾选 +「批量建环境」（确认前给预检摘要，结果显示 created/reused/skipped/error）；代理详情展示运行环境并建独立环境/看日志；调度台与编排页显示环境预检；设置页新增 4 个开关/字段；任务工作区显示「准备环境」进度与日志入口。
- 接口：`GET /api/env/summary`、`GET /api/env/tasks`（status / agent_id / batch_id / limit）、`GET /api/env/tasks/<id>`、`GET /api/env/tasks/<id>/log?offset=`、`GET /api/agents/<id>/env`；`POST /api/agents/<id>/env`（旧 `/venv` 仍可用）、`POST /api/env/tasks/batch`（`agent_ids`，最多 60）、`POST /api/env/tasks/<id>/cancel`、`POST /api/env/tasks/<id>/retry`、`POST /api/env/tasks/retry-interrupted`、`POST /api/jobs/<id>/fix-env`。
- 口径：一键安装 streamlit / gradio 仍使用 `settings.python_exe`，服务本身运行使用当前 `sys.executable`；`/api/health.env.python_exe_mismatch` 提示不一致但不阻止启动。日志与接口响应写入前统一 `redact`，不出现 Key 明文。

## 工作流模板库（v1.7.0，schema v12）

- 数据表 `workflow_templates`（自定义模板）；内置 6 个场景模板随代码放在 `builtins/workflows/*.json`，只读不可改，可复制为自定义后编辑/删除。
- 6 个内置模板：`ops-daily-digest`（任务/运维日报复盘，零凭证）、`workflow-eval-monitor`（工作流评测与监控，零凭证）、`failure-root-cause`（失败/告警根因分析草稿，零凭证）、`rag-quality-audit`（需凭证/Ollama 提示）、`product-content-batch`（商品内容批量素材包，规则草稿）、`support-ticket-draft`（客服工单摘要与回复草稿，规则草稿）。
- 步骤分两类：`step_type=builtin` 走白名单内置动作（`refresh_view / export_report / render_digest / analyze_failures / render_template_text`），不拉起子进程、不递归建任务；`step_type=agent` 仍走现有代理/环境准备链路。明确禁止对外发送/发布类动作。
- 变量：模板 `inputs` 支持 `{{变量名}}` 替换；必填缺失、未知变量、未来/自身步骤引用、非白名单动作、不存在代理、步骤 >6、批量 >20 均 400。缺凭证只列出键名并阻止直接执行/确认，不回显任何值。
- 模式：`plan` 生成来源 `template` 的计划再确认；`job` 直接建任务必须显式 `confirm=true`；`schedule` 建定时；`batch_text` 逐行批量返回 `batch_id` 与逐条结果（最多 20 条）。
- 接口：`GET /api/workflows`（category/q）、`GET /api/workflows/<id>`、`POST /api/workflows`、`PATCH /api/workflows/<id>`、`DELETE /api/workflows/<id>`（内置 409）、`POST /api/workflows/<id>/copy`、`POST /api/workflows/<id>/instantiate`、`GET /api/workflows/export`、`POST /api/workflows/import`。
- 前端：编排页与调度台提供「工作流模板」/「从模板新建」入口，抽屉内按分类浏览、复制、编辑 JSON、预览步骤/风险/输出并实例化；缓存键 `?v=30`。

## 变量管道、人工审批与产物中心（v1.8.0，schema v13）

- 变量管道：模板输入 `{{inputs.x}}` 在实例化时渲染；运行期支持 `{{prev}}`、`{{steps.sN.output}}`、`{{steps.alias.output}}`、`{{steps.sN.artifact}}`、`{{steps.alias.artifact}}`（也可用动作名/代理 id 作别名）。未来/自身/不存在步骤引用在实例化阶段 400；运行期未定义变量步骤失败且 `error_type=undefined_variable`；变量或解析结果超 4000/12000 字符时写入 `data/runs/<job>/var-step*.md`，输出附产物路径并记 `step.var_artifact` 事件。
- 人工审批关卡：步骤 `pause_for_approval=true` 时执行到该步前任务进入 `waiting_approval`（非终态，不计失败/成功率分母），落 `job.waiting_approval` 事件；`POST /api/jobs/<id>/approve` 记 `approved_at/approval_note` 与 `job.approved` 事件并从该步继续，`POST /api/jobs/<id>/reject` 将任务标 `stopped(error_type=approval_rejected)` 并跳过后续步骤；非待审批 409、未知任务 404；待审批任务可取消。商品内容批量模板与客服工单模板首步默认暂停审批。
- 产物中心：`GET /api/artifacts`（job_id/template_id/q/limit，仅 .md/.json/.csv/.txt）、`GET /api/artifacts/<job_id>/<filename>`（默认 JSON 预览，文本上限 200KB 并标 `truncated`；`?download=1` 返回原始字节）、`GET /api/artifacts/export.zip`（按任务/模板/关键词导出 ZIP，空包也是合法 zip）。路径穿越/非白名单扩展名/不存在一律 404。前端任务页新增「产物中心」抽屉（预览/下载/导出 ZIP），任务工作区显示待审批操作与审批备注；缓存键 `?v=31`。
- 任务工作区步骤新增 `output / approved_at / approval_note / pause_for_approval`；schema v13：`jobs.inputs_json`、`steps.alias/pause_for_approval/approved_at/approval_note`，迁移前备份 `pre-v13`。

## 步骤 DAG、KPI 视图、配置包与清理策略（v1.9.0，schema v14）

- 步骤 DAG / 时间线：`steps.depends_on_json` 记录依赖（由 `{{prev}}`、`{{steps.sN.*}}`、`{{steps.alias.*}}` 自动推导）；`GET /api/jobs/<id>/workspace` 返回 `dag.nodes`（id/idx/label/status/step_type/depends_on）与 `dag.edges`（from/to），步骤行同时带 `depends_on`。前端任务工作区用原生 HTML/CSS + SVG 连边渲染节点、状态着色，点击节点定位步骤；缓存键 `?v=32`。
- 只读视图新增 `workflow_kpi`（按模板/来源统计任务数、成功、失败、等待审批、成功率、平均耗时，另有 `summary` 字段）与 `artifact_summary`（产物概览与 `summary.artifact_count/total_bytes`）；数据源白名单扩展 `workflow_kpi`、`artifact_summary`，启动时自动播种默认视图。
- 配置包（bundle）：`GET /api/export/bundle` 导出 zip，仅含 `manifest.json / README.md / workflow_templates.json / custom_agents.json / overrides.json / descriptions_zh.json`，绝不包含 `settings.json`、数据库、日志、产物、venv 或任何凭证值；`POST /api/import/bundle` 支持 zip 二进制或 JSON `bundle_base64`，拒绝非法路径、白名单外文件与损坏 zip（400）；冲突默认跳过，`force=true` 才覆盖。前端设置页底部提供「导出配置包 / 导入配置包」。
- 清理策略：`POST /api/maintenance/cleanup` 默认 dry-run（`apply=true` 或兼容旧参数 `prune_runs` 才真删）；候选包括超龄已归档任务（保护 pinned、活动/待审批任务）、超龄产物与超龄日志（永不删当前 `server.out.log/server.err.log`），返回 `archived_jobs / artifacts / logs / prune / policy` 与 `protected`。
- schema v14 迁移前备份 `pre-v14`，新增 `steps.depends_on_json`；验收脚本 `tests/acceptance_p7_4.py`。

## v2.0.0 端到端收口

- 端到端覆盖：模板实例化 → 变量管道（`{{inputs.x}}` / `{{steps.alias.*}}` / `{{prev}}`）→ 人工审批关卡（`waiting_approval` / approve）→ 步骤 DAG 依赖 → 产物列表/预览/下载 → `workflow_kpi` / `artifact_summary` 只读视图 → bundle 导出/导入（冲突跳过与 force 覆盖、恶意路径 400）→ cleanup dry-run 与保护集合。
- 安全红线：`data/settings.json` 的 `api_keys` 仅允许空值或 `dpapi:` 前缀，日志/决策事件/响应不含 `sk-` 明文；bundle 不包含 settings、数据库、日志、产物、venv 与任何凭证值。
- 版本口径（v2.0.0）：服务 `2.0.0` / schema `14` / 前端 `?v=33`；新增验收脚本 `tests/acceptance_p8_0.py`（43 项），全量 752 项通过。

## v2.0.1 真实体验断点修复

- **计划归一化**：`hubkit/planner.py` 在 `normalize_plan()`、`validate()`、`depth_ok()` 与 `hub.py` 的确认补丁落库前统一把模型返回的 `"s1"/"s2"` 与 `["s1"]` 归一化为整数 `1..N`；空值/非法/重复不静默改好，仍返回 400。
- **环境真校验与自动补装**：`ENV_VERIFY_SCRIPT` 从仅查 metadata 改为真实 `importlib.import_module`（代理 requirements 顶层包 + 入口文件 AST import 探测），捕获 `ModuleNotFoundError`/`ImportError` 后最多一次、最多 3 个缺失模块自动补装到该 venv，记录 `ENV_EXTRA_INSTALLED=` 与 `venv meta.verified/extra_installed`；不可补装时环境任务 failed 且 `error_type` 明确；成功收尾回写 `finished_at`；`/api/env/log?id=` 兼容落库环境任务。
- **真实体验修复**：一级导航新增「工作流」（模板/我的模板/运行记录三 Tab），编排确认成功直达结果工作区；工作区展示输入变量、产物文件（预览/下载）、步骤输出摘要与复制；规则草稿提示内容较薄并默认展开提示词/风险；`[模板]` 真实任务不被名称降噪误伤；重跑名称剥离旧后缀只保留一个（重跑），后端 5 秒内幂等复用子任务。
- **schema v15**：新增 `jobs.is_test`（测试/验收标记），`GET /api/jobs` 支持 `include_test=1` / `exclude_test=1`；21 条历史验收噪音已软归档并标记 `is_test=1`；RAG 代理覆盖层补充 Qdrant(6333)/Ollama(11434) 与模型前置风险，计划风险与实际端口检测联动。
- 版本口径：服务 `2.0.1` / schema `15` / 前端 `?v=34`；验收脚本 `tests/acceptance_p8_1.py`（68 项），全量 823 项通过；附注 tag `v2.0.1`。

## 版本与迁移

- 服务版本 `2.0.4`，`/api/health` 里同时给出 `version`、`db.schema_version`（保持 `16`）、`env.python_exe_mismatch` 与 `workflow_templates` 统计；`hubkit.__version__` 与 `__all__`（9 个模块）同口径
- 凭证解密失败可观测：`/api/health` 的 `credentials.error` 正常为 `null`，DPAPI 解密失败时给一句可读原因（只写原因，不含密文/明文，也不阻止服务启动）
- 许可证：仓库根 `LICENSE` 为 MIT（Copyright 2026 luxselen）
- 迁移是幂等的：启动时从当前 schema 逐级升到最新，已是最新则 `migration.from == migration.to`
- 每次真正发生迁移前，都会用 SQLite backup API 写一份 `data/backup/hub-<时间戳>-pre-v<N>.db`，迁移失败可直接换回去

## 演示数据与验收噪音

- **可删**：`data/custom_agents/demo/`（自定义代理示例「示例回执脚本」）、`示例回执脚本` 登记、`DeepSeek 兼容` 接口示例、`MY_AGENT_TOKEN` 自定义凭证示例，都是给界面留的模板；删掉不影响任何固定功能，重启也不会自动重建
- **会自动重建**：`data/custom_agents/acc_p62`、`acc_p63` 是验收脚本的夹具，跑完可删，下次跑脚本自己重建
- **不硬删**：验收/压测任务一律软归档（`archived_at`），不进左侧「最近」、不计入首屏今日完成；要彻底清空先停服务，再从 `data/backup/` 留一份备份
- 早期用于演示 cron 的「cron验收」（每分钟一条）已经停用并删除，它产生的 241 条任务全部软归档，不再刷屏

## 验收与测试

```bat
rem 服务先起着：python hub.py --port 8720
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
python tests\acceptance_p7_2.py
python tests\acceptance_p7_3.py
python tests\acceptance_p7_4.py
python tests\acceptance_p8_0.py
python tests\acceptance_p8_1.py
python tests\acceptance_p8_2.py
python tests\acceptance_p8_3.py
python tests\acceptance_p8_4.py
node --check web\app.js
```

当前结果（v2.0.4 本地历史验收记录）：单测 53/53、P4 37/37、P6-1 67/67、P6-2 103/103、P6-3 95/95、P6-4 48/48、P6-5 44/44、P6-6 34/34、P6-8 22/22、P6-9 22/22、P7-1 42/42、P7-2 47/47、P7-3 46/46、P7-4 52/52、P8-0 43/43、P8-1 68/68、P8-2 45/45、P8-3 43/43、P8-4 42/42，合计 **953 项全绿**（53 项单测 + 18 个阶段验收脚本 900 项检查），`node --check` 通过。仓库未配置 GitHub Actions CI，这些是本地历史验收记录。各阶段结论与手工待办见 `docs/最终验收汇总.md` 与 `docs/06-final-handoff.md`，阶段过程报告在 `docs/验收报告-P*.md`。

## 主操作防重与治理边界

- **主操作防重复点击**：只锁当前按钮和当前操作对象，不阻塞页面其他按钮。点击后立即 `disabled=true`、`aria-busy=true`，并显示「保存中 / 执行中 / 正在规划」等文案；请求结束在 `finally` 中恢复。
- **按键与目标隔离**：前端用 `inFlight Set` 维护 `操作:目标 id`，例如 `compose:confirm:<plan_id>`、`job:cancel:<job_id>`；页面重绘后同 key 的按钮再点也会被忽略，不会误伤其他对象。
- **跨客户端/直接调 API 不保证幂等**：防重点只解决同一浏览器里的双击/重复点击。直接调 API、两个浏览器标签、两个客户端或重放请求，仍可能创建重复任务。
- **刻意不做的治理项**：本轮不引入 MCP 网关、跨进程熔断、分布式锁和异步任务框架；单机单进程 + SQLite 足够，多实例部署前再补。

## 已知限制

- 中文能力说明为人工撰写：`data/descriptions_zh.json` 共 144 条 = 143 个外部代理全覆盖 + 1 条中台自检代理 `hub-selfcheck`；2 个只读视图代理 `builtin-stats` / `builtin-monitor` 的文案声明在 `hub.py` 内置声明中。仓库若新增模块会出现兜底文案，补一条 `descriptions_zh.json` 即可
- 原项目 README 仍是英文，抽屉里按原文轻量排版展示，不做机器翻译
- 部分模块依赖较多（如 crewai、ag2、langgraph），首次运行会因缺包失败，日志里能看到缺哪个包；v1.6.0 起可对缺依赖代理建独立环境或批量建环境（每个代理一个 venv），但不会自动升级主解释器里已有的包
- 服务型任务端口从 8601 起自动分配，端口池 `8601–8999`，最多同时跑 399 个，够用但不做端口回收池
- 一个代理目录只登记一个入口，目录里多入口的模块取优先级最高的那个
- 减少并发数需要重启服务才生效
- PM 模型默认关闭（`planner.enabled=false`），没配 Key 时只用规则召回 + 人工确认；接口条目只保证「OpenAI Chat Completions 或 Ollama `/api/chat` 两种协议」，其他网关要自己确认协议一致
- 模型接口的测试只做一次 `ping`（5 秒超时），不校验模型是否真能产出合格计划；本地 Ollama 没启动时会如实报 `network`，不算故障
- 视图快照在刷新时物化，默认没有后台轮询；`refresh.mode=poll` 已进契约但未起定时器，需要定时刷新就挂一条 cron 打 `refresh`
- 视图代理（`builtin-stats` / `builtin-monitor`）只声明能力、不参与任务候选；规则召回会排除 builtin 与 resident，避免把视图代理当业务代理派活
- 自定义代理只是一条登记：中台不校验它的代码安全，也不做代码审计；v1.6.0 起目录里有 `requirements.txt` 时会识别为依赖清单，可在独立环境任务里安装；登记目录一旦被删或入口改名，预检会提示「入口不存在」
- 自定义代理超时上限 7200 秒，凭证键名上限 40 个；同一个键不能既算必需又算可选
- `GET /api/agents/refresh` 返回 405，重扫注册表只接受 `POST /api/agents/refresh`
- **真实模型联调（历史记录）**：P6-8（v1.5.3 阶段）曾用 DeepSeek Flash 跑通一次自动规划，计划为 `source=model`、`degraded=false`、3 步、置信度 `0.55`；streamlit serve 曾在 8601 端口验证页面 200、`/_stcore/health=ok`，取消后端口释放。以上均为历史联调记录，未在本快照重新复测；自动验收不覆盖真实 Key 的成稿质量与本地 Ollama 起服务后的效果，需要人工复核
- **PM 规划截断**：OpenAI 兼容接口的 `max_tokens` 设有 8192 下限；若模型仍以 `finish_reason=length` 结束，计划返回 `bad_plan` 并在 `data/logs/planner.log` 记录脱敏截断样本，不静默降级
- **模型空值兜底**：`timeout_sec` / `confidence` 为 `null` 时，后端按 `settings.default_timeout`（默认 900 秒）归一化，前端用 `??` 回退展示；不再因 `None` 比较抛 `TypeError`
- **限流是进程外落库的轻量拦截**：按滚动 1 小时窗口算，不是令牌桶；多开两个服务进程指向同一个库会共享计数，删 `hub.db` 或 `planner_call_log` 会归零；`/test` 不占额度
- **首屏成功率是「按已出结果的任务算」**：`success/(success+failed)`，运行中与已取消不进分母，和 KPI 卡里的「今日完成」口径不同，细条上已写明
- **主操作防重边界**：只防同一浏览器里的重复点击；跨标签页、直接调 API、多个客户端不保证幂等，重复下发仍可能创建重复任务
- **治理非目标**：不做 MCP、不引跨进程熔断、不引分布式锁、不引异步框架；单机单进程下用前端防重 + 后端状态机兜底即可
- 演示数据（`demo` 代理、示例接口、示例凭证）留在库里当模板，可以直接删；删完界面会回到干净的空态，不影响功能
- 架构与风险的完整盘点不在本文件：见 `docs/cognition/`（00–08 与 `AGENTS.md`）、`docs/最终验收汇总.md`、`docs/06-final-handoff.md`


## v2.0.2 真实体验断点修复（schema v16）

- **preparing 闭环**：`preparing` 不再死锁。环境成功回调、启动 `ensure_workers`、`tick_once` 定时兜底扫描 `scan_preparing_jobs` 三路自动唤醒；环境失败/停止/中断收敛为 `failed(env_install_failed)` 并保留 `env_task_id` 供查看日志；支持工作区「立即重试环境 / 立即继续」与接口 `POST /api/jobs/<id>/retry-env|continue`（预置 `retry-env` 别名 `retry-preparing` 返回口径一致）。新增设置 `env_prepare_timeout_sec`（60–7200，默认 600），超时自动失败 `env_timeout`。
- **环境任务一级入口**：导航新增「环境」页（可见导航 11 项），展示阶段条（创建 venv→安装依赖→校验依赖→完成）、百分比、耗时、当前包名/`progress_detail`、脱敏日志、取消/重试；支持「显示测试/验收」、批量重试失败、清理测试环境任务（先备份、仅软归档 `archived=1`，不硬删）。环境任务公共字段新增 `percent/elapsed_sec/stages/progress_detail/is_test`。
- **模板实例化抽屉**：修复三元运算符优先级导致 Body 空白的问题；完整展示名称/分类/描述/凭证键名/env_hint/输入变量/步骤/风险与输出，主按钮随模式切换「生成计划/实例化任务/创建定时」并按必填输入与确认勾选启用。
- **失败闭环与产物交付**：工作区 preparing 状态展示环境阶段/日志/立即重试；失败任务显示失败环节与「补建环境并重跑」（覆盖 `missing_package`、`env_install_failed`、`missing_credential` 等有环境可修场景）；产物中心与工作区新增「导出到目录 / 导出产物到目录」（`POST /api/artifacts/export-dir`），按 `<artifact_export_dir>/<job_id>/<filename>` 校验防越界复制，未配置时提示去设置；设置页新增 `env_prepare_timeout_sec`、`artifact_export_dir`。
- **统一 is_test 降噪**：schema v16 新增 `env_tasks.is_test/archived_at/progress_detail` 与 `jobs.waiting_env_agent_id/preparing_at`；环境任务默认排除测试/归档；任务页「显示测试/验收」关闭时走后端 `exclude_test=1` 并叠加前端噪音过滤；历史验收残留先备份再统一 `is_test=1` + 软归档（不硬删）；验收脚本创建任务支持显式 `is_test`，真实模板任务未传时保持 `0`。
- 版本口径：服务 `2.0.2` / schema `16` / 前端 `?v=35`；验收脚本 `tests/acceptance_p8_2.py`，全量回归见 `docs/最终验收汇总.md`；附注 tag `v2.0.2`（公开快照从 v2.0.4 开始，旧 tag 仅在私有归档保留）。


## v2.0.3 真实使用问题修复（schema 仍 16）

- **外部服务不可达诊断**：日志出现 `WinError 10061` / `Connection refused` / `ECONNREFUSED` 且含 `qdrant`/`6333`、`ollama`/`11434`/model not found、本地 `7777` 时，诊断为 `missing_service`，给出启动 Qdrant/Ollama 并拉取模型或启动 AgentOS 的建议；不误判为缺包/缺凭证。RAG 覆盖层、能力卡、计划风险与任务失败卡片同步展示「需本地 Qdrant + Ollama + 模型；非一次性脚本/常驻 AgentOS」；中台不自动启动外部服务。
- **环境任务详情**：`GET /api/env/tasks/<id>` 增加 `detail` 字段（venv/解释器/基础解释器/命令/依赖/阶段/进度/耗时/日志入口/打开目录）；前端环境任务列表与抽屉新增「详情/点击行」进入详情，展示终端日志、阶段时间线、进度、可复制命令、重试/取消/打开环境目录（复用 `/api/open`）。
- **报告去噪与 task.md**：内置动作 `export_report` 默认排除 `is_test=1` 与归档任务，支持 `action_args` 中 `job_id/batch_id/template_id` 范围过滤；显式 `include_test=true` 才包含测试；`report.md` 头部标明统计范围与排除规则。任务终态回写 `task.md`，包含输入/输入变量、步骤状态、错误类型与诊断建议、日志与产物路径（日志/响应/文档不含凭证）。
- **任务页交互**：任务页「显示测试/验收」「显示归档」统一 `.switch.sw` 开关并明确「关闭：已隐藏 / 开启：显示中」；状态筛选统一 `.seg-btn`，切换筛选/开关/轮询只局部重绘 `#jtable`、保留滚动位置、加载态轻提示；默认隐藏测试/验收；左侧「我的任务」不受影响。环境页筛选与任务页一致（全部/运行中/排队/成功/失败），默认隐藏测试环境任务。
- 版本口径：服务 `2.0.3` / schema `16` / 前端 `?v=36`；新增 `tests/acceptance_p8_3.py`；旧 868 项回归全绿；附注 tag `v2.0.3`（公开快照从 v2.0.4 开始，旧 tag 仅在私有归档保留）。

## v2.0.4 合并收口（schema 仍 16 / 前端 ?v=37）

- 版本口径：服务 `2.0.4` / schema `16` / 前端 `?v=37`；新增 P8-4 验收脚本 `tests/acceptance_p8_4.py`；累计 **953 项自动验收检查**（53 项单元测试 + 18 个阶段验收脚本 900 项），`node --check` 通过；公开快照在 `v2.0.4` 打一个干净 tag，不包含旧版本历史与旧 tag。
- 统一过滤：`analyze_failures`、只读视图 `failure_reasons`、`export_report` 统一排除 `is_test=1` 与归档任务；失败口径仅 failed/timeout，`canceled/stopped` 单列不计入；视图按 7 天窗口与根因分析对齐并带生成时快照元数据。
- 历史噪音：清理前备份到 `data/backup/`；`P71自动准备*`、`P7-3 未定义变量`、`验收自动准备*`、`P8*`、`P6*` 等统一 `is_test=1` 并软归档；`[模板]` 真实业务任务不误伤；清理接口 `POST /api/maintenance/cleanup-legacy-tests`。
- 报告与产物：`view-failure_reasons.json` 为纯 JSON（含生成时快照与统计窗口）；`report.md` 头部带统计范围、排除规则与生成时快照说明，排除报告自身任务；`task.md` 失败任务完整保留输入、步骤状态、诊断建议与日志路径。
- 模板隔离：模板实例化 `mode=plan` 保留 `step_type=builtin/action/action_args`，解析失败返回 400 不静默替换；需求规划 prompt/requirement 与用户输入一致，前端模板状态与需求输入状态隔离（`resetComposeState` / `S.compose.tpl` / `reqText`）。
- 测试代理排除：候选召回（规则与模型上下文）排除名称/id/目录命中 `验收`、`acc_p*`、`P6/P7/P8`、`自动准备`、`data/custom_agents/demo` 的夹具/demo 代理；需求「盘点零凭证代理，设计自检→汇总报告两步计划」生成 `hub-selfcheck` + `export_report` 两步计划。
- 编排回退：新增 `POST /api/plans/<id>/clone`（返回修改复制新草稿）、`regenerate`（重新生成）、`void`（作废当前计划）；旧计划与原任务保留不删除；前端步骤条可点击回退，确认后按钮不误导并显示「返回修改（复制为新草稿）/重新生成/作废当前计划」。

