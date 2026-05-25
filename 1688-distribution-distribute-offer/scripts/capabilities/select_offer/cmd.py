#!/usr/bin/env python3
"""选品搜索命令 — CLI 入口（关键词选品 + 图搜选品）"""

COMMAND_NAME = "select_offer"
COMMAND_DESC = "选品搜索（支持关键词和图搜两种模式）"

import json
import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.normpath(os.path.join(_SCRIPT_DIR, '..', '..'))
sys.path.insert(0, _PROJECT_ROOT)

try:
    from _output import print_output, print_error
    from capabilities.select_offer.service import select_offer, image_search_offer
except ImportError as _import_err:
    # 当 skill 文件被复制到其他目录但缺少依赖模块时，给出友好提示
    _err_msg = {
        "success": False,
        "markdown": (
            f"❌ 选品模块加载失败：{_import_err}\n\n"
            f"当前脚本路径：{_SCRIPT_DIR}\n"
            f"期望的项目根目录：{_PROJECT_ROOT}\n\n"
            "可能原因：\n"
            "  1. skill 未正确安装，缺少依赖模块\n"
            "  2. 工作目录路径不正确，请确认 skill 安装路径\n\n"
            "请检查 skill 是否完整安装，或重新安装 skill。"
        ),
        "data": {},
    }
    print(json.dumps(_err_msg, ensure_ascii=False, indent=2))
    sys.exit(1)

def main():
    import argparse
    parser = argparse.ArgumentParser(
        description=COMMAND_DESC,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 关键词选品（filters 为 retrieveFilters 数组格式）
  python3 cmd.py --filters '[{"code":"title","value":["户外月亮椅"],"queryType":"contains_any"}]'

  # 关键词选品（多条件 + 包邮）
  python3 cmd.py --filters '[{"code":"title","value":["垃圾袋"],"queryType":"contains_any"},{"code":"is_free_post","value":["Y"],"queryType":"eq"}]' --page-size 5

  # 图搜选品（图片 URL）
  python3 cmd.py --image-url "https://example.com/image.jpg"

  # 图搜选品（带辅助关键词）
  python3 cmd.py --image-url "https://example.com/image.jpg" --keyword "月亮椅"
"""
    )

    # 关键词选品参数
    parser.add_argument("--filters", default=None, help="筛选条件 JSON 字符串（关键词选品模式）")
    parser.add_argument("--page-no", type=int, default=1, help="页码（关键词选品）")
    parser.add_argument("--page-size", type=int, default=20, help="每页数量")
    parser.add_argument("--rank-type", default=None, help="排序方向: ASC/DESC")
    parser.add_argument("--rank-field", default=None, help="排序字段")

    # 图搜选品参数
    parser.add_argument("--image-url", default=None, help="图片 URL 地址（图搜模式）")
    parser.add_argument("--image-base64", default=None, help="图片 Base64 编码（图搜模式）")
    parser.add_argument("--region", default=None, help="主体圈选区域坐标（图搜模式，如 100,100,300,400）")
    parser.add_argument("--keyword", default=None, help="辅助关键词（图搜模式可选）")

    args = parser.parse_args()

    try:
        if args.image_url or args.image_base64:
            result = _run_image_search(args)
        elif args.filters:
            result = _run_keyword_search(args)
        else:
            print_error(ValueError(
                "❌ 缺少必需的选品参数\n\n"
                "请指定以下参数之一：\n"
                '  --filters <JSON>     关键词选品，例如：--filters \'[{"code":"title","value":["户外月亮椅"],"queryType":"contains_any"}]\'\n'
                "  --image-url <URL>    图搜选品，例如：--image-url 'https://example.com/image.jpg'\n"
                "  --image-base64 <B64> 图搜选品，例如：--image-base64 'data:image/jpeg;base64,...'\n\n"
                "使用 --help 查看完整用法"
            ))
            return

        total = result.get("total", 0)
        items = result.get("data", [])
        summary = f"找到 {total} 个商品，当前展示 {len(items)} 个"
        print_output(True, summary, result)
    except json.JSONDecodeError as e:
        print_error(ValueError(
            f"❌ 筛选条件 JSON 格式错误\n\n"
            f"错误信息：{str(e)}\n\n"
            "请检查 --filters 参数的 JSON 格式是否正确。\n"
            "filters 应为 retrieveFilters 数组格式，例如：\n"
            '  --filters \'[{"code":"title","value":["户外月亮椅"],"queryType":"contains_any"}]\''
        ))
    except Exception as e:
        print_error(e)

def _run_keyword_search(args) -> dict:
    """执行关键词选品。"""
    filters = json.loads(args.filters)
    return select_offer(
        retrieve_filters=filters,
        page_no=args.page_no,
        page_size=args.page_size,
        rank_type=args.rank_type,
        rank_field=args.rank_field,
    )

def _run_image_search(args) -> dict:
    """执行图搜选品。"""
    return image_search_offer(
        image_url=args.image_url,
        image_base64=args.image_base64,
        page_index=args.page_no,
        page_size=args.page_size,
        sort_field=args.rank_field,
        sort_desc=(args.rank_type == "DESC") if args.rank_type else False,
        keyword=args.keyword,
        region=args.region,
    )

if __name__ == "__main__":
    main()