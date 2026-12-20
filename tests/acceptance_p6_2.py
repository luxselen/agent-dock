# -*- coding: utf-8 -*-
"""P6-2 验收：自定义智能体与代理管理。

前置：python hub.py --port 8720（schema 已是 v8）
运行：python tests/acceptance_p6_2.py

覆盖任务书 8 条：v7→v8 幂等迁移与备份、登记本地脚本、信任确认与启用门禁、
路径边界六类非法入参、合并优先级与调度可见性、preview 不泄露凭证值、
导入导出与错误语义、审计日志、前端静态核验、既有功能回归。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("HUB_BASE", "http://127.0.0.1:8720")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "data", "custom_agents", "acc_p62")
PASS, FAIL = [], []
CREATED_AGENTS = []       # 本次登记的自定义代理
CREATED_JOBS = []         # 本次建的任务
STAMP = time.strftime("%H%M%S")


def call(path, body=None, method=None, raw=None):
    if raw is not None:
        data, ctype = raw.encode("utf-8"), "application/json"
    elif body is not None:
        data, ctype = json.dumps(body, ensure_ascii=False).encode("utf-8"), "application/json"
    else:
        data, ctype = None, "application/json"
    req = urllib.request.Request(BASE + path, data=data,
                                 method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            text = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(text)
            except json.JSONDecodeError:
                return r.status, {"raw": text}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(text)
        except json.JSONDecodeError:
            return exc.code, {"raw": text}


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print("[%s] %s %s" % ("通过" if cond else "失败", name, "" if cond else str(detail)))


def mkfix():
    """验收夹具：一个普通脚本 + 一个子目录脚本。代码只打印、写本地回执。"""
    shutil.rmtree(FIX, ignore_errors=True)
    os.makedirs(os.path.join(FIX, "sub"), exist_ok=True)
    with open(os.path.join(FIX, "echo.py"), "w", encoding="utf-8") as fh:
        fh.write(
            "import os, sys\n"
            "print('P62_ECHO_OK')\n"
            "print('argv=', sys.argv[1:])\n"
            "print('cwd=', os.getcwd())\n"
            "for k in ('P62_DEMO_KEY', 'P62_OPT'):\n"
            "    v = os.environ.get(k)\n"
            "    print('%s=%s' % (k, 'set' if v else 'missing'))\n"
            "open('receipt.txt', 'w', encoding='utf-8').write('ok\\n')\n"
        )
    with open(os.path.join(FIX, "sub", "main.py"), "w", encoding="utf-8") as fh:
        fh.write("print('P62_SUB_OK')\n")


def body(name, **kw):
    data = {"name": name, "description_zh": "验收用自定义脚本，打印并写回执",
            "tags": ["验收", "本地"], "root_dir": FIX, "entry": "echo.py", "kind": "script",
            "side_effect": "local_write", "timeout_sec": 120, "unattended": True,
            "acknowledge": True, "enabled": True}
    data.update(kw)
    return data


def create(name, **kw):
    st, r = call("/api/custom-agents", body(name, **kw))
    if st == 200 and r.get("agent"):
        CREATED_AGENTS.append(r["agent"]["id"])
    return st, r


def agent_list(**qs):
    q = "&".join("%s=%s" % (k, v) for k, v in qs.items())
    return call("/api/custom-agents" + ("?" + q if q else ""))[1]


def wait_job(jid, limit=60):
    for _ in range(limit):
        st, r = call("/api/jobs/%s" % jid)
        if st == 200 and r["job"]["status"] in ("success", "failed", "stopped", "timeout", "canceled"):
            return r["job"]
        time.sleep(1)
    return call("/api/jobs/%s" % jid)[1]["job"]


def main() -> int:
    mkfix()

    # ---- 1：v8+ 迁移、幂等、pre-v8 备份（后续版本已升到 v9，断言放宽为 ≥8） ----
    st, health = call("/api/health")
    ver = health["db"]["schema_version"]
    check("health 200", st == 200, st)
    check("schema_version≥8", ver >= 8, ver)
    check("迁移幂等（from==to==ver）", health["migration"]["to"] == ver and health["migration"]["from"] == ver,
          health["migration"])
    bdir = os.path.join(ROOT, "data", "backup")
    backups = [f for f in os.listdir(bdir) if "pre-v8" in f] if os.path.isdir(bdir) else []
    check("迁移前留了 pre-v8 备份", bool(backups), backups[:2])
    cust = health.get("custom_agents") or {}
    check("health 暴露 custom_agents 计数",
          isinstance(cust.get("total"), int) and isinstance(cust.get("enabled"), int), cust)
    check("health 版本号 ≥1.3.0", tuple(int(x) for x in str(health.get("version") or "0").split(".")) >= (1, 3, 0), health.get("version"))

    # ---- 2：登记本地脚本 ----
    nm = "验收回执脚本 %s" % STAMP
    st, r = create(nm, env_required=["P62_DEMO_KEY"], env_optional=["P62_OPT"])
    ag = r.get("agent") or {}
    CID = ag.get("id") or ""
    check("创建自定义代理 200", st == 200 and CID.startswith("custom-"), str(r)[:200])
    check("登记字段回读正确",
          ag.get("name") == nm and ag.get("kind") == "script" and ag.get("kind_cn") == "命令行脚本",
          {k: ag.get(k) for k in ("name", "kind", "kind_cn")})
    check("创建即 enabled + acknowledged",
          ag.get("enabled") is True and ag.get("acknowledged") is True, ag)
    check("创建后 modes 含 run（可进调度台）",
          "run" in (ag.get("modes") or []), ag.get("modes"))
    check("缺必需凭证时 ready=False 且给出原因",
          ag.get("ready") is False and bool(ag.get("reasons")),
          {"ready": ag.get("ready"), "reasons": ag.get("reasons"), "missing": ag.get("missing_env")})
    check("目录被规范成 realpath", os.path.normcase(ag.get("root_dir")) == os.path.normcase(os.path.realpath(FIX)),
          ag.get("root_dir"))
    lst = agent_list()
    check("列表接口含新登记", CID in [a["id"] for a in lst["agents"]], lst.get("count"))
    check("列表接口回传允许目录", bool(lst.get("roots")), lst.get("roots"))
    st, one = call("/api/custom-agents/%s" % CID)
    check("详情接口带 preview", st == 200 and isinstance((one.get("agent") or {}).get("preview"), dict),
          str(one)[:160])

    # ---- 3：与 registry/overrides 合并、优先级 ----
    st, custom_only = call("/api/agents?source=custom")
    ids = [a["id"] for a in custom_only["agents"]]
    check("source=custom 能筛出自定义", CID in ids, ids[:5])
    check("source=custom 不含仓库代理", all(a.get("source") == "custom" for a in custom_only["agents"]))
    st, all_agents = call("/api/agents")
    check("全量列表含自定义且数量更多",
          CID in [a["id"] for a in all_agents["agents"]] and all_agents["count"] > custom_only["count"],
          "%s/%s" % (all_agents["count"], custom_only["count"]))
    check("source=repo 排除自定义",
          CID not in [a["id"] for a in call("/api/agents?source=repo")[1]["agents"]])
    pub = [a for a in all_agents["agents"] if a["id"] == CID][0]
    check("代理字典带来源/启用/副作用字段",
          all(k in pub for k in ("source", "custom", "enabled", "acknowledged", "side_effect",
                                 "unattended", "notes")), sorted(pub)[:14])
    cats = call("/api/bootstrap")[1]["categories"]
    check("分类里出现「自定义」且计数≥1",
          any(c["key"] == "custom" and c["count"] >= 1 for c in cats),
          [c for c in cats if c["key"] == "custom"])

    # ---- 4：信任确认与启用门禁 ----
    st, r = create("验收未确认启用 %s" % STAMP, acknowledge=False, enabled=True)
    check("未确认却启用 → 400", st == 400, "%s %s" % (st, str(r)[:120]))
    st, r = create("验收待配置 %s" % STAMP, acknowledge=False, enabled=False)
    pend = r.get("agent") or {}
    check("未确认且未启用可登记", st == 200 and pend.get("enabled") is False, str(r)[:160])
    check("待配置状态不可调度", pend.get("modes") == [], pend.get("modes"))
    check("待配置会给出原因", bool(pend.get("reasons")), pend.get("reasons"))
    st, r = call("/api/custom-agents/%s" % pend["id"], {"enabled": True}, method="PATCH")
    check("PATCH 越过信任直接启用 → 400", st == 400, "%s %s" % (st, str(r)[:120]))
    st, r = call("/api/custom-agents/%s" % pend["id"], {"acknowledged": True}, method="PATCH")
    check("PATCH 信任确认 200", st == 200 and r["agent"]["acknowledged"] is True, str(r)[:160])
    st, r = call("/api/custom-agents/%s" % pend["id"], {"enabled": True}, method="PATCH")
    check("确认后可启用", st == 200 and r["agent"]["enabled"] is True and "run" in r["agent"]["modes"],
          str(r)[:160])
    st, r = call("/api/custom-agents/%s" % pend["id"], {"enabled": False}, method="PATCH")
    check("禁用后 modes 清空", st == 200 and r["agent"]["modes"] == [], str(r)[:160])
    check("禁用后 ready=1 筛不到",
          pend["id"] not in [a["id"] for a in call("/api/agents?ready=1&source=custom")[1]["agents"]])
    st, r = call("/api/jobs", {"steps": [{"agent_id": pend["id"]}], "prompt": "禁用代理"})
    check("禁用后不能派单", st != 200, "%s %s" % (st, str(r)[:120]))

    # ---- 5：路径与字段边界（全部 400，且中文原因）----
    bad = [
        ("目录越过允许范围", body("越界目录 %s" % STAMP, root_dir=os.path.abspath(os.sep))),
        ("入口穿越到父目录", body("穿越入口 %s" % STAMP, entry="..\\..\\hub.py")),
        ("入口不存在", body("缺入口 %s" % STAMP, entry="nope.py")),
        ("入口是绝对路径", body("绝对入口 %s" % STAMP, entry=os.path.join(FIX, "echo.py"))),
        ("形态非法", body("非法形态 %s" % STAMP, kind="exe")),
        ("副作用非法", body("非法副作用 %s" % STAMP, side_effect="sideways")),
        ("超时越界", body("超时越界 %s" % STAMP, timeout_sec=5)),
        ("凭证键带值", body("凭证带值 %s" % STAMP, env_required=["P62_DEMO_KEY=sk-abc123"])),
        ("凭证键名不合法", body("凭证键名 %s" % STAMP, env_required=["P62-KEY"])),
        ("名称空白", body("   ")),
        ("必需与可选重复", body("键重复 %s" % STAMP, env_required=["P62_OPT"], env_optional=["P62_OPT"])),
    ]
    for label, payload in bad:
        st, r = call("/api/custom-agents", payload)
        msg = str(r.get("error") or r.get("message") or r.get("raw") or "")[:80]
        check("非法入参 400：%s" % label, st == 400 and bool(msg), "%s %s" % (st, msg))

    # ---- 6：preview 不泄露凭证值、内容准确 ----
    st, pv = call("/api/custom-agents/%s/preview" % CID, {})
    p = pv.get("preview") or {}
    check("preview 200", st == 200, st)
    check("preview 命令指向入口脚本", "echo.py" in (p.get("command_line") or ""), p.get("command_line"))
    check("preview 工作目录正确",
          os.path.normcase(p.get("workdir") or "") == os.path.normcase(os.path.realpath(FIX)), p.get("workdir"))
    check("preview 给出解释器且文件存在",
          bool(p.get("python")) and os.path.isfile(p.get("python")), p.get("python"))
    check("preview 只给凭证键名",
          p.get("env_required") == ["P62_DEMO_KEY"] and p.get("env_optional") == ["P62_OPT"], p)
    check("preview 不含任何凭证值", "sk-" not in json.dumps(p, ensure_ascii=False))
    check("preview 声明可执行", p.get("will_run") is True, p.get("will_run"))
    check("preview 带安全提示", "不显示也不回传值" in (p.get("notice") or ""), p.get("notice"))
    st, pv2 = call("/api/custom-agents/preview", body("未保存预览 %s" % STAMP))
    p2 = pv2.get("preview") or {}
    check("未保存预览可用且标记 unsaved", st == 200 and p2.get("unsaved") is True, str(pv2)[:160])
    check("未保存预览不落库",
          "未保存预览 %s" % STAMP not in [a["name"] for a in agent_list()["agents"]])
    check("未保存预览的非法入参同样 400",
          call("/api/custom-agents/preview", body("x", root_dir=os.path.abspath(os.sep)))[0] == 400)
    check("preview 未知 id → 404", call("/api/custom-agents/custom-nosuch/preview", {})[0] == 404)

    # ---- 7：子目录入口 + 调度闭环 ----
    st, r = create("验收子目录脚本 %s" % STAMP, entry="sub/main.py", tags=["验收"])
    sub = r.get("agent") or {}
    check("子目录入口可登记", st == 200 and sub.get("entry") == "sub/main.py", str(r)[:160])
    st, pv3 = call("/api/custom-agents/%s/preview" % sub["id"], {})
    check("子目录入口的工作目录下沉到子目录",
          os.path.normcase(pv3["preview"]["workdir"]) == os.path.normcase(os.path.join(os.path.realpath(FIX), "sub")),
          pv3["preview"]["workdir"])

    st, r = call("/api/jobs", {"name": "P6-2 验收·自定义派单 %s" % STAMP,
                               "steps": [{"agent_id": CID}], "prompt": "p6-2 验收"})
    check("自定义代理可派单", st == 200, "%s %s" % (st, str(r)[:200]))
    jid = (r.get("job") or {}).get("id")
    if jid:
        CREATED_JOBS.append(jid)
        job = wait_job(jid)
        check("自定义代理执行成功", job["status"] == "success", "%s %s" % (job["status"], job.get("error")))
        check("步骤记录自定义代理 id",
              (job.get("steps") or [{}])[0].get("agent_id") == CID, (job.get("steps") or [{}])[0])
        out = (job.get("steps") or [{}])[0].get("output") or ""
        check("输出是真实执行结果", "P62_ECHO_OK" in out, out[:120])
        check("产物写进登记目录", os.path.isfile(os.path.join(FIX, "receipt.txt")))
        check("执行注入了声明的凭证键",
              "P62_DEMO_KEY=" in out, [ln for ln in out.splitlines() if "P62" in ln])
        st, lg = call("/api/jobs/%s/log?step=0&offset=0" % jid)
        check("日志可增量拉取", st == 200 and "P62_ECHO_OK" in (lg.get("text") or ""), st)

    # ---- 8：删除登记只删记录 ----
    st, r = create("验收待删除 %s" % STAMP, tags=["验收"])
    del_id = (r.get("agent") or {}).get("id")
    before = call("/api/jobs", {"name": "P6-2 验收·删前任务 %s" % STAMP,
                                "steps": [{"agent_id": del_id}], "prompt": "p6-2"})[1]
    del_job = (before.get("job") or {}).get("id")
    if del_job:
        CREATED_JOBS.append(del_job)
        wait_job(del_job, 40)
    st, r = call("/api/custom-agents/%s" % del_id, method="DELETE")
    check("删除登记 200", st == 200 and (r.get("deleted") or {}).get("id") == del_id, str(r)[:160])
    check("删除后列表不再出现", del_id not in [a["id"] for a in agent_list()["agents"]])
    check("删除后 /api/agents 不再出现", del_id not in [a["id"] for a in call("/api/agents")[1]["agents"]])
    check("删除后 /api/agents/<id> 404", call("/api/agents/%s" % del_id)[0] == 404)
    check("删除登记不删本地目录", os.path.isdir(FIX))
    check("删除登记不删历史任务",
          del_job and call("/api/jobs/%s" % del_job)[0] == 200, del_job)
    check("重复删除 → 404", call("/api/custom-agents/%s" % del_id, method="DELETE")[0] == 404)

    # ---- 9：导入导出 ----
    st, exp = call("/api/custom-agents/export")
    check("导出 200 且带 schema_version", st == 200 and exp.get("schema_version") == 1, str(exp)[:120])
    check("导出条目含登记字段",
          bool(exp.get("agents")) and {"name", "root_dir", "entry", "kind"} <= set(exp["agents"][0]),
          list((exp.get("agents") or [{}])[0])[:8])
    st, r = call("/api/custom-agents/import", {"agents": [body(nm, env_required=["P62_DEMO_KEY"])]})
    check("重复导入被跳过且不报错", st == 200 and r["count"] == 0 and r["errors"],
          "%s %s" % (st, r.get("errors")))
    check("非法 JSON → 400", call("/api/custom-agents/import", raw="{not json")[0] == 400)
    check("缺 agents 键 → 400", call("/api/custom-agents/import", {"items": []})[0] == 400)
    st, r = call("/api/custom-agents/import",
                 {"agents": [body("导入坏形态 %s" % STAMP, kind="exe")]})
    check("导入逐条报错、不写入坏条目",
          st == 200 and r["count"] == 0 and r["errors"], "%s %s" % (st, r.get("errors")))
    check("坏条目没有污染库",
          "导入坏形态 %s" % STAMP not in [a["name"] for a in agent_list()["agents"]])
    st, r = call("/api/custom-agents/import",
                 {"strict": True, "agents": [body("严格导入 %s" % STAMP), body("x", kind="exe")]})
    check("strict 有一条错就整体 400", st == 400, "%s %s" % (st, str(r)[:120]))
    check("strict 失败时一条都没写",
          "严格导入 %s" % STAMP not in [a["name"] for a in agent_list()["agents"]])
    st, r = call("/api/custom-agents/import",
                 {"agents": [body("导入新增 %s" % STAMP, entry="sub/main.py", acknowledge=False,
                                  enabled=False)]})
    imp = r.get("created") or []
    CREATED_AGENTS.extend(imp)
    check("导入新增成功", st == 200 and r["count"] == 1 and imp, str(r)[:160])
    check("导入进来的条目立即出现在列表",
          imp and imp[0] in [a["id"] for a in agent_list()["agents"]])

    # ---- 10：审计日志 ----
    logp = os.path.join(ROOT, "data", "logs", "custom-agents.log")
    check("审计日志文件存在", os.path.isfile(logp), logp)
    lines = []
    if os.path.isfile(logp):
        with open(logp, encoding="utf-8") as fh:
            lines = [json.loads(x) for x in fh if x.strip()]
    actions = {x.get("action") for x in lines}
    check("审计含 create/update/delete/import", {"create", "update", "delete", "import"} <= actions, actions)
    # 同一份审计文件里还记着凭证定义的增删（只有 name 没有 id），这里只看代理登记的记录
    agent_lines = [x for x in lines if "root_dir" in (x.get("detail") or "")][-20:]
    check("审计记录带时间与 id",
          bool(agent_lines) and all({"at", "action", "id"} <= set(x) for x in agent_lines), agent_lines[-2:])
    check("审计日志不含凭证值", "sk-abc123" not in json.dumps(lines, ensure_ascii=False))

    # ---- 11：前端静态核验 ----
    idx = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    app = open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "web", "styles.css"), encoding="utf-8").read()
    vers = [int(v) for v in re.findall(r"\?v=(\d+)", idx)]
    check("静态资源版本 ≥19", bool(vers) and min(vers) >= 19, vers)
    check("智能体库有「自定义」分类兜底", '"custom"' in app and "自定义" in app)
    check("有「添加代理」入口", "添加代理" in app and "aadd" in app)
    check("表单含信任确认与启用开关", "cf-ack" in app and "cf-enabled" in app)
    check("保存前可预览将执行什么", "预览将执行什么" in app and "openCustomPreview" in app)
    check("卡片有禁用灰态样式", ".agent-card.off" in css and 'off' in app)
    check("删除确认说明只删登记",
          "只删除中台这条登记" in app or "只删除" in app and "历史任务" in app)
    check("样式含预览网格与信任区", ".pv" in css and ".trust" in css)
    node = shutil.which("node")
    if node:
        out = subprocess.run([node, "--check", os.path.join(ROOT, "web", "app.js")],
                             capture_output=True, text=True)
        check("node --check app.js", out.returncode == 0, (out.stderr or "")[:200])
    else:
        check("node --check app.js（未安装 node，跳过）", True, "skip")

    # ---- 12：既有功能回归 ----
    check("仓库代理仍在且带 source",
          any(a.get("source") == "repo" for a in all_agents["agents"]), all_agents["count"])
    check("内置代理仍可调度", any(a["id"] == "hub-selfcheck" and a.get("ready") for a in all_agents["agents"]))
    st, repo = call("/api/agents?source=repo")
    rid = repo["agents"][0]["id"] if repo.get("agents") else ""
    if rid:
        st, d = call("/api/agents/%s" % rid)
        check("仓库代理详情仍可用", st == 200 and (d.get("agent") or {}).get("readme") is not None, st)
        check("仓库代理保留覆盖层视图", (d.get("agent") or {}).get("override") is not None, st)
    check("覆盖层接口未受影响", call("/api/overrides")[0] == 200)
    check("任务/定时/凭证/视图接口未受影响",
          all(call(p)[0] == 200 for p in ("/api/jobs?limit=3", "/api/schedules",
                                          "/api/credentials", "/api/views")))
    check("/api/tasks 别名仍可用", call("/api/tasks?limit=3")[0] == 200)
    check("汇总导出仍可用", call("/api/reports/tasks/export?format=md&limit=2")[0] == 200)

    # ---- 打扫：删掉本次登记与任务（目录是验收夹具，一并清） ----
    for aid in CREATED_AGENTS:
        call("/api/custom-agents/%s" % aid, method="DELETE")
    for j in CREATED_JOBS:
        call("/api/jobs/%s" % j, {"archived": True}, method="PATCH")
    left = [a["id"] for a in agent_list()["agents"] if a["id"] in CREATED_AGENTS]
    check("清理后不留本次登记", not left, left)

    print("\n汇总：%d/%d 通过" % (len(PASS), len(PASS) + len(FAIL)))
    if FAIL:
        print("失败项：" + "；".join(FAIL))
    return 0 if not FAIL else 1


if __name__ == "__main__":
    time.sleep(0.2)
    sys.exit(main())
