#!/usr/bin/env python3
"""店铺和工具信息查询服务"""

import os
import sys
from typing import List

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..')))

from _http import api_post_tool
from _errors import ServiceError

def get_shop_and_tool_info() -> dict:
    """
    查询当前 AK 绑定用户的分销工具和店铺信息。

    :return: 包含 toolList（工具和店铺列表）的 dict
    """
    inner = api_post_tool(tool_name="shop_and_tool_info", body={})
    data_wrapper = inner.get("data", {})

    if isinstance(data_wrapper, dict) and data_wrapper.get("success") is False:
        raise ServiceError("查询店铺信息失败，请检查 AK 是否正确或稍后重试。")

    if isinstance(data_wrapper, dict) and "data" in data_wrapper:
        data = data_wrapper.get("data", {})
    else:
        data = data_wrapper

    if not isinstance(data, dict):
        return {"toolList": []}
    if not data.get("toolList"):
        return {"toolList": []}
    return data

def filter_available_tools(tool_list: list) -> List[dict]:
    """
    过滤掉已过期的工具和店铺，并按 toolSelected 优先排序。

    移除 toolExpired=True 的工具，以及 channelAuthExpired=True 的店铺。
    toolSelected=True 的工具排在最前面。

    :param tool_list: 原始 toolList
    :return: 过滤后的 toolList（toolSelected=True 的排在前面）
    """
    filtered_tools = []
    for tool in tool_list:
        if tool.get("toolExpired", False):
            continue
        filtered_channels = []
        for channel in tool.get("channelList", []):
            filtered_shops = [
                shop for shop in channel.get("shopList", [])
                if not shop.get("channelAuthExpired", False)
            ]
            if filtered_shops:
                filtered_channel = {**channel, "shopList": filtered_shops}
                filtered_channels.append(filtered_channel)
        if filtered_channels:
            filtered_tool = {**tool, "channelList": filtered_channels}
            filtered_tools.append(filtered_tool)

    # toolSelected=True 的工具优先排在前面
    filtered_tools.sort(key=lambda t: not t.get("toolSelected", False))
    return filtered_tools


def get_selected_tool(tool_list: list) -> dict | None:
    """
    从可用工具列表中获取用户选中的工具（toolSelected=True）。

    :param tool_list: 已过滤的 toolList
    :return: 选中的工具 dict，如果没有选中的则返回 None
    """
    for tool in tool_list:
        if tool.get("toolSelected", False):
            return tool
    return None
