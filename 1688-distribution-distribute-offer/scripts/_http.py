#!/usr/bin/env python3
"""
通用 HTTP 客户端

职责：签名注入、自动重试、统一错误映射。
所有 capability 的 service 层通过 api_post() 调用 1688 API，
不再各自处理 HTTP / 重试 / 错误解析。
"""

import json
import os
import re
import time
import logging
from functools import wraps

import requests

from _auth import get_auth_headers
from _errors import AuthError, ParamError, RateLimitError, ServiceError

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('distribute_offer_http')

BASE_URL = os.environ.get(
    "DISTRIBUTE_BASE_URL",
    "https://1688gateway.alibaba-inc.com",
)
MAX_RETRIES = 3
RETRY_DELAY_BASE = 1


def _read_proxy_from_etc_environment() -> str | None:
    """从 /etc/environment 文件中读取 https_proxy 配置"""
    etc_env_path = "/etc/environment"
    if not os.path.isfile(etc_env_path):
        return None
    try:
        with open(etc_env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("https_proxy=") or line.startswith("HTTPS_PROXY="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
                    return value if value else None
    except OSError:
        return None
    return None


def _get_proxies() -> dict | None:
    """从 /etc/environment 读取 https_proxy，有则返回代理配置，无则返回 None（直连）"""
    https_proxy = _read_proxy_from_etc_environment()
    if https_proxy:
        logger.info("从 /etc/environment 检测到 https_proxy: %s，将使用代理", https_proxy)
        return {"https": https_proxy, "http": https_proxy}
    return None

# ── 重试 ─────────────────────────────────────────────────────────────────────

def _with_retry(max_retries: int = MAX_RETRIES):
    """仅重试 ConnectionError / Timeout，其余异常直接传播"""

    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except (requests.exceptions.ConnectionError,
                        requests.exceptions.Timeout) as e:
                    last_exc = e
                    delay = min(RETRY_DELAY_BASE * (2 ** attempt), 10)
                    logger.warning("网络异常(尝试%d/%d): %s, %ds后重试",
                                   attempt + 1, max_retries, e, delay)
                    if attempt < max_retries - 1:
                        time.sleep(delay)
            raise ServiceError(f"网络异常，已重试{max_retries}次: {last_exc}")
        return wrapper
    return decorator

# ── 错误映射 ──────────────────────────────────────────────────────────────────

def _handle_http_error(e: requests.exceptions.HTTPError):
    """HTTP 状态码 → SkillError"""
    status = e.response.status_code if e.response is not None else None
    if status == 401:
        raise AuthError("签名无效或已过期（401）")
    if status == 429:
        raise RateLimitError("请求被限流（429），请稍后重试")
    if status == 400:
        raise ParamError("请求参数不合法（400）")
    raise ServiceError(f"HTTP 错误 {status}")

def _handle_biz_error(result: dict):
    """业务错误（HTTP 200 但 success=false）→ SkillError"""
    msg_code = str(result.get("msgCode") or "")
    msg_info = result.get("msgInfo")
    code_match = re.search(r"\b(400|401|429|500)\b", msg_code)
    normalized = code_match.group(1) if code_match else ""

    if normalized == "401":
        raise AuthError("签名无效（401）")
    if normalized == "429":
        raise RateLimitError("请求被限流（429）")
    if normalized == "400":
        raise ParamError("请求参数不合法（400）")
    if normalized == "500":
        raise ServiceError("服务异常（500），请稍后重试")

    detail = msg_info or msg_code or "未知业务错误"
    raise ServiceError(str(detail))

# ── 公共请求 ──────────────────────────────────────────────────────────────────

def _build_tool_path(tool_name: str) -> str:
    """将工具名称转换为 API 路径。"""
    return f"/api/{tool_name}/1.0.0"


@_with_retry()
def api_post(path: str, body: dict = None, timeout: int = 30) -> dict:
    """
    POST 请求 1688 API（自动签名 + 重试 + 错误映射）

    Args:
        path:    API 路径，如 /api/distribution_select_offer/1.0.0
        body:    请求体 dict（会 json.dumps）
        timeout: 超时秒数

    Returns:
        API 响应的完整 inner 结构（dict），由调用方自行提取所需字段

    Raises:
        AuthError / ParamError / RateLimitError / ServiceError
    """
    url = f"{BASE_URL}{path}"
    body_str = json.dumps(body or {})

    headers = get_auth_headers("POST", path, body_str)
    if not headers:
        raise AuthError("AK 未配置")

    try:
        resp = requests.post(
            url, headers=headers, data=body_str,
            timeout=timeout, proxies=_get_proxies(), verify=False,
        )
        resp.raise_for_status()
    except requests.exceptions.HTTPError as e:
        _handle_http_error(e)

    result = resp.json()

    # 外层 success 检查
    if result.get("success") is False:
        _handle_biz_error(result)

    # 兼容两种返回格式：
    # 格式A（新网关）：{"result": {"data": ..., "success": true}, "success": true}
    # 格式B（旧网关）：{"data": ..., "success": true, "httpCode": 200}
    if "result" in result and isinstance(result["result"], dict):
        inner = result["result"]
    else:
        inner = result

    if isinstance(inner, dict) and inner.get("success") is False:
        msg = inner.get("bizMsg") or inner.get("message") or "业务处理失败"
        raise ServiceError(str(msg))

    return inner if isinstance(inner, dict) else {}


def api_post_tool(tool_name: str, body: dict = None, timeout: int = 30) -> dict:
    """
    按工具名称调用 1688 API 的便捷函数。

    自动将 tool_name 转换为 /api/{tool_name}/1.0.0 路径。

    Args:
        tool_name: 工具名称，如 distribution_select_offer、shop_and_tool_info
        body:      请求体 dict
        timeout:   超时秒数

    Returns:
        API 响应的完整 inner 结构（dict）

    Raises:
        AuthError / ParamError / RateLimitError / ServiceError
    """
    return api_post(_build_tool_path(tool_name), body, timeout)
