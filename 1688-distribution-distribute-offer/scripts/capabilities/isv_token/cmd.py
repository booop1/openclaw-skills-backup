#!/usr/bin/env python3
"""ISV Token 获取命令 — CLI 入口"""

COMMAND_NAME = "isv_token"
COMMAND_DESC = "获取 ISV Token"

import json
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', '..'))
sys.path.insert(0, _PROJECT_ROOT)

try:
    from _output import print_output, print_error
    from capabilities.isv_token.service import fetch_isv_token, check_token_status
except ImportError as _import_err:
    _err_msg = {
        "success": False,
        "markdown": (
            f"❌ ISV Token 模块加载失败：{_import_err}\n\n"
            "请检查 skill 是否完整安装。"
        ),
        "data": {},
    }
    print(json.dumps(_err_msg, ensure_ascii=False, indent=2))
    sys.exit(1)


def main():
    import argparse
    parser = argparse.ArgumentParser(
        description=COMMAND_DESC,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 获取 ISV Token
  python3 cli.py isv-token --app-key "9018264"

  # 强制刷新 Token（忽略本地缓存）
  python3 cli.py isv-token --app-key "9018264" --force-refresh

  # 查看 Token 状态（不获取新 Token）
  python3 cli.py isv-token --app-key "9018264" --status
"""
    )

    parser.add_argument("--app-key", required=True, help="ISV 的 AppKey")
    parser.add_argument("--expire-hours", type=int, default=24, help="Token 有效期（小时），默认 24")
    parser.add_argument("--force-refresh", action="store_true", help="强制刷新（忽略本地缓存）")
    parser.add_argument("--status", action="store_true", help="仅查看 Token 状态，不获取新 Token")

    args = parser.parse_args()

    try:
        if args.status:
            status_info = check_token_status(args.app_key)
            if status_info["exists"] and not status_info["expired"]:
                summary = f"✅ Token 有效（AppKey: {args.app_key}），剩余 {status_info['remainingHours']} 小时"
            elif status_info["exists"] and status_info["expired"]:
                summary = f"⚠️ Token 已过期（AppKey: {args.app_key}），请重新获取"
            else:
                summary = f"❌ 无本地 Token（AppKey: {args.app_key}），请先获取"
            print_output(True, summary, {"token_status": status_info})
        else:
            token = fetch_isv_token(
                app_key=args.app_key,
                expire_hours=args.expire_hours,
                force_refresh=args.force_refresh,
            )
            summary = f"✅ Token 获取成功（AppKey: {args.app_key}）"
            print_output(True, summary, {"token": token})
    except Exception as error:
        print_error(error)


if __name__ == "__main__":
    main()
