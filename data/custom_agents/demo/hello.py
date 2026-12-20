# -*- coding: utf-8 -*-
"""自定义代理示例：读取提示词，写一份本地回执。

用于验证 P6-2 的「登记 → 预览 → 调度 → 产物」链路，不依赖任何外部服务。
"""
import os
import sys
import time

prompt = (os.environ.get("AGENT_PROMPT") or "").strip()
if not prompt and not sys.stdin.isatty():
    try:
        prompt = sys.stdin.read().strip()
    except OSError:
        prompt = ""

job_id = os.environ.get("HUB_JOB_ID") or "-"
print("custom demo agent 启动")
print("任务：%s" % job_id)
print("提示词：%s" % (prompt or "（空）"))
print("工作目录：%s" % os.getcwd())
time.sleep(0.2)
out = os.path.join(os.getcwd(), "receipt.txt")
with open(out, "w", encoding="utf-8") as fh:
    fh.write("任务 %s 已执行\n提示词：%s\n" % (job_id, prompt or "（空）"))
print("CUSTOM_OK 已写入 receipt.txt")
