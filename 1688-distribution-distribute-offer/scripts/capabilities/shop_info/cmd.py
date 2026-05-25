#!/usr/bin/env python3
"""店铺和工具信息查询命令 — CLI 入口"""

COMMAND_NAME = "shop_info"
COMMAND_DESC = "查询店铺和工具信息"

import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..')))

from _output import print_output, print_error
from capabilities.shop_info.service import get_shop_and_tool_info, filter_available_tools

def _format_shop_list(tool_list: list) -> str:
    """将 toolList 格式化为可读的 Markdown 文本。"""
    if not tool_list:
        return "当前没有绑定任何店铺。"

    lines = ["您当前绑定的店铺如下：\n"]
    for tool in tool_list:
        app_name = tool.get("appName", "未知工具")
        selected_tag = " ✅ 当前选中" if tool.get("toolSelected", False) else ""
        lines.append(f"**【{app_name}】**{selected_tag}")
        for channel in tool.get("channelList", []):
            channel_desc = channel.get("channelDesc", channel.get("channel", "未知渠道"))
            for shop in channel.get("shopList", []):
                shop_name = shop.get("shopName", "未知店铺")
                shop_code = shop.get("shopCode", "")
                lines.append(f"  - {channel_desc} · {shop_name}（店铺编码：{shop_code}）")
        lines.append("")
    return "\n".join(lines)

def main():
    try:
        result = get_shop_and_tool_info()
        tool_list = result.get("toolList", [])
        available_tools = filter_available_tools(tool_list)
        markdown = _format_shop_list(available_tools)
        print_output(True, markdown, {"toolList": available_tools})
    except Exception as e:
        print_error(e)

if __name__ == "__main__":
    main()
