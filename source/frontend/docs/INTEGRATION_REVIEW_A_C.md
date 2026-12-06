# A 后端 × C 安全 × B 前端 —— 整合评估（2026-12-06 实测）

> 评估对象：`dagangjaga_backend_integrated.zip`（A 的 FastAPI 后端 + C 的 member4 安全引擎 + 适配层）
> 评估方式：**真跑**，不是读代码猜。本机启动 uvicorn、配真 DeepSeek key、用 B 的前端做 Live 联调、跑 `pytest`。
> 评估人：Developer B（前端/部署）

---

## 一句话结论

**后端这块是全队完成度最高的：44 个测试全绿、真模型抽取 3–12 秒、C 的安全规则确实接进去了、"一图多单"能真跑出来。**
但**要上台还差 6 个必须修的点**，其中 2 个会当场被评委看出来（金额不符漏判、徽章与按钮自相矛盾）。

---

## 一、实测证据（都是本轮真跑的）

| 项目 | 实测结果 |
|---|---|
| `pytest -q` | **44 passed in 1.19s** |
| `GET /health` | `{"status":"online","contract_version":"1.1","model_configured":true,"model":"deepseek-flash"}` |
| `POST /api/extract` ×5（马来/英/中/混） | 全部 200，耗时 **3.0–11.7s**，SKU 匹配正确，回复草稿语言跟随客户 |
| 中文多品单 | 2 盒凤梨酥 + 1 蛋黄酥 → `CK-PIN-1 ×2 @42` + `CK-YOL-1 ×1 @38` = **122.00**，判 `MISSING_POSTCODE` medium ✅ |
| 短链诈骗单 | `SUSPICIOUS_LINK`(high) + `OFF_PLATFORM`(high) → level **high** ✅ |
| 提示词注入单 | `PROMPT_INJECTION`(high) ×2 + `MISSING_ADDRESS` → level **high**，`injection_detected` 生效 ✅ |
| 一图多单 | `/api/phash` 上传收据 → `8086800000000000`；同 phash 换发件人再提交 → **`DUPLICATE_SCREENSHOT` high + `media.duplicate_of=ord_f505a5b99e`** ✅ |
| CORS | Pages 源预检 200 且回 `access-control-allow-origin: https://zangbingyin-create.github.io`；`evil.example` → 400 无 header ✅ |
| `POST /api/feedback` 非法 action | 422 ✅；不存在的 order_id → 400 `order_id was not found` ✅ |
| B 前端接它（Live 模式） | **7 张卡正常渲染，console 0 error**；库存页 6 SKU 正常 |
| 契约校验 | 我把 `data/order_schema.json` 升到 v1.1 后，**他们 9 条真实输出 9/9 通过校验** |

---

## 二、🔴 必须补（会当场露馅）

### 1. 金额不符**漏判**（最严重，安全隐患）
```
输入：Kak, order 3 kek pandan ya. Total RM95 kan? Alamat: 15 Jalan Saujana, 43000 Kajang.
实算：3 × RM35 = RM105    客户声称：RM95    差额 RM10
后端返回：level=low, score=0, hits=[]      ← 应当 high + AMOUNT_MISMATCH
```
根因（已定位）：`extraction.claimed_payment = {"amount": null, "claimed": false, "verified": false}`
—— 模型没把 "Total RM95" 填进 `claimed_payment`，而 Python 侧**没有正则兜底**去抓 `RM\d+`／`Total ... RM`，
于是金额核对直接跳过。
**C 还是 A 修都行，建议 A 修**：`deterministic_checks` 里对原文正则兜底抽客户声称金额，抽到就比对。
> 反证：同一条消息的回复草稿里模型自己写了 "Saya perlu semak harga dan jumlah sebenar"（我要核对价格和实际金额），
> 说明模型看见了不一致，但代码没接住 → 对外可讲成"模型提示 + 代码判定"，现在只有一半。

### 2. `level=low` 却 `blocked=true`（界面自相矛盾）
真实卡片上同时出现：徽章 **LOW** + **✅ All checks passed** + 状态 chip **PARTIAL** + 按钮 **Approve & send**。
根因：`transformer.py:87-88` → `if extraction_status != "ok": blocked = True`，但 `level` 不变。
**要求**：`blocked` 与 `level` 必须一致 —— 要么 partial 就抬到 `medium`，要么别置 `blocked`，改成一个独立的
`needs_review` 字段由前端渲染成"待确认"（推荐后者，语义更准）。
另：5 个案例里 **4 个都是 `status=partial`**，因为模型 `needs_human` 默认 `true` 被直接当真 → 建议改为
「按字段完整度判定（有 items + 有地址 + qty>0 ⇒ ok）」，`needs_human` 只作参考。

### 3. 同一条规则**重复出现**（卡片会显示两行一样的风险）
实测 `SUSPICIOUS_LINK` ×2、`PROMPT_INJECTION` ×2。
根因：`transformer.py:74` 的 `merge_semantic_flags` 有去重，但 `:75-76` 的 `hits.extend(system_risks)`
（接 C 的引擎）**没有去重**。
**要求**：`system_risks` 合并进 `hits` 时按 `rule_id` 去重、保留更严重的那条（合同里已经这么写了，代码没落地）。

### 4. 冷启动 `/api/orders` 是**空的**
`{"contract_version":"1.1","orders":[]}` —— 因为 `data/orders.json` 不存在。
**现场风险**：评委扫码打开 Pages 站点、切 Live 模式 → **一张卡都没有**。
**要求**：A 侧提供 `data/orders.seed.json`（8 条演示单，形状与 `/api/orders` 一致），启动时若无 `orders.json` 就自动灌种子；
或明确写进 handoff「Live 演示必须先调 `/api/extract` 才有数据」。

### 5. `/api/inventory` 少了 `approved` / `pending`
返回只有 `{sku, name, unit, on_hand, reorder_point}`。
B 的库存页要算「确认后是否够货」，需要 `approved`（已确认待出货）与 `pending`（待审核占用）。
现在实测显示 `0 approved / 0 pending`，"一图多单/待审占用"这条故事讲不出来。
**要求**：要么补 `approved`/`pending`（哪怕先用 `/api/feedback` 的动作计数实时算），要么和 B 定死"库存页只展示 on_hand"。

### 6. 45 条评测数据集**不存在**（评分项"AI 整合 20%"的唯一硬证据）
`evaluation/` 里只有 `cases.template.json` + `run_eval.py` + CSV 模板。
**要求**：A 必须产出 `evaluation/cases.json`（45 条带标注），跑 `run_eval.py` 出 `summary.json`。
没有这个，答辩只能说"我们做了"，给不出"45 条里对 41 条"这种数字。

---

## 三、🟡 建议补（不致命但要交代）

| # | 项 | 说明 |
|---|---|---|
| 7 | 公网部署方式未定 | README 只写本地 `uvicorn`。评委手机打开 Pages 站点时，Live 必须打到**公网** API；现在没有公网地址 → 要么 A 部署（免费额度/隧道皆可），要么台上只用离线模式 + 录屏，**必须二选一并写进讲稿** |
| 8 | 价目表来源 | `data/product_catalog.json` 直接抄了 B 的样例价（他们 README 自己承认是 fixture）→ 团队要确认一份"演示用价目表"并写进披露 |
| 9 | 模型名与披露 | 用了 `deepseek-flash`（不是手册里的 `deepseek-chat`），需在 PPT「AI 整合」页写清最终模型名与理由 |
| 10 | `.env.example` 的 CORS 名单 | 只有 Pages + `localhost:5500`。B 用 `127.0.0.1:8080` 联调会被 CORS 挡 → 建议把 `http://127.0.0.1:8080` 写进示例 |
| 11 | 限流默认 20/min | 现场如果连点几次可能自锁；演示前确认 `RATE_LIMIT_PER_MIN` 够用（我联调用 60） |
| 12 | 日志 PII | README 说日志不含原文（只有 trace_id），这点很好，建议答辩主动讲，加分项 |

---

## 四、B（我）这边已完成 / 待做

已完成：
- `data/order_schema.json` **升到 v1.1**：风险码枚举 9 → **18**，加 `claimed_payment`/`calculated_total`/`needs_human`、
  `meta.trace_id|cache_mode|injection_detected|risk_score|blocked_fields`、`items.unit|sku`、`hits.decided_by`；
  并修了 `sender.phone` 写 `string` 却允许 `null` 的自相矛盾 → **他们真实输出 9/9 通过校验**。
- 前端 `adaptEngineA()`：**同时吃 A 的原始形状与自家形状**，A 上线只换 URL。
- 库存页 `−0 approved` 负零显示修复；Pages 已重新发布（线上 schema 版本已确认为 1.1）。

待做（我这边，按建议序）：
1. **加一个"粘贴群消息 → 抽取"输入框接 `/api/extract`**（他们 FRONTEND_HANDOFF 点名要的；也是现场最有说服力的一幕）；
2. 前端把 `partial` 渲染成"待确认"而不是直接 blocked（等 A 定 #2 的口径）；
3. 把 `review` 按钮的 action 确认成 `review`（现在已发 review，需与 A 的 `/api/feedback` 对齐验证）。

---

## 五、复现命令

```bash
# A 侧
cd dagangjaga_backend_integrated
python -m pytest -q                                   # 44 passed
python -m uvicorn app.main:app --port 8000            # 需 .env 里的 DEEPSEEK_API_KEY

# B 侧联调（Live 模式打真后端）
python server.py --port 8080
# 页面设置里把 API base 填 http://127.0.0.1:8000
```
