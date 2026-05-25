# 店铺和工具信息查询参考文档

## 第一步：查询用户的店铺和工具信息

调用 `shop_and_tool_info` 工具，获取用户绑定的三方工具和店铺列表。

### 请求示例

```
POST /api/shop_and_tool_info/1.0.0
Body: {}
```

### 返回结构

```json
{
  "success": true,
  "model": {
    "toolList": [
      {
        "appKey": "{appKey}",
        "appName": "{工具名称}",
        "toolAuthContent": "已订购",
        "toolExpired": false,
        "channelList": [
          {
            "channel": "douyin",
            "channelDesc": "抖音",
            "shopList": [
              {
                "shopCode": "{shopCode}",
                "shopName": "{店铺名称}",
                "channelAuthExpired": false
              }
            ]
          }
        ]
      }
    ]
  }
}
```

### 解析要点

- `toolList` 中每个工具有 `appKey`（三方服务商唯一标识）、`appName`、`toolExpired`（是否过期）
- 每个工具下有 `channelList`，每个渠道下有 `shopList`
- 过滤掉 `toolExpired: true` 或 `channelAuthExpired: true` 的工具/店铺，这些不可用

## 第二步：确认铺货目标

先检查第一步返回的 `toolList` 是否为空数组：

### toolList 为空（用户未绑定任何分销工具）时

检查是否安装了 `1688-distribution-user-guide` Skill：

- **已安装** → 告诉用户："您还没有绑定店铺，我来引导您完成绑店操作。"然后切换到 `1688-distribution-user-guide` Skill，由该 Skill 引导用户完成绑店（阶段 1.5 绑店教程，包含图文步骤和截图）。绑店完成后，用户可重新发起铺货请求。
- **未安装** → 输出以下绑店引导话术，然后**停止当前流程，等待用户完成绑店后重新发起**：

> 您还没有绑定店铺到 1688 分销系统，需要先完成绑店才能铺货。
>
> ### 绑店步骤
> 1. 进入绑店页面，选择你的下游平台（抖音/淘宝/拼多多等）
> 2. 授权 1688 分销工具，勾选"我同意并签署协议"
> 3. 订购并授权下游工具（铺货工具 + 交易工具）
> 4. 确认显示"已授权"后，绑店完成
>
> **绑店快速入口：**
> - [一件代发页面](https://air.1688.com/app/channel-fe/search/index.html)
> - [绑店管理](https://air.1688.com/app/channel-fe/distribute-manage/simple-distribute.html)
> - [AI 工作台绑店](https://air.1688.com/app/channel-fe/distribution-work/ai-assistant.html#/multi-agent-shop-binding)
>
> 遇到问题可加入官方钉钉群（群号：41361847）咨询。
> 绑店完成后，告诉我"绑好了"，我继续帮您铺货。

### 用户已明确指定渠道但该渠道下没有可用店铺时

提示用户当前没有该渠道的店铺，列出已有的渠道和店铺供选择，或引导用户去绑定目标渠道的店铺（同上绑店引导）。

### toolList 不为空时，正常选择店铺

根据查询结果智能推断：

1. **只有 1 个可用工具** → 直接使用，无需用户选择
2. **有多个可用工具，且用户明确了目标渠道**（如"铺到抖音"）→ 先按渠道过滤，只保留包含该渠道店铺的工具：
   - 过滤后只剩 1 个 → 直接使用
   - 过滤后有多个 → 优先选择其中 `toolSelected: true` 的，没有则列出让用户选择
   - 过滤后为空 → 提示用户当前没有该渠道的店铺，列出已有的渠道和店铺供选择
3. **有多个可用工具，用户未指定渠道，但有 `toolSelected: true` 的工具** → **优先使用选中的工具**，无需用户选择。`toolSelected: true` 表示用户最近使用的工具
4. **有多个可用工具，用户未指定渠道，且没有 `toolSelected: true`** → 列出让用户选择

> **重要**：渠道匹配优先于 `toolSelected`。例如用户说"铺货到抖音"，即使 `toolSelected: true` 的工具只有淘宝店铺，也应该忽略该选中状态，选择包含抖音店铺的工具。

如果用户未提供商品 ID，询问要铺货的商品 ID（多个用逗号分隔）。

### 展示格式示例

```
您当前绑定的店铺如下：
【{工具名称}】
  - 抖音 · {店铺名称}（店铺编码：{shopCode}）
【另一个工具】
  - 拼多多 · {店铺名称2}（店铺编码：{shopCode2}）

请问您要将商品铺货到哪个店铺？
```
