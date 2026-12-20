# 00 · 项目总览（Project Overview）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 仓库路径 | `<PROJECT_ROOT>` |
| 版本口径 | P6-5 基线 v1.5.1（`53a48f0`）→ P6-6 v1.5.2（`70cb642`）→ P6-7 文档同步 → P6-8 v1.5.3（`a915565`）→ v1.5.4 计划空值修复（`850c634`）→ v1.5.5 主操作防重 → v1.6.0 傻瓜式环境/依赖管理 → v1.7.0 工作流模板库 → v1.8.0 变量管道/审批/产物中心；数据库 schema `13`；前端缓存键 `?v=31` |
| 基线 commit | `53a48f0`（`chore: P6-5 final alignment (v1.5.1)`，tag `v1.5.1`）；P6-6 提交 `70cb642`，tag `v1.5.2`；P6-8 提交 `a915565`，tag `v1.5.3`；v1.5.4 提交 `850c634`，tag `v1.5.4`；v1.5.5 提交与 tag 见第 12 节 |
| 生成时间 | 2026-12-17 |
| 分析方式 | 全量静态分析 + 只读运行时数据抽样（未启动服务、未执行写操作、未跑验收） |
| 覆盖范围 | `hub.py`、`registry.py`、`hubkit/*`（8 个能力模块 + `__init__`）、`builtins/*`、`web/*`、`tests/*`、`docs/*`、`README.md`、`.gitignore`/`.gitattributes`/`启动中台.cmd`、`data/hub.db` 只读计数、`data/registry.json` 只读元信息、Git 本地历史 |
| 未覆盖项 | `web/app.js` 约 2815 行仅抽读导航/请求/关键渲染；`tests/*` 未逐条读断言，521 项为 v1.5.5 现场复跑；真实模型质量分布与本地 Ollama 未复验；`data/venvs/` 内环境未检查 |
| 证据级别 | **高**（技术栈、路由、DDL、迁移、启动、Git 状态均有源码/数据/命令证据）；局部 **中**（前端交互细节、并发与故障行为） |

---

## 1. 一句话定位

Agent Dock（代理坞，原 Agent Hub）是一个**单机、零第三方运行时依赖的本地多智能体调度壳**：把 `awesome-llm-apps` 仓库里各自为政的 143 个开源代理扫描成结构化注册表，用队列 + worker + 子进程把它们统一跑起来，并提供浏览器界面做下发、链式编排、定时、日志、凭证、模型接口与只读治理视图。

它不是新代理，也不重写别人的业务逻辑——只解决「有哪些、哪个能跑、跑起来什么样、跑挂了怎么办」。`[README.md:3-4]`

## 2. 业务域与用户角色

| 维度 | 结论 | 证据 |
| --- | --- | --- |
| 业务域 | 本地 AI 代理的运行编排与治理（非 SaaS、非多租户） | 默认仅监听 `127.0.0.1` `[hub.py:4457]`、`[hub.py:4496]` |
| 用户角色 | 单一「本机用户」。`created_by` 默认写「本机」，无登录、无会话、无权限模型 | `[hub.py:2383]` |
| 典型使用者 | 需要批量试跑 LLM 应用的开发者/研究者；README 将其定位为「本机代理的调度壳」，未声称对外服务 | `[README.md:3]`、`[README.md:10]` |
| 多用户/成本统计/RPA | 明确不在范围内 | `[README.md:270-288]`（已知限制段） |

## 3. 运行形态

- **单进程 HTTP 服务**：`ThreadingHTTPServer` + 自定义 `Handler`，`protocol_version = "HTTP/1.1"`。`[hub.py:3736]`、`[hub.py:4490]`
- **三类后台线程**：worker（消费 `JOB_QUEUE`）、调度器（每 `TICK_SECONDS=15` 秒 tick）、按需的日志泵送/venv/环境安装线程。`[hub.py:2293]`、`[hub.py:2881]`、`[hubkit/cron.py:21]`
- **代理以子进程运行**：`subprocess.Popen`，stdout/stderr 合并进日志文件，Windows 下加 `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`。`[hubkit/runtime.py:89]`
- **前端为原生 JS 单页应用**：`web/index.html` 62 行骨架，`app.js` 2815 行承载全部视图；导航 9 个可见项 + 1 个隐藏的「治理视图」。`[web/app.js:28-39]`
- **数据落在本地 SQLite + JSON**：`data/hub.db`、`data/settings.json`、`data/overrides.json`、`data/registry.json`。`[hub.py:54-64]`

## 4. 技术栈表

| 类别 | 技术 | 版本 | 证据 |
| --- | --- | --- | --- |
| 语言（后端） | Python | 本机实测 `3.13.16`（MSC v1944 64bit） | `[hub.py:1-50]` 仅标准库 import；`python -c "import sys;print(sys.version)"` 实测 |
| 语言（前端） | 原生 JavaScript（无框架、无构建） | 静态资源 `?v=28` | `[web/index.html:8]`、`[web/index.html:59]` |
| HTTP 服务 | `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler` | 标准库 | `[hub.py:3736]`、`[hub.py:4490]` |
| 数据库 | SQLite（`sqlite3`，WAL，`busy_timeout=5000`） | schema v10 | `[hubkit/store.py:17]`、`[hubkit/store.py:250-260]` |
| 进程/端口 | `subprocess` + 自建 `PortPool(8601-8999)` | 标准库 | `[hubkit/runtime.py:24-77]` |
| 凭证加密 | Windows DPAPI（`ctypes` 调 `CryptProtectData`），密文前缀 `dpapi:` | 平台绑定 | `[hubkit/security.py:41-113]`、`[hubkit/security.py:286]` |
| 模型调用 | `urllib.request`，OpenAI Chat Completions 兼容 + Ollama | 标准库 | `[hubkit/planner.py:170]` |
| 样式 | 手写 CSS（690 行，亮/暗双主题令牌） | 无构建 | `[web/styles.css:1-40]`、`[web/index.html:8]` |
| 构建/包管理 | **无**（无 `package.json` / `pyproject.toml` / `requirements.txt` / `Dockerfile` / CI） | — | 根目录逐项 `Test-Path=False` 实测 |
| 许可证 | MIT（Copyright 2026 agent-hub） | — | `LICENSE`（1066 B）、`[README.md:243]` |
| 测试 | `unittest` + 自写验收脚本（HTTP 黑盒） | 标准库 | `[tests/test_hubkit.py:1-16]`、`[tests/acceptance_p6_5.py]` |

## 5. 目录树摘要（深度 3，排除 `data/` 运行产物、`__pycache__`、venv）

```text
agent-hub/
├─ hub.py                    4509 行 / 206 KB  调度服务主程序：常量、工具、注册表装配、
│                                              任务状态机、执行器、cron、规划、venv、HTTP 路由、main
├─ registry.py                507 行 / 19 KB   仓库扫描器：分类/入口/形态/依赖/环境变量/README 摘要
├─ README.md                  305 行 / 28 KB   对外主文档（1.5.5 / schema v10 / 147 口径）
├─ LICENSE                   1066 B            MIT
├─ 启动中台.cmd                 2 行             `cd /d` + `python hub.py --port 8720 --open`
├─ .gitignore                 803 B            运行数据/凭证忽略 + data/ 人工资产白名单
├─ .gitattributes              62 B            行尾与二进制规则
├─ hubkit/
│  ├─ __init__.py              21 行            包说明；`__version__="1.5.5"`；`__all__` 8 模块
│  ├─ security.py             287 行            DPAPI、脱敏、子进程环境白名单、凭证探测
│  ├─ runtime.py              320 行            端口池、spawn、kill_tree、探活、孤儿清理、prune、venv
│  ├─ store.py                329 行            DDL、增量列、幂等迁移、备份、连接
│  ├─ cron.py                 162 行            5 段 cron 解析、到点判定、tick
│  ├─ capability.py           183 行            能力卡合成、规则召回打分
│  ├─ planner.py              465 行            PM 规划：规则降级、模型调用、计划校验、风险标注
│  ├─ reports.py              211 行            任务列表/7 天聚合/汇总/报告导出/产物落盘
│  └─ views.py                103 行            只读视图契约（类型、数据源、默认 8 张视图）
├─ builtins/
│  ├─ selfcheck.py             71 行            中台自检代理（无凭证依赖）
│  ├─ stats_view.py            34 行            统计视图代理（只读驻留）
│  └─ monitor_view.py          33 行            监控视图代理（只读驻留）
├─ web/
│  ├─ index.html               62 行            单页骨架 + 侧栏 + 顶栏 + `#view`
│  ├─ styles.css              690 行            设计系统（亮/暗令牌、卡片、状态色）
│  └─ app.js                 2815 行            9 个可见导航 + 隐藏治理视图、fetch、轮询、渲染
├─ tests/                     13 个 .py 文件    单测 + 12 个验收/辅助脚本
│  ├─ test_hubkit.py          651 行
│  ├─ acceptance_p0/p3/p4.py   95/186/230 行
│  ├─ acceptance_p6_1..6_5.py  223/385/403/280/235 行
│  ├─ acceptance_p6_6.py      185 行 / 34 项    认知资产入库与 5 项一致性收口
│  ├─ acceptance_p6_8.py      138 行 / 22 项    真实联调修复与解释器一致性
│  ├─ acceptance_orphan_step1.py 49 行
│  └─ stress_ports.py          62 行
└─ docs/
   ├─ 06-final-handoff.md      136 行 / 8 KB     v1.5.5 交接（含 P6-8/P6-9、v1.5.4 历史）
   ├─ 项目全景说明.md          23.5 KB           历史版本（顶部已加 1.2 口径声明）
   ├─ 验收报告-P0/P1/P2/P4/P5/P6-1/P6-2/P6-3.md  8 份阶段验收
   ├─ 最终验收汇总.md          243 行 / 24 KB     P0→v1.5.5 汇总（521 项）
   ├─ cognition/              本目录            10 份认知资产 + README
   └─ screenshots/*.png       2 张               环境页截图（脱敏保留）
```

> 行数为 `Get-Content` 计数口径。`docs/` 下**不存在** `00-project-overview.md` ~ `05-flows-and-risks.md`；任务书所称的旧基线实际位于项目目录 `<OLD_BASELINE_DIR>/`，差异见 [08-delta-vs-existing.md](./08-delta-vs-existing.md)。

## 6. 入口与启动方式

| 项 | 内容 | 证据 |
| --- | --- | --- |
| 唯一入口 | `hub.py`（`if __name__ == "__main__": main()`） | `[hub.py:4508-4509]` |
| 启动命令 | `python hub.py --port 8720 --open` | `[README.md:15-20]`、`[启动中台.cmd:1-2]` |
| CLI 参数 | `--port`（默认 8720）、`--host`（默认 127.0.0.1）、`--open`、`--verbose` | `[hub.py:4455-4459]` |
| 启动序列 | 建目录 → 明文 Key 加密回写（失败即 `SystemExit(2)`）→ 载入凭证 → `db()` 触发迁移 → 载注册表 → legacy profile 迁移 → 起 worker → 起调度线程 → 监听（端口被占则 +1 重试 20 次） | `[hub.py:4462-4495]` |
| 访问地址 | `http://127.0.0.1:8720` | `[hub.py:4496-4497]` |
| 注册表独立入口 | `python registry.py` / `python registry.py --print` | `[registry.py:480-507]` |
| 启动脚本 | `启动中台.cmd` 首行为 `cd /d`，第 2 行为 `python hub.py --port 8720 --open`；P6-6 已删除原孤立 `bat` 行 | `[启动中台.cmd:1-2]`、07 G7 |

## 7. 常用命令

```bat
:: 启动（前台）
python hub.py --port 8720 --open

:: 重新扫描代理仓库
python registry.py

:: 单元测试
python -m unittest discover -s tests -p "test_*.py"

:: 阶段验收（HTTP 黑盒，需先启动服务）
python tests\acceptance_p4.py
python tests\acceptance_p6_1.py
python tests\acceptance_p6_2.py
python tests\acceptance_p6_3.py
python tests\acceptance_p6_4.py
python tests\acceptance_p6_5.py
python tests\acceptance_p6_6.py
python tests\acceptance_p6_8.py
python tests\acceptance_p6_9.py

:: 前端语法检查（需 Node）
node --check web/app.js
```

> 命令来自 `[README.md:262-278]` 与 `tests/` 实测文件清单；`node --check` 需要 Node，非运行必需。v1.5.5 已启动服务复跑 521 项验收。

## 8. 配置项（只列键名与用途，不含任何值）

`data/settings.json` 由 `DEFAULT_SETTINGS` 派生，落盘时 `api_keys` 走 DPAPI 密文。`[hub.py:67-89]`、`[hub.py:205-244]`

| 键 | 类型 | 默认 | 用途 | 证据 |
| --- | --- | --- | --- | --- |
| `python_exe` | str | 当前解释器 | 子进程 Python 路径；不存在则回退 `sys.executable` | `[hub.py:68]`、`[hub.py:152-153]` |
| `concurrency` | int | 2 | worker 线程数；夹在 1–8，增加立即生效、减少需重启 | `[hub.py:69]`、`[hub.py:154]`、`[hub.py:4403-4406]` |
| `default_timeout` | int | 900 | 步骤默认超时（秒），下限 30 | `[hub.py:70]`、`[hub.py:155]` |
| `registry_root` | str | `<AGENT_REPO_ROOT>` | 代理仓库根 | `[hub.py:71]`、`[registry.py:24]` |
| `api_keys` | map | 空 | 凭证键 → DPAPI 密文；对外只回布尔与指纹 | `[hub.py:72]`、`[hub.py:247-255]` |
| `auto_open_service` | bool | true | 服务型步骤就绪后是否自动开浏览器 | `[hub.py:73]` |
| `prompt_lib_dir` | str | `<PROMPT_LIB_DIR>` | 外部提示词库目录（硬编码默认值） | `[hub.py:65]`、`[hub.py:74]` |
| `cron_catchup` | bool | true | 错过的定时是否补跑（超过 1 小时宽限则不补） | `[hub.py:75]`、`[hubkit/cron.py:21]` |
| `use_agent_venv` | bool | true | 是否为代理使用独立 venv | `[hub.py:76]` |
| `planner_legacy_migrated` | bool | false | 旧 planner 配置是否已迁成 legacy profile | `[hub.py:77]` |
| `planner.*` | map | enabled=false 等 | 旧版规划器字段（`endpoint/model/credential_env/timeout/max_tokens/temperature/max_calls_per_hour`） | `[hub.py:78-88]`、`[hubkit/planner.py:28-37]` |

环境变量：项目自身**不读取**任何环境变量作为配置；只有子进程环境白名单里的系统变量与「按代理声明注入的凭证键」会被透传。`[hubkit/security.py:192-219]`

## 9. 外部服务清单

| 服务 | 用途 | 协议/地址 | 配置来源 | 是否必需 | 证据 |
| --- | --- | --- | --- | --- | --- |
| OpenAI 兼容 Chat Completions 端点 | PM 规划出计划 | HTTPS POST `/v1/chat/completions`（可自定义 `base_url`） | `model_profiles` 行 + 凭证键 | 否（无 Key/未启用则规则降级） | `[hubkit/planner.py:170]`、`[hub.py:1430]` |
| Ollama | 本地模型规划 | 本机 HTTP（`provider=ollama`，无 Key 也放行） | `model_profiles.provider` | 否 | `[hubkit/planner.py:170-230]` |
| 凭证探测端点（10 个） | 「测试凭证」按钮 | 各厂商 `/models` 或 `/user` | `security` 内置探针表 | 否（仅手动触发） | `[hubkit/security.py:246-285]` |
| `npm` | 启动 `web` 形态代理 | 本机可执行文件 | 系统 PATH | 仅 web 型代理需要 | `[hub.py:473-475]`、`[hubkit/runtime.py:319]` |
| `pip` / `venv` | 按代理建独立环境、装运行环境 | 本机 | `python_exe` | 否（按需） | `[hub.py:3667-3755]` |
| 外部提示词库目录 | 提示词页读取 markdown | 本地文件系统 | `prompt_lib_dir` | 否 | `[hub.py:65]` |

## 10. 关键路径

| 路径 | 作用 | 是否可删 | 证据 |
| --- | --- | --- | --- |
| `data/hub.db` | 任务/步骤/定时/计划/视图/模型接口等 15 张表 | 删则历史全丢 | `[hub.py:60]`、`[hubkit/store.py:19-192]` |
| `data/settings.json` | 配置 + DPAPI 密文凭证 | 删则凭证需重配 | `[hub.py:61]`、`[hub.py:205-244]` |
| `data/overrides.json` | 覆盖层（改入口/分类/超时/备注），**已入库** | 可删，回到扫描结果 | `[hub.py:62]`、`[registry.py:210-271]` |
| `data/registry.json` | 扫描缓存（可重建），**被忽略** | 可删，重启重建 | `[registry.py:460-478]`、`.gitignore:21` |
| `data/logs/*.log` | 每步一份完整日志 + planner + 告警 | 可删 | `[hub.py:55]`、`.gitignore:22` |
| `data/runs/<job_id>/` | `task.md` 与步骤产物 | 可删（有保留保护） | `[hub.py:2394-2399]`、`[hubkit/runtime.py:243-280]` |
| `data/runtime/*.json` | 运行中步骤的 pid/port 句柄（崩溃恢复用） | 由程序管理 | `[hubkit/runtime.py:155-176]` |
| `data/venvs/<agent_id>/` | 代理独立环境 | 可删（重建耗时） | `[hubkit/runtime.py:286-296]` |
| `data/backup/` | 迁移/手工备份 | 建议保留 | `[hubkit/store.py:275-296]` |
| `data/custom_agents/demo/` | 自定义代理示例模板（`hello.py` 已入库） | 可删（README 标注） | `[README.md:249]`、`git ls-files data` 实测 |
| `data/descriptions_zh.json` | 代理中文能力文案（人工资产），**已入库** | 不建议删（删则走兜底文案） | `[README.md:85-89]`、`git ls-files data` 实测 |

## 11. 当前数据快照（只读抽样，2026-12-16 P6-8 验收后）

> 以下为分析时刻的库内计数，属**易变数据**，仅用于理解规模，不作为契约。采集方式：`sqlite3.connect('file:data/hub.db?mode=ro', uri=True)`，只取计数/状态分布，未读提示词、日志与凭证。

| 指标 | 值 | 来源 |
| --- | --- | --- |
| 扫描注册代理 | 143 / 12 个仓库分类 | `data/registry.json`（`count=143`、`categories=12`） |
| 界面上限口径 | 147 = 146 固定（143 + 1 自检 + 2 视图）+ 1 自定义；分类 14 = 12 仓库 + 1 内置 + 1 自定义 | `[README.md:7]`、`[hub.py:428]`、`[hub.py:751]` |
| 任务 / 步骤 | 557 / 568 | `data/hub.db` 只读计数 |
| 任务状态分布 | success 465、stopped 41、failed 39、timeout 11、canceled 1；其中已归档 389 | 同上 |
| 需求 / 计划 / 决策事件 | 215 / 237 / 1067 | 同上 |
| 决策事件 / 视图快照 | 1067 / 53 | 同上 |
| 视图 | 8 | 同上 |
| 模型接口 | 3 条（含示例口径；未读取任何 Key） | 同上 |
| 自定义凭证定义 | 2 条（含示例键；未读取值） | 同上 |
| 自定义代理 | 1 条（示例回执脚本） | 同上 |
| 定时任务 / 提示词 / 规划调用日志 | 0 / 0 / 0 | 同上（验收噪音已清理） |
| `schema_version` 历史行 | 4、5、6、7、8、9、10（7 行） | 同上 |

## 12. Git 状态（v1.5.5 收口后）

| 项 | 事实 | 证据 |
| --- | --- | --- |
| 仓库根 | `<PROJECT_ROOT>`（与项目根一致，非嵌套） | `git rev-parse --show-toplevel` |
| Git 可执行文件 | PATH 中的 `git`（历史扫描时记录版本 2.56.1） | `git --version` |
| 提交历史 | 9 条：`ff42ea7` → `c319773` → `53a48f0` → `70cb642`（P6-6）→ `7b47cbb`（P6-7）→ `3c470bf`（P6-8 修复）→ `a915565`（P6-8 文档）→ `850c634`（v1.5.4）→ v1.5.5 收口（见 `git log`） | `git log --oneline -20` |
| 分支 / HEAD | `main` / v1.5.5 提交 | `git status`、`git log` |
| tag | `v1.5.0` → `c319773`；`v1.5.1`（附注）→ `53a48f0`；`v1.5.2`（附注）→ `70cb642`；`v1.5.3`（附注）→ `a915565`；`v1.5.4`（附注）→ `850c634`；`v1.5.5`（附注）→ 本轮提交 | `git tag --list`、`git show -s v1.5.5` |
| 工作区 | clean（v1.5.5 提交后） | 实测 |
| 远端 | 无（`git remote -v` 空），未 push | 实测 |
| 跟踪文件 | 74 个；`hub.py`/`registry.py`/`README.md`/`LICENSE`/`启动中台.cmd`/`.gitignore`/`.gitattributes` 各 1，`hubkit` 9，`web` 3，`tests` 14，`docs` 35（含 `cognition` 11），`builtins` 3，`data` 3 | `git ls-files` 实测 |
| 入库的人工数据 | `data/descriptions_zh.json`、`data/overrides.json`、`data/custom_agents/demo/hello.py` | `git ls-files data` 实测 |

## 13. 覆盖范围与未覆盖项

**已覆盖（有源码/数据/命令证据）**：技术栈与零依赖约束、启动序列、目录职责、配置键、外部服务、数据文件语义、全量路由、DDL 与迁移、任务/步骤状态机、限流实现、计划校验规则、视图契约、前端导航与请求封装、Git 历史与忽略规则。

**未覆盖 / 待确认**：

1. `web/app.js` 只抽读导航、fetch 封装与关键渲染，拖拽排序、键盘快捷键、弹层焦点管理未逐行核实。
2. `tests/*` 未逐条读断言；「521 项全绿」是 v1.5.5 现场复跑结果，记录见 `docs/最终验收汇总.md` 第 8–13 节。
3. 真实模型联调已完成 DeepSeek Flash 单次规划（计划 （ID 已脱敏），`source=model`、`degraded=false`）；模型质量分布与本地 Ollama 起服务后的效果未验证。
4. `streamlit` 已装到服务解释器并验证 1 个 serve 代理；`gradio` 未安装，其余代理依赖未逐项检查。
5. 多 worker 并发、断电恢复、取消竞态未做故障注入与压测。
6. `data/custom_agents/demo/receipt.txt` 属运行产物，被 `.gitignore` 显式忽略，未入库。

## 14. 文档索引

- [01-architecture.md](./01-architecture.md) · 分层、模块清单、内部依赖、调用链
- [02-dependencies.md](./02-dependencies.md) · 依赖清单、外部接口、版本风险
- [03-api-contracts.md](./03-api-contracts.md) · 全量 HTTP/CLI/外部 API 契约
- [04-data-models.md](./04-data-models.md) · 15 张表、字段、索引、迁移、数据风险
- [05-flows-and-risks.md](./05-flows-and-risks.md) · 5 条核心流程、爆炸半径、风险表
- [06-decisions.md](./06-decisions.md) · D01–D23 决策记录与历史包袱
- [07-readme-gaps.md](./07-readme-gaps.md) · README 缺口（只诊断，不修改）
- [08-delta-vs-existing.md](./08-delta-vs-existing.md) · 与旧基线 `项目认知资产/` 的差异
- [AGENTS.md](./AGENTS.md) · Agent 操作手册与增量维护协议
- [README.md](./README.md) · 本目录覆盖范围、自检、Git 状态与不泄密声明

> v1.9.0 更新：服务 `1.9.0` / schema `14` / 前端 `?v=32`；新增步骤 DAG、`workflow_kpi`/`artifact_summary` 视图、bundle 导出导入与清理策略，详见 08-delta 第 16 节。


> v2.0.0 最终收口：服务 `2.0.0` / schema `14` / 前端 `?v=33`；新增 `tests/acceptance_p8_0.py` 43 项端到端验收，全量 752 项通过，附注 tag `v2.0.0`。

> v2.0.1 体验断点修复：服务 `2.0.1` / schema `15` / 前端 `?v=34`；计划归一化（s1→1）、环境真实 import 校验与最多一次缺失模块自动补装（`ENV_EXTRA_INSTALLED=`）、工作流一级入口与结果工作区、`is_test` 降噪与重跑去重；新增 `tests/acceptance_p8_1.py` 68 项，全量 823 项通过，附注 tag `v2.0.1`。



> v2.0.2 更新：服务 `2.0.2` / schema `16` / 前端 `?v=35`；preparing 自动唤醒与兜底扫描、环境一级入口与阶段进度、模板抽屉空白修复、结果工作区 preparing/失败闭环、产物导出到 `artifact_export_dir`、`is_test` 降噪与验收残留软归档；新增 `tests/acceptance_p8_2.py`，附注 tag `v2.0.2`。

> v2.0.3 更新：服务 `2.0.3` / schema `16`（未改 schema）/ 前端 `?v=36`；外部服务不可达诊断为 `missing_service`（Qdrant 6333 / Ollama 11434 / 本地 7777），RAG 前置条件展示；环境任务详情抽屉（venv/解释器/命令/阶段/进度/日志/重试取消/打开目录）；`export_report` 默认排除 `is_test=1` 与归档并支持 `include_test`，`task.md` 终态完整回写；任务页统一开关/筛选样式且局部刷新保留滚动；新增 `tests/acceptance_p8_3.py`，附注 tag `v2.0.3`。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

