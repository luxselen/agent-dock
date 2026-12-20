# -*- coding: utf-8 -*-
"""凭证安全层：本机加密、全链路脱敏、子进程环境变量白名单、凭证可用性测试。

设计约束（来自项目硬约束）：
* 只用标准库。Windows 走 ctypes 调 DPAPI（CryptProtectData / CryptUnprotectData）。
* 明文绝不落盘、绝不出现在接口响应/日志/异常栈/命令行参数里。
* 非 Windows 或 DPAPI 不可用时 **不静默降级为明文**，直接抛错，由上层报明确错误。
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import os
import re
import sys
import urllib.error
import urllib.request

PREFIX = "dpapi:"
ENTROPY = b"agent-hub/credentials/v1"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SecurityError(RuntimeError):
    """加密/解密不可用或失败。调用方必须把错误暴露给用户，而不是忽略。"""


# --------------------------------------------------------------------------- #
# DPAPI
# --------------------------------------------------------------------------- #
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _dpapi_libs():
    if os.name != "nt":
        raise SecurityError("当前平台不支持 Windows DPAPI（os.name=%s）。"
                            "为避免明文落盘，已拒绝保存凭证；请在 Windows 上运行中台。" % os.name)
    try:
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except OSError as exc:  # pragma: no cover - 只在异常环境触发
        raise SecurityError("加载 crypt32 失败：%s" % exc) from exc
    return crypt32, kernel32


def _protect(data: bytes) -> bytes:
    crypt32, kernel32 = _dpapi_libs()
    blob_in, keep_in = _blob(data)
    blob_ent, keep_ent = _blob(ENTROPY)
    blob_out = _BLOB()
    ok = crypt32.CryptProtectData(ctypes.byref(blob_in), "agent-hub", ctypes.byref(blob_ent),
                                  None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out))
    if not ok:
        raise SecurityError("CryptProtectData 失败，错误码 %s" % ctypes.get_last_error())
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _unprotect(data: bytes) -> bytes:
    crypt32, kernel32 = _dpapi_libs()
    blob_in, keep_in = _blob(data)
    blob_ent, keep_ent = _blob(ENTROPY)
    blob_out = _BLOB()
    ok = crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, ctypes.byref(blob_ent),
                                    None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out))
    if not ok:
        raise SecurityError("CryptUnprotectData 失败（可能换了 Windows 账户或机器），错误码 %s"
                            % ctypes.get_last_error())
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


# --------------------------------------------------------------------------- #
# 对外接口
# --------------------------------------------------------------------------- #
def is_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def encrypt_secret(plain: str) -> str:
    """明文 -> 'dpapi:<base64>'。空值原样返回空串。"""
    if not plain:
        return ""
    if is_encrypted(plain):
        return plain
    raw = plain.encode("utf-8")
    return PREFIX + base64.b64encode(_protect(raw)).decode("ascii")


def decrypt_secret(cipher: str) -> str:
    """'dpapi:<base64>' -> 明文。非加密值按明文返回（用于兼容旧数据，调用方负责迁移）。"""
    if not cipher:
        return ""
    if not is_encrypted(cipher):
        return cipher
    try:
        blob = base64.b64decode(cipher[len(PREFIX):], validate=True)
    except Exception as exc:
        raise SecurityError("凭证编码损坏，无法解码：%s" % exc) from exc
    return _unprotect(blob).decode("utf-8", "replace")


def encrypt_map(values: dict) -> dict:
    out = {}
    for k, v in (values or {}).items():
        if not v:
            continue
        out[str(k).upper()] = v if is_encrypted(v) else encrypt_secret(v)
    return out


def decrypt_map(values: dict) -> dict:
    out = {}
    errors = []
    for k, v in (values or {}).items():
        if not v:
            continue
        try:
            out[str(k).upper()] = decrypt_secret(v)
        except SecurityError as exc:
            errors.append("%s: %s" % (k, exc))
    if errors:
        raise SecurityError("以下凭证解密失败：" + "；".join(errors))
    return out


def fingerprint(plain: str) -> str:
    """给前端一个「这是哪一把钥匙」的短指纹，不泄露明文。"""
    if not plain:
        return ""
    return hashlib.sha256((plain + "|agent-hub").encode("utf-8")).hexdigest()[:8]


# --------------------------------------------------------------------------- #
# 脱敏
# --------------------------------------------------------------------------- #
_TOKEN_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{10,}"),
    re.compile(r"\bAKIA[0-9A-Z]{12,}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{8,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\b(?:pplx|fc|exa)-[A-Za-z0-9_\-]{10,}"),
]

MASK = "***"


def redact_text(text: str, secrets=None) -> str:
    """把已知明文与常见密钥样式替换成 ***。日志、异常栈、接口响应都走这里。"""
    if not text:
        return text or ""
    out = str(text)
    for s in sorted({s for s in (secrets or []) if s and len(s) >= 6}, key=len, reverse=True):
        out = out.replace(s, MASK)
        # 带引号/转义的写法也一并抹掉
        out = out.replace(repr(s)[1:-1], MASK)
    for pat in _TOKEN_PATTERNS:
        out = pat.sub(MASK, out)
    return out


def looks_secret(value: str) -> bool:
    return any(p.search(value or "") for p in _TOKEN_PATTERNS)


# --------------------------------------------------------------------------- #
# 子进程环境变量白名单
# --------------------------------------------------------------------------- #
SAFE_PASSTHROUGH = {
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP",
    "HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA",
    "LANG", "LC_ALL", "TZ", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
    "OS", "SHELL", "TERM", "NPM_CONFIG_PREFIX", "NODE_PATH",
}
ALWAYS_STRIP_PREFIX = ("AGENT_HUB_", "SEED_", "BYTED_")
ALWAYS_STRIP_EXACT = {"HUB_TOKEN", "OPENAI_API_KEY_RAW"}


def build_child_env(agent_meta: dict, secrets: dict, base_env: dict, extra: dict | None = None) -> dict:
    """只给子进程它该看到的东西。

    * 只透传系统必需变量（PATH/TEMP 等），不整份继承。
    * 只注入该代理声明的 required/optional 凭证，不把其他代理的钥匙发给它。
    * 无论如何剥掉中台自身内部令牌。
    """
    env: dict[str, str] = {}
    for k, v in (base_env or {}).items():
        if k in SAFE_PASSTHROUGH:
            env[k] = str(v)
    for k in ("PYTHONIOENCODING", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE"):
        if k in (base_env or {}):
            env[k] = str((base_env or {})[k])

    want = {str(k).upper() for k in (agent_meta.get("env_required") or [])}
    want |= {str(k).upper() for k in (agent_meta.get("env_optional") or [])}
    for k, v in (secrets or {}).items():
        ku = str(k).upper()
        if ku in want and v:
            env[ku] = str(v)
    # 显式声明也不许带内部令牌
    env.update({str(k).upper(): str(v) for k, v in (extra or {}).items()})
    for k in list(env):
        if k.startswith(ALWAYS_STRIP_PREFIX) or k in ALWAYS_STRIP_EXACT:
            env.pop(k, None)
    return env


def injected_names(env: dict, secrets: dict) -> list[str]:
    """返回「确实注入了哪些凭证键」，只给键名，不给值。"""
    return sorted(k for k in (secrets or {}) if k.upper() in env and env.get(k.upper()))


# --------------------------------------------------------------------------- #
# 凭证可用性测试
# --------------------------------------------------------------------------- #
_PROBES = {
    "OPENAI_API_KEY": ("https://api.openai.com/v1/models", {"Authorization": "Bearer {v}"}),
    "ANTHROPIC_API_KEY": ("https://api.anthropic.com/v1/models",
                          {"x-api-key": "{v}", "anthropic-version": "2023-06-01"}),
    "GROQ_API_KEY": ("https://api.groq.com/openai/v1/models", {"Authorization": "Bearer {v}"}),
    "MISTRAL_API_KEY": ("https://api.mistral.ai/v1/models", {"Authorization": "Bearer {v}"}),
    "DEEPSEEK_API_KEY": ("https://api.deepseek.com/models", {"Authorization": "Bearer {v}"}),
    "COHERE_API_KEY": ("https://api.cohere.com/v1/models", {"Authorization": "Bearer {v}"}),
    "GOOGLE_API_KEY": ("https://generativelanguage.googleapis.com/v1beta/models?key={v}", {}),
    "GEMINI_API_KEY": ("https://generativelanguage.googleapis.com/v1beta/models?key={v}", {}),
    "GITHUB_TOKEN": ("https://api.github.com/user", {"Authorization": "Bearer {v}"}),
    "GITHUB_PERSONAL_ACCESS_TOKEN": ("https://api.github.com/user", {"Authorization": "Bearer {v}"}),
}

_KEY_SHAPE = re.compile(r"^[A-Za-z0-9_\-\.:/+=]{8,512}$")


def test_credential(name: str, value: str, probe: bool = True, timeout: float = 8.0) -> dict:
    """校验凭证。返回 {ok, error_type, message}，永不回显值本身。

    error_type: empty / bad_shape / invalid / network / unsupported / ok
    """
    name = (name or "").strip().upper()
    value = (value or "").strip()
    if not value:
        return {"ok": False, "error_type": "empty", "message": "凭证为空"}
    if not _KEY_SHAPE.match(value):
        return {"ok": False, "error_type": "bad_shape",
                "message": "格式不像有效凭证（含空格、引号或过短）"}
    if not probe:
        return {"ok": True, "error_type": "ok", "message": "格式检查通过（未做在线验证）"}
    endpoint = _PROBES.get(name)
    if not endpoint:
        return {"ok": True, "error_type": "unsupported",
                "message": "格式检查通过；该凭证没有公开探测端点，无法在线验证"}
    url, headers = endpoint
    url = url.format(v=value) if "{v}" in url else url
    req = urllib.request.Request(url, headers={k: v.format(v=value) for k, v in headers.items()},
                                method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = getattr(resp, "status", 200)
            if 200 <= code < 300:
                return {"ok": True, "error_type": "ok", "message": "在线验证通过"}
            return {"ok": False, "error_type": "invalid", "message": "服务端返回 %s" % code}
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"ok": False, "error_type": "invalid", "message": "凭证被拒绝（HTTP %s）" % exc.code}
        if exc.code == 429:
            return {"ok": True, "error_type": "ok", "message": "凭证有效，但已触发限流（HTTP 429）"}
        return {"ok": False, "error_type": "invalid", "message": "服务端返回 HTTP %s" % exc.code}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return {"ok": False, "error_type": "network",
                "message": "网络不可达，未能验证：%s" % redact_text(str(reason))}


def platform_supports_encryption() -> bool:
    return os.name == "nt" and sys.platform.startswith("win")
