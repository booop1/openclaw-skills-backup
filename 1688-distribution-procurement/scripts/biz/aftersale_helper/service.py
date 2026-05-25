#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""售后助手 - 售后处理、退款退货"""

import os
import sys
from typing import Dict, List

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')))
from scripts._sys._http import api_post
from scripts._sys._errors import ServiceError


def create_refund(order_id: str, reason: str, amount: float = None) -> Dict:
    """
    创建退款申请

    :param order_id: 订单ID
    :param reason: 退款原因
    :param amount: 退款金额（可选，默认全额）
    :return: 退款申请结果
    """
    body = {"orderId": order_id, "reason": reason}
    if amount:
        body["amount"] = amount
    result = api_post(tool_name="fx_create_refund", body=body)
    return result


def create_return(order_id: str, reason: str, logistics: Dict = None) -> Dict:
    """
    创建退货申请

    :param order_id: 订单ID
    :param reason: 退货原因
    :param logistics: 退货物流信息
    :return: 退货申请结果
    """
    body = {"orderId": order_id, "reason": reason}
    if logistics:
        body["logistics"] = logistics
    result = api_post(tool_name="fx_create_return", body=body)
    return result


def get_aftersale_list(order_id: str = None, status: str = None) -> Dict:
    """
    查询售后列表

    :param order_id: 订单ID（可选）
    :param status: 售后状态（可选）
    :return: 售后列表
    """
    body = {}
    if order_id:
        body["orderId"] = order_id
    if status:
        body["status"] = status
    result = api_post(tool_name="fx_aftersale_list", body=body)
    return result
