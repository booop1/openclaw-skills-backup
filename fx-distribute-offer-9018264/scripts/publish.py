#!/usr/bin/env python3
"""
铺货业务动作：对接中台 SkillController 实际接口。
task-submit → POST /task-submit
queryTaskNotes → POST /queryTaskNotes

字段与中台 MultipleCopyParamReq、CopyTakeNotesQueryVO 对齐，逻辑参考 douyin-shop-distribute-query/scripts。
"""
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from _api import ISVApiClient

# queryTaskNotes：脚本侧 snake_case → 后端 camelCase；淘宝场景下 body 仍用 dy* 字段名，由中台映射为 tb*
_QUERY_CONFIG_ALIASES = (
    ("source_product_id", "sourceProductId"),
    ("dy_product_id", "dyProductId"),
    ("tb_product_id", "dyProductId"),
    ("source_product_id_list", "sourceProductIdList"),
    ("dy_product_id_list", "dyProductIdList"),
    ("tb_product_id_list", "dyProductIdList"),
)

_QUERY_OPTIONAL_KEYS = (
    "keyword",
    "sourcePlatform",
    "dyKeyWord",
    "sourceProductId",
    "dyProductId",
    "sourceProductIdList",
    "dyProductIdList",
    "planName",
    "supplyName",
    "reason",
    "templateId",
    "planId",
    "distributionType",
    "productSellStatus",
)


def _merge_query_aliases(config: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(config)
    for snake, camel in _QUERY_CONFIG_ALIASES:
        if snake in out and out[snake] not in (None, "") and camel not in out:
            out[camel] = out[snake]
    return out


def _normalize_time_format(time_str: str, default_time: str = "00:00") -> str:
    """将时间字符串标准化为 yyyy-MM-dd HH:mm 格式。

    如果只传入日期（如 '2025-01-01'），自动补充时分。
    """
    if not time_str:
        return ""
    time_str = time_str.strip()
    # 如果只有日期，补充时分
    if len(time_str) == 10 and "-" in time_str:
        return f"{time_str} {default_time}"
    # 如果已经有时分，直接返回
    return time_str


def _default_time_range_last_24h() -> tuple:
    end = datetime.now().replace(second=0, microsecond=0)
    start = end - timedelta(days=1)
    return start.strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M")


def _normalize_shop_param_item(item: Dict[str, Any]) -> Dict[str, str]:
    """多店项：兼容 shop_id / shopId、template_id / templateId。"""
    sid = item.get("shop_id") if item.get("shop_id") is not None else item.get("shopId")
    if sid is None or str(sid).strip() == "":
        raise ValueError("shop_param_list 某项缺少 shop_id")
    tid = item.get("template_id")
    if tid is None:
        tid = item.get("templateId", "")
    name = item.get("name") or ""
    return {
        "shopId": str(sid).strip(),
        "templateId": str(tid) if tid is not None else "",
        "name": name,
    }


def promise_sign(client: ISVApiClient, shop_id: str, platform: str = "douyin") -> Dict:
    """签署商品复制承诺书接口"""
    params = {
        "shopId": str(shop_id),
        "platform": platform
    }
    return client.get("/promise", params)


def task_submit(
    client: ISVApiClient,
    product_urls: List[str],
    platform: str,
    shop_id: str,
    shop_name: str,
    template_id: str = "",
    main_shop_id: str = "",
    shop_param_list: Optional[List[Dict]] = None,
    goods_source: str = "",
    disposable_num: int = 1,
    ali_user: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict:
    """提交铺货（单店/多店）。

    platform=taobao 时 shopId/mainShopId 等为店铺名（旺旺名）；抖音为店铺数字 ID。
    dcSelfTitleDTOList 与中台 DcSelfTitleDTO 字段口径一致。
    """
    ali_product_urls = []
    for url_or_id in product_urls:
        if not url_or_id.lower().startswith("http"):
            full_url = f"https://detail.1688.com/offer/{url_or_id}.html"
        else:
            full_url = url_or_id
        ali_product_urls.append(full_url)

    dc_self_title_dto_list = [
        {"type": "self", "value": url, "platform": "1688"} for url in ali_product_urls
    ]

    if shop_param_list:
        built = [_normalize_shop_param_item(item) for item in shop_param_list]
        main = main_shop_id or shop_param_list[0].get("main_shop_id") or shop_param_list[0].get("shop_id") or shop_param_list[0].get("shopId")
        if main is None:
            main = built[0]["shopId"]
        payload = {
            "mainShopId": str(main),
            "platform": platform,
            "shopParamList": built,
            "aliProductUrls": ali_product_urls,
            "goodsSource": goods_source,
            "disposableNum": disposable_num,
            "aliUser": ali_user,
            "dcSelfTitleDTOList": dc_self_title_dto_list,
        }
    else:
        main = main_shop_id or shop_id
        payload = {
            "mainShopId": str(main),
            "platform": platform,
            "shopParamList": [
                {
                    "shopId": str(shop_id),
                    "templateId": str(template_id) if template_id is not None else "",
                    "name": shop_name,
                }
            ],
            "aliProductUrls": ali_product_urls,
            "goodsSource": goods_source,
            "disposableNum": disposable_num,
            "aliUser": ali_user,
            "dcSelfTitleDTOList": dc_self_title_dto_list,
        }

    # 透传 MultipleCopyParamReq 其余可选字段（camelCase 或见中台 VO）
    if extra:
        for k, v in extra.items():
            if v is not None:
                payload[k] = v

    # 首先尝试提交铺货
    result = client.post("/task-submit", payload)

    # 检查是否是承诺书未签署错误 - 检查确切的错误信息
    ret_msg = result.get("retMsg", "")
    if "存在未签署 商品复制承诺书 的店铺" in ret_msg:
        # 构造错误信息，包含用户需要了解的信息
        warning_message = (
            "在使用商品搬家、商品复制、商品采集功能进行商品数据上货时，请注意不同平台、不同类目属性的差异，以及属性是否必填等问题。"
            "部分属性可能会默认填上属性值，请在复制后认真核对商品信息是否有误，特别是涉及到商品价格、库存、属性、折扣、专利号、专利类型、3C认证编号、品牌等敏感信息。"
            "如有误，请及时进行修正，避免因商品信息错误而造成法律风险。"
            "如果未进行认真核对，可能会被官方平台判定违规或被职业打假人举报等，造成的一切后果由使用者本人或本单位自行承担。"
        )

        # 将警告信息加入返回结果中
        result["promise_warning"] = warning_message

        # 获取涉及的店铺ID
        shop_ids = []
        if shop_param_list:
            shop_ids = [item["shopId"] for item in built]
        else:
            shop_ids = [str(shop_id)]

        result["unauthorized_shops"] = shop_ids

    return result


def query_task_notes(
    client: ISVApiClient,
    platform: str,
    shop_id: str,
    shop_id_list: List[str],
    start_time: str = "",
    end_time: str = "",
    copy_status: str = "all",
    page_num: int = 1,
    page_size: int = 20,
    source_product_id: str = "",
    dy_product_id: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict:
    """查询铺货记录。

    shop_id / shop_id_list：抖音为店铺数字 ID；淘宝为店铺名列表（旺旺名与中台 VO 一致，须非空）。
    dy_product_id 与 CopyTakeNotesQueryVO 字段一致；淘宝分支由 SkillService 映射为 tb 商品 ID。
    start/end 均省略时默认近 24 小时；支持 extra 透传可选筛选字段。
    """
    config = _merge_query_aliases(
        {
            "shop_id": shop_id,
            "platform": platform,
            "shop_id_list": shop_id_list,
            "start_time": start_time,
            "end_time": end_time,
            "copy_status": copy_status,
            "page_num": page_num,
            "page_size": page_size,
            "source_product_id": source_product_id,
            "dy_product_id": dy_product_id,
        }
    )
    if extra:
        config.update(extra)
    config = _merge_query_aliases(config)

    st = _normalize_time_format(config.get("start_time") or config.get("startTime") or "", "00:00")
    et = _normalize_time_format(config.get("end_time") or config.get("endTime") or "", "23:59")

    if not st and not et:
        st, et = _default_time_range_last_24h()
    elif not st or not et:
        raise ValueError(
            "start_time 与 end_time 须同时填写（格式 yyyy-MM-dd 或 yyyy-MM-dd HH:mm），或二者均省略以使用默认近24小时"
        )

    sid = str(config.get("shop_id") or "").strip()
    plat = (config.get("platform") or "douyin").strip()
    shops = config.get("shop_id_list")
    if not shops or not isinstance(shops, list) or len(shops) == 0:
        raise ValueError("shop_id_list 必须为非空数组")

    shop_id_list_norm = [str(x).strip() for x in shops if str(x).strip()]

    copy_st = (config.get("copy_status") or config.get("copyStatus") or "all").strip()
    pn = int(config.get("page_num") or config.get("pageNum") or 1)
    ps = int(config.get("page_size") or config.get("pageSize") or 20)

    payload: Dict[str, Any] = {
        "shopId": sid,
        "platform": plat,
        "startTime": st,
        "endTime": et,
        "shopIdList": shop_id_list_norm,
        "copyStatus": copy_st,
        "pageNum": pn,
        "pageSize": ps,
    }

    for k in _QUERY_OPTIONAL_KEYS:
        if k in config and config[k] not in (None, ""):
            payload[k] = config[k]

    return client.post("/queryTaskNotes", payload)
