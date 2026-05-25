#!/usr/bin/env python3
"""铺货记录查询命令 — CLI 入口"""

COMMAND_NAME = "distribute_log"
COMMAND_DESC = "查询铺货记录"

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..')))

from _output import print_output, print_error
from _skill_discovery import find_best_isv_skill


def _run_isv_log_command(skill_path: str, token: str, extra_args: list = None) -> str:
    """调用 ISV 技能的 cli.py log 命令并返回 stdout。"""
    cmd = [sys.executable, "cli.py", "log", "--token", token]
    if extra_args:
        cmd.extend(extra_args)
    result = subprocess.run(
        cmd, cwd=skill_path, capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "ISV 铺货日志查询失败")
    return result.stdout.strip()


def main():
    import argparse
    parser = argparse.ArgumentParser(description=COMMAND_DESC)
    parser.add_argument("--token", default=None, help="ISV Token")
    parser.add_argument("--product-id", default=None, help="商品 ID")
    parser.add_argument("--shop-code", default=None, help="店铺编码")
    parser.add_argument("--start-date", default=None, help="开始日期")
    parser.add_argument("--end-date", default=None, help="结束日期")
    parser.add_argument("--limit", type=int, default=None, help="返回数量限制")
    parser.add_argument("--tool-list-json", default=None, help="toolList JSON 字符串")
    args = parser.parse_args()

    try:
        tool_list = json.loads(args.tool_list_json) if args.tool_list_json else []
        isv_result = find_best_isv_skill(tool_list)

        if not isv_result.get("found"):
            print_output(
                False,
                "铺货记录查询需要 ISV 铺货工具支持，当前暂不可用。\n"
                "您可以在 [1688 分销工作台]"
                "(https://air.1688.com/app/channel-fe/distribution-work/ai-assistant.html) "
                "查看铺货记录。",
                {},
            )
            return

        if not args.token:
            print_output(False, "❌ 缺少 ISV Token，请先获取 token", {})
            return

        extra_args = []
        if args.product_id:
            extra_args.extend(["--product-id", args.product_id])
        if args.shop_code:
            extra_args.extend(["--shop-code", args.shop_code])
        if args.start_date:
            extra_args.extend(["--start-date", args.start_date])
        if args.end_date:
            extra_args.extend(["--end-date", args.end_date])
        if args.limit:
            extra_args.extend(["--limit", str(args.limit)])

        output = _run_isv_log_command(isv_result["skill_path"], args.token, extra_args)
        log_data = json.loads(output) if output else {}
        print_output(True, "铺货记录查询完成", log_data)
    except Exception as e:
        print_error(e)


if __name__ == "__main__":
    main()
