# 张飞搬家铺货助手 Skill 测试报告（拼多多）

## 测试环境

| 项 | 内容 |
|---|------|
| Skill 路径 | `d:\work-code\sp-middle-ground\sp-middle-skill\skill\fx-distribute-offer-9018264` |
| Python | 3.x |
| 中台 Skill | **`http://localhost:9201/skill`**（`scripts/skill_auth.py` → `API_BASE`） |
| JWT | 业务侧颁发的 Bearer Token（**claims 含 `userId=3394317850`、`sub=9018264`**）；**本文不写明文 Token** |
| 测试平台 | **拼多多**（`--platform pinduoduo`） |
| 拼多多店铺数字 ID | **`331028007`** |
| 回归数据 | 1688 铺货商品 **`911770064034`**；拼多多商品 **`926658468312`**（标题预览/提交） |
| 测试日期 | **2026-05-13** |
| 文档对齐 | `SKILL.md`「流程 3C」、`docs/distribution_failure_solutions_pdd.md` |

---

## 测试过程与 CLI 行为说明（历史修订）

1. **拼多多批量改价**：中台无拼多多批量改价接口；**`scripts/batch_edit.py`** 对 `pinduoduo` **本地返回 `retCode=1000`**，**不发起 HTTP**。  
2. **`retCode≠0000`**：`cli.py` 对模板、批改、改价提交等在失败时 **`success=false`**（已与 SKILL 展示口径对齐）。  
3. **模板回归**：基于 **`get`** 导出 JSON，仅将 **`stockTotal`：`211`→`212`** 调用 **`update`**，**`get` 校验通过后已改回 `211`**，避免残留测试数据。

---

## 接口覆盖清单

### 真实调用口径

| 约定 | 说明 |
|------|------|
| **拼多多改价** | `price_preview` / `price_update`：**非 HTTP**，CLI 本地 **`1000`**。 |
| **其余命令** | 均为 **`http://localhost:9201/skill/...` 真实 HTTP**（Inner-Auth + Bearer JWT）。 |

### 覆盖表（2026-05-13 实测）

| 模块 | 命令 | 中台路径（相对 `API_BASE`） | 是否 HTTP | 实测摘要 |
|---|---|---|---|---|
| 铺货 | `publish` | `POST /task-submit` | **是** | `retCode=0000`；`retData=null`（异步受理类提示） |
| 铺货 | `log` | `POST /queryTaskNotes` | **是** | 全量 **`3`** 条，`pagination.total=3`；按 **`--product-id 911770064034`** 筛选 **`0`** 条（当次未见该上家 ID 落日志，可能异步或路由字段差异，见「说明」） |
| 铺货 | `promise` | `GET /promise` | **是** | **`331028007`** 下 `retCode=0000` |
| 模板 | `list` | `GET /templateQueryAll` | **是** | `0000`；模板 **`265510`**（默认）、**`1002`** |
| 模板 | `get` | `GET /templateGet` | **是** | `0000`；详情含 **拼多多三档价**（拼单价系数 **1.08**、`unitPricePercentage`/`referencePricePercentage` **200** 等） |
| 模板 | `update` | `POST /templateUpdate` | **是** | `stockTotal` **212** 提交 **`0000`**；校验后 **还原为 211** 再 **`0000`** |
| 模板 | `region` | `GET /region/level1` | **是** | `0000`，**34** 省 |
| 批改 | `price_preview` | — | **否** | 本地 **`retCode=1000`**，`success=false` |
| 批改 | `price_update` | — | **否** | 本地 **`retCode=1000`**，`success=false`（与 `price_preview` 同步验证） |
| 批改 | `title_preview` | `POST /pdd/batch/title/preview` | **是** | `0000`；Body 见附录 A（商品 **`926658468312`**） |
| 批改 | `title_submit` | `POST /pdd/batch/title/submit` | **是** | `0000` |
| 批改 | `history` | `GET /pdd/batch/history` + Body | **是** | `0000`；列表含多条，**最新一条 `historyId=449`**（用于详情） |
| 批改 | `history_detail` | `GET /pdd/batch/history-detail` + Body | **是** | **`historyId=449`**、`editType=1` → `0000`，**`records` 条数 `1`** |

**说明（铺货日志与上家 ID）**：当次 **`publish --item-ids 911770064034`** 返回受理成功，但紧随其后的 **`log --product-id 911770064034`** 未命中记录；日志中可见其它 **`sourceItemId`**（如 **`642202919347`**）的成功样例。建议在后续任务中结合 **`copy-status`**、时间窗或异步完成后再查，或核对 **`queryTaskNotes`** 关于拼多多 **`sourceProductId`** 的映射字段。

---

## 测试用例执行记录（真实店铺）

### 铺货

| # | 用例 | 命令要点 | 实际结果 | 状态 |
|---|------|-----------|----------|:----:|
| P1 | 铺货提交 | `publish --shop-code 331028007 --item-ids 911770064034` | `retCode=0000` | ✅ |
| P2 | 铺货日志 | `log --shop-code 331028007 --copy-status all` | **3** 条，`total=3` | ✅ |
| P3 | 日志分页 | `--page-num 1 --page-size 5` | 同上 | ✅ |
| P3b | 承诺书 | `promise --shop-id 331028007` | `0000` | ✅ |

### 模板

| # | 用例 | 实际结果 | 状态 |
|---|------|----------|:----:|
| P4 | `list` | 两模板；默认 **`265510`** | ✅ |
| P5 | `get --template-id 265510` | 三档价 Markdown / JSON 正常 | ✅ |
| P6 | `update`（212→校验→211） | 两次均 `0000` | ✅ |
| P7 | `region` | 34 省 | ✅ |

### 批改（拼多多改价除外）

| # | 用例 | 实际结果 | 状态 |
|---|------|----------|:----:|
| P8 | `price_preview` | `1000`，不支持批量改价 | ✅ 负例 |
| P9 | `price_update` | `1000`，`success=false` | ✅ 负例 |
| P10 | `history --edit-type 1` | `0000`，含 **`id=449`** | ✅ |
| P11 | `history_detail --history-id 449 --edit-type 1` | `0000`，**1** 条明细 | ✅ |
| P12 | `title_preview` | `0000` | ✅ |
| P13 | `title_submit` | `0000` | ✅ |

---

## 拼多多差异化验证（摘要）

| # | 检查项 | 结论 |
|---|--------|------|
| 1 | 店铺数字 ID | ✅ **`331028007`** |
| 2 | 标题 Body | ✅ `PddSkillBatchTitleReq` 语义，`rangeFilter.shopId` 一致 |
| 3 | `editTypeList` | ✅ 示例 **`[70]`** |
| 4 | 批量改价 | ✅ 本地 **`1000`** |
| 5 | 路由 | ✅ `/pdd/batch/title/*`、`/template*`、`/task-submit` 等 |
| 6 | 模板三档价 | ✅ **`get` 已验证**（系数 **1.08** 原值展示） |
| 9 | 历史 GET + Body | ✅ **`history` / `history_detail`** |

---

## 实际提交验证

| 操作 | 验证方式 | 结果 |
|------|-----------|:----:|
| 模板 `stockTotal` | `get` 前后对照 | ✅ **212 生效后已恢复 211** |
| 铺货 | `publish` + `log` | ✅ 受理成功；上家 ID 精确筛选见上文说明 |
| 改标题 | `title_submit` → `history` → **`historyId=449`** → `history_detail` | ✅ |
| 批量改价 | CLI `1000` | ✅ |

---

## 测试结论

| 统计 | 数量 |
|------|------|
| 计划项（含改价负例） | 核心路径均已 **HTTP 实测**（改价除外） |
| 阻塞 / 未测 | **P14** 多店 `shopIdList` 专项 |

**总结**：在 **`331028007`** 与提供的 JWT 下，除 **拼多多改价** 为约定内的 **CLI 本地负例** 外，**铺货、模板、省份、标题预览/提交、历史与详情**均已 **真实调用中台并拿到 `0000`**；模板 **`stockTotal`** 微调已 **回滚**。**日志按 `911770064034` 未命中**建议在跟异步任务或字段映射后继续核对。

---

## 附录 A：本次 `title_preview` / `title_submit` Body 示例（商品 `926658468312`）

```json
{
  "shopId": "331028007",
  "editType": 1,
  "selectAll": false,
  "productIdList": ["926658468312"],
  "titleContent": {
    "editTypeList": [70],
    "useAiGenerateTitle": false
  },
  "manualOperationMap": {
    "926658468312": "【Skill回归】标题校验926658468312"
  },
  "defaultPage": false,
  "rangeFilter": {
    "shopId": "331028007",
    "pageNum": 1,
    "pageSize": 20,
    "editType": 1
  }
}
```

```bash
python cli.py title_preview --platform pinduoduo --shop-id "331028007" --edit-type 1 --payload-file "./payload.json" --token "<token>"
python cli.py title_submit --platform pinduoduo --shop-id "331028007" --edit-type 1 --payload-file "./payload.json" --token "<token>"
```

---

## 附录 B：JWT 自签（仅当无现成 Token 时）

```bash
pip install PyJWT
python -c "import jwt,base64,time; sk='<jwt.SK>'; key=base64.b64decode(sk); now=int(time.time()); pl={'accessKey':'<jwt.AK>','scope':'read_write','userId':<数字>,'sub':'9018264','iat':now,'exp':now+7200,'jti':'cli'}; print(jwt.encode(pl,key,algorithm='HS256'))"
```

*文档版本：2026-05-13 — 绑定店铺 **`331028007`** 全链路实测回填。*
