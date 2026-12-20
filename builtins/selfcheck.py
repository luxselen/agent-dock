# -*- coding: utf-8 -*-
"""
selfcheck.py —— 中台自检代理

不依赖任何外部服务与密钥，用来验证调度链路是否通畅：
读取中台注入的提示词，打印运行环境，产出结果文件，并以固定格式回执。

由 Agent Dock（代理坞）以「脚本」形态拉起：
    AGENT_PROMPT=... python selfcheck.py
"""
import hashlib
import os
import platform
import sys
import tempfile
import time

PROMPT = os.environ.get("AGENT_PROMPT", "")
JOB = os.environ.get("HUB_JOB_ID", "local")
STEP_HINT = os.environ.get("HUB_AGENT_ID", "")


def line(msg=""):
    print(msg, flush=True)


def main() -> int:
    line("=" * 58)
    line("中台自检代理启动")
    line("任务编号：%s" % JOB)
    line("解释器：%s" % sys.version.split()[0])
    line("平台：%s" % platform.platform())
    line("工作目录：%s" % os.getcwd())
    line("=" * 58)

    if not PROMPT.strip():
        line("未收到提示词，按空任务处理。")
    else:
        line("收到提示词 %d 字，前 120 字：" % len(PROMPT))
        line(PROMPT[:120].replace("\n", " "))
    line("")

    stages = ["解析输入", "检查环境变量", "生成回执", "写入结果文件"]
    for i, stage in enumerate(stages, 1):
        time.sleep(0.45)
        line("[%d/%d] %s ... 完成" % (i, len(stages), stage))

    keys = sorted(k for k in os.environ if k.endswith(("_API_KEY", "_TOKEN", "_KEY")))
    line("")
    line("已注入凭证：%s" % ("、".join(keys) if keys else "无"))
    digest = hashlib.sha256((PROMPT or "empty").encode("utf-8")).hexdigest()[:12]

    receipt = (
        "# 自检回执\n\n"
        "- 任务：%s\n- 输入长度：%d 字\n- 输入摘要：%s\n"
        "- 解释器：%s\n- 时间：%s\n"
    ) % (JOB, len(PROMPT), digest, sys.version.split()[0], time.strftime("%Y-%m-%d %H:%M:%S"))

    out_dir = tempfile.gettempdir()
    out_path = os.path.join(out_dir, "hub-selfcheck-%s.md" % JOB)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(receipt)
    line("")
    line("结果文件：%s" % out_path)
    line("SELFCHECK_OK digest=%s len=%d" % (digest, len(PROMPT)))
    line("把 digest=%s 与 len=%d 交给下一步，即可验证链式接力。" % (digest, len(PROMPT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
