# 03 · 接口契约（API Contracts）

| 项 | 内容 |
| --- | --- |
| 项目名 | Agent Dock（代理坞，原 Agent Hub） |
| 版本口径 | 基线 v1.5.1（HEAD `53a48f0`）→ P6-6 v1.5.2 → P6-8 v1.5.3 → v1.5.4 → v1.5.5 → v1.6.0 环境任务接口（schema v11）→ v1.7.0 工作流模板接口（schema v12）→ v1.8.0 审批与产物接口（schema v13） |
| 生成时间 | 2026-12-16 |
| 覆盖范围 | `hub.py` 全部 HTTP 路由（GET/POST/PUT/PATCH/DELETE）、静态资源、CLI 入口；外部模型 API 与凭证探测契约 |
| 未覆盖项 | 前端对每个响应的实际使用方式；错误码在极端并发下的表现；响应字段未做机器 schema 校验（均为静态阅读） |
| 证据级别 | **高**（路径与实现行号逐条核对）；**中**（响应字段为静态阅读所得，未逐一请求验证） |

---

## 1. 统一约定

| 约定 | 内容 | 证据 |
| --- | --- | --- |
| 协议 | HTTP/1.1，`ThreadingHTTPServer`，`protocol_version = "HTTP/1.1"` | `[hub.py:3736-3755]` |
| 前缀 | 所有业务接口以 `/api/` 开头；其余路径走静态文件 | `[hub.py:3798-3808]` |
| 鉴权 | **无**。仅靠「默认只监听 127.0.0.1」做边界 | `[hub.py:4457]` |
| 成功结构 | 一律 `{"ok": true, ...}`，各接口附加自己的字段 | 全部 `self.json` 调用点 |
| 失败结构 | `{"ok": false, "error": "<已脱敏文案>", "error_type": "<异常类名>"}` | `[hub.py:3759-3778]` |
| 编码 | `ensure_ascii=False`，UTF-8 | `[hub.py:3756-3757]` |
| 缓存 | 所有响应带 `Cache-Control: no-store` | `[hub.py:3740-3749]` |
| 请求体 | 空 body 视为无参数；**非空但解析失败直接 400**（P6-5 起不再静默吞错）；非对象同样 400 | `[hub.py:3780-3795]` |
| 分页 | 无统一分页。列表接口用 `limit` 上限截断（`/api/jobs` 默认 50、`/api/requirements` 默认 20 上限 200、`/api/reports/tasks` 默认 50、导出默认 200、`/api/decision-events` 默认 100） | `[hub.py:4065-4085]`、`[hub.py:4000-4004]`、`[hub.py:4160-4168]`、`[hub.py:4025-4030]` |
| 路由别名 | `/api/tasks` ≡ `/api/jobs`，`/api/tasks/<id>` ≡ `/api/jobs/<id>` | `[hub.py:3906-3912]` |
| 静态资源 | 服务 `WEB_DIR`（`web/`）内的文件；扩展名决定 `Content-Type`，未知类型按 `application/octet-stream` 返回；越界或不存在返回 404 JSON | `[hub.py:3882-3902]` |

### 1.1 错误码映射

`Handler.error()` 把异常翻译成状态码，异常文本经 `redact` 后返回，并附 `error_type`。`[hub.py:3762-3778]`

| 异常 | HTTP | 典型触发 |
| --- | --- | --- |
| `Conflict` | 409 | 计划已确认再确认、凭证名冲突、视图停用 |
| `ValueError` / `TypeError` | 400 | 参数非法（`archived` 取值、`since` 非数字、cron 不合法、坏 JSON） |
| `LookupError` | 404 | 任务/代理/计划/模型接口不存在 |
| `SecurityError` | 409 | 非 Windows 保存凭证、DPAPI 解密失败 |
| `OSError` 且 `EADDRINUSE` | 409 | 端口冲突 |
| 其他 | 500 | 未预期异常，响应只写「服务端异常：…」 |

`/api/health` 例外：`ok=false` 时返回 **503**。`[hub.py:3916-3918]`

### 1.2 方法语义

| 方法 | 语义 | 允许的路径 | 证据 |
| --- | --- | --- | --- |
| `GET` | 读 | 全部查询接口 + 静态资源 | `[hub.py:3798-3808]` |
| `POST` | 业务动作 | 全部写动作（建任务/确认计划/刷新视图/安装/测试） | `[hub.py:3810-3817]` |
| `PUT` | 仅配置类 | `/api/planner/config`、`/api/planner`、`/api/settings`、`/api/views/*`（内部仍转 `api_post`，实际只有 `/refresh` 有分支） | `[hub.py:3828-3841]` |
| `PATCH` | 仅对象属性 | `/api/jobs/<id>`、`/api/model-profiles/<id>`、`/api/credential-defs/<name>`、`/api/custom-agents/<id>` | `[hub.py:3843-3879]` |
| `DELETE` | 删除 | 模型接口、凭证定义、自定义代理、提示词、定时 | `[hub.py:4425-4451]` |

## 2. 接口清单（GET）

| 方法 | 路径 | 主要参数 | 响应要点 | 实现位置 |
| --- | --- | --- | --- | --- |
| GET | `/api/health` | — | `ok/time/time_str/db{ok,schema_version,path}/migration/workers{count,running_jobs,queue}/ports{start,end,in_use}/runtime_handles[]/scheduler{ticks,last_tick,last_fired,last_errors,alerts,retrying}/credentials{encrypted,count,error}/jobs{pinned,archived}/custom_agents{total,enabled}/model_profiles{total,enabled,default}/credential_defs{total}/env{python_exe_mismatch}/version` | `[hub.py:3916-3918]`、`[hub.py:3605-3660]` |
| GET | `/api/overrides` | — | `overrides`、`path` | `[hub.py:3919-3921]` |
| GET | `/api/bootstrap` | — | `settings`（公开版）、`overview`、`categories`、`templates`、`builtin_prompts` | `[hub.py:3922-3931]` |
| GET | `/api/overview` | — | `overview`（见 2.1） | `[hub.py:3932-3933]`、`[hub.py:3548-3602]` |
| GET | `/api/custom-agents/export` | — | 导出结构（`ok` + 导出字段） | `[hub.py:3934-3936]` |
| GET | `/api/custom-agents` | `enabled`(空/1)、`q` | `count`、`agents[]`、`roots[]`（允许登记的根目录） | `[hub.py:3937-3942]` |
| GET | `/api/custom-agents/<id>` | — | `agent`（含 `preview`） | `[hub.py:3943-3952]` |
| GET | `/api/agents` | `category`、`q`、`tag`、`ready=1`、`source=all/repo/custom` | `count`、`agents[]` | `[hub.py:3953-3977]` |
| GET | `/api/agents/<id>/capability` | — | `capability`（能力卡） | `[hub.py:3978-3983]` |
| GET | `/api/agents/<id>` | — | `agent` + `readme`(前 9000 字) + `venv` + `override` + `override_of` | `[hub.py:3984-3999]` |
| GET | `/api/agents/refresh` | — | 405 `{"ok":false,"error":"请使用 POST /api/agents/refresh"}`；真正重扫走 POST | `[hub.py:3984-3987]`、`[hub.py:4269-4272]` |
| GET | `/api/requirements` | `limit`（默认 20，夹在 1–200） | `requirements[]` | `[hub.py:4000-4004]` |
| GET | `/api/plans/<id>` | — | `plan`（payload + 实时重算的 `candidates`） | `[hub.py:4005-4012]` |
| GET | `/api/views` | — | `views[]`（每个含 `last_snapshot`） | `[hub.py:4013-4014]`、`[hub.py:3326-3339]` |
| GET | `/api/views/<id>` 或 `/api/views/<id>/data` | — | `view`（快照 payload；未知子路径 404） | `[hub.py:4015-4024]` |
| GET | `/api/decision-events` | `requirement_id`、`plan_id`、`job_id`、`limit`(100) | `events[]` | `[hub.py:4025-4030]` |
| GET | `/api/planner/config` | — | `planner`（公开配置，不含 Key） | `[hub.py:4031-4032]` |
| GET | `/api/model-profiles` | — | `count`、`profiles[]`（`rate_limit`/`rate_used`）、`default_id`、`providers[]` | `[hub.py:4033-4038]` |
| GET | `/api/model-profiles/<id>` | — | `profile`、`planner` | `[hub.py:4039-4048]` |
| GET | `/api/credential-defs` | — | `count`、`defs[]`、`configured_keys[]`（键名，不含值）、`agents[]`、`name_rule` | `[hub.py:4049-4062]` |
| GET | `/api/credentials` | — | `credentials`（凭证目录：键名/用途/影响面/是否已配） | `[hub.py:4063-4064]` |
| GET | `/api/jobs` | `limit`(50)、`status`、`archived=exclude/include/only`、`pinned=1` | `jobs[]`（摘要） | `[hub.py:4065-4085]` |
| GET | `/api/jobs/sidebar` | `pinned_limit`(5)、`recent_limit`(8) | `pinned[]`、`recent[]`、`total`、`archived_count` | `[hub.py:4086-4093]`、`[hub.py:2572]` |
| GET | `/api/jobs/<id>/workspace` | `events`(20) | `workspace` | `[hub.py:4094-4106]`、`[hub.py:2608]` |
| GET | `/api/jobs/<id>/log` | `step`(0)、`offset`(0) | `text`、`offset`（下一字节位）、`size`、`live`、`step{}` | `[hub.py:4107-4123]` |
| GET | `/api/jobs/<id>/events`（亦接受 `events.json`） | — | `events[]`（`at/kind/message/step_idx`） | `[hub.py:4124-4126]` |
| GET | `/api/jobs/<id>/result` | `download=1` | `markdown` 或 `text/markdown` 附件 | `[hub.py:4127-4141]` |
| GET | `/api/jobs/<id>` | — | `job`（含 `steps`、`events` 最近 40 条、`duration`） | `[hub.py:4142-4145]`、`[hub.py:2405-2415]` |
| GET | `/api/reports/tasks` | `since`、`until`（秒级时间戳）、`status`、`agent_id`、`limit`(50) | `count`、`tasks[]` | `[hub.py:4146-4163]` |
| GET | `/api/reports/tasks/export` | 同上 + `format=md`、`download=1` | `markdown` 或附件 | `[hub.py:4164-4181]` |
| GET | `/api/reports/summary` | — | `summary`（含 `recent7`） | `[hub.py:4182-4183]`、`[hubkit/reports.py:138]` |
| GET | `/api/prompts` | — | `prompts[]`、`library`（外部提示词库）、`templates` | `[hub.py:4185-4188]` |
| GET | `/api/schedules` | — | `schedules[]`（`spec` 已解析为对象） | `[hub.py:4189-4193]` |
| GET | `/api/settings` | — | `settings`（公开版：无明文） | `[hub.py:4194-4195]` |
| GET | `/api/env` | — | `env`（python/npm/streamlit/gradio 可用性） | `[hub.py:4196-4197]` |
| GET | `/api/env/log` | `id` | `task{id,pkg,status,error,started,ended}`、`text`（末 12000 字节） | `[hub.py:4198-4207]` |

### 2.1 `/api/overview` 响应结构（关键字段）

来源 `[hub.py:3548-3602]`：

- 代理维度：`agents_total`、`agents_ready`、`agents_runnable`、`agents_needs_key`、`categories[]`
- 任务维度：`jobs{queued,running,success,failed,stopped,timeout,canceled,today_total,today_success,today_failed}`（`stopped` 是 `stopped + canceled` 的合并口径 `[hub.py:3581]`）
- **今日计数**：`today_*` 只统计「当天创建且 `archived_at IS NULL`」的任务（P6-5 起与左侧/列表同口径）`[hub.py:3557-3560]`
- 列表：`active[]`（在途最多 8，排除归档）、`recent[]`（最近 10，排除归档，含 `agents` 拼接串）
- 定时：`schedules`、`schedules_due`、`alerts`、`retrying`
- 运行态：`concurrency`、`workers`、`env`、`now`
- **7 天细条**：`week`（`reports.recent_days(q,7)`，结构见 04 与 `[hubkit/reports.py:93-136]`）
- 注册表：`registry_root`、`registry_at`

### 2.2 `/api/health` 的凭证可观测字段

`credentials = {encrypted, count, error}`：`encrypted` 为 `"DPAPI"` 或 `"unavailable"`；`error` 正常为 `None`，解密失败时给可读原因，**只写原因，不含密文/明文** `[hub.py:3627-3631]`。此字段是 P6-5 新增，用于把「所有代理突然缺凭证」从 stderr 提升到可查询状态。

### 2.3 `/api/health` 的解释器一致性字段

`env = {python_exe_mismatch: bool}`：比较 `settings.python_exe` 与服务 `sys.executable` 的规范化绝对路径，只返回布尔值，不暴露路径；不一致不阻止启动，但界面型代理可能因 streamlit 不在服务解释器里而显示未就绪。P6-8 新增 `[hub.py:3627-3648]`。

## 3. 接口清单（POST）

| 方法 | 路径 | 主要入参 | 响应要点 | 实现位置 |
| --- | --- | --- | --- | --- |
| POST | `/api/custom-agents/preview` | 自定义代理草稿字段 | `preview` | `[hub.py:4212-4213]` |
| POST | `/api/custom-agents/import` | 导入包（`strict` 可选） | `ok` + 逐条导入结果 | `[hub.py:4214-4216]` |
| POST | `/api/custom-agents` | 同登记表单 | `agent`（并 `reload_agents()`） | `[hub.py:4217-4220]` |
| POST | `/api/custom-agents/<id>/preview` | — | `preview` | `[hub.py:4221-4223]` |
| POST | `/api/requirements` | `text` 或 `requirement` | `requirement` 行 | `[hub.py:4224-4226]` |
| POST | `/api/requirements/<id>/plan` | `mode=auto\|rule` | `plan`（含 `note`、`candidates`） | `[hub.py:4227-4234]`、`[hub.py:3135]` |
| POST | `/api/plans/<id>/validate` | — | 校验结果 + `plan_id`；**不通过时 HTTP 400** | `[hub.py:4241-4243]` |
| POST | `/api/plans/<id>/confirm` | `patch{steps,roles,confidence}` | `ok` + `job` 或 `errors`（400/409） | `[hub.py:4244-4247]`、`[hub.py:3255]` |
| POST | `/api/plans/<id>/reject` | `reason` | `ok`、`status=rejected` | `[hub.py:4248-4249]` |
| POST | `/api/views/<id>/refresh` | — | `view`（新快照） | `[hub.py:4251-4257]` |
| POST | `/api/planner/config`（亦接受 PUT，`/api/planner` 同义） | `{planner:{...}}` 或平铺字段；`profile_id` 必须存在 | `planner` | `[hub.py:4258-4268]` |
| POST | `/api/agents/refresh` | — | `count`、`categories`（强制重扫仓库） | `[hub.py:4269-4272]` |
| POST | `/api/overrides` | `overrides`/`patch`、`delete[]` | `overrides`、`count` | `[hub.py:4273-4276]` |
| POST | `/api/backup` | `tag`（默认 `manual`） | `path`（备份文件路径），失败 500 | `[hub.py:4277-4281]` |
| POST | `/api/maintenance/cleanup` | `max_age_days`(30)、`prune_runs`(真值才真删) | `cleanup`、`prune`、`protected[]`、`ports` | `[hub.py:4282-4291]` |
| POST | `/api/credentials/test` | `name`/`key`、`value`（可空→用已存值）、`probe`(默认 true) | `name`、`result{ok,error_type,message}` | `[hub.py:4292-4302]` |
| POST | `/api/agents/<id>/venv` | — | `venv`（安装任务） | `[hub.py:4303-4308]` |
| POST | `/api/jobs` | `steps[{agent_id,mode,prompt,timeout_sec,role_id}]`、`name`、`prompt`、`timeout`、`priority`、`plan_id`、`schedule_id`、`created_by` | `job`（完整详情） | `[hub.py:4309-4311]`、`[hub.py:2344-2402]` |
| POST | `/api/jobs/<id>/cancel` | — | `ok`、`status`、`job`；`code` 202 表示仍在收敛 | `[hub.py:4318-4321]`、`[hub.py:2242]` |
| POST | `/api/jobs/<id>/retry` | — | `job`（新任务，`retry_of` 指回原任务） | `[hub.py:4322-4323]`、`[hub.py:2270]` |
| POST | `/api/prompts` | `title`(≤60)、`body`、`tags` | `id` | `[hub.py:4325-4330]` |
| POST | `/api/schedules` | `cron`、`name`、`spec` 或 `steps`+`prompt`、`catchup`、`retry_max`(0–5)、`retry_delay_sec`(5–3600) | `id`、`next_run(_at)`、`next_run_str`、重试配置 | `[hub.py:4331-4352]` |
| POST | `/api/schedules/<id>` | `run-now` / `reset-failures` 动作；或 `retry_max`、`retry_delay_sec`、`enabled`、`cron`、`catchup` 增量 | `job` 或 `schedule` | `[hub.py:4353-4382]` |
| POST | `/api/model-profiles` | `name/provider/base_url/model/credential_env/timeout_sec/temperature/max_tokens/rate_limit_per_hour/enabled` | `profile` | `[hub.py:4383-4384]` |
| POST | `/api/model-profiles/<id>/test` | `probe`(默认 true) | 外层 `ok=true` 表示「接口调用成功」；连通性看 `reachable` / `error_type` / `latency_ms` | `[hub.py:4385-4393]` |
| POST | `/api/model-profiles/<id>/default` | — | `profile`（设为默认） | `[hub.py:4394-4396]` |
| POST | `/api/credential-defs` | `name`、`kind`、`note`、`agents[]` | `def` | `[hub.py:4397-4398]` |
| POST | `/api/credentials` | `values{}`、`remove[]` | `credentials`、`settings`（公开版） | `[hub.py:4399-4402]` |
| POST | `/api/settings`（亦接受 PUT） | 任意设置键（`api_keys` 经 `save_settings` 加密） | `settings`、`workers` | `[hub.py:4403-4406]` |
| POST | `/api/env/install` | `pkg`（`streamlit` / `gradio`） | `task{id,pkg,status}` | `[hub.py:4407-4409]` |
| POST | `/api/open` | `url`（http 开头）或 `path`（本地路径） | `ok`；本地路径走 `os.startfile`（非 Windows 用 `xdg-open`） | `[hub.py:4410-4422]` |

## 4. 接口清单（PATCH / DELETE）

| 方法 | 路径 | 入参 | 行为 | 实现位置 |
| --- | --- | --- | --- | --- |
| PATCH | `/api/jobs/<id>` | `name` / `pinned` / `archived` 等属性 | 更新任务属性，返回 `job` + `changed` | `[hub.py:3872-3878]`、`[hub.py:2513]` |
| PATCH | `/api/model-profiles/<id>` | 部分字段 | 更新模型接口 | `[hub.py:3855-3859]` |
| PATCH | `/api/credential-defs/<name>` | 部分字段 | 更新凭证定义 | `[hub.py:3860-3864]` |
| PATCH | `/api/custom-agents/<id>` | 部分字段 | 更新自定义代理并重载注册表 | `[hub.py:3865-3871]` |
| DELETE | `/api/model-profiles/<id>` | — | 删除接口，**同时清该接口的限流计数** | `[hub.py:4427-4431]`、`[hub.py:1323]` |
| DELETE | `/api/credential-defs/<name>` | `?force=1` | 删除定义；被引用时需 force，值不删 | `[hub.py:4432-4437]` |
| DELETE | `/api/custom-agents/<id>` | — | 删除登记（不删用户目录） | `[hub.py:4438-4444]` |
| DELETE | `/api/prompts/<id>` | — | 删除提示词 | `[hub.py:4445-4447]` |
| DELETE | `/api/schedules/<id>` | — | **只删定时定义，不删已生成任务** | `[hub.py:4448-4450]` |

## 5. 外部 API 契约

### 5.1 规划器 → 模型端点

请求（OpenAI 兼容）：`POST {endpoint}`，Header `Authorization: Bearer <key>`，Body `{model, messages[], temperature, max_tokens}`。`[hubkit/planner.py:170-230]`

请求（Ollama）：`POST {endpoint}`，Body `{model, messages[], stream:false}`。`[hubkit/planner.py:170-230]`

响应解析：

| provider | 取值路径 | 失败 error_type |
| --- | --- | --- |
| `openai_compatible` | `choices[0].message.content` | `auth`(401/403)、`timeout`(408/429/504)、`http_error`、`network`、`bad_response`、`bad_plan` |
| `ollama` | `message.content` | 同上 |

依据 `[hubkit/planner.py:170-236]`。**无重试**，超时取 `cfg.timeout`（默认 30s）；`enabled=false` 直接返回 `disabled`；白名单外 provider 返回 `config`。

### 5.2 凭证探测端点

10 个键硬编码映射到厂商 `/models` 或 `/user`；`test_credential` 返回 `{ok,error_type,message}`，**永不回显值**。`[hubkit/security.py:246-285]`

- 形如 `sk-...`、`AIza...`、`gsk_...` 的值会被 `looks_secret` 识别并可用于脱敏，但探测失败不会把值写进日志。`[hubkit/security.py:161-190]`

### 5.3 被调度代理的「契约」

中台与代理之间**没有函数级接口**，只有进程契约：

| 方向 | 约定 | 证据 |
| --- | --- | --- |
| 入 | `run` 模式把提示词写入 stdin（一行 + 换行） | `[hub.py:2050-2053]` |
| 入 | 环境变量只注入该代理声明的 `env_required/env_optional` | `[hubkit/security.py:192-219]` |
| 出 | stdout/stderr 合并进日志文件；`exit=0` 视为成功 | `[hub.py:2032-2047]`、`[hub.py:2139-2149]` |
| 出 | `serve` 模式必须监听 `127.0.0.1:<port>`，最长等 `SERVE_TIMEOUT=120s` | `[hub.py:2059-2083]`、`[hub.py:91]` |
| 产物 | 日志尾部非空且 `exit=0` 时写 `runs/<job_id>/step-N.md` | `[hub.py:2139-2148]`、`[hubkit/reports.py:26-40]` |

## 6. CLI 契约

| 命令 | 参数 | 行为 | 证据 |
| --- | --- | --- | --- |
| `python hub.py` | `--port`(8720)、`--host`(127.0.0.1)、`--open`、`--verbose` | 启动服务；端口占用则 +1 重试最多 20 次 | `[hub.py:4454-4495]` |
| `python registry.py` | 无 | 扫描并写 `data/registry.json` | `[registry.py:480-507]` |
| `python registry.py --print` | `--print` | 只打印统计 | `[registry.py:480-507]` |
| 测试脚本 | 见 00 文档第 7 节 | 黑盒 HTTP 验收，需要服务已启动 | `[tests/acceptance_p6_5.py:1-30]` |

## 7. 兼容性风险与待确认

| 项 | 风险 | 证据 |
| --- | --- | --- |
| 无版本化前缀 | 所有接口都是 `/api/*`，无 `/v1`；破坏性变更无法并行 | `[hub.py:3798-4451]` |
| `tasks` 别名长期存在 | 新旧前端混用两套路径，文档需同时维护 | `[hub.py:3906-3912]` |
| `body()` 已改为严格 | 坏 JSON 从「静默当空参数」变成 400；依赖旧宽松行为的外部脚本会开始报错 | `[hub.py:3780-3795]` |
| `validate` 用 400 表达业务不通过 | 与「请求格式错误」共用状态码，客户端需读 body 区分 | `[hub.py:4241-4243]` |
| `cancel` 用 202 | 表示仍在收敛，不是失败；前端需轮询 | `[hub.py:2242]`、`[hub.py:4318-4321]` |
| `/api/model-profiles/<id>/test` 双层 ok | 外层 `ok=true` 仅表示接口调用成功，连通性看 `reachable` | `[hub.py:4385-4393]` |
| `/api/open` 可打开任意本地路径 | 无鉴权 + 本机可达即可触发；属设计内的便利接口，也是风险面 | `[hub.py:4410-4422]` |
| `PUT /api/views/*` 语义含糊 | 转到 `api_post`，但只有 `/refresh` 有分支，其他子路径 404 | `[hub.py:3837-3838]`、`[hub.py:4251-4257]` |
| 未知接口统一 404 JSON | 静态资源也用 JSON 404，不利于浏览器缓存/调试 | `[hub.py:3890-3891]` |
| 响应字段未做 schema 校验 | 前端直接读字段，后端改名即静默失效（无类型/无契约测试） | `[web/app.js:172-178]` |
| GET `/api/agents/refresh` 曾为空壳 | **P6-6 已修**：GET 返回 405，真正重扫只认 POST；旧行为会「看起来成功但没刷新」 | `[hub.py:3984-3987]`、`[hub.py:4269]` |
| `/api/health` 的 `credentials.error` | 新增字段，旧客户端可忽略；但若把它当布尔会误判（它是字符串或 `null`） | `[hub.py:3627-3631]` |

## v1.9.0 接口补充

- `GET /api/export/bundle`：返回白名单 zip 配置包。
- `POST /api/import/bundle`：接受 zip 二进制或 JSON `bundle_base64`，支持 `force`。
- `POST /api/maintenance/cleanup`：默认 dry-run，`apply=true` 真删，返回 `archived_jobs/artifacts/logs/prune/policy/protected`。

## v2.0.1 接口补充

- `GET /api/health`：`version=2.0.1`、`schema_version=15`；保留 `env.python_exe_mismatch` 布尔提示。
- `GET /api/jobs`：新增 `exclude_test=1`（排除 `is_test=1`）与 `include_test=1`（保留测试任务，默认仍隐藏）。
- `GET /api/jobs/<id>/workspace`：`job.is_test`、`job.inputs`，`artifacts` 合并任务产物文件（`filename/bytes/mtime/path`）并返回步骤 `output`。
- `GET /api/env/log?id=`：内存 `ENV_TASKS` 未命中时回退查询 DB `env_tasks` 并读取日志。
- `POST /api/plans/<id>/validate` 与 `POST /api/plans/<id>/confirm`：对 `s1`/`1` 引用先归一化；非法/重复/空 `step_id` 仍返回 400 且错误语义明确。



## v2.0.2 接口补充

- `GET /api/health`：`version=2.0.2`、`db.schema_version=16`；`env.python_exe_mismatch` 保留布尔提示。
- `GET /api/env/tasks` 支持 `include_test/include_archived`，返回过滤后 `summary`；`GET /api/env/summary` 支持 `include_test`；环境任务公共字段新增 `percent/elapsed_sec/stage_index/stage_order/stages/progress_detail/is_test`。
- 新增 `POST /api/env/tasks/retry-failed`、`POST /api/env/tasks/archive-test`（别名 `clean-test`）、`POST /api/artifacts/export-dir`；`POST /api/env/tasks/batch` 与 `/api/agents/<id>/env|venv` 支持 `is_test`。
- 新增 `POST /api/jobs/<id>/retry-env`（别名 `retry-preparing`）、`POST /api/jobs/<id>/continue`（别名 `continue-preparing`）；非 preparing 返回 409，不存在返回 404。
- `GET /api/jobs/<id>/workspace` 返回 `job.waiting_env_agent_id/preparing_at` 与 `env_task`。

## v2.0.3 接口补充

- `GET /api/health`：`version=2.0.3`、`db.schema_version=16`；`env.python_exe_mismatch` 保持布尔提示。
- `GET /api/env/tasks/<id>`：在公共字段基础上新增 `detail`（`venv_path/python_path/base_python/agent_path/open_path/requirements_file/required_packages/commands/log_path/log_url/can_retry/can_cancel/stages/percent/progress_*/elapsed_sec/error_*`），命令与日志脱敏。
- 内置动作 `export_report`：`action_args` 支持 `title`、`job_id`（或 `current/self`）、`batch_id`、`template_id`、`include_test`；默认排除 `is_test=1` 与归档任务；`report.md` 头部包含「统计范围」「排除规则」。
- 任务终态 `data/runs/<job_id>/task.md` 包含输入/输入变量、步骤状态与错误、失败诊断与建议、日志路径、产物路径；`GET /api/env/tasks/<id>/log?offset=` 保持增量脱敏日志语义。
- 能力卡 `GET /api/agents/<id>/capability` 对声明 `required_services` 的代理返回 `prereq_note`（RAG：需本地 Qdrant + Ollama + 模型；非一次性脚本/常驻 AgentOS）；工作区 `GET /api/jobs/<id>/workspace` 返回 `prereq_note`。

## v2.0.4 同步（schema 16）

- 服务版本 `2.0.4`，schema 仍 `16`，前端 `?v=37`；统一过滤（analyze_failures / failure_reasons / export_report 排除 is_test 与归档、canceled/stopped 单列）、模板隔离（mode=plan 保留 builtin/action/action_args）、测试代理排除、编排回退 clone/regenerate/void（原任务保留）。

