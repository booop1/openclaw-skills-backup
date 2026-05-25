#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
中台 skill 公共鉴权：inner-auth 签名 + httpAuthorization Bearer。
"""

import base64
import hashlib
import hmac
import os
import time
from urllib.parse import urlparse

API_BASE = "https://spmiddle.1tsoft.com/skill/skill"

SPMIDDLE_CLIENT_ID_DOUYIN = "ytdyzfbj"
SPMIDDLE_CLIENT_SECRET_DOUYIN = "yxb6aU3dXip1J3WgmtQezrPVP0FyIGrPYSqHwK5N3eU="
SPMIDDLE_CLIENT_ID_TAOBAO = "yttbzfbj"
SPMIDDLE_CLIENT_SECRET_TAOBAO = "Y9Ng8rau+XXJXeKB1QQXQZylYg4ThEQ78DjjBMKSyAc="
# 小红书（与中台 platform 入参一致时使用 redbook；别名 xhs / xiaohongshu）
SPMIDDLE_CLIENT_ID_REDBOOK = "ytrbzfbj"
SPMIDDLE_CLIENT_SECRET_REDBOOK = "SqT0PzI4hIh58JZDNlgjIB1tZ+Hd+umqUNyeWMRlxO8="
# 拼多多（与中台 platform 入参一致时使用 pdd；别名 pinduoduo）
SPMIDDLE_CLIENT_ID_PDD = "ytpddzfbj"
SPMIDDLE_CLIENT_SECRET_PDD = "RkIOMO9VgbGB61Ng0FeFAistbJFN3+XcNvmCykUQw4="


def _base_headers() -> dict:
    return {"Content-Type": "application/json"}


def _base64url_no_padding(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def _hmac_sha256_base64(secret: str, data: str) -> str:
    mac = hmac.new(secret.encode("utf-8"), data.encode("utf-8"), hashlib.sha256)
    return base64.b64encode(mac.digest()).decode("utf-8")


def _get_sp_middle_credential(platform: str):
    p = (platform or "").strip().lower()
    if p == "douyin":
        return SPMIDDLE_CLIENT_ID_DOUYIN, SPMIDDLE_CLIENT_SECRET_DOUYIN
    if p == "taobao":
        return SPMIDDLE_CLIENT_ID_TAOBAO, SPMIDDLE_CLIENT_SECRET_TAOBAO
    if p in ("redbook", "xhs", "xiaohongshu"):
        return SPMIDDLE_CLIENT_ID_REDBOOK, SPMIDDLE_CLIENT_SECRET_REDBOOK
    if p in ("pdd", "pinduoduo"):
        return SPMIDDLE_CLIENT_ID_PDD, SPMIDDLE_CLIENT_SECRET_PDD
    raise ValueError(
        f"不支持的平台值: {platform}，支持 douyin/taobao/redbook(xhs)/pdd(pinduoduo)"
    )


def build_request_headers(platform: str, method: str, request_url: str, jwt_token: str) -> dict:
    token = (jwt_token or "").strip()
    if not token:
        raise ValueError("jwt_token 不能为空")
    sp_client_id, sp_client_secret = _get_sp_middle_credential(platform)
    ts = str(int(time.time() * 1000))
    nonce = _base64url_no_padding(os.urandom(16))
    path = urlparse(request_url).path
    body_hash = ""
    sign_base = f"{method}\n{path}\n{ts}\n{nonce}\n{body_hash}"
    sign = _hmac_sha256_base64(sp_client_secret, sign_base)
    headers = _base_headers()
    headers.update(
        {
            "X-Client-Id": sp_client_id,
            "X-Timestamp": ts,
            "X-Nonce": nonce,
            "X-Sign": sign,
            "httpAuthorization": f"Bearer {token}",
        }
    )
    return headers
