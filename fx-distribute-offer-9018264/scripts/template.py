#!/usr/bin/env python3
"""
模板相关 HTTP 封装，与中台 `DcTemplateSkill` 一致（字段口径见同目录上级 SKILL.md）。

要点：
- templateGet 的 Query 参数名为 `id`，与列表项 `id` 同主键；详情 JSON 内对应字段名为 `templateId`。
- templateUpdate 的请求体为 DcTemplateSkill JSON，需含 `shopId`、`platform`、`templateId` 等待持久化字段。
- **`platform=pinduoduo`** 时：`percentage`（拼单价乘数）须为 **`1.xx` 小数**（如 **`1.07`、`1.08`**）。`template_update` 会对常见误填做 **单向纠偏**：整数 **`107/108`**、**`1080`、`10700`** 等会尽量还原为 **`1.07`、`1.08`**（仍受平台 **`≤1.08`** 校验）。单买价/参考价字段不在此函数内处理。
"""
import json
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Dict

from _api import SkillApiClient


def _normalize_pdd_groupon_percentage_for_update(payload: Dict) -> None:
    """拼多多 templateUpdate：`percentage` 须为拼单价乘数小数（如 1.07、1.08）。

    编排易犯错误：把用户「107%」写成 **10700**（误套抖音÷100）、**1080**、或仅 **107**，导致多次试提交。
    下游将 `percentage` 与上限 **1.08** 比较；整机 **107** 等会被当成 **107×** 触发「不能超过 1.08 倍」。

    纠偏优先级（仅用绝对值匹配，符号很少见）：
    1. 已在 **[1, 1.089]**：已是合法乘数，不改。
    2. ≥9999：**÷10000**（如 **10700 → 1.07**）。
    3. ≥999：**÷1000**（如 **1080、1070 → 1.08、1.07**）。
    4. **>10：÷100**（如 **107、108 → 1.07、1.08**）。
    5. 仍未落入乘数区间：至多 **6 次**再 **÷100**（兜底 **10700→107→1.07** 等与步 2 重叠情况）。

    无法落入 **[1, 1.089]** 的值保持原样，由下游报错。
    """
    raw = payload.get("percentage")
    if raw is None:
        return
    try:
        v = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError):
        return

    LOW, HI = Decimal("1"), Decimal("1.089")
    sign = Decimal("1") if v >= 0 else Decimal("-1")
    av = abs(v)

    def _emit(x: Decimal) -> None:
        scaled = (sign * abs(x)).quantize(Decimal("0.000001"), ROUND_HALF_UP)
        payload["percentage"] = float(scaled)

    if LOW <= av <= HI:
        _emit(av)
        return

    # 单次缩放：对齐常见手误量级
    if av >= Decimal("9999"):
        t = av / Decimal("10000")
        if LOW <= t <= HI:
            _emit(t)
            return

    if av >= Decimal("999"):
        t = av / Decimal("1000")
        if LOW <= t <= HI:
            _emit(t)
            return

    if av > Decimal("10"):
        t = av / Decimal("100")
        if LOW <= t <= HI:
            _emit(t)
            return

    # 链式 ÷100：如连续的「多写两位」
    tt = av
    for _ in range(6):
        if LOW <= tt <= HI:
            _emit(tt)
            return
        if tt < LOW:
            break
        tt = tt / Decimal("100")


def query_all(client: SkillApiClient, shop_id: str, platform: str) -> Dict:
    return client.get("/templateQueryAll", params={"shopId": shop_id, "platform": platform})


def template_get(client: SkillApiClient, shop_id: str, template_id: str, platform: str) -> Dict:
    return client.get("/templateGet", params={"shopId": shop_id, "id": template_id, "platform": platform})


def template_update(client: SkillApiClient, shop_id: str, platform: str, config_file: str) -> Dict:
    with open(config_file, "r", encoding="utf-8") as f:
        payload = json.load(f)
    payload["shopId"] = shop_id
    payload["platform"] = platform
    pf = (platform or "").strip().lower()
    if pf in ("pinduoduo", "pdd", "pddm"):
        _normalize_pdd_groupon_percentage_for_update(payload)
    return client.post("/templateUpdate", payload)


def region_level1(client: SkillApiClient, platform: str) -> Dict:
    """GET /region/level1：省名列表与 platform 无关，`platform` 仅参与请求签名。"""
    return client.get("/region/level1", params={"platform": platform})
