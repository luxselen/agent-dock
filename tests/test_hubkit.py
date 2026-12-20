"""hubkit 单元测试：只用标准库 unittest，不联网、不启动子进程。

运行：python -m unittest discover -s tests -p "test_*.py" -v
"""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hubkit import capability, cron, planner, reports, runtime, security, store, views  # noqa: E402


class TestSecurity(unittest.TestCase):
    def test_encrypt_roundtrip(self):
        if not security.platform_supports_encryption():
            self.skipTest("当前平台没有 DPAPI")
        cipher = security.encrypt_secret("sk-test-1234567890")
        self.assertTrue(security.is_encrypted(cipher))
        self.assertTrue(cipher.startswith("dpapi:"))
        self.assertNotIn("sk-test", cipher)
        self.assertEqual(security.decrypt_secret(cipher), "sk-test-1234567890")

    def test_decrypt_garbage_raises(self):
        if not security.platform_supports_encryption():
            self.skipTest("当前平台没有 DPAPI")
        with self.assertRaises(security.SecurityError):
            security.decrypt_secret("dpapi:" + "bm90LWEtcmVhbC1ibG9i")

    def test_encrypt_map_keeps_plaintext_keys(self):
        if not security.platform_supports_encryption():
            self.skipTest("当前平台没有 DPAPI")
        out = security.encrypt_map({"OPENAI_API_KEY": "sk-x-1234567890"})
        self.assertTrue(security.is_encrypted(out["OPENAI_API_KEY"]))
        back = security.decrypt_map(out)
        self.assertEqual(back["OPENAI_API_KEY"], "sk-x-1234567890")

    def test_redact_known_and_pattern(self):
        secrets = ["sk-" + "known-abcdef123456"]
        text = "调用失败 key=" + secrets[0] + " 以及 ghp_" + "a" * 30
        out = security.redact_text(text, secrets)
        self.assertNotIn(secrets[0], out)
        self.assertNotIn("ghp_", out)
        self.assertIn(security.MASK, out)

    def test_build_child_env_whitelist(self):
        meta = {"env_required": ["OPENAI_API_KEY"], "env_optional": ["OPENAI_MODEL"]}
        secrets = {"OPENAI_API_KEY": "sk-1", "OPENAI_MODEL": "gpt-4o",
                   "OTHER_KEY": "nope", "HUB_TOKEN": "t"}
        env = security.build_child_env(meta, secrets, {"PATH": "x", "HUB_TOKEN": "t",
                                                       "AGENT_HUB_SECRET": "s", "RANDOM": "r"})
        self.assertEqual(env.get("OPENAI_API_KEY"), "sk-1")
        self.assertEqual(env.get("OPENAI_MODEL"), "gpt-4o")
        self.assertNotIn("OTHER_KEY", env)
        self.assertNotIn("HUB_TOKEN", env)
        self.assertNotIn("AGENT_HUB_SECRET", env)
        self.assertNotIn("RANDOM", env)
        self.assertEqual(env.get("PATH"), "x")

    def test_test_credential_offline(self):
        self.assertEqual(security.test_credential("OPENAI_API_KEY", "")["error_type"], "empty")
        shape = security.test_credential("OPENAI_API_KEY", "not-a-key")
        self.assertFalse(shape["ok"])
        good = security.test_credential("OPENAI_API_KEY", "sk-" + "a" * 40, probe=False)
        self.assertTrue(good["ok"])
        self.assertEqual(good["error_type"], "ok")


class TestCron(unittest.TestCase):
    def test_valid_and_alias(self):
        self.assertTrue(cron.valid("*/5 * * * *"))
        self.assertTrue(cron.valid("@daily"))
        self.assertFalse(cron.valid("61 * * * *"))
        self.assertFalse(cron.valid("not a cron"))

    def test_next_minutes(self):
        base = time.mktime((2026, 12, 15, 9, 3, 0, 0, 0, -1))
        nxt = cron.cron_next("*/5 * * * *", base)
        self.assertEqual(time.localtime(nxt)[4], 5)

    def test_next_weekday(self):
        # 2026-12-19 是周六，工作日九点应跳到 12-21 周一
        base = time.mktime((2026, 12, 19, 12, 0, 0, 0, 0, -1))
        nxt = cron.cron_next("0 9 * * 1-5", base)
        tm = time.localtime(nxt)
        self.assertEqual((tm[3], tm[4]), (9, 0))
        self.assertIn(tm[6], (0, 1, 2, 3, 4))

    def test_due_respects_lock_and_next(self):
        now = time.mktime((2026, 12, 15, 9, 0, 30, 0, 0, -1))
        row = {"id": "s1", "cron": "0 9 * * *", "enabled": 1, "next_run_at": now - 30,
               "locked_until": now + 60, "catchup": 1}
        self.assertFalse(cron.due(row, now))
        row["locked_until"] = 0
        self.assertTrue(cron.due(row, now))


class TestRuntime(unittest.TestCase):
    def test_port_pool_alloc_release(self):
        pool = runtime.PortPool(9601, 9603)
        p1 = pool.allocate()
        p2 = pool.allocate()
        self.assertNotEqual(p1, p2)
        self.assertEqual(p1, 9601)
        pool.release(p1)
        self.assertEqual(pool.allocate(), 9601)
        pool.release(p2)

    def test_port_pool_exhausted(self):
        pool = runtime.PortPool(9611, 9612)
        p = pool.allocate()
        self.assertIsNotNone(p)
        with self.assertRaises(RuntimeError):
            pool.allocate()
        pool.release(p)

    def test_free_port_is_actually_free(self):
        p = runtime.free_port(9621, 9630)
        self.assertTrue(9621 <= p <= 9630)
        self.assertTrue(runtime.port_open(p) is False)


class TestStore(unittest.TestCase):
    def test_migrate_idempotent_and_columns(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            info1 = store.migrate(db, backup_dir=os.path.join(td, "backup"))
            self.assertEqual(info1["to"], store.SCHEMA_VERSION)
            info2 = store.migrate(db, backup_dir=os.path.join(td, "backup"))
            self.assertEqual(info2["added"], [])
            conn = store.connect(db)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
            for need in ("error_type", "error_message", "cancel_requested", "parent_job_id", "retry_of", "schedule_id"):
                self.assertIn(need, cols)
            scols = {r[1] for r in conn.execute("PRAGMA table_info(schedules)")}
            for need in ("retry_max", "retry_delay_sec", "retry_count", "consecutive_failures", "alerted", "next_run_at"):
                self.assertIn(need, scols)
            stcols = {r[1] for r in conn.execute("PRAGMA table_info(steps)")}
            self.assertIn("artifact_path", stcols)
            self.assertEqual(store.current_version(conn), store.SCHEMA_VERSION)
            self.assertGreaterEqual(store.SCHEMA_VERSION, 11)
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0].lower()
            self.assertEqual(mode, "wal")
            conn.execute("INSERT INTO job_events(job_id, at, kind, message) VALUES('j','t','x','y')")
            conn.commit()
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM job_events").fetchone()[0], 1)
            conn.close()

    def test_v7_pin_archive_columns_and_indexes(self):
        """v7：pinned / pinned_at / archived_at 三列 + 两个索引，老库补列后建索引。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            store.migrate(db, backup_dir=os.path.join(td, "backup"))
            conn = store.connect(db)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
            for need in ("pinned", "pinned_at", "archived_at"):
                self.assertIn(need, cols)
            idx = {r[1] for r in conn.execute("PRAGMA index_list(jobs)")}
            self.assertIn("idx_jobs_pinned", idx)
            self.assertIn("idx_jobs_archived", idx)
            # 默认值必须是非空 0，老代码 INSERT 不带该列也能跑
            conn.execute("INSERT INTO jobs(id,name,status,created_at) VALUES('j1','n','queued',1)")
            conn.commit()
            self.assertEqual(conn.execute("SELECT pinned FROM jobs WHERE id='j1'").fetchone()[0], 0)
            self.assertIsNone(conn.execute("SELECT archived_at FROM jobs WHERE id='j1'").fetchone()[0])
            conn.close()

    def test_v6_to_v10_upgrade_keeps_rows(self):
        """模拟老库：先建 v6 结构再迁移，既有任务不能丢，且要留 pre-v10 备份。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            backup = os.path.join(td, "backup")
            conn = store.connect(db)
            conn.executescript("""
                CREATE TABLE jobs(id TEXT PRIMARY KEY, name TEXT, status TEXT, priority INTEGER,
                                  created_at REAL, started_at REAL, ended_at REAL, prompt TEXT,
                                  timeout INTEGER, error TEXT, created_by TEXT);
                CREATE TABLE schema_version(version INTEGER PRIMARY KEY, applied_at REAL);
                INSERT INTO schema_version(version, applied_at) VALUES(6, 1);
                INSERT INTO jobs(id,name,status,created_at) VALUES('old1','老任务','success',10);
            """)
            conn.commit()
            conn.close()
            info = store.migrate(db, backup_dir=backup)
            self.assertEqual(info["from"], 6)
            self.assertEqual(info["to"], store.SCHEMA_VERSION)
            self.assertIn("jobs.pinned", info["added"])
            self.assertTrue(os.path.isdir(backup))
            self.assertTrue(any("pre-v%d" % store.SCHEMA_VERSION in f for f in os.listdir(backup)), os.listdir(backup))
            conn = store.connect(db)
            row = conn.execute("SELECT name, pinned, archived_at FROM jobs WHERE id='old1'").fetchone()
            self.assertEqual(row[0], "老任务")
            self.assertEqual(row[1], 0)
            self.assertIsNone(row[2])
            conn.close()
            # 再跑一次：幂等、不再备份
            again = store.migrate(db, backup_dir=backup)
            self.assertEqual(again["added"], [])
            self.assertEqual(again["backups"], [])


class TestReports(unittest.TestCase):
    """用真实 SQLite（临时库）验证 reports，避免替身与真实 SQL 语义漂移。"""

    def _q(self, td):
        db = os.path.join(td, "hub.db")
        store.migrate(db, backup_dir=os.path.join(td, "backup"))
        conn = store.connect(db)
        conn.execute("INSERT INTO jobs(id,name,status,created_at,started_at,ended_at,error_type,error)"
                     " VALUES('a1','链式验收','success',1765000000,1765000001,1765000005,NULL,NULL)")
        conn.execute("INSERT INTO jobs(id,name,status,created_at,started_at,ended_at,error_type,error)"
                     " VALUES('b2','失败验收','failed',1765000100,1765000101,1765000160,"
                     "'missing_package','缺包：openai')")
        conn.execute("INSERT INTO steps(job_id,idx,agent_id,agent_name,status,exit_code,artifact_path,output)"
                     " VALUES('a1',0,'hub-selfcheck','中台自检代理','success',0,"
                     "'data/runs/a1/step-1.md','ok')")
        conn.execute("INSERT INTO steps(job_id,idx,agent_id,agent_name,status,exit_code,output)"
                     " VALUES('b2',0,'rag-x','RAG 代理','failed',1,'boom')")
        conn.commit()

        def q(sql, args=()):
            return conn.execute(sql, args).fetchall()

        self.addCleanup(conn.close)
        return q

    def test_list_tasks_and_artifacts(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            res = reports.list_tasks(self._q(td), limit=10)
        self.assertEqual(len(res), 2)
        first = [r for r in res if r["id"] == "a1"][0]
        self.assertEqual(first["artifacts"], ["data/runs/a1/step-1.md"])
        self.assertEqual(first["steps"][0]["status"], "success")
        self.assertEqual(first["duration"], 4.0)

    def test_summary_and_filters(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            q = self._q(td)
            s = reports.summary(q)
            only = reports.list_tasks(q, status="failed")
        self.assertEqual(s["total"], 2)
        self.assertEqual(s["success"], 1)
        self.assertEqual(s["failed"], 1)
        self.assertEqual(s["success_rate"], 50.0)
        self.assertEqual(s["by_error_type"][0]["error_type"], "missing_package")
        self.assertEqual(len(only), 1)
        self.assertEqual(only[0]["id"], "b2")

    def test_markdown_structure(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            q = self._q(td)
            md = reports.tasks_markdown(reports.list_tasks(q, limit=10), {"status": "all"})
        self.assertIn("# 任务汇总报告", md)
        self.assertIn("## 二、逐任务明细", md)
        self.assertIn("| 步骤 |", md)
        self.assertIn("链式验收", md)
        self.assertIn("data/runs/a1/step-1.md", md)
        self.assertIn("missing_package", md)

    def test_write_artifact(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            p = reports.write_artifact(td, "j1", 1, "长文本" * 2000, title="自检")
            self.assertTrue(os.path.isfile(p))
            self.assertIn("step-2.md", p)
            with open(p, encoding="utf-8") as fh:
                body = fh.read()
            self.assertIn("长文本", body)
            self.assertIn("j1", body)
            self.assertEqual(reports.write_artifact(td, "j1", 2, ""), "")


class TestSchemaV10(unittest.TestCase):
    def test_version_and_new_tables(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            out = store.migrate(db, backup_dir=os.path.join(td, "backup"))
            self.assertGreaterEqual(store.SCHEMA_VERSION, 11)
            self.assertEqual(out["to"], store.SCHEMA_VERSION)
            conn = store.connect(db)
            names = {r[0] if not isinstance(r, dict) else r["name"]
                     for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"requirements", "plans", "views", "view_snapshots", "decision_events",
                             "custom_agents", "model_profiles", "credential_defs",
                             "planner_call_log"} <= names)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
            self.assertTrue({"plan_id", "pinned", "pinned_at", "archived_at"} <= cols)
            scols = {r[1] for r in conn.execute("PRAGMA table_info(steps)")}
            self.assertIn("role_id", scols)
            conn.close()
            again = store.migrate(db, backup_dir=os.path.join(td, "backup"))
            self.assertEqual(again["from"], store.SCHEMA_VERSION)
            self.assertEqual(again["added"], [])

    def test_v9_model_profiles_and_cred_defs(self):
        """v9：model_profiles / credential_defs 全字段 + 两个索引；默认值要能直接用。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            store.migrate(db, backup_dir=os.path.join(td, "backup"))
            conn = store.connect(db)
            pcols = {r[1] for r in conn.execute("PRAGMA table_info(model_profiles)")}
            need = {"id", "name", "provider", "base_url", "model", "credential_env", "timeout_sec",
                    "temperature", "max_tokens", "rate_limit_per_hour", "enabled", "is_default",
                    "created_at", "updated_at"}
            self.assertTrue(need <= pcols, need - pcols)
            pidx = {r[1] for r in conn.execute("PRAGMA index_list(model_profiles)")}
            self.assertIn("idx_model_profiles_default", pidx)
            self.assertIn("idx_model_profiles_enabled", pidx)
            ccols = {r[1] for r in conn.execute("PRAGMA table_info(credential_defs)")}
            self.assertTrue({"name", "kind", "agents_json", "note", "is_custom",
                             "created_at", "updated_at"} <= ccols, ccols)
            conn.execute("INSERT INTO model_profiles(id,name,provider,base_url,model,created_at,updated_at)"
                         " VALUES('p1','x','openai_compatible','https://a/v1','m','t','t')")
            conn.execute("INSERT INTO credential_defs(name,kind,created_at,updated_at)"
                         " VALUES('MY_KEY','required','t','t')")
            conn.commit()
            row = conn.execute("SELECT timeout_sec, temperature, enabled, is_default"
                               " FROM model_profiles WHERE id='p1'").fetchone()
            self.assertEqual(row[0], 30)
            self.assertAlmostEqual(row[1], 0.2)
            self.assertEqual(row[2], 1)
            self.assertEqual(row[3], 0)
            crow = conn.execute("SELECT kind, is_custom, note, agents_json FROM credential_defs WHERE name='MY_KEY'").fetchone()
            self.assertEqual(crow[0], "required")
            self.assertEqual(crow[1], 1)
            self.assertEqual(crow[2], "")
            self.assertEqual(crow[3], "[]")
            conn.close()

    def test_v10_planner_call_log(self):
        """v10：规划限流计数表 + (profile_id, at) 索引；不存提示词与响应体。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            store.migrate(db, backup_dir=os.path.join(td, "backup"))
            conn = store.connect(db)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(planner_call_log)")}
            self.assertEqual(cols, {"id", "profile_id", "at", "ok", "error_type"}, cols)
            idx = {r[1] for r in conn.execute("PRAGMA index_list(planner_call_log)")}
            self.assertIn("idx_planner_calls_window", idx)
            conn.execute("INSERT INTO planner_call_log(profile_id,at,ok,error_type) VALUES('p1',100,1,'')")
            conn.commit()
            row = conn.execute("SELECT profile_id, ok, error_type FROM planner_call_log").fetchone()
            self.assertEqual(tuple(row), ("p1", 1, ""))
            conn.close()

    def test_migration_makes_backup(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            bdir = os.path.join(td, "backup")
            store.migrate(db, backup_dir=bdir)
            conn = store.connect(db)
            conn.execute("DELETE FROM schema_version")     # 冒充老库
            conn.commit()
            conn.close()
            out = store.migrate(db, backup_dir=bdir)
            self.assertEqual(out["from"], 0)
            files = os.listdir(bdir)
            self.assertTrue(any("pre-v%d" % store.SCHEMA_VERSION in f for f in files), files)

    def test_v11_env_tasks(self):
        """v11：env_tasks 表 + 三个索引；jobs 增加 env_task_id / retry_env_task。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            store.migrate(db, backup_dir=os.path.join(td, "backup"))
            conn = store.connect(db)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(env_tasks)")}
            need = {"id", "agent_id", "status", "stage", "progress_current", "progress_total", "log_path",
                    "pid", "error_type", "error_message", "created_by", "created_at", "started_at",
                    "finished_at", "retry_of", "batch_id"}
            self.assertTrue(need <= cols, need - cols)
            idx = {r[1] for r in conn.execute("PRAGMA index_list(env_tasks)")}
            self.assertTrue({"idx_env_tasks_agent", "idx_env_tasks_status", "idx_env_tasks_created"} <= idx, idx)
            jcols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
            self.assertTrue({"env_task_id", "retry_env_task"} <= jcols, jcols)
            conn.execute("INSERT INTO env_tasks(id,agent_id,status,stage,created_at) VALUES('t1','a1','queued','queued',1)")
            conn.commit()
            row = conn.execute("SELECT status, stage, progress_current, progress_total FROM env_tasks WHERE id='t1'").fetchone()
            self.assertEqual(tuple(row), ("queued", "queued", 0, 0))
            conn.close()

    def test_v8_custom_agents_schema_and_index(self):
        """v8：custom_agents 全字段 + enabled 索引；默认值必须能直接用。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = os.path.join(td, "hub.db")
            store.migrate(db, backup_dir=os.path.join(td, "backup"))
            conn = store.connect(db)
            cols = {r[1] for r in conn.execute("PRAGMA table_info(custom_agents)")}
            need = {"id", "name", "description_zh", "tags_json", "category", "root_dir", "entry",
                    "kind", "env_required_json", "env_optional_json", "timeout_sec", "unattended",
                    "side_effect", "enabled", "acknowledged", "notes", "created_at", "updated_at"}
            self.assertTrue(need <= cols, need - cols)
            idx = {r[1] for r in conn.execute("PRAGMA index_list(custom_agents)")}
            self.assertIn("idx_custom_agents_enabled", idx)
            conn.execute("INSERT INTO custom_agents(id,name,root_dir,entry,kind,created_at,updated_at)"
                         " VALUES('custom-x','x','r','e.py','script','2026-01-01T00:00:00','2026-01-01T00:00:00')")
            conn.commit()
            row = conn.execute("SELECT enabled, acknowledged, timeout_sec, unattended, side_effect"
                               " FROM custom_agents WHERE id='custom-x'").fetchone()
            self.assertEqual(row[0], 1)     # enabled 默认开着，但没有 acknowledged 仍不可调度
            self.assertEqual(row[1], 0)
            self.assertEqual(row[2], 300)
            self.assertEqual(row[3], 0)
            self.assertEqual(row[4], "local_write")
            conn.close()


class TestPinnedProtection(unittest.TestCase):
    """保留任务必须受保护：清理句柄与运行目录轮转都不能碰它。"""

    def test_cleanup_skips_protected_handle(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            rt_dir = os.path.join(td, "runtime")
            os.makedirs(rt_dir)
            # 假句柄：进程早已不存在，只验证“保留任务不删句柄、不释放端口”
            with open(os.path.join(rt_dir, "keep.json"), "w", encoding="utf-8") as fh:
                json.dump({"job_id": "keep1", "pid": 0, "port": 0}, fh)
            with open(os.path.join(rt_dir, "drop.json"), "w", encoding="utf-8") as fh:
                json.dump({"job_id": "drop1", "pid": 0, "port": 0}, fh)
            out = runtime.cleanup_orphans(rt_dir, pool=runtime.PortPool(9701, 9702),
                                          protected={"keep1"})
            self.assertEqual([x["job"] for x in out["protected"]], ["keep1"])
            self.assertTrue(os.path.isfile(os.path.join(rt_dir, "keep.json")))
            self.assertFalse(os.path.isfile(os.path.join(rt_dir, "drop.json")))

    def test_prune_runs_never_touches_pinned(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            runs = os.path.join(td, "runs")
            for jid in ("keep1", "old1"):
                os.makedirs(os.path.join(runs, jid))
                os.utime(os.path.join(runs, jid), (time.time() - 90 * 86400,) * 2)
            out = runtime.prune_runs(runs, protected={"keep1"}, max_age_days=30)
            self.assertTrue(os.path.isdir(os.path.join(runs, "keep1")))
            self.assertTrue(os.path.isdir(os.path.join(runs, "old1")), "dry-run 不该删盘")
            self.assertEqual([c["job"] for c in out["candidates"]], ["old1"])
            self.assertEqual(out["skipped"], ["keep1"])
            # 真正删除时也只删非保留的
            out2 = runtime.prune_runs(runs, protected={"keep1"}, max_age_days=30, dry_run=False)
            self.assertEqual(out2["deleted"], ["old1"])
            self.assertTrue(os.path.isdir(os.path.join(runs, "keep1")))
            self.assertFalse(os.path.isdir(os.path.join(runs, "old1")))

    def test_prune_keeps_fresh_runs(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            runs = os.path.join(td, "runs")
            os.makedirs(os.path.join(runs, "fresh"))
            out = runtime.prune_runs(runs, max_age_days=30, dry_run=False)
            self.assertEqual(out["candidates"], [])
            self.assertTrue(os.path.isdir(os.path.join(runs, "fresh")))


class TestPlanner(unittest.TestCase):
    def _card(self, **kw):
        base = {"agent_class": "script", "runtime_kind": "streamlit", "unattended": True,
                "interactive": False, "side_effect": "read_only", "required_credentials": [],
                "timeout_default_sec": 900, "common_failures": [], "success_rate": 0.8}
        base.update(kw)
        return base

    def _plan(self, steps, **kw):
        plan = {"schema_version": 1, "requirement_summary": "x", "confidence": 0.7,
                "roles": [{"role_id": "r1", "name": "执行", "credentials": []}],
                "steps": steps, "risks": [], "notes": ""}
        plan.update(kw)
        return plan

    def _step(self, sid=1, aid="a1", **kw):
        st = {"step_id": sid, "role_id": "r1", "agent_id": aid, "prompt": "做事",
              "depends_on": [], "human_confirm": True, "handoff": "text",
              "timeout_sec": 600, "failure_policy": "human"}
        st.update(kw)
        return st

    def test_extract_json_tolerates_fence(self):
        raw = '好的：\n```json\n{"a": 1}\n```\n以上。'
        self.assertEqual(planner.extract_json(raw), {"a": 1})
        self.assertEqual(planner.extract_json('{"b": {"c": 2}} 尾巴'), {"b": {"c": 2}})
        self.assertIsNone(planner.extract_json("没有 JSON"))

    def test_extract_json_fenced_object(self):
        raw = '```json\n{"a": 1, "nested": {"b": 2}}\n```'
        self.assertEqual(planner.extract_json(raw), {"a": 1, "nested": {"b": 2}})

    def test_extract_json_surrounded_by_prose(self):
        raw = '先说明一下：\n{"a": 1, "nested": {"b": 2}}\n以上是计划。'
        self.assertEqual(planner.extract_json(raw), {"a": 1, "nested": {"b": 2}})

    def test_extract_json_non_json(self):
        self.assertIsNone(planner.extract_json("抱歉，我无法生成计划。"))
        self.assertIsNone(planner.extract_json('{"unfinished": '))

    def test_call_model_reports_truncation(self):
        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps({
                    "choices": [{
                        "message": {"content": '{"requirement_summary": "x"'},
                        "finish_reason": "length",
                    }]
                }).encode("utf-8")

        cfg = {"enabled": True, "provider": "openai_compatible",
               "endpoint": "https://example.invalid/v1/chat/completions",
               "model": "deepseek-flash", "max_tokens": 1600, "timeout": 5}
        with mock.patch.object(planner.urllib.request, "urlopen", return_value=FakeResp()), \
                mock.patch.object(planner, "_log_bad_plan_raw") as logged:
            out = planner.call_model(cfg, "需求", [], "sk-test-1234567890")
        self.assertFalse(out["ok"])
        self.assertEqual(out["error_type"], "bad_plan")
        self.assertIn("截断", out["message"])
        self.assertEqual(out["finish_reason"], "length")
        self.assertTrue(logged.called)

    def test_rule_plan_is_low_confidence(self):
        cands = [{"agent_id": "a1", "agent_name": "A", "reason": "x", "confidence": 0.4}]
        plan = planner.rule_plan("随便做点事", cands)
        self.assertEqual(plan["steps"][0]["human_confirm"], True)
        self.assertLess(plan["confidence"], 0.5)
        self.assertTrue(any(r["type"] == "low_confidence" for r in plan["risks"]))

    def test_validate_rejects_fabricated_and_too_many(self):
        agents = {"a1": {"id": "a1"}, "a2": {"id": "a2"}}
        cards = {"a1": self._card(), "a2": self._card()}
        ok = planner.validate(self._plan([self._step()]), agents, cards, {"a1"}, set())
        self.assertTrue(ok["ok"], ok["errors"])
        bad = planner.validate(self._plan([self._step(aid="ghost")]), agents, cards, {"a1"}, set())
        self.assertFalse(bad["ok"])
        many = planner.validate(self._plan([self._step(sid=i + 1) for i in range(7)]),
                                agents, cards, {"a1"}, set())
        self.assertFalse(many["ok"])
        outside = planner.validate(self._plan([self._step()]), agents, cards, {"a2"}, set())
        self.assertFalse(outside["ok"])

    def test_validate_credential_subset_and_interactive(self):
        agents = {"a1": {"id": "a1"}}
        card = self._card(interactive=True, required_credentials=["OPENAI_API_KEY"])
        plan = self._plan([self._step(human_confirm=False)],
                          roles=[{"role_id": "r1", "name": "执行", "credentials": ["SECRET_X"]}])
        res = planner.validate(plan, agents, {"a1": card}, {"a1"}, set())
        self.assertFalse(res["ok"])
        plan2 = self._plan([self._step(human_confirm=False)],
                           roles=[{"role_id": "r1", "name": "执行", "credentials": ["OPENAI_API_KEY"]}])
        res2 = planner.validate(plan2, agents, {"a1": card}, {"a1"}, set())
        self.assertFalse(res2["ok"])
        self.assertTrue(any("确认" in w or "交互" in w for w in res2["warnings"] + res2["errors"]))

    def test_validate_blocks_plaintext_secret(self):
        agents = {"a1": {"id": "a1"}}
        plan = self._plan([self._step(prompt="用 sk-" + "abcdef1234567890abcdef" + " 调用")])
        res = planner.validate(plan, agents, {"a1": self._card()}, {"a1"}, set())
        self.assertFalse(res["ok"])

    def test_depth_ok(self):
        self.assertTrue(planner.depth_ok(self._plan([self._step(1), self._step(2, depends_on=[1])]))[0])
        self.assertFalse(planner.depth_ok(self._plan([self._step(1, depends_on=[2]), self._step(2)]))[0])
        self.assertFalse(planner.depth_ok(self._plan([self._step(1, depends_on=[9])]))[0])

    def test_validate_none_timeout_falls_back_and_depth_guard(self):
        """模型返回 timeout_sec=null 时回退全局默认，不能因 None 比较崩溃。"""
        agents = {"a1": {"id": "a1"}}
        plan = self._plan([self._step(timeout_sec=None)], confidence=None)
        res = planner.validate(plan, agents, {"a1": self._card()}, {"a1"}, set(),
                               default_timeout=900)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(plan["steps"][0]["timeout_sec"], 900)
        self.assertTrue(any("回退默认 900" in w for w in res["warnings"]))

    def test_normalize_step_refs_for_model_plan(self):
        """v2.0.1：模型返回 s1/s2 与 ['s1'] 时归一化为整数，计划可校验可执行。"""
        agents = {"a1": {"id": "a1"}, "a2": {"id": "a2"}}
        steps = [
            self._step(sid="s1", aid="a1", timeout_sec=None),
            self._step(sid="s2", aid="a2", depends_on=["s1"], timeout_sec=None),
        ]
        plan = self._plan(steps, confidence=None)
        planner.normalize_plan(plan, 900)
        self.assertEqual([s["step_id"] for s in plan["steps"]], [1, 2])
        self.assertEqual(plan["steps"][1]["depends_on"], [1])
        self.assertEqual([s["timeout_sec"] for s in plan["steps"]], [900, 900])
        self.assertEqual(plan["confidence"], 0.0)
        res = planner.validate(plan, agents, {"a1": self._card(), "a2": self._card()},
                               {"a1", "a2"}, set(), default_timeout=900)
        self.assertTrue(res["ok"], res["errors"])
        self.assertTrue(planner.depth_ok(plan)[0])

    def test_normalize_keeps_invalid_and_duplicate_errors(self):
        """非法/重复 step_id 不能被静默改好，仍应校验失败。"""
        agents = {"a1": {"id": "a1"}}
        bad = self._plan([self._step(sid="foo"), self._step(sid="")])
        planner.normalize_plan(bad, 900)
        self.assertEqual([s["step_id"] for s in bad["steps"]], ["foo", ""])
        res = planner.validate(bad, agents, {"a1": self._card()}, {"a1"}, set())
        self.assertFalse(res["ok"])
        self.assertTrue(any("step_id" in e for e in res["errors"]), res["errors"])
        dup = self._plan([self._step(sid="s1"), self._step(sid=1)])
        planner.normalize_plan(dup, 900)
        res2 = planner.validate(dup, agents, {"a1": self._card()}, {"a1"}, set())
        self.assertFalse(res2["ok"])
        self.assertTrue(any("重复" in e for e in res2["errors"]), res2["errors"])

    def test_plan_risks_surfaces_service_prerequisite_notes(self):
        cards = {"rag": self._card(risk_notes=["需本地 Qdrant(6333)、Ollama(11434)"],
                                   required_services=[{"name": "Qdrant", "port": 6333}])}
        risks = planner.plan_risks(cards, [{"agent_id": "rag"}], set())
        hit = [r for r in risks if r["type"] == "service_prerequisite"]
        self.assertTrue(hit)
        self.assertIn("Qdrant", hit[0]["detail"])
        bad = self._plan([self._step(sid=None, depends_on=[None])])
        ok, msg = planner.depth_ok(bad)
        self.assertFalse(ok)
        self.assertIn("step_id", msg)

    def test_plan_risks_types(self):
        cards = {"a1": self._card(interactive=True, unattended=False, side_effect="external_api",
                                  required_credentials=["OPENAI_API_KEY"], common_failures=["timeout"])}
        types = {r["type"] for r in planner.plan_risks(cards, [{"step_id": 1, "agent_id": "a1"}], set())}
        self.assertEqual(types, {"missing_credential", "interactive", "low_confidence",
                                 "side_effect", "missing_package"})
        have = {"OPENAI_API_KEY"}
        types2 = {r["type"] for r in planner.plan_risks(cards, [{"step_id": 1, "agent_id": "a1"}], have)}
        self.assertNotIn("missing_credential", types2)


class TestCapability(unittest.TestCase):
    def test_build_card_shape_and_side_effect(self):
        agent = {"id": "x1", "name": "X 代理", "category": "rag", "entry": "agent.py",
                 "kind": "streamlit", "env_required": ["OPENAI_API_KEY"], "tags": ["rag"],
                 "description": "调用 openai 做 RAG 检索"}
        card = capability.build_card(agent, None, {}, True, False)
        self.assertEqual(card["agent_id"], "x1")
        self.assertEqual(card["runtime_kind"], "streamlit")
        self.assertIn(card["side_effect"], ("external_api", "read_only", "write_local"))
        self.assertEqual(card["required_credentials"], ["OPENAI_API_KEY"])
        self.assertGreater(card["timeout_default_sec"], 0)
        self.assertIsInstance(card["view_capable"], bool)

    def test_recall_skips_builtin_and_ranks_keywords(self):
        agents = {
            "rag-a": {"id": "rag-a", "name": "RAG 检索代理", "description": "做 RAG 检索质量评估",
                      "category": "rag", "kind": "streamlit", "tags": ["检索"]},
            "builtin-stats": {"id": "builtin-stats", "name": "统计", "kind": "builtin",
                              "description": "统计视图", "category": "builtin"},
        }
        cards = [capability.build_card(agents["rag-a"], None, {}, True, True),
                 capability.build_card(agents["builtin-stats"], None, {}, True, True)]
        res = capability.recall(cards, "做一次 RAG 检索质量评估")
        ids = [r["agent_id"] for r in res]
        self.assertIn("rag-a", ids)
        self.assertNotIn("builtin-stats", ids)
        top = res[0]
        self.assertIn("reason", top)
        self.assertGreaterEqual(top["confidence"], 0)
        self.assertLessEqual(len(res), 20)


class TestViews(unittest.TestCase):
    def test_default_views_are_valid(self):
        self.assertGreaterEqual(len(views.DEFAULT_VIEWS), 8)
        for v in views.DEFAULT_VIEWS:
            res = views.validate_view(v)
            self.assertEqual(res["view_id"], v["view_id"])
            self.assertIn(res["data_source"], views.DATA_SOURCES)
            self.assertEqual(res["permissions"]["scope"], "read_only")

    def test_rejects_bad_contract(self):
        bad_cases = [
            {"view_id": "Bad ID", "type": "metric_card", "title": "t",
             "data_source": "report_summary"},
            {"view_id": "x1", "type": "html", "title": "t", "data_source": "report_summary"},
            {"view_id": "x2", "type": "metric_card", "title": "t", "data_source": "raw_sql"},
            {"view_id": "x3", "type": "table", "title": "", "data_source": "tasks"},
            {"view_id": "x4", "type": "table", "title": "t", "data_source": "tasks",
             "query": {"sql": "SELECT 1"}},
            {"view_id": "", "type": "table", "title": "t", "data_source": "tasks"},
        ]
        for case in bad_cases:
            with self.assertRaises(ValueError, msg=str(case)):
                views.validate_view(case)

    def test_safe_id(self):
        self.assertTrue(views.SAFE_ID.match("task_summary_metrics"))
        for bad in ("A B", "a", "x" * 41, "a-b", ""):
            self.assertFalse(views.SAFE_ID.match(bad), bad)


class TestPackageMeta(unittest.TestCase):
    """P6-5/P6-6：包版本与模块清单要和真实文件对齐，死常量不再回来。"""

    def test_version_matches_service(self):
        import hubkit
        self.assertGreaterEqual(tuple(int(x) for x in hubkit.__version__.split(".")), (1, 5, 5))
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "registry.py"), encoding="utf-8") as fh:
            reg_src = fh.read()
        with open(os.path.join(root, "hub.py"), encoding="utf-8") as fh:
            hub_src = fh.read()
        self.assertIn("AGENT_HUB_REGISTRY_ROOT", reg_src)
        self.assertIn("AGENT_HUB_PROMPT_LIB", hub_src)
        self.assertNotRegex(reg_src, r"DEFAULT_ROOT\s*=\s*r?[\"'][A-Za-z]:[\\/]")
        self.assertNotRegex(hub_src, r"PROMPT_LIB_DIR\s*=\s*r?[\"'][A-Za-z]:[\\/]")

    def test_all_lists_every_module(self):
        import hubkit
        here = os.path.dirname(os.path.abspath(hubkit.__file__))
        files = {f[:-3] for f in os.listdir(here)
                 if f.endswith(".py") and f not in ("__init__.py",)}
        self.assertEqual(set(hubkit.__all__), files)
        for name in hubkit.__all__:
            self.assertIsNotNone(__import__("hubkit.%s" % name, fromlist=["*"]), name)

    def test_artifact_min_removed(self):
        self.assertFalse(hasattr(reports, "ARTIFACT_MIN"))
        with open(os.path.abspath(reports.__file__), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("ARTIFACT_MIN", src)

    def test_short_output_also_written(self):
        """删除阈值后行为不变：有输出就落 step-N.md，空输出不落。"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            p = reports.write_artifact(td, "j2", 0, "短输出", title="自检")
            self.assertTrue(os.path.isfile(p))
            with open(p, encoding="utf-8") as fh:
                self.assertIn("短输出", fh.read())
            self.assertEqual(reports.write_artifact(td, "j2", 1, ""), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
