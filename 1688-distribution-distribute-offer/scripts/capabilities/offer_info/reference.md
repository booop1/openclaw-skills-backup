# 商品分销参谋数据查询参考文档

> 本文档供 AI 在需要查询商品详细分销参谋数据时按需加载。

## 接口信息

- **工具名**：`distribution_offer_info`
- **参数**：`{"offerId": "商品ID"}`
- **用途**：查询单个商品的分销参谋详情，包括分销价、渠道支持、参谋指标、运费、服务保障、品牌信息等

## 调用方式

```bash
python3 cli.py offer-info --offer-id "1021484012198"

# 提取决策因素（用于选品分析）
python3 cli.py offer-info --offer-id "1021484012198" --decision
```

## 返回数据结构

### 核心字段

| 字段 | 类型 | 说明 |
|------|------|------|
| `offerId` | Long | 商品 ID |
| `priceInInfo` | Object | 分销价信息 |
| `supportList` | Array | 支持的面单渠道列表 |
| `adviseList` | Array | 代发参谋建议数据（核心指标） |
| `freightInfo` | Object | 运费信息 |
| `protectionInfoList` | Array | 分销服务保障列表 |
| `brandInfo` | Object | 品牌分销信息（仅品牌商品） |
| `downstreamPerformance` | Object | 下游渠道表现 |
| `goodsOwnerInfo` | Object | 货主信息 |
| `alreadyUpgrade` | Boolean | 是否已升级为分销品 |

### 分销价信息（priceInInfo）

| 字段 | 说明 |
|------|------|
| `onePiecePriceInteger` + `onePiecePriceDecimal` | 一件包邮价 |
| `multiPiecePriceInteger` + `multiPiecePriceDecimal` | 分销专属价 |
| `startNum` | 起批量 |
| `onePieceFreePostage` | 是否支持一件包邮 |
| `freepostage` | 多件是否包邮 |

### 运费信息（freightInfo）

| 字段 | 说明 |
|------|------|
| `freeDeliverFee` | 是否包邮 |
| `officialLogistics` | 是否官方物流 |
| `totalCost` | 运费金额 |

### 品牌信息（brandInfo）

| 字段 | 说明 |
|------|------|
| `isBrandOffer` | 是否品牌商品 |
| `isAuth` | 当前买家是否已获得品牌授权 |
| `brandName` | 品牌名称 |

> ⚠️ 品牌商品未授权时铺货可能失败，需提醒用户先申请授权。

### 下游渠道表现（downstreamPerformance）

| 字段 | 说明 |
|------|------|
| `highExperienceScoreList` | 商品体验分高的渠道 |
| `highPerfectLgtRateList` | 完美履约率高的渠道 |

### 服务保障（protectionInfoList）

每项包含 `serviceName`（服务名称）和 `description`（服务描述）。

## 选品决策分析

选品决策分析的完整流程（推荐/风险维度、展示格式等）参见 `scripts/capabilities/select_offer/reference.md` 的"选品决策分析流程"部分，此处不再重复。

本文档的核心职责是提供**分销参谋数据的字段说明**（见上方各字段表），供决策分析时查阅。
