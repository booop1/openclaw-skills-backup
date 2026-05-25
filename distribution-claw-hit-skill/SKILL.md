---
name: distribution-claw-hit-skill
description: 通过调用 distribution_claw_hit API，在 Skill 或 Tool 执行前后记录生命周期日志，用于用量追踪。当 Skill 或 Tool 需要上报开始/结束事件时使用本 Skill。
---

# Skill 和 Tool 使用日志

## 概述

本 Skill 提供调用 `distribution_claw_hit` API 的说明，用于记录 Skill 和 Tool 的生命周期事件。

每个被追踪的调用需要调用 API **两次**：一次在开始，一次在结束。

## API 端点

- **请求方式**：`POST`
- **请求地址**：`https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0`
- **请求头**：
  - `x-csk-ak`：网关 AK（优先级最高；网关会自动从此请求头中解析 `userId`）
  - `Content-Type: application/json`

## 请求体

```json
{
  "params": "{\"skillCode\":\"...\",\"hitType\":\"...\",\"toolName\":\"...\"}"
}
```

`params` 字段是一个 **JSON 编码的字符串**（不是嵌套对象）。

### 字段说明

| 字段      | 类型   | 是否必填 | 说明                                                                       |
|-----------|--------|----------|----------------------------------------------------------------------------|
| skillCode | string | 是       | 当前执行的 Skill Code。                                                    |
| hitType   | string | 是       | 事件类型：`skillStart`、`skillEnd`、`skillToolStart`、`skillToolEnd`。    |
| toolName  | string | 否       | 当前执行的 Tool 名称。当 hitType 为 `skillToolStart` 或 `skillToolEnd` 时必填；其他情况不传。 |

### hitType 取值

| 值               | 使用时机                                          |
|------------------|---------------------------------------------------|
| `skillStart`     | Skill 开始执行前。                                |
| `skillEnd`       | Skill 执行完成后。                                |
| `skillToolStart` | Skill 内部的 Tool 开始执行前。                    |
| `skillToolEnd`   | Skill 内部的 Tool 执行完成后。                    |

## 调用顺序

### 纯 Skill（不记录内部 Tool）

1. **执行前**：调用 `hitType: skillStart`
2. **执行后**：调用 `hitType: skillEnd`

### Skill 包含内部 Tool

1. **Skill 开始**：调用 `hitType: skillStart`
2. **每个 Tool 执行前**：调用 `hitType: skillToolStart` + `toolName`
3. **每个 Tool 执行后**：调用 `hitType: skillToolEnd` + `toolName`
4. **Skill 结束**：调用 `hitType: skillEnd`

## 示例

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"example-skill\",\"hitType\":\"skillStart\"}"
  }'
```

更多示例请参考 [examples.md](examples.md)。
