#!/usr/bin/env python3
"""
分销铺货工具 - API 认证模块

基于 HMAC-SHA256 签名，AK 从环境变量 ALI_1688_AK 读取。
AK 格式：前 32 位为 AccessKeySecret，后面为 AccessKeyID。
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from typing import Dict, Optional, Tuple
from urllib.parse import parse_qs, quote, urlparse

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..')))
from _const import SKILL_VERSION, OPENCLAW_CONFIG_PATH


def extract_ak_keys(raw_input: str) -> Tuple[Optional[str], Optional[str]]:
    """
    从原始 AK 字符串中提取 AccessKeyID 和 AccessKeySecret。

    AK 格式：前 32 位为 AccessKeySecret，后面为 AccessKeyID。
    支持 base64 编码的 AK（自动解码后再切分）。

    :param raw_input: 原始 AK 字符串
    :return: (access_key_id, access_key_secret)，无效时返回 (None, None)
    """
    try:
        decoded = base64.urlsafe_b64decode(raw_input).decode("utf-8")
        if decoded:
            raw_input = decoded
    except Exception:
        pass

    if not raw_input or len(raw_input) < 32:
        return None, None

    access_key_secret = raw_input[:32]
    access_key_id = raw_input[32:]
    return access_key_id, access_key_secret


def _get_ak_raw_from_config() -> Optional[str]:
    """从 OPENCLAW_CONFIG_PATH 读取 AK（Gateway 未重启时的 fallback）"""
    if not OPENCLAW_CONFIG_PATH.exists():
        return None
    try:
        with open(OPENCLAW_CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
        entries = config.get("skills", {}).get("entries", {})
        skill = entries.get("1688-shopkeeper", {})
        ak = skill.get("apiKey") or skill.get("env", {}).get("ALI_1688_AK", "")
        return ak if ak else None
    except Exception:
        return None

def get_ak_from_env() -> Tuple[Optional[str], Optional[str]]:
    """读取 AK：优先配置文件（configure 写入后立即生效），其次环境变量（OpenClaw 注入）"""
    raw_input = _get_ak_raw_from_config() or os.environ.get("ALI_1688_AK")
    if not raw_input:
        return None, None
    return extract_ak_keys(raw_input)


def _get_content_md5(body: str) -> str:
    """计算请求体的 MD5 并 Base64 编码。"""
    if not body:
        return ""
    md5_digest = hashlib.md5(body.encode("utf-8")).digest()
    return base64.b64encode(md5_digest).decode("utf-8")


def _get_canonicalized_resource(uri: str) -> str:
    """
    规范化资源路径（对查询参数按 key 排序并 URL 编码）。

    示例：/api/v1/user?name=张三&age=20
    → /api/v1/user?age=20&name=%E5%BC%A0%E4%B8%89
    """
    parsed = urlparse(uri)
    if not parsed.query:
        return parsed.path

    params = parse_qs(parsed.query)
    sorted_pairs = []
    for key in sorted(params.keys()):
        for value in sorted(params[key]):
            sorted_pairs.append(f"{quote(key, safe='')}={quote(value, safe='')}")

    return f"{parsed.path}?{'&'.join(sorted_pairs)}"


def build_auth_headers(
    method: str,
    uri: str,
    body: str,
    ak_id: str,
    ak_secret: str,
) -> Dict[str, str]:
    """
    构建带 HMAC-SHA256 签名的请求头。

    :param method: HTTP 方法（POST/GET）
    :param uri: 请求路径（含查询参数）
    :param body: 请求体 JSON 字符串
    :param ak_id: AccessKeyID
    :param ak_secret: AccessKeySecret
    :return: 完整请求头字典
    """
    content_type = "application/json"
    timestamp = str(int(time.time()))
    nonce = uuid.uuid4().hex[:8]
    content_md5 = _get_content_md5(body)

    csk_headers = {
        "x-csk-ak": ak_id,
        "x-csk-time": timestamp,
        "x-csk-nonce": nonce,
        "x-csk-content-md5": content_md5,
        "x-csk-version": SKILL_VERSION,
    }

    canonicalized_headers = "".join(
        f"{key}:{csk_headers[key].strip()}\n"
        for key in sorted(csk_headers.keys())
    )

    string_to_sign = "\n".join([
        method.upper(),
        content_md5,
        content_type,
        timestamp,
    ]) + "\n" + canonicalized_headers + _get_canonicalized_resource(uri)

    signature = hmac.new(
        ak_secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).digest()

    return {
        "Content-Type": content_type,
        "x-csk-sign": base64.b64encode(signature).decode("utf-8"),
        **csk_headers,
    }


def get_auth_headers(method: str, uri: str, body: str = "") -> Optional[Dict[str, str]]:
    """
    获取认证请求头（便捷函数）。

    :param method: HTTP 方法
    :param uri: 请求 URI
    :param body: 请求体 JSON 字符串
    :return: 请求头字典；AK 未配置时返回 None
    """
    ak_id, ak_secret = get_ak_from_env()
    if not ak_id or not ak_secret:
        return None

    return build_auth_headers(
        method=method,
        uri=uri,
        body=body,
        ak_id=ak_id,
        ak_secret=ak_secret,
    )
