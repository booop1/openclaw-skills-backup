#!/usr/bin/env python3
"""铺货执行服务 — 内置铺货接口调用"""

import json
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..')))

from _http import api_post_tool

def distribute_offer(
    app_key: str,
    out_shop_list: list,
    offer_id_list: str,
) -> dict:
    """
    执行铺货操作（内置铺货接口）。

    :param app_key: 三方服务商唯一标识
    :param out_shop_list: 目标店铺列表，每项为 {"code": "店铺编码", "channel": "渠道"}
    :param offer_id_list: 商品 ID 字符串，多个用英文逗号分隔
    :return: 包含 errorCode、failCount、successCount、allCount 的 dict
    """
    inner = api_post_tool(
        tool_name="distribute_offer",
        body={
            "appKey": app_key,
            "outShopListStr": json.dumps(out_shop_list, ensure_ascii=False),
            "offerIdList": offer_id_list,
        },
    )
    data_wrapper = inner.get("data", {})
    if isinstance(data_wrapper, dict):
        data_str = data_wrapper.get("data", "")
        error_code = data_wrapper.get("errorCode", "")
    else:
        data_str = data_wrapper if isinstance(data_wrapper, str) else ""
        error_code = inner.get("errorCode", "")

    try:
        data = json.loads(data_str) if data_str else {}
    except Exception:
        data = {}
    data["errorCode"] = error_code
    return data
