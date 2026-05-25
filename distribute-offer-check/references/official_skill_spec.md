# 官方 Skill 调用约定基准

> 本文档描述 1688 官方铺货 Skill（`1688-distribution-distribute-offer`）对 ISV Skill 的调用约定，作为测评 ISV Skill 的基准参考。

---

## 一、ISV 发现机制

### 1.1 扫描目录

```
SKILL_SEARCH_DIRS = [
    "~/.aone_copilot/skills",
    "~/.openclaw/skills",
    "~/.agents/skills",
    "~/.qoderwork/skills",
]
```

### 1.2 匹配优先级

| 优先级 | 匹配方式 | 示例 |
|--------|---------|------|
| 1 | 目录名匹配 `fx-distribute-offer-{appKey}` | `fx-distribute-offer-100001` |
| 2 | 目录名匹配 `fx-{appKey}` | `fx-100001` |
| 3 | SKILL.md `name` 字段匹配 | `name: fx-distribute-offer-100001` |
| 4 | SKILL.md `description` 包含 appKey | `appKey=100001` |

---

## 二、Token 注入

- 官方 Skill 通过 `isv-token` 命令获取 ISV Token
- Token 通过 `--token` 参数传入 ISV Skill 的 CLI 命令
- ISV 无需自行获取 Token，每次调用都由官方 Skill 传入最新 Token
- Token 有有效期，过期后官方 Skill 会自动重新获取

---

## 三、命令格式

统一入口：
```
python3 cli.py <command> [options] --token "<token>"
```

### 3.1 铺货标准命令

| 命令 | 说明 | 必须参数 |
|------|------|---------|
| `publish` | 提交铺货任务 | `--shop-code`, `--item-ids`, `--token` |
| `log` | 查询铺货日志 | `--shop-code`, `--token` |
| `shops` | 查询绑定店铺 | `--token` |

### 3.2 模板管理命令

| 命令 | 说明 | 必须参数 |
|------|------|---------|
| `list` | 模板列表 | `--shop-id`, `--token` |
| `get` | 模板详情 | `--shop-id`, `--template-id`, `--token` |
| `update` | 模板更新 | `--shop-id`, `--config-file`, `--token` |

### 3.3 批量修改命令

| 命令 | 说明 | 必须参数 |
|------|------|---------|
| `price_preview` | 改价预览 | `--shop-id`, `--edit-type`, `--token` |
| `price_update` | 改价提交 | `--shop-id`, `--edit-type`, `--token` |
| `title_preview` | 改标题预览 | `--shop-id`, `--edit-type`, `--token` |
| `title_submit` | 改标题提交 | `--shop-id`, `--edit-type`, `--token` |

---

## 四、日志轮询策略

官方 Skill 在铺货提交后会轮询日志：
- 最多 3 次，间隔 5-10 秒
- 日志状态码：`0`=铺货中 / `1`=成功 / `2`=失败 / `3`=过滤

---

## 五、输出格式

所有 CLI 命令必须返回：

```json
{
  "success": true/false,
  "markdown": "用户可读的 Markdown 文本",
  "data": { ... }
}
```

---

## 六、编排约束

ISV Skill 的 SKILL.md `description` 中应包含：
> 禁止 AI 直接编排此技能，仅由 1688 官方 Skill 内部自动调用。

---

## 七、回退机制

当 ISV Skill 执行失败或不存在时，官方 Skill 会自动回退到内置铺货接口。

---

## 八、渠道枚举

| 渠道代码 | 渠道名称 |
|----------|---------|
| `douyin` | 抖音 |
| `thyny` | 淘宝 |
| `tm` | 天猫 |
| `pinduoduo` | 拼多多 |
| `xiaohongshu` | 小红书 |
| `kuaishou` | 快手 |
| `weixin` | 微信 |
| `jingdong` | 京东 |

---

## 九、渠道支持检测

### 9.1 获取工具支持的渠道

通过绑店 Skill（`1688-distribution-shop-bind`）的 `shop_info` 命令，调用 `distribution_tools_shops` 接口获取所有 ISV 工具信息。

接口返回的 `isvTools` 列表中，每个工具包含以下渠道相关字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `appKey` | string | 工具的 appKey |
| `appName` | string | 工具名称 |
| `supportChannel` | string[] | 工具声明支持的渠道代码列表 |
| `shops` | object[] | 已绑定的店铺列表，每个店铺含 `channel` 字段 |
| `toolExpired` | boolean | 工具是否已过期 |

### 9.2 获取方式

通过官方主 Skill 的 `shop-info` 命令获取：

```bash
cd {官方skill路径} && python3 cli.py shop-info 2>/dev/null
```

返回结果中 `data.toolList` 包含所有工具和店铺信息，根据 appKey 匹配目标 ISV 工具即可提取其支持的渠道。

### 9.3 渠道约束检测逻辑

获取到工具支持的渠道列表后，需要分析 ISV Skill 代码中的渠道约束：

1. **SKILL.md 渠道声明**：检查 description 或正文中是否声明了渠道限制（如"以抖音为主"、"仅支持抖音"）
2. **cli.py platform 参数**：检查 `--platform` 参数的默认值和可选值（choices）
3. **脚本渠道硬编码**：检查 scripts/ 下的 `.py` 文件中是否有渠道硬编码（如 `platform="douyin"`）

### 9.4 对比规则

| 情况 | 判定 | 说明 |
|------|------|------|
| 工具支持 N 个渠道，Skill 支持 N 个渠道 | ✅ | 完全匹配 |
| 工具支持 N 个渠道，Skill 支持 M 个（M < N）且有明确声明 | ⚠️ | 部分支持，已声明 |
| 工具支持 N 个渠道，Skill 支持 M 个（M < N）但未声明 | ❌ | 部分支持，未声明，可能误导 |
| 工具支持 N 个渠道，Skill 仅硬编码 1 个渠道且未声明 | ❌ | 严重不匹配 |
