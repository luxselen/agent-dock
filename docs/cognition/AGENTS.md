# AGENTS.md · Agent 操作手册（Agent Dock / agent-hub）

> 面向后续接手的 AI Agent 与人类维护者。先读本文件，再读正文；本文件只写「怎么安全地改」，不重复业务细节。

| 项 | 内容 |
| --- | --- |
| 仓库根 | `<PROJECT_ROOT>`（= 项目根，不是父目录） |
| 当前版本 | 服务 `2.0.4` / schema `16` / 前端 `?v=37`；历史基线 `53a48f0`（v1.5.1）→ P6-6 `70cb642` → v1.5.3 `a915565` → v1.5.4 `850c634` → v1.5.5 → v1.6.0 → v1.7.0 → v1.8.0 → v1.9.0 → v2.0.0 → v2.0.1 → v2.0.2 → v2.0.3 → v2.0.4（公开脱敏快照） |
| 平台 | Windows（DPAPI、taskkill 绑定） |
| 运行时依赖 | 无第三方包；Python 3.10+ |
| Git | 本地仓库，tag `v1.5.0`–`v2.0.2` 全保留 + 当前 `v2.0.3`，**历史阶段当时无远端、未 push** |
| 数据边界 | `data/` 里只有 3 类人工资产入库；库/日志/备份/venv/凭证全部忽略 |
| 认知资产 | `docs/cognition/`（本目录）为唯一事实源；`项目认知资产/` 冻结为历史快照 |

---

## 1. 加载顺序（每次接手必读）

1. 本文件 `docs/cognition/AGENTS.md`
2. `docs/cognition/README.md`（覆盖范围、自检、Git 状态、不泄密声明）
3. `docs/cognition/00-project-overview.md`（定位、技术栈、启动、配置、当前快照）
4. 与任务相关的专题：
   - 改结构/拆分模块 → `01-architecture.md`
   - 加依赖/换环境 → `02-dependencies.md`
   - 改接口/前端请求 → `03-api-contracts.md`
   - 改表/迁移/统计口径 → `04-data-models.md`
   - 改执行/定时/规划/凭证 → `05-flows-and-risks.md`
   - 要推翻旧设计 → `06-decisions.md`（先看是否已有决策与代价）
   - 改 README → `07-readme-gaps.md`
   - 任何结论变化 → `08-delta-vs-existing.md`（先记差异，再改正文）
5. 最后读 `README.md` 与 `docs/最终验收汇总.md`，确认对外口径与验收基线。

## 2. 事实优先级（冲突时按此裁决）

```text
运行中的源码 / DDL / 实际命令输出
  > 本轮 docs/cognition/*（P6-5 基线 `53a48f0`；P6-6 `70cb642`；P6-8 `a915565`；v1.5.4 `850c634`；v1.5.5 当前）
  > docs/最终验收汇总.md / 阶段验收报告
  > README.md
  > docs/项目全景说明.md（历史 1.2 口径，仅参考）
  > 项目认知资产/（旧快照，已冻结）
```

- 任何「行号」只在本次提交的当前文件上有效；P6-6/P6-8/v1.5.4/v1.5.5 已改动 `hub.py`、`planner.py` 与 `app.js`，总行数变化（`hub.py` 4524、`planner.py` 501、`app.js` 2815）。**改代码后必须重锚行号，不得假设不变。**
- 计划 payload 的 `timeout_sec` / `confidence` 可能是模型返回的 `null`；校验/渲染前先 `normalize_plan()` 或 `??` 回退，不得直接比较或拼接。
- 新增主操作按钮必须用 `withBusy(btn, "操作:目标 id", "进行中…", fn)`；不要只写 `btn.disabled = true`，页面重绘会丢锁。
- `python_exe` 与服务 `sys.executable` 不一致时，界面型代理可能显示未就绪；先看 `/api/health.env.python_exe_mismatch`，对齐后重扫。
- 任何「库内计数」都是易变快照；不要拿它做断言。

## 3. 修改前检查清单

### 3.1 通用

- [ ] 确认当前目录是 `<PROJECT_ROOT>`，不是父目录或另一个项目目录。
- [ ] `git status --short` 为空（或明确知道未提交改动属于谁）。
- [ ] 明确本次改动属于哪个领域（执行 / 调度 / 规划 / 存储 / 前端 / 文档）。
- [ ] 确认不会把 `data/`、`*.db*`、`*.log`、`*.bak`、`.env*`、`venv/`、`node_modules/` 带入暂存区。
- [ ] 确认不会修改 `LICENSE`、`README.md` 之外的对外承诺（除非任务明确要求）。

### 3.2 改 `hub.py`

- [ ] 新增静态路由必须放在动态路由之前（尤其 `/api/jobs/<子路径>` 要在 `/api/jobs/<id>` 之前）。
- [ ] 所有 SQL 走 `q()`，不新开连接；不在锁内做网络/文件大 IO。
- [ ] 新异常优先用 `ValueError/LookupError/Conflict/SecurityError`，让 `error()` 自动映射状态码。
- [ ] 任何返回给前端/日志的文本都要经过 `redact`。
- [ ] 新增任务字段/状态：同步 `job_detail`、`reports`、`overview`、前端工作区、验收脚本。

### 3.3 改 `hubkit/store.py`

- [ ] 只加幂等 DDL（`IF NOT EXISTS` / 逐列 `ALTER`）。
- [ ] 先加 `COLUMNS`，再改 `POST_SCHEMA` 索引；顺序不能反。
- [ ] 升 `SCHEMA_VERSION` 必须同时写数据回填（如新字段的默认值/旧字段映射）。
- [ ] 迁移前必须能生成备份；改 `backup()` 后手工核对「备份文件表数/大小」。
- [ ] 新增表/字段要同步 `04-data-models.md` 与 `08-delta-vs-existing.md`。

### 3.4 改 `hubkit/security.py`

- [ ] 不得引入明文落盘路径；不得把密文/明文写进日志或响应。
- [ ] 新增凭证键要同步 `CREDENTIAL_DEFS`/探针表/前端凭证页/README 凭证清单。
- [ ] 改 `redact` 必须保留「已知键名 + 长随机串」两类规则。
- [ ] 非 Windows 分支必须明确失败（`SecurityError`），不得静默降级为明文。

### 3.5 改 `hubkit/planner.py`

- [ ] 不得放宽校验红线：越权凭证、编造代理、明文 Key、交互型未确认、深度/环依赖。
- [ ] 模型调用必须保持「无重试 + 超时 + 可降级」。
- [ ] 新增计划字段要同步 `SCHEMA_VERSION`（planner 的 1，不是 DB 的 10）、前端计划编辑器、验收脚本。

### 3.6 改 `web/*`

- [ ] 改 `app.js`/`styles.css`/`index.html` 后，必须把 `?v=` 从 26 递增，并同步 README/文档里的缓存键描述。
- [ ] 不引入框架、构建链、CDN 依赖；保持单文件可直接服务。
- [ ] 新增请求必须走统一 `api()` 封装，错误要落到可见提示，不静默。
- [ ] 改导航要同步「9 个可见导航」的口径与 README 功能表。

### 3.7 改 `registry.py` 或代理仓库

- [ ] 扫描规则变更会影响「143/147」口径，必须同步 README、00 总览、验收断言。
- [ ] 覆盖层键与代理 id 绑定；上游改名会导致失配，需提供迁移/提示。

## 4. 禁止事项

1. **禁止**引入第三方运行时依赖（Flask/FastAPI/requests/pydantic/APScheduler 等），除非任务明确要推翻 D02。
2. **禁止**把 `data/` 运行数据、数据库、日志、备份、venv、`.env`、任何凭证提交进 Git；**禁止** `git add -f` 绕过忽略。
3. **禁止** push、创建远端、上传 GitHub（当前仓库定位为本地）。
4. **禁止**覆盖已有 tag、改写已推送/已存在提交历史（本地也不得 `reset --hard` 丢别人的提交）。
5. **禁止**在未备份的情况下手工改 `data/hub.db` 结构或批量改状态。
6. **禁止**把 `.env`、Key、密文、指纹以外的凭证信息写进文档、日志、验收输出。
7. **禁止**在 `--host 0.0.0.0` 下运行并对外暴露；本项目无鉴权。
8. **禁止**修改 `项目认知资产/`（历史快照）来「让文档看起来一致」；要改就改 `docs/cognition/` 并记 08。
9. **禁止**用「大概行号」引用源码；行号必须来自当前 commit。

## 5. 增量维护协议（文档与代码同步）

```mermaid
flowchart LR
    A["发现事实变化"] --> B["在 08-delta-vs-existing.md 记一行<br/>旧结论 → 新结论 → 证据"]
    B --> C["改对应专题正文<br/>00–07"]
    C --> D["更新 README.md 的覆盖范围/自检"]
    D --> E["跑自检清单（第 6 节）"]
    E --> F["Git 提交（仅本地）<br/>docs: refresh cognition assets"]
```

规则：

1. **先记差异，再改正文**：08 是审计日志，正文是当前事实。
2. **一次改动只碰一个主题**：不要把「接口变更 + 表结构 + 前端」混在一个提交里。
3. **数据快照标注时间**：任何计数都写「采集时间 + 只读方式」，不写「当前有 N 条」这种绝对句。
4. **废弃结论不删除**：在 08 的「旧基线中应废弃的表述」表里保留一行，防止后来者又从旧文档捡回来。
5. **版本三处同步**：`hubkit.__version__`（health 与 `Server` 头读它）、`README.md`、`web/index.html` 的 `?v=`；发版后在 08 记一条。
6. **验收口径同步**：新增验收脚本要更新 `docs/最终验收汇总.md` 的项数与命令；不要只写「全绿」。

## 6. 自检清单（改完必跑）

```bat
:: 1. 工作区与忽略规则
git status --short
git check-ignore -v data/settings.json data/hub.db data/logs data/backup data/venvs

:: 2. 语法
python -m py_compile hub.py registry.py
node --check web/app.js

:: 3. 单元测试
python -m unittest discover -s tests -p "test_*.py"

:: 4. 启动 + 健康
python hub.py --port 8720
:: 另开窗口
curl http://127.0.0.1:8720/api/health

:: 5. 阶段验收（按改动范围选跑）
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
node --check web\app.js
```

- 单测基线：53 项（`Ran 53 tests ... OK`）。
- 全套验收基线：823 项（53 + 37 + 67 + 103 + 95 + 48 + 44 + 34 + 22 + 22 + 42 + 47 + 46 + 52 + 43 + 68）。
- 任何一项失败：先判断是「改动引入」还是「环境/数据前置不满足」，不要直接改断言。

## 7. 出问题时的第一现场

| 现象 | 先看 | 再看 |
| --- | --- | --- |
| 重扫代理「假成功」 | `GET /api/agents/refresh` 是否 405 | 必须改用 `POST /api/agents/refresh` |
| 服务起不来 | 终端 stderr（DPAPI/端口/迁移） | `data/settings.json.bak` 是否生成、`data/backup/` 是否有迁移备份 |
| 所有代理都「缺凭证」 | `GET /api/health` 的 `credentials.error` | 是否换了 Windows 账户/机器；`data/settings.json` 是否被替换 |
| 任务一直排队 | `GET /api/health` 的 `workers/queue` | `concurrency` 是否被设为 1、是否有 serve 任务长期占用 |
| 任务失败但没日志 | `data/logs/<job8>-<idx>.log` | `steps.error_type`、`/api/jobs/<id>/events` |
| 端口冲突 | `/api/health` 的 `ports`、`data/runtime/*.json` | `cleanup_orphans` / `taskkill` 残留 |
| 定时不触发 | `/api/schedules` 的 `next_run_at`、`locked_until` | 是否 `enabled=0`、是否被锁 120s、时区/本地时间 |
| 计划一直降级 | `decision_events` 的 `degraded.error_type` | 限流（`planner_call_log`）、凭证、endpoint、超时 |
| 前端改了没生效 | `web/index.html` 的 `?v=` | 浏览器强刷；`app.js` 是否语法错误 |
| 数据库异常 | `data/backup/` 最近备份 | `schema_version`、`PRAGMA integrity_check`（手工） |

## 8. 交付前最后三问

1. **这份改动会不会让「克隆即跑」失效？**（引入依赖、改硬编码路径、改启动参数）
2. **这份改动会不会把不该入库的东西带进 Git？**（`git status --short` 是否只剩预期文件）
3. **这份改动会不会让文档与代码再次漂移？**（08 是否记了差异、版本三处是否同步）

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

