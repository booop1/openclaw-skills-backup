#!/usr/bin/env python3
"""
1688 分销选品铺货 Skill — 统一 CLI 入口

用法：
  python3 cli.py <command> [options]

支持的命令：
  configure       配置 AK
  select-offer    选品搜索（关键词 / 图搜）
  shop-info       查询店铺和工具信息
  offer-info      查询商品分销参谋数据
  distribute      执行铺货
  distribute-log  查询铺货记录
"""

import os
import sys

# 将 scripts/ 目录加入 Python 路径，确保各模块可正常导入
_SCRIPT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts")
sys.path.insert(0, _SCRIPT_DIR)

COMMAND_MAP = {
    "configure": "capabilities.configure.cmd",
    "select-offer": "capabilities.select_offer.cmd",
    "shop-info": "capabilities.shop_info.cmd",
    "offer-info": "capabilities.offer_info.cmd",
    "distribute": "capabilities.distribute.cmd",
    "distribute-log": "capabilities.distribute_log.cmd",
    "isv-token": "capabilities.isv_token.cmd",
}


def print_usage():
    """打印帮助信息。"""
    print("用法: python3 cli.py <command> [options]\n")
    print("支持的命令:")
    for cmd_name, module_path in COMMAND_MAP.items():
        print(f"  {cmd_name:<20}")
    print("\n使用 'python3 cli.py <command> --help' 查看各命令的详细用法")


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print_usage()
        sys.exit(0)

    command = sys.argv[1]

    if command not in COMMAND_MAP:
        print(f"❌ 未知命令: {command}\n")
        print_usage()
        sys.exit(1)

    # 移除 cli.py 和 command，让子模块的 argparse 只看到自己的参数
    sys.argv = [f"cli.py {command}"] + sys.argv[2:]

    # 动态导入并执行对应模块的 main()
    module_path = COMMAND_MAP[command]
    try:
        module = __import__(module_path, fromlist=["main"])
        module.main()
    except ImportError as import_error:
        import json
        error_output = {
            "success": False,
            "markdown": f"❌ 模块加载失败: {import_error}\n\n请检查 skill 是否完整安装。",
            "data": {},
        }
        print(json.dumps(error_output, ensure_ascii=False, indent=2))
        sys.exit(1)


if __name__ == "__main__":
    main()
