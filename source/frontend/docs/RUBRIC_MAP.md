# 评分项 → 证据 → 状态（B 部分核对表）

> 依据：`DagangJaga_参赛方案_v3_中英文_20261205.docx` §0 评分表（**拟定版，待主办方最终确认**）+ §7.1 Developer B 职责
> 核对日期：2026-12-05 ｜ 负责人：Developer B ｜ 口径：**只看能点开、能复跑的证据，不看"应该没问题"**

---

## A. 四项评分项（B 视角）

| # | 评分项 | 权重 | B 侧证据（可点开/可复跑） | 状态 |
|---|---|---|---|---|
| 1 | **原型执行** | 20% | 移动端 390 零溢出（`tools/shoot.py`）；8 单 / 4 拦截 / 6 SKU 库存全可点；离线双击可跑；Live 死端口 6s 回落；公网 HTTPS 手机验收 PASS（`tools/check_public.py`）；**2026-12-06 重录** 79.52s 完整流程录屏 + **六张成品截图** `out/final/01…06`；品牌复验 `tools/check_brand.py` = 0 命中 | ✅ B 侧闭环（现场需按同一路径再走一遍） |
| 2 | **创新与创意** | 20% | ①提示词注入卡：`PROMPT_INJECTION` 命中 3 条注入特征、原句引为证据、标注"模型输出未采纳该指令" ②库存联动：订单风险桶 → 库存需求 → 低于补货线告警 ③三语混排单条消息仍能拆解 | ✅ B 侧有可演素材 |
| 3 | **AI 整合** | 20% | 真实后端模型抽取 + `backend/evaluation/run_20261206/` 的 45 条逐例结果、汇总与元数据；`backend/evaluation/cases.json` 为按手册配比重建的合成集，非原始聊天记录 | ✅ 已实测；报告披露 12/45 fallback、单标注员与合成数据限制 |
| 4 | **展示与路演** | 10% | `out/dagangjaga_demo_90s.mp4`（79.5s，英文真人声库 + 烧录字幕）+ `out/*.png` 证据图 | ⏳ 待统筹把 3 分钟稿与 Demо 对齐 |

---

## B. 评分项 1「原型执行」逐条核销（最硬的一条）

| 要求 | 证据 | 实测值 |
|---|---|---|
| 90 秒内完整流程不中断 | `out/dagangjaga_demo_90s.mp4` | 79.52s，7 个场景：概览 → 订单卡 → 金额不符 → 短链拦截 → 注入拦截 → 库存告警 → 回复/离线 |
| 断网可演 | 双击 `index.html`；Live 失败回落 | 死端口 `127.0.0.1:9` → 6s 超时 → 离线 + 橙色横幅 |
| 评委手机能打开 | `out/LIVE_LINK.md` 的 HTTPS 地址 + `mobile_public_*.png` | 公网 200；第三方抓取器读到正文；Playwright 手机档 PASS（orders 8 / blocked 4 / inv 6 / overflow 0） |
| 有测试记录 | 本文件 + `README.md` §5 | 见下方"复跑命令" |

### 复跑命令（30 秒）

```bash
python server.py --port 8080 --lan          # 本地
python tools/shoot.py                       # 手机/桌面布局 + console 错误
python tools/shoot_inventory.py             # 库存页 + 横向溢出
python tools/check_public.py <公网URL>       # 手机 + HTTPS + 三视图 PASS/FAIL
```

---

## C. 本轮已关闭的 8 个失分风险

1. 旧品牌名 ↔ DagangJaga 不一致 → 全仓清除（页面 / header / server 横幅 / 视频 / README / **契约标题**），复验 `python tools/check_brand.py` = 0 处
2. 样本收款账号像真的 → `Maybank 0000 0000 0000 (DEMO account — not for payment)`
3. 预置数据可能被当成真实客户 → 顶部 `DEMO DATA` + `data_notice` + `producer` 说明
4. 方案要库存页但前端没有 → 新库存视图 + `/api/inventory` + 库存变化进契约
5. 90 秒旅程未验收 → 79.5s 七场景录屏，音画等长
6. 公网链接失效 → 新隧道 + 新二维码（解码校验）+ 三通道验证
7. B→A 契约缺库存 → `inventory_delta` + `InventoryChange` 定义
8. README 新旧混排 → 单一最终入口，旧版本进 `out/_archive/`

---

## D. 仍然不在 B 手里、但会被扣分的事（要别人交）

| 项 | 归属 | 现状 | 建议动作 |
|---|---|---|---|
| 45 条模型评测（含失败案例） | 当前窗口 | 已重建合成 45-case 集并真实运行；原始 45 条消息缺失，结果见 `backend/evaluation/run_20261206/` | 引用更新报告，并明确合成数据/单标注员/fallback 限制 |
| 提示词注入的**后端**审计日志证据 | Developer A + 安全 | 前端已展示"未采纳指令" | 补一条真实日志截图，串在 Demo 第 5 幕 |
| 12 位小商家访谈 / 5 个官方证据来源 | 统筹 | 未在本目录 | 放进 Evidence slides，别与演示数据混说 |
| 3 分钟路演稿与 Demo 时序对齐 | 统筹 | 未核验 | 用 79.5s 片当骨架，人讲 3 分钟 = 片 + 逐条解释 |
| 评分表最终版本 | 主办方 | 拟定版 | 拿到正式 rubric 后重跑本表 |

---

## E. 一句话结论

**B 侧「原型执行」这条 20% 现在有完整证据链**（离线 / 手机 / 公网 / 库存 / 90 秒内流程 / 复跑命令），创新项素材齐；**AI 整合已有一次真实模型评测记录**，但它基于重建合成集、单标注员且本轮 12/45 走 fallback，报告已披露限制；路演稿与最终评分表仍需按主办方正式版本核实。
