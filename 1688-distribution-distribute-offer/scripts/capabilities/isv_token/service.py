#!/usr/bin/env python3
"""ISV Token 获取服务 — 调用 distribution_isv_token 接口"""

import json
import os
import sys
from typing import Optional

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..')))

from _http import api_post_tool
from _errors import ServiceError
from capabilities.isv_token.token_store import get_token, save_token, is_token_expired


def fetch_isv_token(app_key: str, expire_hours: int = 24, force_refresh: bool = False) -> str:
    """
    获取 ISV token。

    流程：
    1. 检查本地是否已有有效 token（除非 force_refresh=True）
    2. 如果 token 不存在或已过期，调用 distribution_isv_token 接口获取新 token
    3. 将新 token 保存到本地文件

    :param app_key: ISV 的 AppKey
    :param expire_hours: token 有效期（小时），默认 24
    :param force_refresh: 是否强制刷新（忽略本地缓存）
    :return: token 字符串
    :raises ServiceError: 获取失败时抛出异常
    """
    # 1. 检查本地是否有有效 token
    if not force_refresh:
        existing_token = get_token(app_key)
        if existing_token and not is_token_expired(app_key):
            return existing_token

    # 2. 调用接口获取新 token
    inner = api_post_tool(
        tool_name="distribution_isv_token",
        body={"appKey": app_key, "expireHours": expire_hours},
        timeout=30,
    )

    # 解析返回结果：可能是 {"data": {"success": bool, "model": "<token>"}} 或 {"result": {...}}
    data = inner.get("data") or inner.get("result") or inner
    if isinstance(data, dict):
        success = data.get("success", False)
        token = data.get("model")
    else:
        success = inner.get("success", False)
        token = inner.get("model")

    if not success or not token:
        msg = inner.get("message") or inner.get("msgInfo") or "获取 ISV token 失败"
        raise ServiceError(f"获取 ISV token 失败（AppKey: {app_key}）：{msg}")

    # 3. 保存到本地
    save_token(app_key, str(token), expire_hours)

    return str(token)


def check_token_status(app_key: str) -> dict:
    """
    检查指定 AppKey 的 token 状态。

    :param app_key: ISV 的 AppKey
    :return: {"exists": bool, "expired": bool, "token": str or None}
    """
    import time

    token = get_token(app_key)
    expired = is_token_expired(app_key) if token else True

    # 计算剩余有效期
    remaining_hours = None
    if token and not expired:
        from capabilities.isv_token.token_store import load_tokens
        tokens = load_tokens()
        token_info = tokens.get(app_key, {})
        expire_time = token_info.get("expireTime", 0)
        remaining_seconds = expire_time - int(time.time())
        remaining_hours = round(remaining_seconds / 3600, 1)

    return {
        "exists": token is not None,
        "expired": expired,
        "token": token,
        "remainingHours": remaining_hours,
    }
