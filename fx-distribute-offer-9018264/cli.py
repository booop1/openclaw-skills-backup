#!/usr/bin/env python3
import argparse
import json
import os
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _api import ISVApiClient, SkillApiClient  # noqa: E402
from batch_edit import (  # noqa: E402
    ensure_payload,
    ensure_tb_title_batch_payload,
    history,
    history_detail,
    price_preview,
    price_update,
    title_preview,
    title_submit,
)
from publish import query_task_notes, task_submit  # noqa: E402
from template import query_all, region_level1, template_get, template_update  # noqa: E402

FLOW_PUBLISH_COMMANDS = {"publish", "log", "promise"}
FLOW_TEMPLATE_COMMANDS = {"list", "get", "update", "region"}
FLOW_BATCH_COMMANDS = {
    "price_preview",
    "price_update",
    "title_preview",
    "title_submit",
    "history",
    "history_detail",
}


def output(success: bool, markdown: str, data: dict):
    print(json.dumps({"success": success, "markdown": markdown, "data": data}, ensure_ascii=False))


def token_of(token: str) -> str:
    return token


def _is_ok(resp: dict) -> bool:
    return isinstance(resp, dict) and resp.get("retCode") == "0000"


def _count_history_records(resp: dict) -> int:
    rd = (resp or {}).get("retData")
    if isinstance(rd, dict):
        records = rd.get("records")
        if isinstance(records, list):
            return len(records)
        items = rd.get("list") or rd.get("data")
        if isinstance(items, list):
            return len(items)
    if isinstance(rd, list):
        return len(rd)
    return 0


def _tb_batch_preview_markdown(resp: dict, heading: str) -> str:
    """淘宝批量修改预览结果Markdown（淘宝专用，与抖店分流）"""
    if not _is_ok(resp):
        return f"## {heading}\n\n{_safe_md((resp or {}).get('retMsg', '请求失败'))}"
    return (
        f"## {heading}\n\n淘宝侧结果为下游分页 Map，结构与抖店不同；编排请读取 `data.raw.retData`，"
        "向用户只摘要成功/失败与条数。"
    )


def _safe_str(value) -> str:
    """通用字符串安全处理（抖音/淘宝共用）"""
    if value is None:
        return ""
    return str(value).strip()


def _safe_md(value) -> str:
    text = _safe_str(value)
    if not text:
        return "-"
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _to_bool(value, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "1", "yes", "y", "on"):
            return True
        if v in ("false", "0", "no", "n", "off", ""):
            return False
    return default


def _is_empty_value(value) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _is_price_formula_mode(payload: dict) -> bool:
    if not isinstance(payload, dict):
        return False
    value = payload.get("priceTy")
    return _safe_str(value) == "1"


def _apply_price_formula_defaults(payload: dict):
    out = dict(payload or {})
    applied = []
    if not _is_price_formula_mode(out):
        return out, applied

    defaults = {
        "firstPercent": 100,
        "sum": 0,
        "subtract": 0,
        "finalPercent": 100,
    }
    for key, default_val in defaults.items():
        if _is_empty_value(out.get(key)):
            out[key] = default_val
            applied.append(key)

    missing = [k for k in defaults if _is_empty_value(out.get(k))]
    if missing:
        raise ValueError(f"priceTy=1(公式) 时参数不完整，缺少: {', '.join(missing)}")
    return out, applied


def _has_price_modify_fields(payload: dict) -> bool:
    if not isinstance(payload, dict):
        return False
    keys = ("priceTy", "newPrice", "firstPercent", "sum", "subtract", "finalPercent")
    for key in keys:
        if key not in payload:
            continue
        value = payload.get(key)
        if value is None:
            continue
        if isinstance(value, str) and value.strip() == "":
            continue
        return True
    return False


def _join_sku_name(*parts) -> str:
    cleaned = [_safe_str(x) for x in parts]
    cleaned = [x for x in cleaned if x and x.lower() != "null"]
    return "/".join(cleaned)


def _calc_effective_select_all_count(payload: dict):
    total_raw = payload.get("total")
    try:
        total = int(total_raw)
    except (TypeError, ValueError):
        return None, None, None

    exclude_list = payload.get("excludeProductIdList")
    exclude_count = len(exclude_list) if isinstance(exclude_list, list) else 0
    effective_count = max(total - exclude_count, 0)
    return total, exclude_count, effective_count


def _extract_records(resp: dict):
    ret_data = (resp or {}).get("retData")
    if isinstance(ret_data, list):
        return ret_data
    if isinstance(ret_data, dict):
        records = ret_data.get("records")
        if isinstance(records, list):
            return records
    return []


def _first_non_empty(record: dict, keys):
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            if value.strip() == "" or value.strip().lower() == "null":
                continue
            return value
        return value
    return None


def _format_price_preview_items(resp: dict):
    items = []
    for record in _extract_records(resp):
        if not isinstance(record, dict):
            continue

        skus = []
        sku_rows = record.get("dyProductSpecPrices")
        if isinstance(sku_rows, list):
            for sku in sku_rows:
                if not isinstance(sku, dict):
                    continue
                skus.append(
                    {
                        "skuName": _join_sku_name(
                            sku.get("specDetailName1"),
                            sku.get("specDetailName2"),
                            sku.get("specDetailName3"),
                        ),
                        "afterPrice": sku.get("afterPrice"),
                        "convertUnitPrice": sku.get("convertUnitPrice"),
                    }
                )

        items.append(
            {
                "title": record.get("title"),
                "imgUrl": record.get("imgUrl"),
                "productId": record.get("productId"),
                "statusDetailNew": record.get("statusDetailNew"),
                "discountPrice": record.get("discountPrice"),
                "dyProductSpecPrices": skus,
            }
        )
    return items


def _format_title_preview_items(resp: dict, is_preview: bool):
    items = []
    for record in _extract_records(resp):
        if not isinstance(record, dict):
            continue

        after_title = _first_non_empty(record, ("title", "pageAfterContent", "afterTitle", "newTitle"))
        before_title = _first_non_empty(record, ("beforeTitle", "beforeContent", "oldTitle", "title"))
        current_title = _first_non_empty(record, ("title", "beforeTitle", "beforeContent", "oldTitle"))
        item = {
            "title": after_title if is_preview else current_title,
            "imgUrl": record.get("imgUrl"),
            "productId": record.get("productId"),
            "statusDetailNew": record.get("statusDetailNew"),
            "discountPrice": record.get("discountPrice"),
        }
        if is_preview:
            item["beforeTitle"] = before_title
        items.append(item)
    return items


def _build_price_preview_markdown(items: list, is_preview: bool) -> str:
    lines = [
        ("## 价格预览结果" if is_preview else "## 价格商品列表查询结果"),
        "",
        f"{'预览请求' if is_preview else '列表查询'}执行成功，共返回 {len(items)} 条商品。",
        "",
        (
            "> 提示：`defaultPage=false` 为预览模式，SKU 中 `afterPrice` 为修改后价格，`convertUnitPrice` 为原价。"
            if is_preview
            else "> 提示：`defaultPage=true` 为商品列表查询模式（通过预览接口查询），不是修改历史记录查询。"
        ),
    ]
    if not items:
        return "\n".join(lines)

    for idx, item in enumerate(items, start=1):
        lines.extend(
            [
                "",
                f"### 商品 {idx}",
                "",
                f"- 商品标题：{_safe_md(item.get('title'))}",
                f"- 商品ID：{_safe_md(item.get('productId'))}",
                f"- 商品状态：{_safe_md(item.get('statusDetailNew'))}",
                f"- 商品价格：{_safe_md(item.get('discountPrice'))}",
                f"- 商品主图：{_safe_md(item.get('imgUrl'))}",
            ]
        )
        skus = item.get("dyProductSpecPrices") or []
        if not skus:
            lines.extend(["", "SKU 预览：无数据"])
            continue

        lines.extend(
            [
                "",
                (
                    "| SKU名称 | 原价(convertUnitPrice) | 修改后(afterPrice) |"
                    if is_preview
                    else "| SKU名称 | 当前价格(convertUnitPrice) |"
                ),
                ("|---|---|---|" if is_preview else "|---|---|"),
            ]
        )
        for sku in skus:
            if is_preview:
                lines.append(
                    f"| {_safe_md((sku or {}).get('skuName'))} | {_safe_md((sku or {}).get('convertUnitPrice'))} | {_safe_md((sku or {}).get('afterPrice'))} |"
                )
            else:
                lines.append(
                    f"| {_safe_md((sku or {}).get('skuName'))} | {_safe_md((sku or {}).get('convertUnitPrice'))} |"
                )

    return "\n".join(lines)


def _build_title_preview_markdown(items: list, is_preview: bool) -> str:
    lines = [
        ("## 标题预览结果" if is_preview else "## 标题商品列表查询结果"),
        "",
        f"{'预览请求' if is_preview else '列表查询'}执行成功，共返回 {len(items)} 条商品。",
        "",
        (
            "> 提示：`defaultPage=false` 为预览模式，`title` 为修改后标题，`beforeTitle` 为修改前标题。"
            if is_preview
            else "> 提示：`defaultPage=true` 为商品列表查询模式（通过预览接口查询），不是修改历史记录查询。"
        ),
    ]
    if not items:
        return "\n".join(lines)

    lines.append("")
    if is_preview:
        lines.extend(
            [
                "| 商品ID | 修改前标题(beforeTitle) | 修改后标题(title) | 商品状态 | 商品价格 |",
                "|---|---|---|---|---|",
            ]
        )
        for item in items:
            lines.append(
                f"| {_safe_md(item.get('productId'))} | {_safe_md(item.get('beforeTitle'))} | {_safe_md(item.get('title'))} | {_safe_md(item.get('statusDetailNew'))} | {_safe_md(item.get('discountPrice'))} |"
            )
    else:
        lines.extend(
            [
                "| 商品ID | 当前标题(title) | 商品状态 | 商品价格 |",
                "|---|---|---|---|",
            ]
        )
        for item in items:
            lines.append(
                f"| {_safe_md(item.get('productId'))} | {_safe_md(item.get('title'))} | {_safe_md(item.get('statusDetailNew'))} | {_safe_md(item.get('discountPrice'))} |"
            )
    return "\n".join(lines)


# ============== 模板字段映射（抖店）==============
PUSH_TYPE_MAP = {"1": "立即上架", "2": "放入仓库", "3": "放至草稿箱"}
PUSH_TYPE_AUTO_MAP = {"true": "是", "false": "否", "1": "是", "0": "否"}
IS_POSTAGE_MAP = {"0": "不包邮加钱", "1": "使用邮费百分比"}
SELLING_PRICE_OPTION_MAP = {
    "1": "通过价格公式计算",
    "2": "所有商品所有 SKU 设置为统一价格",
    "3": "非标准公式/统一价模式",
}
SALES_TYPE_MAP = {"1": "批发价", "2": "代发价"}
PRICE_TYPE_MAP = {"1": "无代发跳过", "2": "使用批发价"}
CHECK_BOX_STATUS_MAP = {"1": "库存统一设置", "2": "库存小于阈值时设为 0"}

# 模板详情第三列：首次展示即可读的「可选值/释义」（全中文，不出现 JSON 字段名）
_HINT_PUSH_TYPE = "可选：1 立即上架；2 放入仓库；3 放至草稿箱"
_HINT_PUSH_AUTO = "可选：是 / 否（发品达上限时是否自动改草稿箱等，具体以后台规则为准）"
_HINT_SELLING_PRICE = "可选：1 按价格公式；2 全 SKU 统一价；3 非标准公式/统一价模式"
_HINT_SALES_TYPE = "可选：1 批发价；2 代发价"
_HINT_PRICE_TYPE = "可选：1 无代发价则跳过；2 无代发价时改用批发价"
_HINT_IS_POSTAGE = "可选：0 不包邮加固定金额；1 按邮费百分比"
_HINT_CHECK_BOX = "可选：1 上家非 0 时统一为固定库存；2 小于阈值时抖店库存置 0"

# ============== 拼多多搬家（对齐 com.yitao.core.bean.req.DcTemplateSkill PDD 专属注释）==============
PUSH_TYPE_MAP_PDD = {"1": "立即上架", "2": "放入仓库", "3": "放至草稿箱"}
SELLING_PRICE_OPTION_MAP_PDD = {
    "1": "通过价格公式计算",
    "2": "所有商品所有 SKU 设置为统一价格",
}
SALES_TYPE_MAP_PDD = {"1": "批发价", "2": "代发价"}
PRICE_TYPE_MAP_PDD = {
    "1": "取不到代发价时自动使用批发价",
    "2": "取不到代发价时自动使用批发价",
}
IS_POSTAGE_MAP_PDD = {"0": "不包邮加钱", "1": "使用邮费百分比"}
CHECK_BOX_STATUS_MAP_PDD = {
    "0": "未选",
    "1": "已勾选库存统一为",
    "2": "已选择 SKU 库存小于",
    "3": "同时勾选：统一库存 + 小于阈值置 0",
}
_HINT_PUSH_TYPE_PDD = "可选：1 立即上架；2 放入仓库；3 放至草稿箱"
_HINT_SELLING_PRICE_PDD = "可选：1 按价格公式；2 全 SKU 统一价"
_HINT_SALES_TYPE_PDD = "可选：1 批发价；2 代发价"
_HINT_PRICE_TYPE_PDD = (
    "拼多多：无「跳过」配置；取不到代发价时自动使用批发价。接口 1/2 为与抖/淘对齐的兼容存值，释义相同，勿按抖音「1=跳过」理解。"
)
_HINT_IS_POSTAGE_PDD = (
    "可选：0 不包邮加固定金额；1 按邮费百分比。"
    "拼多多详情：本列与「不包邮加价金额」展示值若大于 10，均按 10 展示。"
)
_HINT_CHECK_BOX_PDD = "可选：0 未选；1 上家非 0 时统一库存；2 小于阈值时置 0；3 同时勾选 1 与 2（见 PddStockDTO.checkBoxStatus）"

# ============== 淘宝搬家（对齐 com.yitao.core.bean.req.DcTemplateSkill @ApiModelProperty）==============
PUSH_TYPE_MAP_TB = {
    "0": "立即上架",
    "1": "定时上架（配合定时首点时间 / 间隔分钟）",
    "2": "放入仓库",
}
SELLING_PRICE_OPTION_MAP_TB = {
    "1": "通过价格公式计算",
    "2": "所有商品所有 SKU 设置为统一价格",
}
# 注释仅列 1、2、5；其它码仍回显数值
SALES_TYPE_MAP_TB = {
    "1": "批发价",
    "2": "代发价",
    "5": "最低价",
}
PRICE_TYPE_MAP_TB = {"1": "无代发跳过", "2": "使用批发价"}
IS_POSTAGE_MAP_TB = {"0": "使用不包邮加多少钱", "1": "使用邮费百分比"}

CHECK_BOX_STATUS_MAP_TB = {
    "0": "未选（0 或空）",
    "1": "已勾选库存统一为",
    "2": "已选择 SKU 库存小于",
    "3": "同时勾选库存统一为与 SKU 库存小于",
}
_HINT_PUSH_TYPE_TB = (
    "上架方式字符串：0 立即上架；1 定时上架（需配置定时首点时间、间隔分钟）；2 放入仓库；"
)
_HINT_SELLING_PRICE_TB = "售卖价策略：1 通过价格公式计算；2 所有商品所有 SKU 设置为统一价格"
_HINT_SALES_TYPE_TB = "基准价类型（淘宝）：1 批发价；2 代发价；5 最低价"
_HINT_PRICE_TYPE_TB = "代发价策略（1688）：1 无代发跳过；2 使用批发价"
_HINT_CHECK_BOX_TB = (
    "库存勾选状态：0 或 null 不选；1 勾选库存统一为；"
    "2 勾选 SKU 库存小于；3 同时勾选 1 与 2"
)
_HINT_IS_POSTAGE_TB = "淘宝：0 使用不包邮加多少钱；1 使用邮费百分比"


def _template_detail_row(label: str, value, hint: str) -> str:
    return f"| {_safe_md(label)} | {_safe_md(value)} | {_safe_md(hint)} |"


def _to_str(val) -> str:
    if val is None:
        return ""
    return str(val).lower()


def _map_enum(val: str, mapping: dict, default: str = "未知") -> str:
    return mapping.get(_to_str(val), default)


def _format_template_list_markdown(data: list) -> str:
    if not data:
        return "## 模板列表\n\n暂无模板数据。"

    lines = ["## 模板列表\n"]
    lines.append("| 模板 ID | 模板名称 | 是否默认 |")
    lines.append("|---------|----------|----------|")

    default_template_id = None
    rows = []

    for item in data:
        template_id = item.get("templateId", item.get("id", "-"))
        template_name = item.get("templateName", item.get("name", "-"))
        is_default = item.get("isValid", 0)
        is_default_str = "是" if str(is_default) == "1" else "否"
        if str(is_default) == "1":
            default_template_id = template_id
        rows.append(f"| {template_id} | {template_name} | {is_default_str} |")

    lines.extend(rows)

    if default_template_id:
        lines.append("")
        lines.append(f"> **默认模板 ID**: `{default_template_id}`（铺货时未指定模板将使用该默认模板）")
    else:
        lines.append("")
        lines.append("> **提示**: 暂无默认模板，铺货时需手动指定模板 ID。")

    return "\n".join(lines)


def _format_template_detail_markdown_douyin(template: dict) -> str:
    if not template:
        return "## 模板详情\n\n暂无模板数据。"

    lines = ["## 模板详情\n"]
    lines.append("| 说明 | 当前值 | 可选值 / 释义 |")
    lines.append("|------|--------|---------------|")

    if template.get("templateId"):
        lines.append(
            _template_detail_row("模板 ID", template["templateId"], "本店模板主键，仅在本店有效")
        )
    if template.get("templateName"):
        lines.append(_template_detail_row("模板名称", template["templateName"], "展示名称"))

    push_type = template.get("pushType")
    if push_type is not None:
        lines.append(
            _template_detail_row(
                "上架商品类型",
                _map_enum(push_type, PUSH_TYPE_MAP, str(push_type)),
                _HINT_PUSH_TYPE,
            )
        )

    push_type_auto = template.get("pushTypeAuto")
    if push_type_auto is not None:
        lines.append(
            _template_detail_row(
                "达上限自动放草稿箱",
                _map_enum(push_type_auto, PUSH_TYPE_AUTO_MAP, str(push_type_auto)),
                _HINT_PUSH_AUTO,
            )
        )

    selling_price_option = template.get("sellingPriceOption")
    if selling_price_option is not None:
        lines.append(
            _template_detail_row(
                "售卖价设置方式",
                _map_enum(selling_price_option, SELLING_PRICE_OPTION_MAP, str(selling_price_option)),
                _HINT_SELLING_PRICE,
            )
        )

    sales_type = template.get("salesType")
    if sales_type is not None:
        lines.append(
            _template_detail_row(
                "基准价类型",
                _map_enum(sales_type, SALES_TYPE_MAP, str(sales_type)),
                _HINT_SALES_TYPE,
            )
        )

    price_type = template.get("priceType")
    if price_type is not None:
        lines.append(
            _template_detail_row(
                "代发价缺失策略",
                _map_enum(price_type, PRICE_TYPE_MAP, str(price_type)),
                _HINT_PRICE_TYPE,
            )
        )

    percentage = template.get("percentage")
    if percentage is not None:
        lines.append(
            _template_detail_row(
                "价格公式百分比",
                f"{percentage}%",
                "公式中与基准价相乘的百分比（÷100 后代入公式）",
            )
        )

    price_markup = template.get("priceMarkup")
    if price_markup is not None:
        lines.append(
            _template_detail_row(
                "价格公式加价（元）",
                price_markup,
                "公式中在百分比之后的固定加价",
            )
        )

    uniform_price = template.get("uniformPrice")
    if uniform_price is not None:
        lines.append(
            _template_detail_row(
                "统一售价（元）",
                uniform_price,
                "统一价或相关模式下各 SKU 的售价",
            )
        )

    is_postage = template.get("isPostage")
    if is_postage is not None:
        lines.append(
            _template_detail_row(
                "运费计入方式",
                _map_enum(is_postage, IS_POSTAGE_MAP, str(is_postage)),
                _HINT_IS_POSTAGE,
            )
        )

    add_mone = template.get("addMone")
    if add_mone is not None:
        lines.append(
            _template_detail_row(
                "不包邮加价金额（元）",
                add_mone,
                "仅在「不包邮加钱」模式下使用",
            )
        )

    receive_address = template.get("receiveAddress")
    if receive_address:
        lines.append(
            _template_detail_row(
                "收货地址省份",
                receive_address,
                "邮费百分比模式下的参考省份，须与 region 列表一致",
            )
        )

    postage_percentage = template.get("postagePercentage")
    if postage_percentage is not None:
        lines.append(
            _template_detail_row(
                "运费百分比",
                f"{postage_percentage}%",
                "与「使用邮费百分比」联用",
            )
        )

    postage_price_markup = template.get("postagePriceMarkup")
    if postage_price_markup is not None:
        lines.append(
            _template_detail_row(
                "运费百分比后加价（元）",
                postage_price_markup,
                "邮费按百分比计入后的追加金额（若有）",
            )
        )

    source_stock_equal_to = template.get("sourceStockEqualTo")
    if source_stock_equal_to is not None:
        lines.append(
            _template_detail_row(
                "上家库存为 0 时库存值",
                source_stock_equal_to,
                "上家 SKU 库存为 0 时写入目标店铺的库存",
            )
        )

    check_box_status = template.get("checkBoxStatus")
    if check_box_status is not None:
        lines.append(
            _template_detail_row(
                "库存策略",
                _map_enum(check_box_status, CHECK_BOX_STATUS_MAP, str(check_box_status)),
                _HINT_CHECK_BOX,
            )
        )

    stock_total = template.get("stockTotal")
    if stock_total is not None:
        lines.append(
            _template_detail_row(
                "库存统一设置值",
                stock_total,
                "策略为「统一库存」时写入的固定值",
            )
        )

    source_stock_less_than = template.get("sourceStockLessThan")
    if source_stock_less_than is not None:
        lines.append(
            _template_detail_row(
                "库存小于该值时设为 0 的阈值",
                source_stock_less_than,
                "策略为「小于阈值置 0」时生效",
            )
        )

    lines.append("")
    lines.append("### 价格公式说明")
    lines.append("")
    lines.append("```text")
    lines.append("售卖价 = 基准价 × (百分比 ÷ 100) + 加价（元）")
    lines.append("```")
    lines.append("")
    lines.append("例：若 1688 代发价为 10 元，按照下列填写计算公式为：10×150%+10=25 元")
    lines.append("1. 设置了个位数金额，则修改后最终售卖价为：28 元")
    lines.append("2. 设置保留两位小数，则修改后最终售卖价为：25.00 元")
    return "\n".join(lines)


def _format_template_detail_markdown_taobao(template: dict) -> str:
    if not template:
        return "## 模板详情\n\n暂无模板数据。"

    lines = ["## 模板详情\n"]
    lines.append("| 说明 | 当前值 | 可选值 / 释义 |")
    lines.append("|------|--------|---------------|")

    if template.get("templateId"):
        lines.append(
            _template_detail_row("模板 ID", template["templateId"], "本店模板主键，仅在本店有效")
        )
    if template.get("templateName"):
        lines.append(_template_detail_row("模板名称", template["templateName"], "展示名称"))

    push_type = template.get("pushType")
    if push_type is not None and _safe_str(push_type) != "":
        lines.append(
            _template_detail_row(
                "上架方式",
                _map_enum(push_type, PUSH_TYPE_MAP_TB, str(push_type)),
                _HINT_PUSH_TYPE_TB,
            )
        )

    push_start = template.get("pushStartTime")
    if push_start:
        lines.append(
            _template_detail_row(
                "定时上架首点时间",
                push_start,
                "上架方式为定时时参与计算；批次内多件时复制链路按间隔顺延；格式 yyyy-MM-dd HH:mm:ss",
            )
        )
    push_interval = template.get("pushIntervalDuration")
    if push_interval is not None and _safe_str(push_interval) != "":
        lines.append(
            _template_detail_row(
                "定时上架间隔（分钟）",
                push_interval,
                "自动上架间隔时长；批量复制时多件商品上架错峰（StartTimeBuilder 偏移逻辑）",
            )
        )

    selling_price_option = template.get("sellingPriceOption")
    if selling_price_option is not None:
        lines.append(
            _template_detail_row(
                "售卖价策略",
                _map_enum(selling_price_option, SELLING_PRICE_OPTION_MAP_TB, str(selling_price_option)),
                _HINT_SELLING_PRICE_TB,
            )
        )

    sales_type = template.get("salesType")
    if sales_type is not None:
        lines.append(
            _template_detail_row(
                "基准价类型",
                _map_enum(sales_type, SALES_TYPE_MAP_TB, str(sales_type)),
                _HINT_SALES_TYPE_TB,
            )
        )

    price_type = template.get("priceType")
    if price_type is not None:
        lines.append(
            _template_detail_row(
                "代发价策略（1688）",
                _map_enum(price_type, PRICE_TYPE_MAP_TB, str(price_type)),
                _HINT_PRICE_TYPE_TB,
            )
        )

    percentage = template.get("percentage")
    if percentage is not None:
        lines.append(
            _template_detail_row(
                "价格公式百分比",
                f"{percentage}%",
                "公式计价时的百分比（÷100 后代入公式）",
            )
        )

    price_markup = template.get("priceMarkup")
    if price_markup is not None:
        lines.append(
            _template_detail_row(
                "价格公式加价（元）",
                price_markup,
                "公式计价时在百分比基础上的加价，可为负；淘宝侧可能与减价合并回显，以本接口为准",
            )
        )

    uniform_price = template.get("uniformPrice")
    if uniform_price is not None:
        lines.append(
            _template_detail_row(
                "统一售价（元）",
                uniform_price,
                "售卖价策略为统一价（选项 2）时使用",
            )
        )

    is_postage = template.get("isPostage")
    if is_postage is not None:
        lines.append(
            _template_detail_row(
                "运费计入方式",
                _map_enum(is_postage, IS_POSTAGE_MAP_TB, str(is_postage)),
                _HINT_IS_POSTAGE_TB,
            )
        )

    add_mone = template.get("addMone")
    if add_mone is not None:
        lines.append(
            _template_detail_row(
                "不包邮加价金额（元）",
                add_mone,
                "不包邮加到售价的金额；运费计入方式为「不包邮加钱」时有效",
            )
        )

    receive_address = template.get("receiveAddress")
    if receive_address:
        lines.append(
            _template_detail_row(
                "收货地址省份",
                receive_address,
                "运费加价场景的展示/计算用地址文案",
            )
        )

    postage_percentage = template.get("postagePercentage")
    if postage_percentage is not None:
        lines.append(
            _template_detail_row(
                "邮费百分比",
                f"{postage_percentage}%",
                "运费计入方式为邮费百分比时填写",
            )
        )

    postage_price_markup = template.get("postagePriceMarkup")
    if postage_price_markup is not None:
        lines.append(
            _template_detail_row(
                "运费按比例加价（元）",
                postage_price_markup,
                "淘宝库表通常无 Skill 同名字段，读接口多为空",
            )
        )

    source_stock_equal_to = template.get("sourceStockEqualTo")
    if source_stock_equal_to is not None:
        lines.append(
            _template_detail_row(
                "来源库存为 0 时的锚点值",
                source_stock_equal_to,
                "库存规则：来源库存为 0 时统一库存策略的锚点（与库存勾选状态等联用）",
            )
        )

    source_zero_flag = template.get("sourceStockEqualToStatus")
    if source_zero_flag is not None:
        lines.append(
            _template_detail_row(
                "来源库存为 0 开关",
                "是" if _to_bool(source_zero_flag) else "否",
                "对应「来源库存为 0」类按钮是否勾选",
            )
        )
    zero_skip = template.get("zeroStockSkip")
    if zero_skip is not None:
        lines.append(
            _template_detail_row(
                "库存为 0 跳过",
                "是" if _to_bool(zero_skip) else "否",
                "库存为 0 是否跳过复制",
            )
        )

    check_box_status = template.get("checkBoxStatus")
    if check_box_status is not None:
        lines.append(
            _template_detail_row(
                "库存勾选状态",
                _map_enum(check_box_status, CHECK_BOX_STATUS_MAP_TB, str(check_box_status)),
                _HINT_CHECK_BOX_TB,
            )
        )

    stock_total = template.get("stockTotal")
    if stock_total is not None:
        lines.append(
            _template_detail_row(
                "统一库存设置",
                stock_total,
                "统一库存设置",
            )
        )

    source_stock_less_than = template.get("sourceStockLessThan")
    if source_stock_less_than is not None:
        lines.append(
            _template_detail_row(
                "来源库存「小于」阈值",
                source_stock_less_than,
                "与库存勾选状态中「SKU 库存小于」联用",
            )
        )

    lines.append("")
    lines.append("### 价格公式说明")
    lines.append("")
    lines.append("```text")
    lines.append("售卖价 = 基准价 × (百分比 ÷ 100) + 加价（元）")
    lines.append("```")
    lines.append("")
    lines.append("例：若 1688 代发价为 10 元，按照下列填写计算公式为：10×150%+10=25 元")
    lines.append("1. 设置了个位数金额，则修改后最终售卖价为：28 元")
    lines.append("2. 设置保留两位小数，则修改后最终售卖价为：25.00 元")
    return "\n".join(lines)


def _pdd_api_scalar_display(val) -> str:
    """拼多多拼单价乘数（percentage 等）：按接口 JSON 原样展示，不追加 %、不做 ×100 换算。"""
    if val is None:
        return "—"
    raw = str(val).strip()
    return _safe_md(raw) if raw else "—"


def _pdd_unit_ref_percent_display(val) -> str:
    """单买价 / 参考价系数（unitPricePercentage、referencePricePercentage）：接口常为百分比分子（如 200 表示 200%），对用户展示时追加 %。"""
    if val is None:
        return "—"
    raw = str(val).strip()
    if not raw:
        return "—"
    if raw.endswith("%"):
        return _safe_md(raw)
    return f"{_safe_md(raw)}%"


def _pdd_price_markup_display(val) -> str:
    if val is None or (isinstance(val, str) and not val.strip()):
        return "无"
    return f"+{_safe_md(val)} 元"


def _pdd_price_tier_row(tier: str, coeff: str, markup: str, relation: str) -> str:
    return (
        f"| {_safe_md(tier)} | {_safe_md(coeff)} | {_safe_md(markup)} | {_safe_md(relation)} |"
    )


def _pdd_postage_numeric_display_cap10(val):
    """拼多多邮费相关 Markdown：数值大于 10 时按 10 展示（`isPostage`、`addMone` 等与搬家配置一致）。"""
    if val is None:
        return ""
    try:
        n = float(str(val).strip())
        if n > 10:
            return "10"
        if n == int(n):
            return str(int(n))
        return str(n)
    except (ValueError, TypeError):
        return str(val)


def _format_template_detail_markdown_pdd(template: dict) -> str:
    """拼多多模板详情：三列表 + 价格三档四列表（拼单价乘数原样；单买/参考价系数展示追加 %）。"""
    if not template:
        return "## 模板详情\n\n暂无模板数据。"

    lines = ["## 模板详情\n"]
    lines.append("| 说明 | 当前值 | 可选值 / 释义 |")
    lines.append("|------|--------|---------------|")

    if template.get("templateId"):
        lines.append(_template_detail_row("模板 ID", template["templateId"], "本店模板主键，仅在本店有效"))
    if template.get("templateName"):
        lines.append(_template_detail_row("模板名称", template["templateName"], "展示名称"))

    push_type = template.get("pushType")
    if push_type is not None:
        lines.append(_template_detail_row(
            "上架商品类型",
            _map_enum(push_type, PUSH_TYPE_MAP_PDD, str(push_type)),
            _HINT_PUSH_TYPE_PDD,
        ))

    selling_price_option = template.get("sellingPriceOption")
    if selling_price_option is not None:
        lines.append(_template_detail_row(
            "售卖价设置方式",
            _map_enum(selling_price_option, SELLING_PRICE_OPTION_MAP_PDD, str(selling_price_option)),
            _HINT_SELLING_PRICE_PDD,
        ))

    sales_type = template.get("salesType")
    if sales_type is not None:
        lines.append(_template_detail_row(
            "基准价类型",
            _map_enum(sales_type, SALES_TYPE_MAP_PDD, str(sales_type)),
            _HINT_SALES_TYPE_PDD,
        ))

    price_type = template.get("priceType")
    if price_type is not None:
        lines.append(_template_detail_row(
            "代发价策略（拼多多）",
            _map_enum(price_type, PRICE_TYPE_MAP_PDD, str(price_type)),
            _HINT_PRICE_TYPE_PDD,
        ))

    pdd_percentage = template.get("percentage")
    unit_pct = template.get("unitPricePercentage")
    unit_markup = template.get("unitPriceMarkup")
    ref_pct = template.get("referencePricePercentage")
    ref_markup = template.get("referencePriceMarkup")

    lines.append("")
    lines.append("### 价格三档（拼多多 · 与搬家配置一致）")
    lines.append("")
    lines.append(
        "| 档位 | 系数 / 原值 | 加价（元） | 本档计价关系 |"
    )
    lines.append("|------|---------------|------------|--------------|")
    lines.append(
        _pdd_price_tier_row(
            "拼单价（拼团价）",
            _pdd_api_scalar_display(pdd_percentage),
            "无",
            "拼单价 = 基准价 × 拼单价乘数；乘数为接口原样（如 1.05），**不加** `%`，**不是**抖音「百分比÷100」",
        )
    )
    lines.append(
        _pdd_price_tier_row(
            "单买价",
            _pdd_unit_ref_percent_display(unit_pct),
            _pdd_price_markup_display(unit_markup),
            "单买价 = 拼单价 × 单买价系数 + 加价；系数接口为百分比分子，**展示列追加 %**（如 `200` → `200%`）",
        )
    )
    lines.append(
        _pdd_price_tier_row(
            "参考价",
            _pdd_unit_ref_percent_display(ref_pct),
            _pdd_price_markup_display(ref_markup),
            "参考价 = 单买价 × 参考价系数 + 加价；系数接口为百分比分子，**展示列追加 %**",
        )
    )
    lines.append("")
    lines.append(
        "> **列说明**：**拼单价**列为乘数（如 `1.05`，不续 `%`）；**单买价 / 参考价**列为百分比分子，展示时 **追加 `%`**，与搬家后台「按百分比」语义一致；提交 `templateUpdate` 时仍为接口裸数字。"
    )
    lines.append("")
    lines.append(
        "> **说明**：拼多多 `get` Markdown **固定包含**拼单价 / 单买价 / 参考价三行；值为「—」表示接口本条未回填（与前端是否展示搬家子项无关）。"
        "**禁止**用抖音单列「价格公式百分比」顶替三档表。"
    )

    uniform_price = template.get("uniformPrice")
    if uniform_price is not None:
        lines.append(_template_detail_row(
            "统一售价（元）",
            uniform_price,
            "统一价模式下各 SKU 的售卖价",
        ))

    is_postage = template.get("isPostage")
    if is_postage is not None:
        disp_postage = _pdd_postage_numeric_display_cap10(is_postage)
        lines.append(_template_detail_row(
            "运费计入方式",
            _map_enum(disp_postage, IS_POSTAGE_MAP_PDD, disp_postage),
            _HINT_IS_POSTAGE_PDD,
        ))

    add_mone = template.get("addMone")
    if add_mone is not None:
        disp_add = _pdd_postage_numeric_display_cap10(add_mone)
        lines.append(_template_detail_row(
            "不包邮加价金额（元）",
            disp_add,
            "仅在「不包邮加钱」模式下使用；展示值大于 10 时按 10 展示（与运费计入方式封顶一致）",
        ))

    receive_address = template.get("receiveAddress")
    if receive_address:
        lines.append(_template_detail_row(
            "收货地址省份", receive_address, "邮费百分比模式下的参考省份，须与 region 列表一致"
        ))

    postage_percentage = template.get("postagePercentage")
    if postage_percentage is not None:
        lines.append(_template_detail_row(
            "运费百分比",
            _pdd_api_scalar_display(postage_percentage),
            "「使用邮费百分比」时参与运费计入；值为接口原样，本列不追加 %",
        ))

    postage_price_markup = template.get("postagePriceMarkup")
    if postage_price_markup is not None:
        lines.append(_template_detail_row("运费百分比后加价（元）", postage_price_markup, "邮费按百分比计入后的追加金额（若有）"))

    source_stock_equal_to = template.get("sourceStockEqualTo")
    if source_stock_equal_to is not None:
        lines.append(_template_detail_row(
            "上家库存为 0 时库存值", source_stock_equal_to, "上家 SKU 库存为 0 时写入拼多多的库存数"
        ))

    source_zero_flag = template.get("sourceStockEqualToStatus")
    if source_zero_flag is not None:
        lines.append(_template_detail_row(
            "来源库存为 0 开关", "是" if _to_bool(source_zero_flag) else "否", "对应「来源库存为 0」策略是否启用"
        ))

    zero_skip = template.get("zeroStockSkip")
    if zero_skip is not None:
        lines.append(_template_detail_row(
            "库存为 0 跳过", "是" if _to_bool(zero_skip) else "否", "上家 SKU 库存为 0 时是否跳过复制"
        ))

    check_box_status = template.get("checkBoxStatus")
    if check_box_status is not None:
        lines.append(_template_detail_row(
            "库存策略",
            _map_enum(check_box_status, CHECK_BOX_STATUS_MAP_PDD, str(check_box_status)),
            _HINT_CHECK_BOX_PDD,
        ))

    stock_total = template.get("stockTotal")
    if stock_total is not None:
        lines.append(_template_detail_row("统一库存值", stock_total, "策略为「统一库存」时写入的固定值"))

    source_stock_less_than = template.get("sourceStockLessThan")
    if source_stock_less_than is not None:
        lines.append(_template_detail_row(
            "库存小于该值时设为 0 的阈值", source_stock_less_than, "策略为「小于阈值置 0」时生效"
        ))

    lines.append("")
    lines.append("### 价格公式说明（拼多多三档价）")
    lines.append("")
    lines.append(
        "拼多多：**不采用**上文抖音/淘宝单行公式「售卖价 = 基准价 × (百分比 ÷ 100) + 加价」。"
        "三档价格为 **基准价 × 拼单乘数** 再递推；**拼单价乘数**（`percentage`）多为 **`1.xx`**，**不**续 `%`，**不**把 **`1.05`** 解释成 **`1.05%`** 或 **`×0.0105`**。"
        "**单买价 / 参考价**系数（`unitPricePercentage`、`referencePricePercentage`）接口为**百分比分子**，上表展示列 **带 `%`** 便于阅读，提交 JSON 仍为裸数。"
    )
    lines.append("")
    lines.append("```text")
    lines.append("拼单价 = 基准价 × percentage        （percentage 多为 1.xx，与接口字段同名同形）")
    lines.append("单买价 = 拼单价 × unitPricePercentage + unitPriceMarkup")
    lines.append("参考价 = 单买价 × referencePricePercentage + referencePriceMarkup")
    lines.append("```")
    lines.append("")
    lines.append(
        "例：基准价 10，`percentage`=1.05 → 拼单价 = 10.5；其后单买/参考按接口系数与加价递推。"
    )
    return "\n".join(lines)


def _format_template_detail_markdown(template: dict, platform: str = "") -> str:
    if not template:
        return "## 模板详情\n\n暂无模板数据。"

    plat = (_safe_str(platform) or _safe_str(template.get("platform")) or "douyin").lower()
    if plat == "taobao":
        return _format_template_detail_markdown_taobao(template)
    if plat in ("pdd", "pddm", "pinduoduo"):
        return _format_template_detail_markdown_pdd(template)
    return _format_template_detail_markdown_douyin(template)


def _common_modify_parser(sub, name: str):
    p = sub.add_parser(name)
    p.add_argument("--shop-id", required=True)
    p.add_argument("--edit-type", required=True, choices=["1", "11"])
    p.add_argument("--platform", default="douyin")
    p.add_argument("--payload-json", default="", help="直接传 JSON 字符串")
    p.add_argument("--payload-file", default="", help="传 JSON 文件路径")
    p.add_argument("--confirmed", action="store_true", help="全选模式已确认，跳过确认提示直接提交")
    p.add_argument("--token", default="")
    return p


def main():
    parser = argparse.ArgumentParser(description="fx-distribute-offer-9018264 unified cli")
    sub = parser.add_subparsers(dest="command", required=True)

    # 铺货
    p_publish = sub.add_parser("publish")
    p_publish.add_argument("--shop-code", required=True, help="抖音/拼多多：店铺数字 ID；淘宝：店铺名（旺旺名），非数字店铺 ID")
    p_publish.add_argument("--shop-name", default="", help="店铺名称")
    p_publish.add_argument("--item-ids", required=True, help="商品 ID，英文逗号分隔")
    p_publish.add_argument("--template-id", default="", help="模板 ID，不填走默认")
    p_publish.add_argument("--platform", default="douyin")
    p_publish.add_argument("--main-shop-id", default="", help="主店铺 ID，多店时用")
    p_publish.add_argument("--shop-param-json", default="", help="多店 JSON 数组，每项含 shop_id/name/template_id")
    p_publish.add_argument("--extra-json", default="", help="追加铺货参数 JSON，合并进 task-submit")
    p_publish.add_argument("--token", default="")

    p_promise = sub.add_parser("promise")
    p_promise.add_argument("--shop-id", required=True, help="抖音/拼多多：店铺数字 ID；淘宝：店铺名（旺旺名）")
    p_promise.add_argument("--platform", default="douyin")
    p_promise.add_argument("--token", default="")

    p_log = sub.add_parser("log")
    p_log.add_argument("--shop-code", required=True, help="抖音/拼多多：店铺数字 ID；淘宝：店铺名（旺旺名），与中台 Body shopId 一致")
    p_log.add_argument("--platform", default="douyin")
    p_log.add_argument("--shop-id-list", default="", help="查询范围（逗号分隔）；淘宝与 shop-code 同为店铺名/旺旺名")
    p_log.add_argument("--start-date", default="", help="格式 yyyy-MM-dd（自动补00:00）或 yyyy-MM-dd HH:mm")
    p_log.add_argument("--end-date", default="", help="格式 yyyy-MM-dd（自动补23:59）或 yyyy-MM-dd HH:mm")
    p_log.add_argument("--product-id", default="", help="上家商品 ID 精确筛选")
    p_log.add_argument("--dy-product-id", default="", help="下游店铺商品 ID（Body 仍为 dyProductId；淘宝时为淘宝商品 ID）")
    p_log.add_argument("--tb-product-id", default="", help="等同 --dy-product-id，便于编排淘宝场景")
    p_log.add_argument("--pdd-product-id", default="", help="等同 --dy-product-id，便于编排拼多多场景")
    p_log.add_argument("--copy-status", default="all", help="all/Copying/success/fail/Filtered")
    p_log.add_argument("--page-num", type=int, default=1)
    p_log.add_argument("--page-size", type=int, default=20)
    p_log.add_argument("--extra-json", default="", help="追加查询条件 JSON")
    p_log.add_argument("--token", default="")

    # 模板
    p_list = sub.add_parser("list")
    p_list.add_argument("--shop-id", required=True, help="抖音/拼多多：店铺数字 ID；淘宝：店铺名（旺旺名）")
    p_list.add_argument("--platform", default="douyin")
    p_list.add_argument("--token", default="")

    p_get = sub.add_parser("get")
    p_get.add_argument("--shop-id", required=True, help="抖音/拼多多：店铺数字 ID；淘宝：店铺名（旺旺名）")
    p_get.add_argument("--template-id", required=True)
    p_get.add_argument("--platform", default="douyin")
    p_get.add_argument("--token", default="")

    p_update = sub.add_parser("update")
    p_update.add_argument("--shop-id", required=True, help="抖音/拼多多：店铺数字 ID；淘宝：店铺名（旺旺名）")
    p_update.add_argument("--platform", default="douyin")
    p_update.add_argument("--config-file", required=True)
    p_update.add_argument("--token", default="")

    p_region = sub.add_parser("region")
    p_region.add_argument("--platform", default="douyin")
    p_region.add_argument("--token", default="")

    # 批改
    _common_modify_parser(sub, "price_preview")
    _common_modify_parser(sub, "price_update")
    _common_modify_parser(sub, "title_preview")
    _common_modify_parser(sub, "title_submit")

    p_history = sub.add_parser("history")
    p_history.add_argument("--shop-id", required=True)
    p_history.add_argument("--edit-type", required=True, choices=["1", "11"])
    p_history.add_argument("--page-num", type=int, default=1)
    p_history.add_argument("--page-size", type=int, default=15)
    p_history.add_argument("--platform", default="douyin")
    p_history.add_argument("--token", default="")

    p_detail = sub.add_parser("history_detail")
    p_detail.add_argument("--shop-id", required=True)
    p_detail.add_argument("--history-id", type=int, required=True)
    p_detail.add_argument("--edit-type", type=int, required=True, choices=[1, 11])
    p_detail.add_argument("--product-id", default="")
    p_detail.add_argument("--exe-status", default="")
    p_detail.add_argument("--page-num", type=int, default=1)
    p_detail.add_argument("--page-size", type=int, default=30)
    p_detail.add_argument("--platform", default="douyin")
    p_detail.add_argument("--token", default="")

    args = parser.parse_args()
    token = token_of(getattr(args, "token", ""))
    if not token:
        output(False, "## 执行失败\n\n缺少 token。", {"error": "missing token"})
        return

    try:
        command = args.command
        platform = getattr(args, "platform", "douyin")

        # 流程 1：铺货流程
        if command in FLOW_PUBLISH_COMMANDS:
            client = ISVApiClient(token, platform=platform)

            if command == "publish":
                item_ids = [x.strip() for x in args.item_ids.split(",") if x.strip()]
                shop_param_list = json.loads(args.shop_param_json) if args.shop_param_json else None
                extra = json.loads(args.extra_json) if getattr(args, "extra_json", "") else None

                # 首先尝试执行铺货
                resp = task_submit(
                    client,
                    product_urls=item_ids,
                    platform=platform,
                    shop_id=args.shop_code,
                    shop_name=args.shop_name,
                    template_id=args.template_id,
                    main_shop_id=args.main_shop_id,
                    shop_param_list=shop_param_list,
                    extra=extra,
                )

                # 检查是否有承诺书相关的错误
                if "unauthorized_shops" in resp and resp.get("promise_warning"):
                    # 显示承诺书警告信息
                    warning_msg = resp.get("promise_warning", "")
                    unauthorized_shops = resp.get("unauthorized_shops", [])

                    # 构建需要签署承诺书的店铺信息
                    shop_list_str = ", ".join(unauthorized_shops)

                    # 提示用户需要手动签署承诺书
                    output(False,  # 改为失败状态，提示用户需要先签署承诺书
                        f"## 提示：需要签署商品复制承诺书\n\n"
                        f"店铺 ID `{shop_list_str}` 存在未签署商品复制承诺书的情况。\n\n"
                        f"**操作步骤：**\n"
                        f"1. 请先手动签署承诺书：\n"
                        f"   `python cli.py promise --shop-id \"{shop_list_str}\" --token \"{token}`\n"
                        f"2. 签署完成后，重新运行当前的铺货命令。\n\n"
                        f"**风险提示：**\n"
                        f"{warning_msg}\n\n"
                        f"**重要提醒：** 请在签署承诺书后，再次运行相同的铺货命令以继续操作。",
                        {"requires_manual_promise": True, "unauthorized_shops": unauthorized_shops, "raw": resp})
                    return

                if _is_ok(resp):
                    ret_data = resp.get("retData", "")
                    output(True, f"## 铺货结果\n\n铺货任务已提交成功。\n\n{ret_data}", {"raw": resp})
                else:
                    msg = resp.get("retMsg", "未知错误")
                    output(False, f"## 铺货失败\n\n{msg}", {"raw": resp})
                return

            if command == "promise":
                from publish import promise_sign
                client = ISVApiClient(token, platform=platform)
                resp = promise_sign(client, args.shop_id, platform)
                if _is_ok(resp):
                    output(True, f"## 承诺书签署结果\n\n商品复制承诺书已成功签署。\n\n店铺 ID：{args.shop_id}", {"raw": resp})
                else:
                    msg = resp.get("retMsg", "未知错误")
                    output(False, f"## 承诺书签署失败\n\n{msg}", {"raw": resp})
                return

            if command == "log":
                shop_id_list_raw = args.shop_id_list or args.shop_code
                shop_id_list = [x.strip() for x in shop_id_list_raw.split(",") if x.strip()]
                log_extra = json.loads(args.extra_json) if getattr(args, "extra_json", "") else None
                resp = query_task_notes(
                    client,
                    platform=platform,
                    shop_id=args.shop_code,
                    shop_id_list=shop_id_list,
                    start_time=args.start_date,
                    end_time=args.end_date,
                    copy_status=args.copy_status,
                    page_num=args.page_num,
                    page_size=args.page_size,
                    source_product_id=args.product_id,
                    dy_product_id=(args.tb_product_id or args.dy_product_id),
                    extra=log_extra,
                )
                if _is_ok(resp):
                    ret_data = resp.get("retData", {})
                    records = ret_data.get("records", []) if isinstance(ret_data, dict) else []
                    pagination = {k: ret_data.get(k) for k in ("total", "size", "current", "pages") if ret_data.get(k) is not None}
                    output(True, f"## 铺货日志\n\n共查询到 {len(records)} 条记录。", {"records": records, "pagination": pagination, "raw": resp})
                else:
                    msg = resp.get("retMsg", "未知错误")
                    output(False, f"## 查询失败\n\n{msg}", {"raw": resp})
                return

        # 流程 2：模板流程；流程 3：批量修改流程
        if command in (FLOW_TEMPLATE_COMMANDS | FLOW_BATCH_COMMANDS):
            client = SkillApiClient(token, platform=platform)

            if command in FLOW_TEMPLATE_COMMANDS:
                if command == "list":
                    resp = query_all(client, args.shop_id, platform)
                    if not _is_ok(resp):
                        msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                        output(False, f"## 查询模板列表失败\n\n{msg}", {"raw": resp})
                        return
                    data = resp.get("retData", []) if isinstance(resp, dict) else []
                    output(True, _format_template_list_markdown(data), {"templates": data, "raw": resp})
                    return

                if command == "get":
                    resp = template_get(client, args.shop_id, args.template_id, platform)
                    if not _is_ok(resp):
                        msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                        output(False, f"## 查询模板详情失败\n\n{msg}", {"raw": resp})
                        return
                    template_data = resp.get("retData") if isinstance(resp, dict) else {}
                    output(True, _format_template_detail_markdown(template_data, platform), {"template": template_data, "raw": resp})
                    return

                if command == "update":
                    resp = template_update(client, args.shop_id, platform, args.config_file)
                    if not _is_ok(resp):
                        msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                        output(False, f"## 模板更新失败\n\n{msg}", {"raw": resp})
                        return
                    output(True, "## 模板更新\n\n更新请求已提交。", {"raw": resp})
                    return

                if command == "region":
                    resp = region_level1(client, platform)
                    if not _is_ok(resp):
                        msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                        output(False, f"## 查询省份列表失败\n\n{msg}", {"raw": resp})
                        return
                    region = resp.get("retData", []) if isinstance(resp, dict) else []
                    output(True, f"## 省份列表\n\n共 {len(region)} 条。", {"regions": region, "raw": resp})
                    return

            if command in FLOW_BATCH_COMMANDS:
                if command in ("price_preview", "price_update", "title_preview", "title_submit"):
                    payload = ensure_payload(args.shop_id, args.edit_type, args.payload_json, args.payload_file, platform)
                    if (platform or "").lower() == "taobao" and command in ("title_preview", "title_submit"):
                        try:
                            ensure_tb_title_batch_payload(payload)
                        except ValueError as e:
                            output(False, f"## 参数错误\n\n{e}", {"error": str(e)})
                            return

                    if command == "price_preview":
                        payload_for_call, formula_defaults_applied = _apply_price_formula_defaults(payload)
                        requested_default_page = _to_bool(payload_for_call.get("defaultPage"), default=False)
                        auto_switched_to_preview = False
                        if (platform or "").lower() != "taobao":
                            if requested_default_page and _has_price_modify_fields(payload_for_call):
                                payload_for_call["defaultPage"] = False
                                auto_switched_to_preview = True

                        resp = price_preview(client, platform, payload_for_call)
                        if (platform or "").lower() != "taobao" and not _is_ok(resp):
                            msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                            output(False, f"## 批量改价预览失败\n\n{msg}", {"raw": resp})
                            return

                        if (platform or "").lower() == "taobao":
                            default_page = _to_bool(payload_for_call.get("defaultPage"), default=False)
                            is_preview = not default_page
                            preview_markdown = _tb_batch_preview_markdown(resp, "淘宝批量改价预览")
                            if formula_defaults_applied:
                                preview_markdown += "\n\n> 公式参数缺失已自动补默认值：`firstPercent=100`、`sum=0`、`subtract=0`、`finalPercent=100`。"
                            output(
                                True,
                                preview_markdown,
                                {
                                    "mode": ("preview" if is_preview else "list"),
                                    "platform": "taobao",
                                    "defaultPage": default_page,
                                    "formulaDefaultsApplied": formula_defaults_applied,
                                    "raw": resp,
                                },
                            )
                            return

                        default_page = _to_bool(payload_for_call.get("defaultPage"), default=False)
                        is_preview = not default_page
                        preview_items = _format_price_preview_items(resp)
                        preview_markdown = _build_price_preview_markdown(preview_items, is_preview)
                        if auto_switched_to_preview:
                            preview_markdown += "\n\n> 已检测到改价参数，系统自动使用 `defaultPage=false` 返回 SKU 预览结果（修改后价格）。"
                        if formula_defaults_applied:
                            preview_markdown += "\n\n> 公式参数缺失已自动补默认值：`firstPercent=100`、`sum=0`、`subtract=0`、`finalPercent=100`。"

                        output(
                            True,
                            preview_markdown,
                            {
                                "mode": ("preview" if is_preview else "list"),
                                "requestedDefaultPage": requested_default_page,
                                "defaultPage": default_page,
                                "autoSwitchedToPreview": auto_switched_to_preview,
                                "formulaDefaultsApplied": formula_defaults_applied,
                                "items": preview_items,
                                "raw": resp,
                            },
                        )
                        return

                    if command == "price_update":
                        # ⚠️ 安全检查：selectAll 模式确认 + 参数一致性检查
                        select_all = _to_bool(payload.get("selectAll"), default=False)
                        total_count = payload.get("total")

                        if select_all and total_count and (not getattr(args, "confirmed", False)):
                            # 提取筛选条件用于提示
                            filter_desc = []
                            if payload.get("productCreateTimeLeft") and payload.get("productCreateTimeRight"):
                                filter_desc.append(f"创建时间 {payload['productCreateTimeLeft']} ~ {payload['productCreateTimeRight']}")
                            if payload.get("titleKeyword"):
                                filter_desc.append(f'标题包含 "{payload["titleKeyword"]}"')
                            is_tb_pf = (platform or "").lower() == "taobao"
                            if is_tb_pf and payload.get("tbProductId"):
                                filter_desc.append(f'淘宝商品 ID: {payload["tbProductId"]}')
                            elif payload.get("dyProductId"):
                                filter_desc.append(f'商品 ID: {payload["dyProductId"]}')
                            if payload.get("productIdList"):
                                filter_desc.append(f'商品 ID 列表：{len(payload["productIdList"])} 条')

                            filter_str = "无筛选（全选所有商品）" if not filter_desc else ", ".join(filter_desc)

                            total_all, exclude_count, effective_count = _calc_effective_select_all_count(payload)
                            count_line = f"将修改 **{effective_count} 条** 商品。"
                            if total_all is not None:
                                count_line = f"总数 **{total_all} 条**，排除 **{exclude_count} 条**，预计修改 **{effective_count} 条** 商品。"

                            return output(True,
                                "## 全选模式确认提醒\n\n"
                                f"检测到本次提交使用 **全选模式** (`selectAll=true`)，{count_line}\n\n"
                                "> **重要提示**：请先确认以下信息：\n"
                                f"> 1. 筛选条件：{filter_str}\n"
                                f"> 2. 确认修改数量正确（预览总数 {total_count}，已排除 {exclude_count or 0}）\n"
                                f"> 3. 确认修改内容与预览一致\n\n"
                                "**请用户输入：确认全部修改价格**\n\n"
                                "确认后再执行本次批量修改。",
                                {
                                    "requires_confirmation": True,
                                    "mode": "select_all",
                                    "total": total_count,
                                    "excludeCount": exclude_count or 0,
                                    "effectiveEditCount": effective_count,
                                    "filter": filter_str,
                                    "can_submit_with_confirmed": True
                                })

                        payload_for_update, formula_defaults_applied = _apply_price_formula_defaults(payload)
                        resp = price_update(client, platform, payload_for_update)
                        if not _is_ok(resp):
                            msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                            output(False, f"## 价格修改提交失败\n\n{msg}", {"raw": resp})
                            return

                        markdown = "## 价格修改提交\n\n提交请求执行成功。"
                        if (platform or "").lower() == "taobao":
                            markdown += "\n\n> 淘宝：价格为异步处理，`history --edit-type 11` 对应中台记录的改价类型。"
                        else:
                            markdown += "\n\n> 提示：本次提交修改的是 SKU 价格。"
                        if formula_defaults_applied:
                            markdown += "\n\n> 公式参数缺失已自动补默认值：`firstPercent=100`、`sum=0`、`subtract=0`、`finalPercent=100`。"
                        output(True, markdown, {"formulaDefaultsApplied": formula_defaults_applied, "raw": resp})
                        return

                    if command == "title_preview":
                        resp = title_preview(client, platform, payload)
                        plat_norm = (platform or "").strip().lower()
                        if plat_norm == "taobao":
                            default_page = _to_bool((payload or {}).get("defaultPage"), default=False)
                            is_preview = not default_page
                            md = _tb_batch_preview_markdown(resp, "淘宝批量改标题预览")
                            ok = _is_ok(resp)
                            output(
                                ok,
                                md,
                                {
                                    "mode": ("preview" if is_preview else "list"),
                                    "platform": "taobao",
                                    "defaultPage": default_page,
                                    "raw": resp,
                                },
                            )
                            return
                        if plat_norm in ("pdd", "pddm", "pinduoduo"):
                            # 拼多多预览返回结构与淘宝类似（下游 Map），以 data.raw.retData 为准
                            default_page = _to_bool((payload or {}).get("defaultPage"), default=False)
                            is_preview = not default_page
                            md = _tb_batch_preview_markdown(resp, "拼多多批量改标题预览")
                            ok = _is_ok(resp)
                            output(
                                ok,
                                md,
                                {
                                    "mode": ("preview" if is_preview else "list"),
                                    "platform": "pinduoduo",
                                    "defaultPage": default_page,
                                    "raw": resp,
                                },
                            )
                            return
                        default_page = _to_bool((payload or {}).get("defaultPage"), default=False)
                        is_preview = not default_page
                        if not _is_ok(resp):
                            msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                            output(False, f"## 标题预览失败\n\n{msg}", {"raw": resp})
                            return
                        preview_items = _format_title_preview_items(resp, is_preview)
                        output(
                            True,
                            _build_title_preview_markdown(preview_items, is_preview),
                            {"mode": ("preview" if is_preview else "list"), "defaultPage": default_page, "items": preview_items, "raw": resp},
                        )
                        return

                    if command == "title_submit":
                        # ⚠️ 安全检查：selectAll 模式确认 + 参数一致性检查
                        select_all = _to_bool(payload.get("selectAll"), default=False)
                        total_count = payload.get("total")

                        if select_all and total_count and (not getattr(args, "confirmed", False)):
                            # 提取筛选条件用于提示
                            filter_desc = []
                            if payload.get("productCreateTimeLeft") and payload.get("productCreateTimeRight"):
                                filter_desc.append(f"创建时间 {payload['productCreateTimeLeft']} ~ {payload['productCreateTimeRight']}")
                            if payload.get("titleKeyword"):
                                filter_desc.append(f'标题包含 "{payload["titleKeyword"]}"')
                            is_tb_tl = (platform or "").lower() == "taobao"
                            if is_tb_tl and payload.get("tbProductId"):
                                filter_desc.append(f'淘宝商品 ID: {payload["tbProductId"]}')
                            elif payload.get("dyProductId"):
                                filter_desc.append(f'商品 ID: {payload["dyProductId"]}')
                            if payload.get("productIdList"):
                                filter_desc.append(f'商品 ID 列表：{len(payload["productIdList"])} 条')

                            filter_str = "无筛选（全选所有商品）" if not filter_desc else ", ".join(filter_desc)

                            # 提取替换规则用于提示
                            replace_list = payload.get("replaceKeywordList", [])
                            replace_desc = ""
                            if replace_list:
                                replace_parts = [f'"{r.get("keyword","")}" -> "{r.get("target","")}"' for r in replace_list]
                                replace_desc = ", ".join(replace_parts)

                            total_all, exclude_count, effective_count = _calc_effective_select_all_count(payload)
                            count_line = f"将修改 **{effective_count} 条** 商品。"
                            if total_all is not None:
                                count_line = f"总数 **{total_all} 条**，排除 **{exclude_count} 条**，预计修改 **{effective_count} 条** 商品。"

                            return output(True,
                                "## 全选模式确认提醒\n\n"
                                f"检测到本次提交使用 **全选模式** (`selectAll=true`)，{count_line}\n\n"
                                "> **重要提示**：请先确认以下信息：\n"
                                f"> 1. 筛选条件：{filter_str}\n"
                                f"> 2. 修改内容：{replace_desc if replace_desc else '标题修改'}\n"
                                f"> 3. 确认修改数量正确（预览总数 {total_count}，已排除 {exclude_count or 0}）\n"
                                f"> 4. 确认提交参数与预览一致\n\n"
                                "**请用户输入：确认全部修改标题**\n\n"
                                "确认后再执行本次批量修改。",
                                {
                                    "requires_confirmation": True,
                                    "mode": "select_all",
                                    "total": total_count,
                                    "excludeCount": exclude_count or 0,
                                    "effectiveEditCount": effective_count,
                                    "filter": filter_str,
                                    "replace": replace_desc,
                                    "can_submit_with_confirmed": True
                                })

                        resp = title_submit(client, platform, payload)
                        if not _is_ok(resp):
                            msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                            output(False, f"## 标题修改提交失败\n\n{msg}", {"raw": resp})
                            return
                        msg = "## 标题修改提交\n\n提交请求执行成功。"
                        plat_sub = (platform or "").strip().lower()
                        if plat_sub == "taobao":
                            msg += "\n\n> 淘宝：标题异步落库，请在「修改历史」中查看进度。"
                        elif plat_sub in ("pdd", "pddm", "pinduoduo"):
                            msg += "\n\n> 拼多多：标题修改为异步处理，请在「修改历史」中查看进度。"
                        output(True, msg, {"raw": resp})
                        return

                if command == "history":
                    resp = history(client, platform, args.shop_id, args.edit_type, args.page_num, args.page_size)
                    if not _is_ok(resp):
                        msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                        output(False, f"## 查询历史失败\n\n{msg}", {"raw": resp})
                        return
                    n = _count_history_records(resp)
                    records = (((resp or {}).get("retData") or {}).get("records") or [])
                    plat_hist = (platform or "").strip().lower()
                    if plat_hist == "taobao":
                        # 淘宝：格式化历史记录，将 filterNum 显示为"跳过"
                        md_lines = ["## 批量修改历史\n\n共返回 {} 条记录。\n".format(n)]
                        md_lines.append("| 历史ID | 创建时间 | 修改数量 | 成功 | 失败 | 跳过 | 状态 | 完成时间 |")
                        md_lines.append("|--------|----------|----------|------|------|------|------|----------|")
                        for rec in records:
                            edit_status = rec.get("editStatus", 0)
                            status_text = "已完成" if edit_status == 2 else ("执行中" if edit_status == 1 else "待执行")
                            md_lines.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
                                rec.get("id", "-"),
                                rec.get("createTime", "-"),
                                rec.get("editNum", 0),
                                rec.get("successNum", 0),
                                rec.get("failNum", 0),
                                rec.get("filterNum", 0),
                                status_text,
                                rec.get("finishTime", "-")
                            ))
                        output(True, "\n".join(md_lines), {"raw": resp, "records": records})
                    elif plat_hist in ("pdd", "pddm", "pinduoduo"):
                        # 拼多多：字段与抖音类似，editStatus 含义一致
                        md_lines = ["## 拼多多批量修改历史\n\n共返回 {} 条记录。\n".format(n)]
                        md_lines.append("| 历史ID | 创建时间 | 修改数量 | 成功 | 失败 | 跳过 | 无效 | 状态 |")
                        md_lines.append("|--------|----------|----------|------|------|------|------|------|")
                        _pdd_status_map = {0: "待执行", 1: "执行中", 2: "已完成", 3: "已停止", 4: "撤销中", 5: "已撤销"}
                        for rec in records:
                            edit_status = rec.get("editStatus", 0)
                            status_text = _pdd_status_map.get(edit_status, str(edit_status))
                            md_lines.append("| {} | {} | {} | {} | {} | {} | {} | {} |".format(
                                _safe_md(rec.get("id")),
                                _safe_md(rec.get("createTime")),
                                rec.get("editNum", 0),
                                rec.get("successNum", 0),
                                rec.get("failNum", 0),
                                rec.get("skipNum", 0),
                                rec.get("invalidNum", 0),
                                status_text,
                            ))
                        output(True, "\n".join(md_lines), {"raw": resp, "records": records})
                    else:
                        output(True, f"## 批量修改历史\n\n共返回 {n} 条记录。", {"raw": resp, "records": records})
                    return

                if command == "history_detail":
                    resp = history_detail(
                        client,
                        platform,
                        args.shop_id,
                        args.history_id,
                        args.edit_type,
                        args.product_id,
                        args.exe_status,
                        args.page_num,
                        args.page_size,
                    )
                    if not _is_ok(resp):
                        msg = _safe_md((resp or {}).get("retMsg", "请求失败"))
                        output(False, f"## 查询历史详情失败\n\n{msg}", {"raw": resp})
                        return
                    n = _count_history_records(resp)
                    records = (((resp or {}).get("retData") or {}).get("records") or [])
                    output(True, f"## 历史详情\n\n共返回 {n} 条详情。", {"raw": resp, "records": records})
                    return

                output(False, "## 执行失败\n\n批量修改命令未处理。", {"error": "unhandled batch command", "command": command})
                return

            output(False, "## 执行失败\n\n模板命令未处理。", {"error": "unhandled template command", "command": command})
            return

        output(False, "## 执行失败\n\n未知命令。", {"error": "unknown command", "command": command})
    except Exception as e:
        # 对用户返回脱敏信息，详细异常仅放在结构化字段供调用方排查
        output(
            False,
            "## 执行失败\n\n请求处理异常，请稍后重试或联系技术支持。",
            {"error": str(e), "errorType": type(e).__name__},
        )


if __name__ == "__main__":
    main()
