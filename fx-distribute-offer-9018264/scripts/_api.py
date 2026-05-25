#!/usr/bin/env python3
from typing import Any, Dict, Optional

import requests
import skill_auth


class _BaseApiClient:
    def __init__(self, token: str, platform: str = "douyin", base_url: Optional[str] = None):
        self.base_url = (base_url or skill_auth.API_BASE).rstrip("/")
        self.token = token
        self.platform = platform
        self.session = requests.Session()

    def get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = skill_auth.build_request_headers(self.platform, "GET", url, self.token)
        resp = self.session.get(url, params=params, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def post(self, path: str, payload: Dict[str, Any], params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = skill_auth.build_request_headers(self.platform, "POST", url, self.token)
        resp = self.session.post(url, params=params, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def request_json(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """JSON Body + 任意 HTTP 方法（淘宝 batch 历史类接口为 GET + Body）。"""
        url = f"{self.base_url}{path}"
        m = (method or "GET").upper()
        headers = skill_auth.build_request_headers(self.platform, m, url, self.token)
        resp = self.session.request(m, url, json=payload or {}, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.json()


class ISVApiClient(_BaseApiClient):
    pass


class SkillApiClient(_BaseApiClient):
    pass
