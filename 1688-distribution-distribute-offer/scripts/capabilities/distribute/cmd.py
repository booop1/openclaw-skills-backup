#!/usr/bin/env python3
"""铺货执行命令 — CLI 入口"""

COMMAND_NAME = "distribute"
COMMAND_DESC = "执行铺货"

import json
import os
import sys

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..')))

from _output import print_output, print_error
from capabilities.distribute.service import distribute_offer

def main():
    import argparse
    parser = argparse.ArgumentParser(description=COMMAND_DESC)
    parser.add_argument("--app-key", required=True, help="三方服务商 appKey")
    parser.add_argument("--shop-code", required=True, help="目标店铺编码")
    parser.add_argument("--channel", required=True, help="目标渠道，如 douyin")
    parser.add_argument("--offer-ids", required=True, help="商品 ID，逗号分隔")
    args = parser.parse_args()

    try:
        out_shop_list = [{"code": args.shop_code, "channel": args.channel}]
        result = distribute_offer(
            app_key=args.app_key,
            out_shop_list=out_shop_list,
            offer_id_list=args.offer_ids,
        )
        error_code = str(result.get("errorCode", ""))
        success_count = result.get("successCount", 0)
        fail_count = result.get("failCount", 0)
        all_count = result.get("allCount", 0)

        if error_code in ("200", "0"):
            md = f"✅ 铺货完成！成功 {success_count} 件，共 {all_count} 件"
        elif error_code == "210":
            md = f"⚠️ 铺货部分成功。成功 {success_count} 件，失败 {fail_count} 件，共 {all_count} 件"
        elif error_code == "511":
            md = "❌ 铺货失败：下游店铺授权信息已失效，请重新授权后再试"
        elif error_code == "512":
            md = "❌ 铺货失败：您未完成铺货设置，请先完成设置后再铺货"
        else:
            md = "❌ 铺货失败：三方工具服务请求错误，请稍后重试或联系技术支持"

        print_output(error_code in ("200", "210"), md, result)
    except Exception as e:
        print_error(e)

if __name__ == "__main__":
    main()
