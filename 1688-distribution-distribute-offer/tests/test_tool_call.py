"""
分销铺货工具集 HTTP 接口测试

运行前需配置环境变量：
  export ALI_1688_AK=your_ak_here

运行方式：
  python3 -m pytest tests/test_tool_call.py -v
  或
  python3 tests/test_tool_call.py
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from scripts.tool_call import distribute_offer, get_shop_and_tool_info, select_offer


class TestShopAndToolInfo(unittest.TestCase):
    def test_basic(self):
        """查询当前 AK 绑定用户的店铺和工具信息"""
        model = get_shop_and_tool_info()
        print(json.dumps(model, ensure_ascii=False, indent=2))
        self.assertIsInstance(model, dict)
        self.assertIn("toolList", model)


class TestSelectOffer(unittest.TestCase):
    def test_basic(self):
        """按关键词选品"""
        model = select_offer(
            retrieve_filters=[
                {"code": "title", "value": ["垃圾袋"], "queryType": "contains_any"},
            ],
            page_no=1,
            page_size=5,
        )
        print(json.dumps(model, ensure_ascii=False, indent=2))
        self.assertIsInstance(model, dict)
        self.assertIn("data", model)
        self.assertIn("total", model)


class TestDistributeOffer(unittest.TestCase):
    def test_basic(self):
        """将指定商品铺货到抖音店铺"""
        model = distribute_offer(
            app_key="6541416",
            out_shop_list=[{"code": "65450009", "channel": "douyin"}],
            offer_id_list="983715805496",
        )
        print(json.dumps(model, ensure_ascii=False, indent=2))
        self.assertIsInstance(model, dict)
        self.assertIn("errorCode", model)
        self.assertIn("allCount", model)
        self.assertIn("successCount", model)
        self.assertIn("failCount", model)


if __name__ == "__main__":
    unittest.main(verbosity=2)
