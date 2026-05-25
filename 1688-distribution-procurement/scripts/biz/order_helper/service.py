#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""订单助手 - 自动跟单、采购下单、订单查询、旺旺催发

功能：
1. 自动跟单 - 下游出单后自动完成采购
2. 采购下单 - 手动创建1688采购订单
3. 订单查询 - 查询1688分销订单（支持多条件筛选、风险订单识别）
4. 旺旺消息 - 发送旺旺消息给卖家、批量催发、查询商家回复
"""

import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')))
from scripts._sys._http import api_post
from scripts._sys._errors import ServiceError


# ==================== 配置常量 ====================

# 订单状态映射
ORDER_STATUS_MAP = {
    "cancel": "已取消",
    "cancelled": "已取消",
    "waitbuyerpay": "等待买家付款",
    "waitingsellerconfirm": "等待卖家确认",
    "waitbuyerreceive": "等待买家收货",
    "finish": "完成",
    "waitsellersend": "等待卖家发货",
    "success": "交易完成"
}

# 退款状态映射
REFUND_STATUS_MAP = {
    "": "无退款",
    "waitselleragree": "等待卖家同意",
    "refundsuccess": "退款成功",
    "refundclose": "退款关闭",
    "waitbuyermodify": "商家拒绝待修改",
    "waitbuyersend": "待寄回退货",
    "waitsellerreceive": "等待卖家确认收货",
    "waitbuyerreceive": "等待买家确认收货",
    "wait_seller_agree": "等待卖家同意",
    "refund_success": "退款成功",
    "refund_closed": "退款关闭",
    "wait_buyer_modify": "商家拒绝待修改",
    "wait_buyer_send": "待寄回退货",
    "wait_seller_receive": "等待卖家确认收货",
    "wait_buyer_receive": "等待买家确认收货"
}


# ==================== 自动跟单 ====================

def auto_follow_order(order_id: str) -> Dict:
    """
    自动跟单 - 下游出单后自动完成采购

    :param order_id: 下游订单ID
    :return: 跟单结果
    """
    body = {"orderId": order_id}
    result = api_post(tool_name="fx_auto_follow_order", body=body)
    return result


# ==================== 采购下单 ====================

def create_purchase_order(sku_id: str, quantity: int, address: Dict = None) -> Dict:
    """
    创建采购订单

    :param sku_id: SKU ID
    :param quantity: 采购数量
    :param address: 收货地址信息
    :return: 采购订单结果
    """
    body = {"skuId": sku_id, "quantity": quantity}
    if address:
        body["address"] = address
    result = api_post(tool_name="fx_create_purchase_order", body=body)
    return result


# ==================== 订单查询（新增）====================

def query_order(
    order_id: Optional[str] = None,
    create_start_time: Optional[str] = None,
    create_end_time: Optional[str] = None,
    pay_start_time: Optional[str] = None,
    pay_end_time: Optional[str] = None,
    order_status: Optional[str] = None,
    refund_status: Optional[str] = None,
    auto_default_today: bool = True
) -> Dict:
    """
    查询1688分销订单

    支持多种条件：订单ID、创建时间、支付时间、订单状态、退款状态
    自动识别风险订单

    :param order_id: 订单ID
    :param create_start_time: 创建开始时间
    :param create_end_time: 创建结束时间
    :param pay_start_time: 支付开始时间
    :param pay_end_time: 支付结束时间
    :param order_status: 订单状态
    :param refund_status: 退款状态
    :param auto_default_today: 是否默认查询当天
    :return: 订单查询结果
    """
    arguments = {}

    has_filter = any([
        order_id, create_start_time, create_end_time,
        pay_start_time, pay_end_time, order_status, refund_status
    ])

    if not has_filter and auto_default_today:
        default_times = get_date_range(days_back=1)
        create_start_time = default_times[0]
        create_end_time = default_times[1]

    if order_id:
        arguments["orderId"] = order_id
    if create_start_time:
        arguments["createStartTime"] = create_start_time
    if create_end_time:
        arguments["createEndTime"] = create_end_time
    if pay_start_time:
        arguments["payStartTime"] = pay_start_time
    if pay_end_time:
        arguments["payEndTime"] = pay_end_time
    if order_status:
        arguments["orderStatus"] = order_status
    if refund_status:
        arguments["refundStatus"] = refund_status

    response_data = api_post(tool_name="fx_query_order", body=arguments)

    model_data = response_data.get("model", {}) if isinstance(response_data, dict) else {}
    if not isinstance(model_data, dict):
        model_data = {}

    orders_data = model_data.get("orderList", [])
    total_count = model_data.get("totalCount", len(orders_data))

    parsed_orders = []
    for order in orders_data:
        parsed_orders.append(_parse_order(order))

    result = {
        "success": True,
        "orders": parsed_orders,
        "totalCount": total_count,
        "actualCount": len(parsed_orders),
        "queryStartTime": create_start_time,
        "queryEndTime": create_end_time
    }

    if total_count > 3000:
        result["warning"] = f"符合条件的订单共有 {total_count} 笔，但单次最多返回 3000 笔"

    return result


def _parse_order(order: Dict) -> Dict:
    """解析单个订单数据，包含风险判断"""
    status_code = order.get("orderStatus", "")
    refund_status_code = order.get("refundStatus", "")
    risk_order_desc = order.get("riskOrderDesc", "")

    is_risk_order = False
    if risk_order_desc:
        is_cancelled_or_completed = status_code.lower() in ["cancel", "cancelled", "finish", "success"]
        refund_ended = refund_status_code.lower() in [
            "refundsucceed", "refundsuccess", "refundclose", "success", "closed",
            "refund_success", "refund_closed"
        ]
        if not (is_cancelled_or_completed and refund_ended):
            is_risk_order = True

    return {
        "orderId": order.get("orderId"),
        "createTime": order.get("createTime"),
        "payTime": order.get("payTime"),
        "orderStatus": status_code,
        "orderStatusText": translate_order_status(status_code),
        "sellerLoginId": order.get("sellerLoginId"),
        "actualTotalFee": order.get("actualTotalFee"),
        "productName": order.get("productName"),
        "riskOrderDesc": risk_order_desc,
        "isRiskOrder": is_risk_order,
        "refundStatus": refund_status_code,
        "refundStatusText": translate_refund_status(refund_status_code)
    }


def get_order_status(order_id: str) -> Dict:
    """
    查询订单状态

    :param order_id: 订单ID
    :return: 订单状态
    """
    body = {"orderId": order_id}
    result = api_post(tool_name="fx_order_status", body=body)
    return result


# ==================== 旺旺消息（新增）====================

def send_ww_message(question: str, order_ids: List[str]) -> Dict:
    """
    发送旺旺消息给卖家

    :param question: 消息内容
    :param order_ids: 关联的订单ID列表
    :return: 发送结果（包含task_id）
    """
    if not question:
        raise ServiceError("参数错误：question 为必填参数")
    if not order_ids or not isinstance(order_ids, list):
        raise ServiceError("参数错误：order_ids 为必填参数")

    arguments = {
        "question": question,
        "orderIds": order_ids
    }

    response_data = api_post(tool_name="fx_send_ww", body=arguments)
    model_data = response_data.get("model") if isinstance(response_data, dict) else response_data

    if isinstance(model_data, str) and model_data:
        return {"success": True, "task_id": model_data}
    else:
        msg = response_data.get("msg", "发送失败") if isinstance(response_data, dict) else f"发送失败"
        raise ServiceError(msg)


def query_ww_task_reply(task_id: str) -> Dict:
    """
    查询商家回复记录

    :param task_id: 催发任务ID
    :return: 商家回复记录
    """
    if not task_id:
        raise ServiceError("参数错误：task_id 为必填参数")

    import json as _json

    response_data = api_post(tool_name="fx_ww_reply", body={"wwTaskId": task_id})
    model_data = response_data.get("model") if isinstance(response_data, dict) else None

    if isinstance(model_data, str):
        try:
            replies = _json.loads(model_data)
            if not isinstance(replies, list):
                replies = [replies] if replies else []
        except Exception:
            replies = []
    elif isinstance(model_data, list):
        replies = model_data
    elif isinstance(model_data, dict):
        replies = model_data.get("replyList", []) or model_data.get("records", []) or []
    else:
        replies = []

    return {"success": True, "hasReply": len(replies) > 0, "replies": replies}


def batch_urge_sellers(orders: List[Dict], template: str = "default") -> Dict:
    """
    批量催促卖家发货

    :param orders: 订单列表（自动筛选风险订单）
    :param template: 消息模板（default/polite/urgent）
    :return: 发送结果统计
    """
    if not orders:
        raise ServiceError("订单列表为空")

    seller_orders = defaultdict(list)
    risk_count = 0
    for order in orders:
        if order.get("isRiskOrder"):
            seller_id = order.get("sellerLoginId")
            if seller_id:
                seller_orders[seller_id].append(order)
                risk_count += 1

    if not seller_orders:
        return {
            "success": False,
            "error": "没有需要催促的风险订单",
            "total_orders_checked": len(orders),
            "risk_orders_found": 0
        }

    total_sent = 0
    total_failed = 0
    results = []

    for seller_login_id, orders_list in seller_orders.items():
        try:
            message = generate_urge_message(orders_list, template)
            order_ids = [o.get("orderId", "") for o in orders_list]
            result = send_ww_message(question=message, order_ids=order_ids)

            total_sent += 1
            results.append({
                "seller": seller_login_id,
                "orders_count": len(orders_list),
                "status": "success",
                "task_id": result.get("task_id")
            })
        except Exception as e:
            total_failed += 1
            results.append({
                "seller": seller_login_id,
                "orders_count": len(orders_list),
                "status": "failed",
                "error": str(e)
            })

    return {
        "success": True,
        "total_sellers": len(seller_orders),
        "sent": total_sent,
        "failed": total_failed,
        "details": results
    }


def generate_urge_message(orders: List[Dict], template: str = "default") -> str:
    """
    生成催发消息

    :param orders: 订单列表
    :param template: 消息模板类型（default/polite/urgent）
    :return: 催发消息内容
    """
    if not orders:
        return ""

    order_ids = ", ".join([o.get("orderId", "") for o in orders[:5]])
    if len(orders) > 5:
        order_ids += f" 等{len(orders)}个订单"

    if template == "polite":
        message = f"老板好，我这边有几个订单想催一下：{order_ids}，麻烦帮忙尽快安排发货哈，谢谢啦！"
    elif template == "urgent":
        message = f"老板，这几个订单已经超过 48 小时没有揽收了：{order_ids}，买家那边催得比较急，麻烦尽快处理一下哥！"
    else:
        message = f"老板您好，我这边有几个订单需要发货：{order_ids}，麻烦尽快处理一下哦，谢谢！"

    return message


# ==================== 辅助函数 ====================

def get_date_range(days_back: int = 7) -> Tuple[str, str]:
    """获取最近N天的时间范围"""
    today = datetime.now().date()
    start_date = today - timedelta(days=days_back - 1)
    end_date = today
    return (
        start_date.strftime("%Y-%m-%d") + " 00:00:00",
        end_date.strftime("%Y-%m-%d") + " 23:59:59"
    )


def translate_order_status(status_code: str) -> str:
    """翻译订单状态"""
    if not status_code:
        return "未知状态"
    return ORDER_STATUS_MAP.get(status_code.lower(), status_code)


def translate_refund_status(refund_status_code: str) -> str:
    """翻译退款状态"""
    if not refund_status_code:
        return "无退款"
    lower_code = refund_status_code.lower()
    if lower_code in REFUND_STATUS_MAP:
        return REFUND_STATUS_MAP[lower_code]
    return refund_status_code
