# -*- coding: utf-8 -*-
"""监控视图代理（只读驻留）。

同样是能力声明：渲染用的数据由中台 `view_payload()` 按白名单数据源算好写进
view_snapshots，本文件不查库、不发网络请求、不接触凭证。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hubkit import views  # noqa: E402

AGENT_ID = "builtin-monitor"
ALLOWED_SOURCES = ("health", "ports", "schedules", "runtime_handles", "credentials_bool")


def describe() -> dict:
    return {
        "agent_id": AGENT_ID,
        "class": "resident",
        "read_only": True,
        "allowed_sources": ALLOWED_SOURCES,
        "views": [v["view_id"] for v in views.DEFAULT_VIEWS if v["agent_id"] == AGENT_ID],
    }


if __name__ == "__main__":
    import json

    print(json.dumps(describe(), ensure_ascii=False, indent=2))
