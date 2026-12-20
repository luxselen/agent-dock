# 05 · 核心流程与风险（Flows & Risks）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 版本口径 | 基线 v1.5.1（HEAD `53a48f0`）→ P6-6 v1.5.2 → P6-8 v1.5.3 → v1.5.4 → v1.5.5 → v1.6.0（schema v11 / `?v=29`）→ v1.7.0 工作流模板（schema v12 / `?v=30`）→ v1.8.0 审批/产物（schema v13 / `?v=31`） |
| 生成时间 | 2026-12-17 |
| 覆盖范围 | 任务执行、定时调度、P4 编排、凭证链路、视图刷新 5 条主流程；失败路径与并发/事务/安全/性能风险 |
| 未覆盖项 | 真实多 worker 并发压测数据；异常断电/进程崩溃的实测恢复；真实模型接口的失败率分布 |
| 证据级别 | **高**（流程与状态机来自源码）；**中**（并发与故障行为为静态推断，未做故障注入） |

---

## 1. 流程一：任务下发 → 入队 → 执行 → 终态

```mermaid
sequenceDiagram
    participant C as 客户端
    participant H as Handler
    participant J as create_job
    participant Q as JOB_QUEUE
    participant W as worker
    participant E as execute_job
    participant S as run_step
    participant P as 代理子进程
    C->>H: POST /api/jobs
    H->>J: steps/name/prompt/timeout/priority
    alt 代理非法或不可执行
        J-->>H: ValueError → 400
    else 校验通过
        J->>J: 写 jobs(queued) + steps(queued) + runs/<id>/task.md
        J->>Q: put(priority, ts, job_id)
        H-->>C: job 详情
    end
    W->>Q: get()
    W->>E: execute_job
    E->>E: status=running, started_at
    loop 每个步骤
        E->>S: run_step(job, step, prev_output)
        S->>P: spawn + 注入白名单 env + 写 stdin
        alt serve 模式
            S->>S: 最长 120s 探活 → 记录 url 常驻
        else run 模式
            S->>S: 等待退出/超时/取消
        end
        S-->>E: step 结果
        alt 失败
            E->>E: 余下步骤 skipped
        end
    end
    E->>E: 写 job 终态 + schedule_after_job
```

**关键约束**：

- 建单前先把所有代理解析完，避免「半条脏任务」`[hub.py:2348-2358]`。
- 步骤失败即中断，后续标 `skipped`，不继续跑 `[hub.py:2219-2225]`。
- 上一步输出（尾部 6000 字）通过 `{{prev}}` 或自动拼接到下一步；若产物已落盘，还会附加产物路径 `[hub.py:2212-2218]`。

**失败路径**：

| 场景 | 结果状态 | error_type | 证据 |
| --- | --- | --- | --- |
| 代理不在注册表 | `failed` | `unknown_agent` | `[hub.py:1980-1982]` |
| 端口池耗尽 | `failed` | `port_exhausted` | `[hub.py:1996-2001]` |
| 进程拉起失败 | `failed` | `spawn_failed` | `[hub.py:2032-2039]` |
| 服务未在 120s 内监听 | `failed` | `startup_timeout` | `[hub.py:2133-2138]`、`[hub.py:1945-1948]` |
| 超时 | `timeout` | `timeout` | `[hub.py:2128-2132]` |
| 手动取消 | `stopped` | `canceled` | `[hub.py:2125-2127]` |
| 非 0 退出 | `failed` | 规则匹配（缺 Key/缺包/端口冲突/被终止/安装失败） | `[hub.py:1920-1938]`、`[hub.py:2151-2155]` |
| 中台内部异常 | `failed` | `internal_error` | `[hub.py:2208-2211]` |

## 2. 流程二：定时调度（cron → 建单 → 记账 → 重试 → 告警）

```mermaid
sequenceDiagram
    participant L as scheduler_loop
    participant T as tick_once
    participant K as cron.tick
    participant D as schedules 表
    participant J as create_job
    participant A as schedule_after_job
    L->>T: 每 15 秒
    T->>D: SELECT enabled=1
    T->>K: tick(rows, create_job, update)
    loop 每个定时
        K->>K: due() 到点？catchup 宽限？locked？
        alt 未到点且 next_run_at 为空
            K->>D: 补算 next_run_at
        else 到点且抢锁成功
            K->>J: create_job(spec, schedule_id)
            K->>D: 推进 next_run_at / run_count / missed / 解锁
        else 已锁
            K->>K: skipped(locked)
        end
    end
    T->>T: process_retries（retry_at 到点）
    T->>D: 同步 last_status / last_error
    A->>D: 任务结束后累加失败/安排重试/写告警
```

**关键约束**：

- `TICK_SECONDS=15`、`GRACE_SECONDS=3600`、锁 120s、告警阈值 3 次。`[hubkit/cron.py:21-22]`、`[hubkit/cron.py:103-161]`、`[hub.py:93]`、`[hub.py:2919-2922]`
- 重试不是「重跑同一个任务」，而是按 spec 新建任务并写 `retry_of`。`[hub.py:2891-2924]`、`[hub.py:2937-2964]`
- 手动停止不计入失败（只记 `last_status`），避免误触告警。`[hub.py:2905-2908]`

## 3. 流程三：需求 → 计划 → 校验 → 确认建任务

```mermaid
sequenceDiagram
    participant U as 编排页
    participant H as Handler
    participant R as recall_candidates
    participant M as make_plan
    participant G as planner
    participant V as validate_plan
    participant C as confirm_plan
    U->>H: POST /api/requirements {text}
    H-->>U: requirement(id)
    U->>H: POST /api/requirements/{id}/plan {mode}
    H->>M: make_plan
    M->>R: 能力卡打分 Top20 + recall 决策事件
    alt 模型启用且未超限且有凭证
        M->>G: call_model（单次，30s）
        alt 模型返回合法 JSON
            G-->>M: plan(source=model)
        else 失败/超时/结构不符
            M->>M: rule_plan 降级 + degraded(error_type)
        end
    else 超限 / 无凭证 / 未启用
        M->>M: rule_plan 降级 + degraded(error_type=rate_limit/config)
    end
    M->>M: plan_risks 补风险 + plans(draft) 落库
    U->>H: POST /api/plans/{id}/validate
    H->>V: 结构/数量/越权/编造/明文Key/深度
    U->>H: POST /api/plans/{id}/confirm {patch?}
    H->>C: 再校验 → create_job(plan_id) → plans=confirmed
```

**P6-8 截断诊断**：DeepSeek Flash 在 `max_tokens=1600` 时 `finish_reason=length`、`raw_len=985`，JSON 从 `requirement_summary` 写到 `allowed_credentia...` 中断；提到 4096 后 `raw_len=7493`，尾部仍断在 `fallback` 字段。结论是输出长度截断，不是 Markdown 围栏。`call_model` 现对 OpenAI 兼容接口使用 `max(max_tokens, 8192)`；`finish_reason=length` 返回 `bad_plan` + 明确「截断」文案，并把脱敏截断样本写入 `data/logs/planner.log`。

**校验红线**（全部在 `planner.validate` + `depth_ok`）：

| 规则 | 证据 |
| --- | --- |
| 步骤 1–6、角色 1–5 | `[hubkit/planner.py:319-324]`、`[hubkit/planner.py:20-22]` |
| 代理必须存在且在候选 Top20 内 | `[hubkit/planner.py:353-358]` |
| 角色申请凭证必须是代理声明子集 | `[hubkit/planner.py:379-385]` |
| 交互型 / 外部 API 必须人工确认 | `[hubkit/planner.py:373-378]` |
| handoff / failure_policy 枚举 | `[hubkit/planner.py:335-336]`、`[hubkit/planner.py:362-364]` |
| 超时 10–7200 | `[hubkit/planner.py:365-367]` |
| 计划里出现明文凭证或疑似 Key → 拒绝 | `[hubkit/planner.py:305-311]` |
| 依赖必须指向更早的已存在步骤（防环） | `[hubkit/planner.py:453-465]` |
| 置信度 < 0.5 强制人工确认 | `[hubkit/planner.py:402-403]` |

## 4. 流程四：凭证保存 → 注入 → 脱敏

```mermaid
flowchart TD
    A["POST /api/credentials 或 /api/settings"] --> B["save_settings"]
    B --> C{"平台支持 DPAPI?"}
    C -->|否| X["SecurityError → 409，拒绝写明文"]
    C -->|是| D["encrypt_map → dpapi:base64"]
    D --> E["settings.json 落盘（tmp + os.replace）"]
    E --> F["load_settings 解密"]
    F -->|解密失败| G["打印错误 + 降级空 map + _credential_error"]
    F --> H["run_step → build_child_env"]
    H --> I["仅注入该代理声明键 + 剥内部令牌"]
    I --> J["子进程"]
    J --> K["_pump 逐行 redact → logs"]
    J --> L["异常栈 redact → 响应/库"]
    G --> M["/api/health.credentials.error"]
```

- 首次启动会把历史明文 Key 加密回写，失败前先备份 `settings.json.bak` `[hub.py:170-202]`。
- 解密失败**不会阻止服务启动**，但会让所有代理「看起来缺凭证」；P6-5 起该原因可在 `/api/health.credentials.error` 与 `public_settings.credential_error` 读到 `[hub.py:3627-3631]`、`[hub.py:255]`。
- `public_settings` 只回布尔 + `api_key_fp` 指纹 `[hub.py:247-259]`、`[hubkit/security.py:138-159]`。
- 落盘使用临时文件 + `os.replace`，避免半写坏配置 `[hub.py:240-243]`。

## 5. 流程五：只读视图刷新

```mermaid
sequenceDiagram
    participant U as 治理视图页
    participant H as Handler
    participant R as refresh_view
    participant P as view_payload
    participant D as views/view_snapshots
    participant J as jobs
    U->>H: POST /api/views/{id}/refresh
    H->>R: refresh_view(id)
    R->>D: 读视图定义（停用则 409）
    R->>J: 建一条「视图」只读任务用于留痕
    R->>P: 按 data_source 白名单计算
    P->>D: 直接查任务/事件/健康/端口/定时
    R->>D: 写 view_snapshots(payload_json)
    H-->>U: view + 快照
```

- 数据源是**白名单 if 分支**，不接受任意 SQL：`report_summary / job_events / health / ports / schedules / runtime_handles / credentials_bool`。`[hub.py:3356-3435]`
- 「视图任务」只是记账载体，不真正拉起代理子进程（`builtin-stats`/`builtin-monitor` 为驻留只读代理）。`[hub.py:3438]`、`[hub.py:346-386]`

## 6. 爆炸半径表

| 变更对象 | 直接影响 | 间接影响 | 需回归 | 不可逆风险 |
| --- | --- | --- | --- | --- |
| `hub.py` 的 `q()` / `db()` | 全部 API、worker、调度器 | 迁移时机、锁粒度、事务边界 | 全量单测 + P0/P4/P6 验收 | 迁移写坏库；须先备份 |
| `hubkit/store.py` DDL/迁移 | 所有表结构与历史数据 | 老库升级、报告字段、前端字段 | `test_hubkit` 全部 Store/Schema 用例 + 迁移备份用例 | **不可逆**：错误迁移会破坏历史；必须先 `data/backup/` |
| `hubkit/store.py` `backup()` | 迁移前备份、手工备份 | 灾难恢复能力 | `test_migration_makes_backup` | **不可逆**：方向写反会覆盖源库（历史事故） |
| `hubkit/security.py` 加解密 | 所有凭证可读性 | 代理能否跑、界面是否显示「已配置」 | `TestSecurity` + 手工起服务验证 | 换账户/换机后密文不可解，需重配 |
| `run_step` / `runtime` | 任务执行、端口、日志 | 全部代理可用性、工作区展示 | `acceptance_p0` + 手工跑自检代理 | 残留进程/端口占用 |
| `cron.py` / `tick_once` | 定时触发与补跑 | 任务量、告警、重试 | `TestCron` + `acceptance_p3` | 重复触发会重复建任务（可用软删/归档挽回） |
| `planner` / `make_plan` / `validate` | 计划生成与建单 | 编排页、决策事件、限流 | `acceptance_p4`、`acceptance_p6_3/6_4` | 校验放宽会放行越权/明文 Key 计划 |
| `reports.recent_days` | 总览 7 天细条、summary | 视图快照、KPI 口径 | `acceptance_p6_4` + `TestReports` | 口径变化会让历史对比失真（可回滚代码） |
| `web/app.js` / `styles.css` | 全部界面 | 用户操作路径、轮询、主操作防重 | `node --check` + 手工双击 + P6-9 静态断言 | 缓存键 `?v=28` 漏改导致「改了没生效」 |
| `registry.py` 扫描规则 | 代理数量与分类 | 147 口径、凭证清单、召回候选 | `acceptance_p6_1/6_2` + `/api/agents/refresh` | 数量口径变化会打破文档与验收断言 |
| `data/settings.json` 结构 | 启动配置、凭证 | 所有功能 | 起服务 + `/api/health` | 覆盖前须备份；密文与账户绑定 |
| `.gitignore` / Git 历史 | 哪些文件入库、回滚能力 | 凭证/运行数据是否可能被提交 | `git status`、`git check-ignore` | 误提交 `data/` 后即使删除也留在历史里 |

## 7. 高风险文件 / 模块表

| # | 风险 | 位置 | 触发条件 | 影响面 | 严重度 | 状态 | 建议 | 验证方式 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R1 | 数据库备份方向错误（历史事故） | `[hubkit/store.py:275-296]` | 修改 `backup()` 未做方向校验 | 全库丢失 | **高** | 已修（`src.backup(dst)` + `copy2`） | 备份后加 `integrity_check` | 迁移用例 + 手工核对备份大小/表数 |
| R2 | 单文件上帝模块 | `[hub.py:1-4524]` | 任意功能改动 | 全系统 | 高 | 存在 | 按领域继续下沉到 `hubkit`；新增功能不再进 `hub.py` | 代码评审 + 圈复杂度 |
| R3 | 无鉴权 + `/api/open` | `[hub.py:4410-4422]` | 本机任意页面/进程访问 | 可打开任意本地路径、可改凭证 | 中 | 设计选择 | 保持仅 127.0.0.1；如需更强边界加本机 token | 安全评审；检查监听地址 |
| R4 | 全局状态与单 DB 连接 | `[hub.py:99-139]`、`[hub.py:1787-1795]` | 高并发/长查询 | 请求排队、状态不一致 | 中 | 存在 | 拆分读写连接、减少锁内计算 | 并发压测；`/api/health` 观察队列 |
| R5 | 多语句非事务 | `[hub.py:2380-2392]` | 建单途中崩溃 | `jobs` 有行但 `steps` 缺失 | 中 | 存在 | 用 `BEGIN/COMMIT` 包住 job+steps 写入 | 故障注入；检查孤儿 job |
| R6 | 路由顺序陷阱 | `[hub.py:4086-4087]` | 新增 `/api/jobs/<子路径>` | 子路径被当成 id，404/错对象 | 中 | 有注释防护 | 静态路由必须在动态路由之前；加回归断言 | `acceptance_p6_1` 的 sidebar 用例 |
| R7 | 凭证解密失败静默降级 | `[hub.py:156-167]` | 换 Windows 账户/换机/密文损坏 | 全部代理「缺凭证」 | 中 | **P6-5 改善**：`health.credentials.error` 可查 | 界面继续强化提示 | 手工改坏一条密文，观察 `/api/health` 与界面 |
| R8 | `serve` 模式无总超时 | `[hub.py:2072-2083]` | 服务常驻不退出 | 长期占用 worker 与端口 | 中 | 存在 | 可配置「serve 最长寿命」或空闲回收 | 起一个 serve 任务放置数小时观察 |
| R9 | 端口池耗尽 | `[hubkit/runtime.py:47-56]` | 多个 serve 任务堆积 | 新任务 `port_exhausted` | 中 | 存在 | 提高回收频率；界面暴露占用 | 压测脚本 `tests/stress_ports.py` |
| R10 | 归档/保留语义误用 | `[hub.py:4076-4079]`、`[hubkit/runtime.py:193-223]` | 误把任务当删除 | 数据看似消失、清理受保护 | 低 | 存在 | 文档明确「归档=软隐藏、保留=保护」 | 手工操作 + 侧栏/清理结果核对 |
| R11 | 验收噪音刷屏 | `[README.md:247-252]` | 反复跑验收 | 任务列表被 `[验收]` 占满 | 低 | 已缓解（软归档 376 条） | 归档 + 清理脚本（保留备份） | 目视首屏 + `/api/jobs?archived=exclude` |
| R12 | 版本号多处维护漂移 | `[hubkit/__init__.py:21]`、`[hub.py:3650]`、`[web/index.html:8]` | 发版 | 文档/健康检查/缓存不一致 | 低 | **v1.5.5 已同步**（1.5.5；health 与 Server 头读 `hubkit.__version__`；前端 `?v=28`） | 前端缓存键仍需与包版本同步递增 | `/api/health`、响应头与 README 对照 |
| R13 | 死常量误导 | 已从 `hubkit/reports.py` 删除（当前产物落盘见 `[hubkit/reports.py:26-40]`） | 误以为有 1200 字阈值 | 产物数量与预期不符 | 低 | **P6-5 已删** | — | 跑一次长输出任务看是否落产物 |
| R14 | 静态资源目录前缀判断 | `[hub.py:3885-3891]` | 构造相邻同前缀目录 | 理论越权读文件 | 低 | **P6-5 已修**（`commonpath`） | 保留路径穿越用例 | 代码评审 + 路径穿越用例 |
| R15 | 今日计数未排除归档 | `[hub.py:3557-3560]` | 归档任务恰好在当天创建 | 「今日完成」与 README 不一致 | 低 | **P6-5 已修** | — | 造一条当日归档任务，对比 `/api/overview` 与列表 |
| R16 | GET `/api/agents/refresh` 是空壳 | `[hub.py:3984-3987]` | 误用 GET 调刷新 | 旧行为返回 `ok` 但未重扫，误判为成功 | 低 | **P6-6 已修**（GET 405，指向 POST） | 保持 GET 405 断言 | 手工 GET 看 405 |
| R17 | `启动中台.cmd` 首行孤立 `bat` | `[启动中台.cmd:1-2]` | 双击启动 | 命令行先报未知命令，随后仍启动；观感与自动化解析受影响 | 低 | **P6-6 已修**（首行 `cd /d`，CRLF、UTF-8 无 BOM） | 保留首行断言 | 双击观察；或用 `cmd /c` 检查退出码 |
| R18 | 仅本地仓库、无远端 | Git 配置 | 磁盘损坏/误删 | 全部历史丢失 | 中 | 按用户约束保持 | 至少定期导出 bundle 到另一块盘 | `git remote -v`、异地 `git bundle` |
| R19 | 无数据库历史版本 | `.gitignore:17-25` | 误删/误改库 | 只能靠 `data/backup/` 恢复 | 中 | 有意设计 | 定期 `POST /api/backup` 并异地留存 | 检查 `data/backup/` 时间戳 |
| R20 | 一键安装解释器与运行解释器不一致 | `settings.python_exe` vs `sys.executable` | 换机/换启动方式 | streamlit 显示未安装、界面代理不就绪 | 中 | **P6-8 已加 `health.env.python_exe_mismatch` 并对齐本机** | 启动脚本固定解释器；不一致时先对齐再重扫 | 对照 health 布尔与 `/api/agents?ready=1` |
| R21 | 模型返回 `null` 数值字段导致计划校验/渲染崩溃 | `[hubkit/planner.py:299-313]`、`[hubkit/planner.py:485-501]`、`[web/app.js:1954]` | 模型输出 `timeout_sec=null` / `confidence=null` | 计划详情 500、无法确认建单 | 中 | **v1.5.4 已修**（归一化 + 判空 + 前端 `??`） | 新模型/新提示词上线后跑一次空值样例 | 单测 `test_validate_none_timeout_falls_back_and_depth_guard` |
| R22 | 前端防重不覆盖跨客户端 / 直接 API | `[web/app.js:84-130]`、`[tests/acceptance_p6_9.py]` | 多标签、多客户端、脚本重放 | 重复建任务 / 重复安装 | 低 | v1.5.5 明确只做同一浏览器主操作防重 | 多实例前补幂等键或服务端去重 | P6-9 静态断言 + 手工双击 |

## 8. 并发 / 事务 / 幂等 / 权限 / 安全 / 性能 / 测试缺口

### 8.1 并发

| 点 | 现状 | 风险 |
| --- | --- | --- |
| HTTP | `ThreadingHTTPServer`，每请求一线程 | 无连接数限制 |
| DB | 单连接 + 全局 `RLock` `[hub.py:99]` | 所有 SQL 串行；长查询阻塞全站 |
| Worker | `concurrency` 个守护线程消费 `PriorityQueue` `[hub.py:2293]` | 减少并发需重启 `[hub.py:2305-2315]` |
| 取消 | `_CANCEL[job_id]` Event + `kill_tree` `[hub.py:1789]`、`[hub.py:2249-2254]` | 两处都可能杀进程，靠「取消位」统一判定 `[hub.py:2118-2121]` |
| 调度 | 单线程 + DB 级 `locked_until` | 多进程同时跑同一库时靠锁字段，仍有读-改-写竞争窗口 |
| 视图刷新 | 每请求新建任务 + 写快照 | 并发刷新会产生多条快照与多条「视图任务」 |

### 8.2 事务与幂等

- 迁移**幂等**：`IF NOT EXISTS` + 逐列补 + `INSERT OR REPLACE` `[hubkit/store.py:298-326]`。
- 建任务**不幂等**：重复 POST 会建两条任务（无幂等键）。
- 备份**不严格幂等**：同秒同名会覆盖（时间戳到秒）`[hubkit/store.py:280]`。
- 视图刷新**不幂等**：每次新增快照。
- 多语句操作（建单、确认计划）**未包事务**，中途异常可能留下部分数据。

### 8.3 权限与安全

| 面 | 现状 | 证据 |
| --- | --- | --- |
| 网络边界 | 默认仅 127.0.0.1，但 `--host` 可覆盖且代码不拦 0.0.0.0 | `[hub.py:4457]`、`[hub.py:4490-4496]` |
| 认证/授权 | 无 | 全部路由 |
| 路径穿越（自定义代理） | 有校验：允许根 + 禁 `..` + realpath 比对 | `[hub.py:569-625]` |
| 路径穿越（静态资源） | 已用 `os.path.commonpath` 判断归属，异盘符一律拒绝 | `[hub.py:3885-3891]` |
| 凭证回显 | 响应只回布尔/指纹；日志逐行脱敏 | `[hub.py:247-259]`、`[hubkit/security.py:161-190]` |
| 子进程环境 | 白名单透传 + 剥内部令牌 | `[hubkit/security.py:192-219]` |
| 计划明文 Key | 校验阶段直接拒绝 | `[hubkit/planner.py:252-258]` |
| 数据落盘 | 日志/产物/`task.md` 明文 | 结构事实 |
| 命令注入 | 子进程用列表参数（无 shell=True），custom entry 校验在允许根内 | `[hubkit/runtime.py:89-99]`、`[hub.py:608-625]` |
| Git 泄露面 | `data/` 白名单只放行 3 类人工资产；`settings.json`/`hub.db*`/日志/备份/venv 全部忽略 | `.gitignore:3-25`、`git ls-files data` 实测 |

### 8.4 性能

| 点 | 观察 | 证据 |
| --- | --- | --- |
| 任务列表 | 每条任务再查一次 steps（N+1） | `[hubkit/reports.py:64-91]` |
| 总览 | 10+ 条 SQL/请求，且轮询频繁 | `[hub.py:3548-3602]`、`[web/app.js:423]` |
| cron | 每个表达式最多 53.28 万次分钟循环；每 15s 全表扫 enabled | `[hubkit/cron.py:66-80]`、`[hub.py:2881]` |
| 日志 | 每 1.2s 增量读文件（前端轮询） | `[README.md:56]`、`[web/app.js:1669]` |
| 仓库扫描 | 全量 `os.walk`，靠目录签名做增量复用 | `[registry.py:325-394]` |

### 8.5 测试覆盖缺口

| 缺口 | 说明 | 证据 |
| --- | --- | --- |
| HTTP 层单测缺失 | `test_hubkit.py` 只测 `hubkit`，`Handler` 无单测；靠 `acceptance_*.py` 黑盒覆盖 | `[tests/test_hubkit.py:1-16]` |
| `/api/open`、`/api/env/install`、`/api/backup` | 无自动化断言（涉及系统副作用） | `[hub.py:4407-4422]`、`[hub.py:4277-4281]` |
| DPAPI 失败路径 | 无自动化（依赖平台/账户）；P6-5 只验证 `credentials.error` 字段存在 | `[hubkit/security.py:41-113]`、`[tests/acceptance_p6_5.py]` |
| 备份正确性 | 有「迁移会生成备份」用例，但**未断言备份内容可读/表数一致** | `[tests/test_hubkit.py:348-360]` |
| 并发/取消竞态 | 无压测用例 | `[tests/stress_ports.py:1-62]` 只压端口 |
| 前端 | 仅 `node --check` 语法检查，无 DOM 测试 | `[README.md:266]` |
| 真实模型联调 | 未纳入自动化（README 明确需手工验证） | `[README.md:284]` |
| Git 卫生 | 无 pre-commit/CI 检查是否误提交 `data/` | `.git` 钩子目录无自定义钩子（`git status` 干净，但无自动化） |

## 9. 刻意不做的治理项（非目标）

v1.5.5 只做主操作前端防重与文档化，以下能力明确不在本轮范围。它们是**非目标**，不是待办遗漏；只有单机单进程假设被打破时才重新评估。

### 9.1 MCP

- **MCP 不接**：不引入 MCP 服务、不把代理暴露成 MCP tool，也不做 MCP 网关。现有代理通过 `agent_id` + 子进程入口调度，MCP 会额外引入协议层、权限模型和进程生命周期，收益不足以覆盖复杂度。
- **边界**：需要被外部编排器调用时，直接调现有 HTTP API；不承诺 MCP 兼容。

### 9.2 熔断

- **不做跨进程熔断**：没有失败率窗口、半开状态、自动摘除代理。单个任务失败按现有状态机标 `failed`，不自动熔断整个代理。
- **理由**：代理多为一次性脚本/Streamlit，失败原因以缺包、缺 Key、超时为主，熔断会掩盖真实错误；需要时看日志和任务成功率即可。
- **不做**：全局熔断器、代理级熔断器、失败率自动降级。

### 9.3 分布式锁

- **不用 Redis/文件锁做分布式互斥**：当前队列是进程内 `PriorityQueue`，DB 是单文件 SQLite + 全局 `RLock`；设计前提是单机单进程。
- **现有保护**：cron 调度用 DB 的 `locked_until` 防同一进程重复触发；这不是跨进程分布式锁，不承诺多实例安全。
- **多实例前**：先换共享队列与 DB 锁，再谈分布式锁；本轮不预埋。

### 9.4 异步框架

- **不引入 Celery / RQ / asyncio 任务框架**：worker 是守护线程 + 队列，HTTP 是 `ThreadingHTTPServer`；引入异步框架会改动任务状态机、日志尾随与取消链路，超出收口范围。
- **不做**：异步 API、事件总线、后台任务编排框架、消息中间件。

### 9.5 跨客户端幂等

- **不做服务端幂等键**：`POST /api/jobs`、`POST /api/requirements/.../plan`、`POST /api/env/install` 仍可能被重复调用创建重复对象。
- **前端只防同一浏览器主操作**：按钮级 `inFlight Set` 按 `操作:目标 id` 拦截双击；跨标签页、两个浏览器、脚本重放、直接 API 不在保证范围。
- **明确写进 README**：`跨客户端/直接调 API 不保证幂等`，避免把前端防重误当成系统级幂等。

## 10. v1.6.0 环境任务流程与风险

**流程**：`POST /api/jobs`（或计划确认）→ `create_job` 解析步骤 → 若 `auto_prepare_env=true` 且存在 `needs_env` 代理，先 `start_env_task`（同代理有活跃任务则复用）并把任务置 `preparing(env_task_id)`，不入队列 → `_env_pump` 按 `env_concurrency`（1–4，默认 2）从 `queued` 认领，置 `preparing_venv` → `_run_env_task` 创建/复用 `data/venvs/<agent_id>` → `installing`（`pip install -r requirements.txt` 或包列表，可选 `--index-url`）→ `verifying`（venv python 用 stdlib `importlib.metadata` 校验包名）→ `success` 写 venv meta → `_env_on_success` 检查链上是否还有缺依赖代理（有则继续建任务）否则清 `env_task_id`、任务 `queued` 入队 → worker 执行。失败/停止/中断走 `_env_on_failure`：等待中的任务标 `failed(env_install_failed)`；`retry_env_task` 关联的缺包任务保留失败记录，由用户重新补建。

**错误语义**：`requirements_missing`（声明了依赖但无 requirements.txt）、`python_missing`（解释器/venv 模块缺失或创建失败）、`network`（pip 输出含连接失败/超时/DNS 关键字）、`pip_failed`、`verify_failed`、`timeout`（`env_timeout_sec` 30–7200 默认 1800）、`canceled`、`interrupted`（服务重启时运行中任务标记并清理孤儿进程）；所有日志逐行 `redact` 写入 `data/logs/env-<id>.log`。

**风险**：
- 首次建 venv + pip 安装耗时约 5–30 秒，自动准备会让任务在 `preparing` 停留；前端工作区显示环境任务进度与日志入口，避免误以为卡住。
- 主解释器已满足依赖时 `mode=main` 直接视为就绪（不强制建 venv）；若用户主动点建独立环境仍可建。
- 同一代理同时只允许一个活跃环境任务，重复请求返回 `reused=true`；批量最多 60 个，跳过无依赖/已就绪/主环境已满足的代理。
- 并发上限降低后不打断已运行任务，只限制后续认领；服务重启后 `queued` 会重新调度。
- `python_exe` 与服务解释器不一致只做 `/api/health.env.python_exe_mismatch` 提示，不阻止启动；一键安装用 `python_exe`，服务运行用当前 `sys.executable`。

## 11. v1.7.0 工作流模板流程与风险

- 流程：选择模板（内置/自定义）→ 填输入并校验变量/动作/代理 → `plan` 生成来源 `template` 的计划 → 人工确认 → 创建任务（内置步骤直接由 `run_builtin_step` 状态机执行并落产物；代理步骤沿用环境准备与子进程链路）；`job` 必须显式 `confirm=true`；`batch_text` 逐行实例化并返回 `batch_id`；`schedule` 写 `schedules.spec` 由 cron tick 复用。
- 风险边界：模板不携带凭证值，只声明键名；缺凭证阻止直接执行/确认；动作白名单固定，禁止对外发送/发布；`refresh_view` 直接落快照避免递归建视图任务；内置模板不可改，自定义模板通过复制产生。

## 12. v1.8.0 审批与产物流程

- 审批流程：execute_job 遇到 `pause_for_approval` 且未 `approved_at` → 步骤 `waiting_approval`、任务 `waiting_approval` 并退出 worker；`approve` 设置 `approved_at/approval_note`、回队重排（execute_job 跳过已完成步骤）；`reject` 置 `stopped(approval_rejected)` 并 skip 后续。`waiting_approval` 非终态，不计失败/成功率分母。
- 变量风险：模板渲染发生在实例化阶段；运行期 `steps.*` 仅能引用更早步骤；未定义变量直接失败不静默空串；超长变量写 `data/runs/<job>/var-step*.md`，输出附路径。
- 产物安全：仅允许 `.md/.json/.csv/.txt`，job_id/文件名校验 + commonpath 边界，禁止路径穿越；预览截断 200KB；ZIP 只打包任务产物。

## 13. v1.9.0 步骤 DAG / 配置包 / 清理流程

- 依赖推导：模板/计划步骤中的 `{{prev}}`、`{{steps.sN.*}}`、`{{steps.alias.*}}` 由 `workflows.step_depends` 转为 0 基依赖索引，建任务时写入 `steps.depends_on_json`；`job_workspace` 输出 `dag.nodes/edges`，不改变执行顺序语义。
- bundle 导出：只读汇总自定义模板、自定义代理元数据、覆盖层与 `descriptions_zh`，写入固定白名单 zip；不读取/不写入任何 settings、DB、日志、产物或凭证值。导入先校验条目名（禁止路径穿越/白名单外文件/重复/超大），再按模板、代理元数据、覆盖层、说明顺序合并；冲突默认跳过并回传 `conflicts`，`force=true` 覆盖。
- 清理：`/api/maintenance/cleanup` 默认 dry-run；`apply=true` 时删除超龄已归档任务（DB 行 + 运行目录）、超龄产物与超龄日志；pinned、活动/待审批任务在 `protected` 中永不进入候选，当前 `server.out.log/server.err.log` 永不删。

## 14. v2.0.1 计划归一化 / 环境真校验 / 结果直达流程

- 计划归一化：`normalize_plan()`、`validate()`、`depth_ok()` 与 `confirm_plan()` 落库前统一把 `"s1"/"s2"`、`["s1"]` 归一化为正整数；非法/重复/空 `step_id` 保留原样并在校验返回 400，不静默改好。`（ID 已脱敏）` 由 400 恢复为校验通过。
- 环境真校验：建 venv 后 `ENV_VERIFY_SCRIPT` 真实 `importlib.import_module`（requirements 顶层包 + 入口文件 AST import 探测，不执行入口脚本）；发现缺失模块（含 `agno.models.ollama` 触发的 `openai` 等间接导入）时最多一次、最多 3 个自动补装到该 venv（有本地 wheel 时先离线 `--no-index --find-links`），日志写 `ENV_EXTRA_INSTALLED=`，venv 元数据写 `verified=true`/`extra_installed`；不可补装如实 failed（`network`/`pip_failed`/`verify_failed`），成功收尾回写 `finished_at`。
- 结果直达：编排页确认成功 `closeLayer(); go("tasks/<id>")`；工作区 `wsResultPanelHtml` 展示输入变量、产物文件（预览/下载）与步骤输出摘要；任务页点击行仍保留抽屉旧路径。
- 风险提示：覆盖层 `risk_notes`/`required_services` 进入能力卡；计划生成时动态探测本机端口（Qdrant 6333 / Ollama 11434），缺失写入 `service_prerequisite` 风险。


## 15. v2.0.2 preparing / 环境任务 / 产物导出流程

- **preparing 自动唤醒**：任务下发发现缺依赖代理 → `prepare_env_for_job` 在 `_PREP_LOCK` 内创建/绑定环境任务并 pump；若环境任务快速完成，立即 `scan_preparing_jobs(only_job)` 对账；后续环境成功/失败回调、启动 `ensure_workers`、周期 `tick_once` 兜底扫描共同推进，消除错过回调死锁。
- **准备超时与重试**：超过 `env_prepare_timeout_sec`（默认 600）标记 `failed(env_timeout)`；环境失败/停止/中断标 `failed(env_install_failed)` 且保留 `env_task_id`；工作区提供「立即重试环境 / 立即继续」调用 `retry-env/continue`。
- **环境一级页**：导航「环境」页按状态/关键词筛选并轮询；阶段条展示 创建 venv→安装依赖→校验→完成；`on_line` 解析 pip 输出写入 `progress_detail`；默认隐藏 `is_test=1` 与归档，清理测试环境任务先备份再软归档。
- **模板实例化与结果交付**：修复抽屉 body 三元优先级截断；模板实例化支持 `is_test` 透传到 plan/job；任务工作区展示 preparing 阶段/进度/日志与失败环节，产物中心与工作区可导出到 `artifact_export_dir/<job_id>/...`。
- **风险**：真实模型返回字段仍可能缺失（v1.5.4 已做 `None` 兜底）；`export-dir` 仅复制已识别产物到本地目录，不移动原文件；`retry-env` 仅在 `preparing` 状态可用（409 保护），避免误重跑已完成任务。

## 16. v2.0.3 外部服务诊断 / 环境详情 / 报告去噪 / 任务页交互流程

- **外部服务诊断**：运行/启动失败日志进入 `diagnose()` 前先由 `_diagnose_missing_service()` 识别连接拒绝/模型缺失：`qdrant`/`6333`、`ollama`/`11434`/`model not found`、本地 `7777` 分别给出 `missing_service` 与可执行建议；常规 `DIAG_RULES` 中的缺包/缺凭证仅在纯包/凭证错误时命中；`analyze_failures` 的 `tip_map` 同步增加 `missing_service`；不自动启动外部服务。
- **环境任务详情**：`env_task_detail()` 返回命令列表（venv/pip/真实 import 校验）、解释器路径、阶段时间线、进度/耗时与日志入口；前端 `openEnvDetail()` 打开抽屉，定时拉取详情与 `/log?offset=` 增量日志，提供重试/取消/打开环境目录（`/api/open`）；日志写入与返回均 `redact`。
- **报告与 task.md**：`export_report` 从 `action_args` 读取范围与 `include_test`，调用 `reports.list_tasks()` 过滤（默认排除测试/归档），报告头输出范围/排除规则；`execute_job` 终态调用 `write_job_task_md()`，即使只有一步失败也会写清输入、步骤、错误类型/摘要/建议、日志与产物路径。
- **任务页交互**：筛选按钮/开关只更新状态并调用 `loadJobs(true)` 局部重绘 `#jtable`（保留滚动位置，`jobsReqSeq` 丢弃过期响应，加载中仅降低透明度并显示刷新提示）；开关默认隐藏测试/验收（`hideNoise` 持久化）与归档。
- **风险/边界**：`missing_service` 建议需要用户手工启动服务与拉取模型；环境详情命令中的 pip 源账号信息会被去凭据；`task.md` 不写凭证；报告范围默认最多 30 条避免大表阻塞。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

