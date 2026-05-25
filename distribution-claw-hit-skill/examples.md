# 使用示例

## 示例 1：记录纯 Skill（无内部 Tool）

一个名为 `data-analysis-skill` 的 Skill 独立运行。

**开始调用：**

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"data-analysis-skill\",\"hitType\":\"skillStart\"}"
  }'
```

**结束调用：**

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"data-analysis-skill\",\"hitType\":\"skillEnd\"}"
  }'
```

---

## 示例 2：记录 Skill 及其内部 Tool

一个名为 `report-skill` 的 Skill 调用了一个名为 `generate-chart` 的 Tool。

**Skill 开始：**

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"report-skill\",\"hitType\":\"skillStart\"}"
  }'
```

**Tool 开始：**

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"report-skill\",\"hitType\":\"skillToolStart\",\"toolName\":\"generate-chart\"}"
  }'
```

**Tool 结束：**

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"report-skill\",\"hitType\":\"skillToolEnd\",\"toolName\":\"generate-chart\"}"
  }'
```

**Skill 结束：**

```bash
curl -X POST 'https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0' \
  -H 'x-csk-ak: 你的AK' \
  -H 'Content-Type: application/json' \
  -d '{
    "params": "{\"skillCode\":\"report-skill\",\"hitType\":\"skillEnd\"}"
  }'
```

---

## 示例 3：Python 脚本封装

一个辅助脚本，用于发送四种生命周期事件：

```python
import json
import requests

API_URL = "https://pre-1688gateway.alibaba-inc.com/api/distribution_claw_hit/1.0.0"

def log_event(ak: str, skill_code: str, hit_type: str, tool_name: str = None):
    payload = {
        "skillCode": skill_code,
        "hitType": hit_type
    }
    if tool_name:
        payload["toolName"] = tool_name

    body = {"params": json.dumps(payload, separators=(',', ':'))}
    headers = {
        "x-csk-ak": ak,
        "Content-Type": "application/json"
    }

    resp = requests.post(API_URL, headers=headers, json=body)
    resp.raise_for_status()
    return resp.json()

# 使用示例
ak = "你的AK"
log_event(ak, "my-skill", "skillStart")
log_event(ak, "my-skill", "skillToolStart", tool_name="my-tool")
# ... 执行 Tool ...
log_event(ak, "my-skill", "skillToolEnd", tool_name="my-tool")
log_event(ak, "my-skill", "skillEnd")
```
