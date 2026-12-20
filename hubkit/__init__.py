# -*- coding: utf-8 -*-
"""agent-hub 的可拆分子模块。

注意：入口仍是仓库根目录的 ``hub.py``。因为 Python 里同名的 ``hub/`` 包会与
``hub.py`` 互相遮蔽（脚本目录优先，``import hub`` 拿到的是模块不是包），
这里用 ``hubkit`` 作为包名，模块边界与设计要求保持一致：

    hubkit.security   —— 凭证加密、脱敏、子进程环境变量白名单、凭证测试
    hubkit.runtime    —— 端口池、进程拉起/探活/进程树停止、孤儿清理
    hubkit.store      —— SQLite 连接、WAL、幂等迁移、备份
    hubkit.cron       —— cron 解析与到点触发
    hubkit.planner    —— PM 规划器（提示词、调用、降级、限流窗口）
    hubkit.capability —— 能力卡生成、候选召回与打分
    hubkit.views      —— 内置只读视图与快照
    hubkit.reports    —— 任务汇总、步骤产物落盘与报告导出
    hubkit.workflows  —— 工作流模板与白名单内置动作

版本与服务 ``/api/health`` 的 ``version`` 保持同一口径（当前 2.0.4）。
"""

__all__ = ["security", "runtime", "store", "cron", "planner", "capability", "views", "reports", "workflows"]
__version__ = "2.0.4"
