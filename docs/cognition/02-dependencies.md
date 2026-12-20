# 02 · 依赖（Dependencies）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 版本口径 | 基线 v1.5.1（HEAD `53a48f0`）→ P6-6 v1.5.2 → P6-8 v1.5.3 → v1.5.4 计划空值修复 → v1.5.5 主操作防重 → v1.6.0 环境/依赖管理（schema v11 / `?v=29`）→ v1.7.0 工作流模板库（schema v12 / `?v=30`）→ v1.8.0 变量管道/审批/产物中心（schema v13 / `?v=31`） |
| 生成时间 | 2026-12-16 |
| 覆盖范围 | 所有 `.py` 的 import 段、外部可执行文件调用、外部 HTTP 调用、前端静态资源引用、根目录依赖清单文件检查 |
| 未覆盖项 | `data/venvs/` 内各代理自带的第三方包（属被调度对象，不属中台自身）；无锁文件，故无版本锁定分析 |
| 证据级别 | **高**（逐文件 import 与调用点核实） |

---

## 1. 结论先行：项目自身零第三方依赖

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| `package.json` | 不存在 | 根目录 `Test-Path` 实测 |
| `pyproject.toml` / `setup.py` / `requirements.txt` / `Pipfile` / `tox.ini` | 不存在 | 同上 |
| `go.mod` / `pom.xml` / `build.gradle` / `Cargo.toml` / `composer.json` | 不存在 | 同上 |
| `Dockerfile` / `docker-compose.yml` / K8s 清单 | 不存在 | 同上 |
| CI/CD 配置（`.github/workflows` 等） | 不存在 | 同上 |
| `.env.example` | 不存在 | 同上 |
| `LICENSE` | **存在**：MIT，Copyright 2026 agent-hub（P6-5 补齐） | `LICENSE`、`[README.md:243]` |
| 锁文件 | 不存在（无依赖可锁） | 根目录文件清单 |
| Git 仓库 | **存在**：本地仓库，9 提交，HEAD 为 v1.5.5 提交，tag `v1.5.0`/`v1.5.1`/`v1.5.2`/`v1.5.3`/`v1.5.4`/`v1.5.5`，无远端 | `git log` / `git tag` / `git remote -v` 实测 |

因此「技术栈」结论只能由源码 import 与调用点推导，而不是由依赖清单推导。

## 2. 语言依赖分类表（Python 标准库）

### 2.1 `hub.py` 直接 import

| 依赖 | 类型 | 用途 | 证据 |
| --- | --- | --- | --- |
| `argparse` | 标准库 | CLI 参数 | `[hub.py:19]` |
| `hashlib` | 标准库 | 自定义代理 id 摘要、指纹 | `[hub.py:20]` |
| `importlib.util` | 标准库 | `find_spec` 判断 streamlit/gradio 是否安装 | `[hub.py:21]`、`[hub.py:421-425]` |
| `json` | 标准库 | 配置、事件、计划 payload | `[hub.py:22]` |
| `os` / `shutil` / `sys` | 标准库 | 路径、进程、环境 | `[hub.py:23-30]` |
| `queue` | 标准库 | `JOB_QUEUE`（PriorityQueue） | `[hub.py:24]` |
| `re` | 标准库 | 键名/路径/日志匹配 | `[hub.py:25]` |
| `socket` | 标准库 | 端口探测（间接经 runtime） | `[hub.py:27]` |
| `sqlite3` | 标准库 | 数据库异常类型判断与直接 SQL | `[hub.py:28]` |
| `subprocess` | 标准库 | 子进程、pip、taskkill | `[hub.py:29]` |
| `threading` | 标准库 | RLock、worker、scheduler、日志泵 | `[hub.py:31]` |
| `time` / `datetime` | 标准库 | 时间戳与本地化 | `[hub.py:32]`、`[hub.py:38]` |
| `traceback` | 标准库 | 异常栈（经 `redact` 后落库） | `[hub.py:33]` |
| `urllib.error` / `urllib.request` | 标准库 | 模型接口调用 | `[hub.py:34-35]` |
| `uuid` | 标准库 | 任务/计划/定时 id | `[hub.py:36]` |
| `webbrowser` | 标准库 | `--open` 与服务就绪后开浏览器 | `[hub.py:37]`、`[hub.py:4499-4500]` |
| `http.server` | 标准库 | `ThreadingHTTPServer` / `BaseHTTPRequestHandler` | `[hub.py:39]` |
| `urllib.parse` | 标准库 | 路由与查询串解析 | `[hub.py:40]` |
| `registry`（内部） | 内部模块 | 代理扫描 | `[hub.py:42]` |
| `hubkit.capability/cron/planner/reports/runtime/security/store/views`（内部） | 内部模块 | 能力卡/cron/规划/报告/运行时/安全/存储/视图 | `[hub.py:43-50]` |

### 2.2 `hubkit` 各模块 import

| 模块 | import | 证据 |
| --- | --- | --- |
| `security.py` | `base64`、`ctypes`、`hashlib`、`os`、`re`、`sys`、`urllib.error`、`urllib.request` | `[hubkit/security.py:11-18]` |
| `runtime.py` | `json`、`os`、`shutil`、`socket`、`subprocess`、`threading`、`time`、`uuid` | `[hubkit/runtime.py:12-19]` |
| `store.py` | `os`、`shutil`、`sqlite3`、`time` | `[hubkit/store.py:12-15]` |
| `cron.py` | `time`、`datetime` | `[hubkit/cron.py:9-10]` |
| `capability.py` | `os`、`re` | `[hubkit/capability.py:13-14]` |
| `planner.py` | `json`、`re`、`time`、`urllib.error`、`urllib.request` | `[hubkit/planner.py:14-18]` |
| `reports.py` | `os`、`time`（另有函数内 `datetime`） | `[hubkit/reports.py:11-12]`、`[hubkit/reports.py:94]` |
| `views.py` | `re` | `[hubkit/views.py:9]` |
| `registry.py` | `json`、`os`、`re`、`sys`、`time` | `[registry.py:14-19]` |

**没有一个是 PyPI 包。** 这是项目的硬约束：`README.md` 明确「Python 3 标准库 + 原生 JS，无第三方依赖，单机运行」`[README.md:10]`。

### 2.3 前端依赖

| 依赖 | 类型 | 说明 | 证据 |
| --- | --- | --- | --- |
| 无框架 | — | 原生 DOM 操作；无 React/Vue/jQuery | `[web/app.js:1-70]` |
| 无构建 | — | 直接 `<script src="/app.js?v=28">` | `[web/index.html:59]` |
| 无图表库 | — | 7 天细条用纯 CSS 段，不用 Chart.js/ECharts | `[README.md:69]` |
| 缓存键 | `?v=28` | 手工版本号，改前端必须同步改（v1.5.5 从 27 升到 28） | `[web/index.html:8]`、`[web/index.html:59]` |

## 3. 中间件与外部 API 表

| 名称 | 用途 | 协议 | 配置来源 | 超时/重试 | 失败影响 | 是否可降级 |
| --- | --- | --- | --- | --- | --- | --- |
| OpenAI 兼容 Chat Completions | PM 规划出 JSON 计划 | HTTPS POST（`endpoint` 可配） | `model_profiles`（`provider=openai_compatible`）+ 凭证键 | `timeout` 默认 30s；**无重试** | 该次规划失败 | 是：`rule_plan` 降级 + `degraded` 事件 `[hubkit/planner.py:231-236]`、`[hub.py:3135]` |
| Ollama `/api/chat` | 本地规划 | HTTP POST，`stream=false` | `model_profiles`（`provider=ollama`） | 同上，默认 30s | 同上 | 是（同上） |
| 凭证探测端点 ×10 | 「测试凭证」按钮 | HTTPS GET | `security` 内置探针表 | 默认 8s；无重试 | 仅该次测试失败 | 是：失败只回 `error_type` 不回值 `[hubkit/security.py:246-285]` |
| `npm` | 启动 `web` 形态代理 | 本机进程 | 系统 PATH | 无 | 该代理不可调度 | 否（功能性依赖） `[hub.py:473-475]` |
| `pip` + `venv` | 建代理独立环境、装运行环境 | 本机进程 | `python_exe` | 无超时上限（线程阻塞式） | 安装任务失败并写日志 | 否（按需） `[hub.py:3667-3755]` |
| `taskkill /T /F` | Windows 杀进程树 | 本机命令 | 系统 | 6s 等待 | 端口/句柄可能短暂滞留 | 有兜底：`proc.kill()` `[hubkit/runtime.py:109-140]` |
| 代理仓库目录 | 代理来源 | 本地文件系统 | `registry_root` | 无 | 注册表为空 | 否（核心数据源） `[registry.py:24]` |
| 外部提示词目录 | 提示词库 | 本地文件系统 | `prompt_lib_dir` | 无 | 提示词页少了外部库 | 是 `[hub.py:65]` |

## 4. 内部依赖矩阵与循环依赖

| 模块 | 被谁依赖 | 依赖谁 | 循环 |
| --- | --- | --- | --- |
| `hub.py` | 无（进程入口） | registry + 8 个 hubkit 模块 | 无 |
| `registry.py` | hub.py | 仅标准库 | 无 |
| `hubkit.security` | hub.py | 仅标准库 | 无 |
| `hubkit.runtime` | hub.py | 仅标准库 | 无 |
| `hubkit.store` | hub.py | 仅标准库 | 无 |
| `hubkit.cron` | hub.py | 仅标准库 | 无 |
| `hubkit.capability` | hub.py | 仅标准库 | 无 |
| `hubkit.planner` | hub.py | 仅标准库 | 无 |
| `hubkit.reports` | hub.py | 仅标准库 | 无 |
| `hubkit.views` | hub.py | 仅标准库 | 无 |

**循环依赖检查：通过（0 处）。** 详细矩阵见 [01-architecture.md](./01-architecture.md) 第 4 节。

## 5. 可疑 / 未使用 / 漂移依赖

| 项 | 问题 | 证据 | 状态 / 建议 |
| --- | --- | --- | --- |
| `hubkit.__version__` | 曾漂移为 `1.1.0` | `[hubkit/__init__.py:21]` | **v1.6.0 已同步**：现为 `1.6.0`，`hub.py` 的 health 与 `Server` 头都读它 |
| `hubkit.__all__` | 曾只列 4 个模块 | `[hubkit/__init__.py:20]` | **P6-5 已修**：现列 8 个真实子模块 |
| `PROMPT_LIB_DIR` 硬编码 | 换机/换目录即失效，且是绝对盘符路径 | `[hub.py:65]` | 已在 settings 暴露 `prompt_lib_dir`，但默认值仍写死 |
| `registry.DEFAULT_ROOT` 硬编码 | 同上 | `[registry.py:24]` | 依赖覆盖层/设置页改 |
| `socketserver` 默认错误日志 | `log_message` 仅 `--verbose` 时输出，其余静默 | `[hub.py:3736]` 起 Handler | 排查网络问题需加 `--verbose` |
| `socket` in hub.py | 顶部 import 但主要端口逻辑在 `hubkit.runtime` | `[hub.py:27]` | 低风险冗余 |
| `_PLANNER_CALLS` 内存列表 | 无 profile 时的旧限流窗口，重启清零；与 DB 计数并存两套语义 | `[hub.py:3100-3132]` | 文档需写清「两套限流」区别（05 第 3 节） |
| `ARTIFACT_MIN = 1200` | 曾为死常量，定义后全仓无引用 | 已从 `hubkit/reports.py` 删除（当前产物落盘见 `[hubkit/reports.py:26-40]`） | **P6-5 已删**，产物策略为「有输出就落文件」 |

## 6. 版本与升级风险

| 风险 | 说明 | 影响 | 证据 |
| --- | --- | --- | --- |
| Python 版本下限未声明 | 代码用了 `X \| None`、`dict[str, ...]`，实际需 **3.10+**（3.9 会因 union 语法/内建泛型在运行时报错；本机为 3.13.16） | 换低版本解释器可能直接起不来 | `[hub.py:100]`、`[hub.py:2405]`、`[hubkit/planner.py:238-239]`、`README.md:10`（仅写「Python 3」） |
| 仅 Windows | DPAPI 与 `taskkill`、`CREATE_NO_WINDOW` 都是 Windows 专用 | Linux/macOS 无法保存凭证，且强杀逻辑退化 | `[hubkit/security.py:41-113]`、`[hubkit/runtime.py:117-122]`、`[hub.py:184-186]` |
| SQLite 版本 | 依赖 `sqlite3.Connection.backup()`（Python 3.7+ 标准能力）与 WAL | 老 Python/极简发行版可能缺 | `[hubkit/store.py:275-296]` |
| 前端缓存键手工维护 | `?v=28` 需人工 +1，漏改会导致浏览器用旧 JS | 改前端后「看起来没生效」 | `[web/index.html:8]`、`[web/index.html:59]` |
| 外部代理仓库无版本锁定 | 直接扫描工作区目录，上游更新会改变注册表数量与入口 | 数量口径变化、入口失效 | `[registry.py:325-354]` |
| 模型接口协议漂移 | 仅支持 OpenAI Chat Completions 与 Ollama `/api/chat` 两种结构 | 新协议需改 `call_model` | `[hubkit/planner.py:170-230]` |
| 无依赖清单 | 无 `requirements.txt` 反而消除了依赖漂移，但也无法用工具锁定 Python 版本 | 环境差异只能靠 README | 根目录实测 |

> v1.9.0 更新：服务 `1.9.0` / schema `14` / 前端 `?v=32`；未引入任何第三方运行时依赖。

> v2.0.1 更新：服务 `2.0.1` / schema `15` / 前端 `?v=34`；仍未引入任何第三方运行时依赖。环境校验改为真实 `importlib` 导入 + 入口 AST 探测，缺失模块自动补装只在目标 venv 内进行且最多一次、最多 3 个。



> v2.0.2 更新：服务 `2.0.2` / schema `16` / 前端 `?v=35`；仍无第三方运行时依赖（仅 Python 标准库 + 原生前端）。`export_artifacts_to_dir` 使用 `shutil.copy2` 与 `os.path.commonpath` 做本地复制与越界防护。

> v2.0.3 更新：服务 `2.0.3` / schema `16` / 前端 `?v=36`；仍仅使用 Python 标准库与原生 JS，无第三方运行时依赖；未自动启动 Qdrant/Ollama，也未联网安装重包。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

