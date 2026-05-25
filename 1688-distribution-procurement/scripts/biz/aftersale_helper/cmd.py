#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""售后助手命令"""

import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')))
from scripts._sys._output import print_output, print_error
from scripts.biz.aftersale_helper.service import create_refund as _create_refund
from scripts.biz.aftersale_helper.service import create_return as _create_return
from scripts.biz.aftersale_helper.service import get_aftersale_list as _get_aftersale_list


def create_refund(order_id: str = "", reason: str = "", amount: str = ""):
    """创建退款申请"""
    try:
        if not order_id:
            print_output(False, "❌ 缺少必填参数 order_id", {})
            return
        if not reason:
            print_output(False, "❌ 缺少必填参数 reason", {})
            return
        amt = float(amount) if amount else None
        result = _create_refund(order_id=order_id, reason=reason, amount=amt)
        print_output(True, "## 退款申请结果", result)
    except Exception as e:
        print_error(e)


def create_return(order_id: str = "", reason: str = "", logistics: str = ""):
    """创建退货申请"""
    try:
        if not order_id:
            print_output(False, "❌ 缺少必填参数 order_id", {})
            return
        if not reason:
            print_output(False, "❌ 缺少必填参数 reason", {})
            return
        log = None
        if logistics:
            import json
            log = json.loads(logistics)
        result = _create_return(order_id=order_id, reason=reason, logistics=log)
        print_output(True, "## 退货申请结果", result)
    except Exception as e:
        print_error(e)


def get_aftersale_list(order_id: str = "", status: str = ""):
    """查询售后列表"""
    try:
        result = _get_aftersale_list(order_id=order_id if order_id else None,
                                     status=status if status else None)
        print_output(True, "## 售后列表", result)
    except Exception as e:
        print_error(e)
