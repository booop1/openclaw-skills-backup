#!/usr/bin/env python3
import json
from typing import Dict, Optional

from _api import SkillApiClient


def _load_json(json_str: str, json_file: str) -> Dict:
    if json_file:
        with open(json_file, "r", encoding="utf-8") as f:
            return json.load(f)
    if json_str:
        return json.loads(json_str)
    return {}


def _norm_platform(platform: str) -> str:
    p = (platform or "douyin").strip().lower()
    # 拼多多别名统一归一化
    if p in ("pdd", "pddm", "pinduoduo"):
        return "pinduoduo"
    return p


def _dy_edit_type_to_tb_history(edit_type: str) -> str:
    """抖音 history 用 1/11；淘宝历史接口用 title / priceV2。"""
    et = str(edit_type).strip()
    if et == "1":
        return "title"
    if et == "11":
        return "priceV2"
    raise ValueError(f"不支持的 editType={edit_type}，淘宝历史仅支持 1→title、11→priceV2")


def price_preview(client: SkillApiClient, platform: str, payload: Dict) -> Dict:
    plat = _norm_platform(platform)
    if plat == "taobao":
        return client.post("/tb/batch/price/preview", payload, params=None)
    if plat == "pinduoduo":
        # 不向抖店改价链路转发：避免出现「成功但 retData 为空」的误判（见 SKILL.md 拼多多批量改价说明）
        return {
            "retCode": "1000",
            "retMsg": "拼多多暂不支持批量改价，请在拼多多商家后台手动调价。",
            "retData": None,
        }
    return client.post("/priceModification/preview", payload, params={"platform": platform})


def price_update(client: SkillApiClient, platform: str, payload: Dict) -> Dict:
    plat = _norm_platform(platform)
    if plat == "taobao":
        return client.post("/tb/batch/price/submit", payload, params=None)
    if plat == "pinduoduo":
        return {
            "retCode": "1000",
            "retMsg": "拼多多暂不支持批量改价，请在拼多多商家后台手动调价。",
            "retData": None,
        }
    return client.post("/priceModification/update", payload, params={"platform": platform})


def title_preview(client: SkillApiClient, platform: str, payload: Dict) -> Dict:
    plat = _norm_platform(platform)
    if plat == "taobao":
        return client.post("/tb/batch/title/preview", payload, params=None)
    if plat == "pinduoduo":
        return client.post("/pdd/batch/title/preview", payload, params=None)
    return client.post("/titleModification/preview", payload, params={"platform": platform})


def title_submit(client: SkillApiClient, platform: str, payload: Dict) -> Dict:
    plat = _norm_platform(platform)
    if plat == "taobao":
        return client.post("/tb/batch/title/submit", payload, params=None)
    if plat == "pinduoduo":
        return client.post("/pdd/batch/title/submit", payload, params=None)
    return client.post("/titleModification/submit", payload, params={"platform": platform})


def history(client: SkillApiClient, platform: str, shop_id: str, edit_type: str, page_num: int, page_size: int) -> Dict:
    plat = _norm_platform(platform)
    if plat == "taobao":
        body = {
            "shopName": shop_id,
            "editType": _dy_edit_type_to_tb_history(edit_type),
            "pageNum": page_num,
            "pageSize": page_size,
        }
        return client.request_json("GET", "/tb/batch/history", body)
    if plat == "pinduoduo":
        # 拼多多历史接口：GET /pdd/batch/history，RequestBody 传 PddSkillBatchHistoryReq
        # editType 可直接传数字字符串（"1"→标题，"11"→价格），服务端 normalizePddSkillBatchHistoryEditType 处理
        body = {
            "shopId": shop_id,
            "editType": str(edit_type),
            "pageNum": page_num,
            "pageSize": page_size,
        }
        return client.request_json("GET", "/pdd/batch/history", body)
    params = {
        "platform": platform,
        "shopId": shop_id,
        "editType": edit_type,
        "pageNum": page_num,
        "pageSize": page_size,
    }
    return client.get("/batchEdit/history", params=params)


def history_detail(
    client: SkillApiClient,
    platform: str,
    shop_id: str,
    history_id: int,
    edit_type: int,
    product_id: str,
    exe_status: Optional[str],
    page_num: int,
    page_size: int,
) -> Dict:
    plat = _norm_platform(platform)
    if plat == "taobao":
        body = {
            "shopName": shop_id,
            "historyId": history_id,
            "editType": _dy_edit_type_to_tb_history(str(edit_type)),
            "productId": product_id or "",
            "pageNum": page_num,
            "pageSize": page_size,
            "newVersionEdit": True,
        }
        if exe_status is not None and str(exe_status).strip() != "":
            try:
                body["exeStatus"] = int(str(exe_status).strip())
            except ValueError:
                body["exeStatus"] = exe_status
        return client.request_json("GET", "/tb/batch/history-detail", body)
    if plat == "pinduoduo":
        # 拼多多历史详情：GET /pdd/batch/history-detail，RequestBody 传 PddSkillBatchHistoryDetailReq
        body = {
            "shopId": shop_id,
            "historyId": history_id,
            "editType": str(edit_type),
            "productId": product_id or "",
            "pageNum": page_num,
            "pageSize": page_size,
        }
        if exe_status is not None and str(exe_status).strip() != "":
            try:
                body["exeStatus"] = int(str(exe_status).strip())
            except ValueError:
                body["exeStatus"] = exe_status
        return client.request_json("GET", "/pdd/batch/history-detail", body)
    params = {
        "platform": platform,
        "shopId": shop_id,
        "historyId": history_id,
        "editType": edit_type,
        "productId": product_id,
        "exeStatus": exe_status or "",
        "pageNum": page_num,
        "pageSize": page_size,
    }
    return client.get("/batchEdit/historyDetail", params=params)


def ensure_tb_title_batch_payload(payload: Dict) -> None:
    """
    淘宝批量改标题：仅支持 titleMode=REPLACE_KEYWORD（批量替换关键字）或 NEW_TITLE（全文统一新标题）。
    若未传 titleMode 且携带抖音语义的 editTypeList，则做单模式兼容映射；混用 10+80 或未识别码则抛错。
    """
    if not isinstance(payload, dict):
        return
    tm = payload.get("titleMode")
    if tm is not None and str(tm).strip() != "":
        payload.pop("editTypeList", None)
        return
    raw_et = payload.get("editTypeList")
    if raw_et is None:
        return
    if isinstance(raw_et, list) and len(raw_et) == 0:
        payload.pop("editTypeList", None)
        return
    nums = []
    if isinstance(raw_et, list):
        for x in raw_et:
            try:
                nums.append(int(x))
            except (TypeError, ValueError):
                continue
    has_10 = 10 in nums
    has_80 = 80 in nums
    if has_10 and has_80:
        raise ValueError(
            "淘宝批量改标题不支持同时替换关键字与全文新标题，请拆成两次操作；"
            "并显式使用 titleMode=REPLACE_KEYWORD 或 NEW_TITLE。"
        )
    if has_80:
        payload["titleMode"] = "NEW_TITLE"
    elif has_10:
        payload["titleMode"] = "REPLACE_KEYWORD"
    else:
        raise ValueError(
            "淘宝批量改标题须传 titleMode=REPLACE_KEYWORD 或 NEW_TITLE；"
            "若临时使用 editTypeList，仅允许单独包含 10（替换）或单独包含 80（新标题）。"
        )
    payload.pop("editTypeList", None)


def ensure_payload(
    shop_id: str, edit_type: str, payload_json: str, payload_file: str, platform: str = "douyin"
) -> Dict:
    payload = _load_json(payload_json, payload_file)
    plat = _norm_platform(platform)
    if plat == "taobao":
        name = (payload.get("shopName") or payload.get("shopId") or shop_id or "").strip()
        payload["shopName"] = name
        payload.pop("shopId", None)
        if not payload.get("tbProductId") and payload.get("dyProductId"):
            payload["tbProductId"] = payload.get("dyProductId")
        if not payload.get("shopNameList") and payload.get("shopIdList"):
            payload["shopNameList"] = list(payload.get("shopIdList") or [])
    elif plat == "pinduoduo":
        # 拼多多批量标题：shopId 为数字店铺 ID；editType 在 PddSkillBatchTitleReq 为 Integer
        payload.setdefault("shopId", shop_id)
        if edit_type and str(edit_type).strip():
            try:
                payload.setdefault("editType", int(edit_type))
            except ValueError:
                payload.setdefault("editType", edit_type)
        # rangeFilter.shopId 与顶层 shopId 保持一致
        rf = payload.get("rangeFilter")
        if isinstance(rf, dict) and not rf.get("shopId"):
            rf["shopId"] = shop_id
    else:
        payload.setdefault("shopId", shop_id)
        if edit_type in ("1", "11"):
            payload.setdefault("editType", edit_type)
    return payload
