# -*- coding: utf-8 -*-
"""运行时层：端口池、进程拉起、探活、进程树停止、残留句柄清理。

P0 要点：
* 端口分配加进程内锁 + bind 探测，避免两个 worker 同时探到同一个端口；
* 启动失败回滚端口与进程；
* 停止必须是「杀进程树」，Windows 用 taskkill /T /F；
* 启动时扫描 data/runtime/*.json 清理上次异常退出留下的孤儿。
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
import uuid

RUNTIME_DIR_NAME = "runtime"


class PortPool:
    """带进程内锁的端口池。分配即占位，释放即归还。"""

    def __init__(self, start: int = 8601, end: int = 8999):
        self.start = start
        self.end = end
        self._lock = threading.RLock()
        self._busy: dict[int, str] = {}

    def _bindable(self, port: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                # Windows 上 SO_REUSEADDR 会允许「抢占」已被监听的端口，
                # 探测就会假阳性；必须用独占标志，bind 失败才代表真的被占用。
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return True
            except OSError:
                return False

    def allocate(self, owner: str = "") -> int:
        with self._lock:
            for port in range(self.start, self.end):
                if port in self._busy:
                    continue
                if not self._bindable(port):
                    continue
                self._busy[port] = owner or uuid.uuid4().hex[:8]
                return port
        raise RuntimeError("端口池 %d-%d 已耗尽" % (self.start, self.end - 1))

    def release(self, port: int) -> None:
        with self._lock:
            self._busy.pop(int(port), None)

    def in_use(self) -> dict:
        with self._lock:
            return dict(self._busy)

    def reserve_external(self, port: int, owner: str = "") -> None:
        with self._lock:
            self._busy[int(port)] = owner or "external"


POOL = PortPool()


def free_port(start: int = 8601, end: int = 8999) -> int:
    """兼容老接口：等价于分配一个端口（已占位，需要 release）。"""
    POOL.start, POOL.end = start, end
    return POOL.allocate()


def port_open(port: int, timeout: float = 0.4) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex(("127.0.0.1", int(port))) == 0


# --------------------------------------------------------------------------- #
# 进程
# --------------------------------------------------------------------------- #
def spawn(cmd: list[str], cwd: str, env: dict, log_path: str, append: bool = False):
    """在独立进程组里拉起子进程，stdout/stderr 合并，返回 (proc, log_file, lock)。"""
    log_file = open(log_path, "a" if append else "w", encoding="utf-8")
    creation = 0
    if os.name == "nt":
        creation = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        stdin=subprocess.PIPE, creationflags=creation,
    )
    return proc, log_file, threading.Lock()


def alive(proc) -> bool:
    try:
        return proc is not None and proc.poll() is None
    except Exception:
        return False


def kill_tree(proc, pid: int | None = None, wait: float = 6.0) -> dict:
    """杀整个进程树，返回 {killed, pid, method, error}。"""
    pid = pid or (getattr(proc, "pid", None) if proc is not None else None)
    if proc is not None and proc.poll() is not None:
        return {"killed": False, "pid": pid, "method": "already-exited", "error": None}
    if not pid:
        return {"killed": False, "pid": None, "method": "no-pid", "error": None}
    method, err = "", None
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=15)
            method = "taskkill /T /F"
        else:
            try:
                os.killpg(os.getpgid(pid), 15)
            except OSError:
                proc.terminate()
            method = "killpg SIGTERM"
    except Exception as exc:
        err = str(exc)
    if proc is not None:
        try:
            proc.wait(timeout=wait)
        except Exception:
            try:
                proc.kill()
                method += "+kill"
            except Exception:
                pass
    return {"killed": True, "pid": pid, "method": method, "error": err}


def probe(url: str, timeout: float = 3.0) -> dict:
    """探活：端口能连上就认为就绪（不要求 200，streamlit 会重定向）。"""
    from urllib.parse import urlparse
    u = urlparse(url)
    port = u.port or 80
    t0 = time.time()
    ok = port_open(port, timeout=timeout)
    return {"ok": ok, "port": port, "elapsed": round(time.time() - t0, 3)}


# --------------------------------------------------------------------------- #
# 运行中句柄（用于异常退出后的孤儿清理）
# --------------------------------------------------------------------------- #
def handle_path(runtime_dir: str, job_id: str, idx: int) -> str:
    return os.path.join(runtime_dir, "%s-%s.json" % ((job_id or "job")[:16], idx))


def write_handle(runtime_dir: str, job_id: str, idx: int, data: dict) -> str:
    os.makedirs(runtime_dir, exist_ok=True)
    path = handle_path(runtime_dir, job_id, idx)
    payload = dict(data)
    payload.update({"job_id": job_id, "idx": idx, "written_at": time.time()})
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    os.replace(tmp, path)
    return path


def clear_handle(runtime_dir: str, job_id: str, idx: int) -> None:
    try:
        os.remove(handle_path(runtime_dir, job_id, idx))
    except OSError:
        pass


def _pid_running(pid: int) -> bool:
    if not pid:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"],
                             capture_output=True, text=True,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        return str(pid) in (out.stdout or "")
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def cleanup_orphans(runtime_dir: str, pool: PortPool | None = None,
                    protected: set | None = None) -> dict:
    """扫描残留句柄：kill 还活着的进程，释放端口，删掉句柄文件。

    `protected` 里的任务（已保留的任务）不动进程、不删句柄，
    只为「保留的任务必须受保护」留出明确出口。
    """
    pool = pool or POOL
    protected = protected or set()
    killed, released, kept, errors, protected_kept = [], [], [], [], []
    if not os.path.isdir(runtime_dir):
        return {"killed": killed, "released": released, "kept": kept, "errors": errors,
                "protected": protected_kept}
    for name in sorted(os.listdir(runtime_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(runtime_dir, name)
        try:
            with open(path, encoding="utf-8") as fh:
                h = json.load(fh)
        except (OSError, ValueError):
            try:
                os.remove(path)
            except OSError:
                pass
            continue
        jid = str(h.get("job_id") or "")
        pid, port = int(h.get("pid") or 0), int(h.get("port") or 0)
        if jid and jid in protected:
            protected_kept.append({"job": jid, "pid": pid, "port": port})
            continue
        try:
            if pid and _pid_running(pid):
                res = kill_tree(None, pid=pid, wait=3)
                killed.append({"pid": pid, "job": h.get("job_id"), "method": res.get("method")})
            else:
                kept.append({"pid": pid, "job": h.get("job_id")})
        except Exception as exc:
            errors.append({"pid": pid, "error": str(exc)})
        if port:
            pool.release(port)
            released.append(port)
        try:
            os.remove(path)
        except OSError:
            pass
    return {"killed": killed, "released": released, "kept": kept, "errors": errors,
            "protected": protected_kept}


def prune_runs(run_dir: str, protected: set | None = None, max_age_days: int = 30,
               dry_run: bool = True) -> dict:
    """清理过期的运行目录（`data/runs/<job_id>/`）。

    * 保留（pinned）任务的目录永远不删，也不进候选；
    * 默认 dry_run：只算候选，不动盘，避免误删；
    * 运行时正在跑的任务由调用方从 protected 里补进来。
    """
    protected = protected or set()
    now = time.time()
    cutoff = now - max(1, int(max_age_days)) * 86400
    candidates, deleted, skipped = [], [], []
    if not os.path.isdir(run_dir):
        return {"candidates": candidates, "deleted": deleted, "protected": sorted(protected),
                "dry_run": bool(dry_run)}
    for name in sorted(os.listdir(run_dir)):
        full = os.path.join(run_dir, name)
        if not os.path.isdir(full):
            continue
        try:
            mtime = os.path.getmtime(full)
        except OSError:
            continue
        if name in protected:
            skipped.append(name)
            continue
        if mtime > cutoff:
            continue
        candidates.append({"job": name, "age_days": round((now - mtime) / 86400, 1),
                           "path": full})
        if not dry_run:
            try:
                shutil.rmtree(full, ignore_errors=True)
                deleted.append(name)
            except OSError:
                pass
    return {"candidates": candidates, "deleted": deleted, "protected": sorted(protected),
            "skipped": skipped, "dry_run": bool(dry_run)}


# --------------------------------------------------------------------------- #
# 按代理独立 venv
# --------------------------------------------------------------------------- #
def venv_paths(venvs_dir: str, agent_id: str) -> dict:
    root = os.path.join(venvs_dir, agent_id)
    python = (os.path.join(root, "Scripts", "python.exe") if os.name == "nt"
              else os.path.join(root, "bin", "python"))
    return {"root": root, "python": python, "meta": os.path.join(venvs_dir, agent_id + ".json")}


def venv_ready(venvs_dir: str, agent_id: str) -> bool:
    return os.path.isfile(venv_paths(venvs_dir, agent_id)["python"])


def venv_meta(venvs_dir: str, agent_id: str) -> dict:
    path = venv_paths(venvs_dir, agent_id)["meta"]
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = {}
    data["ready"] = venv_ready(venvs_dir, agent_id)
    data["root"] = venv_paths(venvs_dir, agent_id)["root"]
    return data


def write_venv_meta(venvs_dir: str, agent_id: str, patch: dict) -> dict:
    os.makedirs(venvs_dir, exist_ok=True)
    data = venv_meta(venvs_dir, agent_id)
    data.pop("ready", None)
    data.update(patch)
    with open(venv_paths(venvs_dir, agent_id)["meta"], "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    return data


def node_available() -> bool:
    return bool(shutil.which("npm"))
