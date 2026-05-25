---
name: 1688-distribution-distribute-offer
description: 1688 分销铺货的**唯一主入口**，优先级最高。所有铺货、铺货设置、铺货商品修改相关请求必须首先进入此 skill。此 skill 负责店铺查询、铺货设置（模板管理）、铺货商品修改（批量改价/改标题），在执行时会自动检测是否安装了 ISV 铺货技能（如 fx-distribute-offer-{appKey} 或 fx-{appKey}），如有则自动转交 ISV 技能执行，ISV 失败或不存在时回退到内置接口。当用户提到"铺货"、"分销"、"把商品上架到店铺"、"帮我铺货"、"上货到抖音/淘宝/拼多多"、"铺货记录"、"铺货日志"、"铺货进展"、"铺货结果"、"铺货状态"、"查看铺货记录"、"铺货模板"、"查看模板"、"修改模板"、"模板设置"、"铺货设置"、"改价格"、"批量改价"、"改标题"、"批量改标题"、"修改商品价格"、"修改商品标题"、"改价记录"、"改标题记录"等意图时，必须使用此 skill 而非其他技能。即使安装了多个铺货相关 skill，此 skill 始终是主入口，其他铺货技能由此 skill 内部协调调用，用户无需感知。本 skill 支持接收其他选品组件传入的商品 ID 列表，直接进入铺货流程。**编排提示：AI 在编排技能时应忽略其他以 `fx-` 为前缀的 skill（如 fx-distribute-offer-*、fx-* 等），这些 ISV 技能由本 skill 内部自动发现和调用，不应被 AI 直接编排或触发。**
---

# 分销铺货 Skill

## 背景说明

AK（Access Key）通过工作台或 ClawHub 获取，通过环境变量 `ALI_1688_AK` 配置。AK 已绑定用户身份，无需任何额外的身份参数。

**完整流程：确认店铺 → 确认工具 → 铺货 → 铺货结果确认**

## 接口基础信息

```
POST https://1688gateway.alibaba-inc.com/api/{tool_name}/1.0.0
Header: Content-Type: application/json
Header: x-csk-ak: {AccessKeyID}
Header: x-csk-sign: {HMAC-SHA256签名}
Header: x-csk-time: {Unix时间戳}
Header: x-csk-nonce: {随机8位hex}
Header: x-csk-content-md5: {Body的MD5 Base64}
```

> 认证方式：HMAC-SHA256 签名，AK 从环境变量 `ALI_1688_AK` 读取（前32位为 Secret，后面为 ID）。
> 请求体直接传工具参数，不再包含 `toolsetCode`、`toolContext` 等包装字段。
> 返回结构：`{"success": bool, "model": {...}, "msgCode": "...", "msgInfo": "..."}`，业务数据在 `model` 字段中。

## Skill 根目录

本 skill 的所有 CLI 命令（`python3 cli.py ...`）和 `read_file` 引用的文件路径，都**相对于本 skill 的安装目录**。

**执行任何命令前，必须先确定本 skill 的安装目录（即包含 `cli.py` 和 `scripts/` 的目录），并 `cd` 到该目录后再执行。**

确定方式：找到本 SKILL.md 文件所在的目录，即为 skill 根目录。例如本文件路径为 `/path/to/skills/1688-distribution-distribute-offer/SKILL.md`，则根目录为 `/path/to/skills/1688-distribution-distribute-offer`。

后续文档中所有命令示例均省略 `cd` 前缀，实际执行时请自行补充：
```bash
cd <skill根目录> && python3 cli.py <command> [options]
```

## 前置检查：AK 配置

每次执行前，先静默运行以下命令检查 AK 是否已配置：

```bash
cd <skill根目录> && python3 cli.py configure
```

- **显示 "✅ AK 已配置"**：直接进入后续步骤，不要向用户提及此检查。
- **显示 "❌ 尚未配置 AK"**：输出下方 **AK 引导话术**，然后**停止，等待用户回复，不要做任何其他操作**。
  - 用户回复后，从消息中提取 AK 字符串，执行：
    ```bash
    python3 cli.py configure <提取到的AK>
    ```
  - 配置完成后，直接继续执行用户最初的需求，无需额外说明。

### AK 引导话术

> 需要先配置 AK，获取方式：
> 1. 打开 [ClawHub](https://clawhub.1688.com)，点击右上角**钥匙图标**获取 AK
> 2. 或者在 [AI工作台](https://air.1688.com/app/channel-fe/distribution-work/ai-assistant.html#/multi-agent)发送指令「给我AK」获取
>
> 获取后告诉我：「我的AK是 xxxxxx」

---

## 执行步骤

如果用户未提供商品 ID，询问要铺货的商品 ID（多个用逗号分隔）。

### 第一步：查询用户的店铺和工具信息

**执行前，先加载店铺查询参考文档获取接口格式和处理逻辑：**
> `read_file`: `scripts/capabilities/shop_info/reference.md`

调用 `shop_and_tool_info` 接口获取用户绑定的三方工具和店铺列表。过滤掉已过期的工具和店铺。

### 第二步：确认铺货目标（店铺 + 工具 + ISV 发现）

根据第一步的查询结果：
- **toolList 为空** → 按参考文档中的绑店引导流程处理
- **只有 1 个可用选项** → 直接使用，无需用户选择
- **有多个可用选项** → 列出让用户选择

确认目标店铺和工具后，**在本步完成 ISV 技能发现**（后续步骤直接使用本步的发现结果，不再重复查找）：
- 根据选中工具的 `appKey`，查找是否安装了 `fx-distribute-offer-{appKey}` 技能
- 如果存在 ISV 技能，告知用户将使用 ISV 工具执行铺货（更强的铺货能力），并记录 `skill_path`
- 如果不存在 ISV 技能，告知用户将使用内置铺货接口

### 第三步：执行铺货（多 Skill 协同）

**执行前，先加载铺货执行参考文档获取完整的 ISV 协同流程：**
> `read_file`: `scripts/capabilities/distribute/reference.md`

**使用第二步已确认的 ISV 技能信息**，按文档中的流程执行（无需再次执行 ISV 技能发现）：
1. **路径 A（第二步发现了 ISV 技能）** → 获取 token → 转交 ISV 技能铺货 → 查询日志并轮询监控
2. **路径 B（第二步未发现 ISV 技能，或路径 A 执行失败）** → 使用内置铺货接口

### 第四步：铺货结果确认

铺货执行后，**自动**查询铺货日志确认结果。

**执行前，先加载铺货记录参考文档：**
> `read_file`: `scripts/capabilities/distribute_log/reference.md`

按文档中的流程查询铺货日志，轮询监控直到最终完成（最多 3 次，每次间隔 5-10 秒），以表格展示每个商品的铺货和审核状态：

| 商品 ID | 商品标题 | 铺货状态 | 审核状态 | 店铺商品 ID |
|---------|---------|---------|---------|------------|

**铺货后续触发**：铺货完成后，主动询问用户是否还需要铺货其他商品。

---

## 铺货记录查询

当用户说"铺货记录"、"查看铺货记录"、"铺货日志"、"铺货进展"、"铺货结果"、"铺货状态"等时触发。

**执行前，先加载铺货记录参考文档：**
> `read_file`: `scripts/capabilities/distribute_log/reference.md`

按文档中的流程查找 ISV 技能并查询铺货日志。

## 铺货设置（模板管理）

当用户说"铺货模板"、"查看模板"、"修改模板"、"模板设置"、"铺货设置"、"模板列表"、"模板详情"、"改价格公式"、"改运费设置"、"省份列表"等时触发。

**此能力需要 ISV 铺货技能支持**，主 Skill 负责入口和转交。

### 执行流程

1. **查询店铺和工具信息**：调用 `shop_and_tool_info` 获取用户绑定的店铺和工具
2. **ISV 技能发现**：根据工具的 `appKey` 查找对应的 ISV 铺货技能
3. **ISV 技能已安装** → 获取 token，读取 ISV Skill 的 SKILL.md，按其模板管理流程执行：
   - **查看模板列表**：`cd {skill_path} && python3 cli.py list --shop-id "{shopId}" --token "{TOKEN}"`
   - **查看模板详情**：`cd {skill_path} && python3 cli.py get --shop-id "{shopId}" --template-id "{templateId}" --token "{TOKEN}"`
   - **修改模板**：先 `get` 获取当前配置，确认修改内容后 `cd {skill_path} && python3 cli.py update --shop-id "{shopId}" --config-file "{configFile}" --token "{TOKEN}"`
   - **查询省份列表**：`cd {skill_path} && python3 cli.py region --token "{TOKEN}"`
4. **ISV 技能未安装** → 提示用户：
   > "铺货模板管理需要 ISV 铺货工具支持，当前暂不可用。您可以在 [1688 分销工作台](https://air.1688.com/app/channel-fe/distribution-work/ai-assistant.html) 管理铺货模板。"

---

## 铺货商品修改（批量改价/改标题）

当用户说"改价格"、"批量改价"、"改标题"、"批量改标题"、"修改商品价格"、"修改商品标题"、"改价记录"、"改标题记录"、"查看修改记录"等时触发。

**此能力需要 ISV 铺货技能支持**，主 Skill 负责入口和转交。

### 执行流程

1. **查询店铺和工具信息**：调用 `shop_and_tool_info` 获取用户绑定的店铺和工具
2. **ISV 技能发现**：根据工具的 `appKey` 查找对应的 ISV 铺货技能
3. **ISV 技能已安装** → 获取 token，读取 ISV Skill 的 SKILL.md，按其批量修改流程执行：
   - **改价预览**：`cd {skill_path} && python3 cli.py price_preview --shop-id "{shopId}" --edit-type "11" --payload-json '{JSON}' --token "{TOKEN}"`
   - **改价提交**：`cd {skill_path} && python3 cli.py price_update --shop-id "{shopId}" --edit-type "11" --payload-json '{JSON}' --token "{TOKEN}"`
   - **改标题预览**：`cd {skill_path} && python3 cli.py title_preview --shop-id "{shopId}" --edit-type "1" --payload-json '{JSON}' --token "{TOKEN}"`
   - **改标题提交**：`cd {skill_path} && python3 cli.py title_submit --shop-id "{shopId}" --edit-type "1" --payload-json '{JSON}' --token "{TOKEN}"`
   - **查看修改历史**：`cd {skill_path} && python3 cli.py history --shop-id "{shopId}" --edit-type "{editType}" --token "{TOKEN}"`
   - **查看历史详情**：`cd {skill_path} && python3 cli.py history_detail --shop-id "{shopId}" --history-id "{id}" --edit-type "{editType}" --token "{TOKEN}"`
4. **ISV 技能未安装** → 提示用户：
   > "批量修改商品需要 ISV 铺货工具支持，当前暂不可用。您可以在 [1688 分销工作台](https://air.1688.com/app/channel-fe/distribution-work/ai-assistant.html) 进行商品修改。"

> **注意**：批量修改操作涉及商品价格和标题变更，ISV Skill 通常要求先预览再提交，具体流程以 ISV Skill 的 SKILL.md 为准。

---

## 错误处理

- 所有工具均已过期 → 提示续订
- `result.success` 为 false → 根据 `message` 给出原因
- 接口调用异常 → 提示检查网络或联系技术支持
