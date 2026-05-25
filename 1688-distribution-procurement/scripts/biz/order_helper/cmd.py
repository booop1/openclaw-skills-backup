#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""订单助手命令 - 自动跟单、采购下单、订单查询、旺旺催发"""

import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')))
from scripts._sys._output import print_output, print_error
from scripts.biz.order_helper.service import (
    auto_follow_order as _auto_follow_order,
    create_purchase_order as _create_purchase_order,
    get_order_status as _get_order_status,
    query_order,
    send_ww_message,
    query_ww_task_reply,
    batch_urge_sellers,
    generate_urge_message
)


# ==================== 自动跟单 ====================

def auto_follow_order(order_id: str = ""):
    """自动跟单 - 下游出单后自动完成采购"""
    try:
        if not order_id:
            print_output(False, "❌ 缺少必填参数 order_id", {})
            return
        result = _auto_follow_order(order_id=order_id)
        print_output(True, "## 自动跟单结果", result)
    except Exception as e:
        print_error(e)


# ==================== 采购下单 ====================

def create_purchase_order(sku_id: str = "", quantity: str = "", address: str = ""):
    """创建采购订单"""
    try:
        if not sku_id:
            print_output(False, "❌ 缺少必填参数 sku_id", {})
            return
        if not quantity:
            print_output(False, "❌ 缺少必填参数 quantity", {})
            return
        qty = int(quantity)
        addr = None
        if address:
            import json
            addr = json.loads(address)
        result = _create_purchase_order(sku_id=sku_id, quantity=qty, address=addr)
        print_output(True, "## 采购订单创建结果", result)
    except Exception as e:
        print_error(e)


# ==================== 订单查询（新增）====================

def query(
    order_id: str = "",
    create_start_time: str = "",
    create_end_time: str = "",
    pay_start_time: str = "",
    pay_end_time: str = "",
    order_status: str = "",
    refund_status: str = "",
    auto_default_today: str = "true"
):
    """
    查询1688分销订单

    用法：
      python3 scripts/cli.py order_helper query
      python3 scripts/cli.py order_helper query --order_id=xxx
      python3 scripts/cli.py order_helper query --order_status=waitbuyerreceive
      python3 scripts/cli.py order_helper query --create_start_time="2026-03-20 00:00:00"
    """
    try:
        result = query_order(
            order_id=order_id or None,
            create_start_time=create_start_time or None,
            create_end_time=create_end_time or None,
            pay_start_time=pay_start_time or None,
            pay_end_time=pay_end_time or None,
            order_status=order_status or None,
            refund_status=refund_status or None,
            auto_default_today=(auto_default_today.lower() != "false")
        )

        if result.get("success"):
            orders = result.get("orders", [])
            total_count = result.get("totalCount", len(orders))

            # 打印订单汇总
            _display_orders_summary(orders, total_count)

            print_output(True, f"查询完成，共 {total_count} 笔订单", result)
        else:
            print_output(False, f"查询失败：{result.get('error', '未知错误')}", result)
    except Exception as e:
        print_error(e)


def _display_orders_summary(orders: list, total_count: int):
    """打印订单汇总信息"""
    if not orders:
        print("暂无订单数据")
        return

    risk_count = sum(1 for o in orders if o.get("isRiskOrder", False))
    refund_count = sum(1 for o in orders if o.get('refundStatus') and o.get('refundStatus') != '')

    print(f"\n## 📊 订单汇总")
    print(f"- 总订单数：{total_count} 个")
    print(f"- 风险订单：{risk_count} 个")
    print(f"- 退款订单：{refund_count} 个")

    if risk_count > 0:
        print(f"\n### ⚠️ 风险订单")
        for order in orders:
            if order.get("isRiskOrder"):
                print(f"- {order.get('orderId')} | {order.get('sellerLoginId')} | {order.get('riskOrderDesc', '')}")


def get_order_status(order_id: str = ""):
    """查询订单状态"""
    try:
        if not order_id:
            print_output(False, "❌ 缺少必填参数 order_id", {})
            return
        result = _get_order_status(order_id=order_id)
        print_output(True, "## 订单状态", result)
    except Exception as e:
        print_error(e)


# ==================== 旺旺消息（新增）====================

def send(question: str = "", order_ids: str = ""):
    """
    发送旺旺消息

    用法：
      python3 scripts/cli.py order_helper send --question="请尽快发货" --order_ids=xxx
      python3 scripts/cli.py order_helper send --question="请尽快发货" --order_ids=xxx,yyy
    """
    try:
        if not question:
            print_output(False, "❌ 缺少必填参数 question", {})
            return
        if not order_ids:
            print_output(False, "❌ 缺少必填参数 order_ids", {})
            return

        order_id_list = [oid.strip() for oid in order_ids.split(",") if oid.strip()]
        result = send_ww_message(question=question, order_ids=order_id_list)
        task_id = result.get("task_id", "")
        print_output(True, f"✅ 消息发送成功，任务 ID：{task_id}", result)
    except Exception as e:
        print_error(e)


def query_reply(task_id: str = ""):
    """
    查询商家回复记录

    用法：
      python3 scripts/cli.py order_helper query_reply --task_id=xxx
    """
    try:
        if not task_id:
            print_output(False, "❌ 缺少必填参数 task_id", {})
            return

        result = query_ww_task_reply(task_id=task_id)
        has_reply = result.get("hasReply", False)
        replies = result.get("replies", [])

        if has_reply:
            md = f"✅ 商家已回复，共 {len(replies)} 条回复记录"
        else:
            md = "⚠️ 商家暂未回复"

        print_output(True, md, result)
    except Exception as e:
        print_error(e)


def urge(template: str = "default"):
    """
    批量催发风险订单

    用法：
      python3 scripts/cli.py order_helper urge
      python3 scripts/cli.py order_helper urge --template=polite
      python3 scripts/cli.py order_helper urge --template=urgent
    """
    try:
        # 先查询订单
        result = query_order(auto_default_today=True)
        if not result.get("success"):
            print_output(False, "查询订单失败", result)
            return

        orders = result.get("orders", [])
        if not orders:
            print_output(True, "暂无订单需要催发", {})
            return

        # 批量催发
        urge_result = batch_urge_sellers(orders, template=template)

        if urge_result.get("success"):
            md = f"""## 批量催发完成

**涉及卖家数**: {urge_result.get('total_sellers', 0)}
**发送成功**: {urge_result.get('sent', 0)}
**发送失败**: {urge_result.get('failed', 0)}
"""
            print_output(True, md, urge_result)
        else:
            print_output(False, urge_result.get("error", "催发失败"), urge_result)
    except Exception as e:
        print_error(e)
