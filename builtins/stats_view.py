# -*- coding: utf-8 -*-
"""统计视图代理（只读驻留）。

这个文件是“能力声明”，不参与子进程执行：视图计算由中台在 `refresh_view()` 里跑，
只允许调用受限只读数据源（report_summary / job_events），不接触数据库连接，
也不接收任何凭证。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hubkit import views  # noqa: E402

AGENT_ID = "builtin-stats"
ALLOWED_SOURCES = ("report_summary", "job_events")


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
