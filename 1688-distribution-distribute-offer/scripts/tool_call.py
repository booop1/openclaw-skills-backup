#!/usr/bin/env python3
"""
分销铺货工具集 — 向后兼容的 re-export 层

实际实现已拆分到各 capability 模块和独立模块中：
  - 选品：capabilities.select_offer.service
  - 店铺查询：capabilities.shop_info.service
  - 铺货执行：capabilities.distribute.service
  - Skill 发现：_skill_discovery
  - HTTP 客户端：_http

本文件仅做 re-export，确保已有的 `from tool_call import xxx` 不会报错。
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ── 业务函数 re-export ───────────────────────────────────────────────────────
from capabilities.select_offer.service import select_offer, image_search_offer  # noqa: F401
from capabilities.shop_info.service import get_shop_and_tool_info  # noqa: F401
from capabilities.distribute.service import distribute_offer  # noqa: F401
from capabilities.offer_info.service import get_offer_info, get_batch_offer_info, extract_decision_factors  # noqa: F401
from capabilities.isv_token.service import fetch_isv_token, check_token_status  # noqa: F401
from capabilities.isv_token.token_store import get_token as get_isv_token, save_token as save_isv_token, is_token_expired  # noqa: F401

# ── Skill 发现 re-export ─────────────────────────────────────────────────────
from _skill_discovery import (  # noqa: F401
    discover_skill_directories as _discover_skill_directories,
    find_isv_skill,
    find_skill_by_name,
    find_best_isv_skill,
)

# ── HTTP 客户端 re-export（兼容旧调用方式）────────────────────────────────────
from _http import api_post_tool as api_post  # noqa: F401
