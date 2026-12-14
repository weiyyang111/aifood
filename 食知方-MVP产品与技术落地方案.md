# 「食知方」微信小程序 MVP 产品与技术落地方案

> **文档版本**：v1.0.0（MVP 研发落地版）  
> **基准规划**：[ChatGPT-推荐小程序名字!-20261213-0346.md](file:///f:/aifood/ChatGPT-推荐小程序名字!-20261213-0346.md)  
> **技术栈选型**：微信小程序原生（WXML / WXSS / TypeScript）+ Python FastAPI + PostgreSQL 16（`pgvector` + `pg_trgm`）+ Redis + Dify / LLM Gateway  
> **核心主线闭环**：`我有食材 → AI/规则生成 3 套推荐方案 → 菜谱详情与三特色问答 → 并行做饭顺序时间线 → 做完反馈记录`

---

## 目录

- [第一章：项目总览与 MVP 范围界定](#第一章项目总览与-mvp-范围界定)
- [第二章：MVP 产品需求说明（PRD）与交互设计](#第二章mvp-产品需求说明prd与交互设计)
- [第三章：系统总体架构与 AI 混合引擎设计](#第三章系统总体架构与-ai-混合引擎设计)
- [第四章：PostgreSQL + pgvector 数据库与八大知识库 Schema（完整 DDL）](#第四章postgresql--pgvector-数据库与八大知识库-schema完整-ddl)
- [第五章：FastAPI RESTful API 接口设计规范](#第五章fastapi-restful-api-接口设计规范)
- [第六章：前后端工程目录规划与关键实现要点](#第六章前后端工程目录规划与关键实现要点)
- [第七章：首期知识库数据标准与审核红线](#第七章首期知识库数据标准与审核红线)
- [第八章：4 周 MVP 开发排期与核心验证指标](#第八章4-周-mvp-开发排期与核心验证指标)

---

## 第一章：项目总览与 MVP 范围界定

### 1.1 双品牌与产品定位架构

| 品牌载体 | 名称 | 核心角色 | 商业职责 |
|---|---|---|---|
| **内容与知识品牌** | 科学食研室 | 小红书 / 视频号 / 公众号科普矩阵 + 底层知识库背书 | 建立专业信任、低成本内容获客、导流小程序 |
| **微信小程序** | 食知方 | AI 家庭厨房顾问（`家里有什么，就能做什么`） | 工具留存、决策转化、会员订阅与家庭复购 |
| **AI 交互人格** | 小方 | 嵌入式私厨问答与菜谱解释助手 | 承接长尾烹饪提问，串联知识库检索 |
| **会员体系** | 食知方 Pro / 家庭管家 | 分层订阅权益体系（MVP 预留字段，二期接支付） | 验证付费意愿并覆盖 LLM 推理成本 |

### 1.2 功能范围矩阵（MVP 与二三期预留）

本次 MVP 覆盖标准 Phase 1 全部工具与内容能力，并**提前纳入「做饭顺序规划」作为核心差异化亮点**，同时在数据库与接口中为 Phase 2/3 预留扩展结构。

| 模块 | 子功能 | 归属阶段 | 技术驱动层级 | 备注 |
|---|---|---|---|---|
| **我有食材** | 食材文本/别名搜索、常用胶囊、人数/时间/灶具/忌口筛选 | `MVP-P0` | L1 规则引擎 | 首页第一视觉核心入口 |
| **我有食材** | 3 套差异化推荐方案（直接做 / 少补料 / 换口味） | `MVP-P0` | L1 召回 + L2 LLM 编排 | 附带降级规则兜底 |
| **我有食材** | 拍照识别入口、语音录入入口 | `Phase 2 预留` | 多模态模型 | MVP 展示灰态引导「敬请期待」 |
| **菜谱详情** | 动态人数分量换算、调味比例、关键操作、翻车原因 | `MVP-P0` | L0/L1 本地+DB | 纯结构化数据渲染 |
| **菜谱详情** | 三大特色按钮：为什么这样搭配 / 缺食材怎么办 / 怎样做得更好吃 | `MVP-P0` | L1 查库 + L3 RAG | 前两项优先命中结构化库 |
| **做饭顺序规划** | 1~4 道菜并行时间轴（分灶具1/灶具2/备菜台/电饭煲）+ 节点倒计时 | `MVP-P0 (亮点)` | L2 编排 + 确定性防冲突校验 | 原二期功能提前至 MVP 主闭环 |
| **今天吃什么** | 10 大生活场景卡片 + 换一道 / 换一桌 / 屏蔽食材 / 微信分享 | `MVP-P0` | L1 规则 + 轻量随机/推荐 | 解决无明确食材时的决策疲劳 |
| **食材档案** | 10 维度食材说明书 + 底部三入口（用它做菜/看搭配/问 AI） | `MVP-P0` | L1 结构化库 | 首期 100 种高频食材 |
| **厨房科学** | 6 大内容分类 + 7 段式科普卡片 + 人工审核徽章 + 追问 AI | `MVP-P0` | L1 DB + L3 RAG | 承接「科学食研室」内容沉淀 |
| **厨房实用工具箱** | 5 个核心计算器（万能料汁/腌肉/替代查询/蒸蛋比例/分量换算） | `MVP-P1` | L0 纯本地 / L1 查表 | 零大模型调用成本，适合裂变 |
| **个人与闭环** | 收藏菜单、历史记录、做完反馈（👍/😐/👎/太复杂/耗时）、本人过敏原设置 | `MVP-P0` | L1 业务库 | 完成主线闭环与数据回流 |
| **会员与智能管理** | AI 拍照识食材、智能冰箱库存、一周食谱与采购清单、小方私厨对话、微信支付 | `Phase 2 预留` | L2/L3 + 支付 | 已在表结构与路由契约预留 |
| **家庭管家** | 家庭成员档案（最多6人）、多人口味兼容、家庭长期饮食记忆、月报/周报 | `Phase 3 预留` | 画像 + 约束引擎 | 已预留 `families`/`family_members` |

### 1.3 免费与会员配额策略（MVP 逻辑预留）

MVP 上线阶段暂不接入微信虚拟支付，所有注册用户默认处于 `membership_tier = 'free'`，但后端从第一天起即上线配额拦截中间件与 `user_quota_logs` 流水记录，用于真实测试用户高频需求强度与控制大模型成本：

| 权益项 (`quota_type`) | `free` (MVP 免费版) | `pro` (二期预留) | `family` (三期预留) | 超额后交互策略 |
|---|---|---|---|---|
| `ai_meal_recommend`（我有食材 AI 搭配） | **3 次 / 天** | 30 次 / 天 | 60 次 / 天 | 仍可使用 L1 纯规则匹配（不耗 AI 次数）或提示明日重置 |
| `cooking_schedule`（做饭顺序规划） | **3 次 / 天** | 不限 | 不限 | 提示「今日 AI 统筹次数已用完」，展示基础菜谱串行提示 |
| `rag_ask`（三特色按钮走 RAG/厨房科学追问） | **5 次 / 天** | 50 次 / 天 | 100 次 / 天 | 命中结构化库（DB）的问答不扣次数；仅调用 LLM 时扣减 |
| `scene_recommend`（今天吃什么） | 不限（规则池） | 不限 | 不限 | 零成本全开放 |
| 食材档案 / 厨房科学阅读 / 厨房工具箱 | 不限 | 不限 | 不限 | 零成本全开放 |

> [!IMPORTANT]
> **配额扣除原则**：仅当请求实际触发了 LLM 推理（未命中缓存且未发生规则降级）时才扣减用户当日配额；若 LLM 超时降级到规则结果，**绝不扣除用户配额**。

### 1.4 微信小程序合规与上线前置检查清单

| 合规域 | 强制落地措施 | 技术接入点 |
|---|---|---|
| **服务类目** | 申请「生活服务 - 菜谱 / 餐饮信息服务」及对应 UGC/AI 类目；切勿在无医疗资质下使用「治病、降糖、医疗饮食处方」等表述 | 小程序管理后台类目配置 |
| **内容安全（`msgSecCheck`）** | 所有用户自由文本输入（私厨追问、反馈备注、自定义食材搜索词若入库）提交至 LLM 前，必须同步调用微信 `security.msgSecCheck`（v2 `scene=1/2`） | FastAPI `ContentSafetyMiddleware` |
| **生成式 AI 标识** | 所有由大模型生成的推荐理由、时间线、回答卡片底部统一展示浅灰小字：`以上内容由 AI 辅助生成，仅供参考` | 前端公共组件 `<ai-disclaimer />` |
| **食品安全与过敏原红线** | 1. 过敏原设置后执行数据库级强制排除；<br>2. 页面显式提示：`AI 无法识别食材变质或隐藏交叉过敏风险，烹饪前请人工核验食材新鲜度与配料表`；<br>3. 涉及生熟分开、海鲜/豆角加热时间等食安卡片需人工审核 (`review_status = 'approved'`) 才展示 | DB 硬约束 + 食安提示条 |
| **支付与虚拟商品合规（二期预留）** | 微信小程序在 iOS 端对纯虚拟会员订阅存在虚拟支付政策限制，二期商业化前需提前确认「苹果端指引 / 公众号H5结算 / 小程序虚拟支付资质」合规路径 | Phase 2 支付模块设计 |

---

## 第二章：MVP 产品需求说明（PRD）与交互设计

### 2.1 底部导航与页面流转地图

底部采用 4 个主 Tab 导航，保持功能清晰且为二、三期留足入口：

| Tab 位置 | 名称 | 核心承接模块 | MVP 内容 | 二三期扩展定位 |
|---|---|---|---|---|
| **Tab 1** | 首页 | 「我有食材」+「今天吃什么」+「做饭顺序」入口 | 我有食材核心输入区、4 大快捷入口、今日科学卡片 | 叠加「冰箱推荐」「拍照识食材」 |
| **Tab 2** | 食材库 | 「食材档案」+「厨房科学」+「实用工具箱」 | 分类浏览、全局搜索、300/100种食材百科、科普卡片、5大计算器 | 叠加「调味配方库」「视频实拍」 |
| **Tab 3** | 我的家庭 | 本人饮食/过敏原设置 + 家庭模块预览 | 本人忌口/过敏原/常备灶具设置 + Phase 3 家庭档案预告卡片 | 家庭成员档案、冰箱库存、一周食谱 |
| **Tab 4** | 我的 | 收藏、历史、反馈与权益 | 我的收藏、做饭历史与评价、意见反馈、配额余量看板 | Pro/家庭会员中心、饮食月报 |

```mermaid
flowchart LR
    T1["Tab1 首页<br/>我有食材 / 快捷入口"] --> R1["AI 三套搭配方案页"]
    T1 --> S1["今天吃什么场景页"]
    R1 --> D1["菜谱详情页<br/>分量换算 + 三特色问答"]
    R1 --> C1["做饭顺序时间线页<br/>多灶具并行 + 倒计时"]
    D1 --> C1
    C1 --> F1["做完反馈弹窗<br/>👍/😐/👎 + 耗时感受"]
    T2["Tab2 食材库<br/>档案 / 科学 / 工具箱"] --> I1["食材 10 维档案页"]
    I1 -->|用它做菜| T1
    I1 -->|问问 AI| D1
```

### 2.2 核心页面功能规格与边界条件

#### 2.2.1 首页 &「我有食材」主流程

1. **顶部栏**：`食知方` Logo + 当前灶具配置快捷标签（如 `双灶·2人`）+ 今日剩余 AI 搭配次数胶囊（`今日余 3/3 次`）。
2. **核心输入区（「今天家里有什么食材？」）**：
   - **已选食材标签区**：支持点击删除、最多同时选择 `12` 种主辅食材（防止输入过长导致匹配发散）；提供「清清空」「一键填入常用」辅助按钮。
   - **联想搜索框**：输入中文/拼音首字母/别名（如输入 `洋芋`、`马铃薯` 均自动归一化为标准食材 `土豆`）；支持手动选择「现有调料默认充足」（默认勾选盐、生抽、油、葱姜蒜等基础调味，避免因未填盐油而被过滤）。
   - **快捷胶囊**：按高频分类（鸡蛋、西红柿、土豆、猪肉、豆腐、青椒、洋葱、鸡胸肉等）展示 12 个一键点选标签。
   - **二期灰态入口**：输入框右侧放置「拍照识菜」「语音输入」图标按钮，点击弹出轻量提示：`拍照/语音识菜正在内测，二期优先向首批体验官开放`。
3. **烹饪约束筛选条**：
   - **就餐人数**：`1人` / `2人` / `3-4人` / `5人以上`（默认取个人设置，支持单次覆盖）。
   - **时间上限**：`15分钟` / `30分钟` / `45分钟` / `不限`。
   - **厨房设备**：`双灶`（默认）/ `单灶` / `仅电饭煲` / `双灶+电饭煲`。
   - **过敏原/忌口**：默认自动带入用户在「我的家庭」中勾选的硬性过敏原（如花生、海鲜、乳糖），允许本次临时补充不吃食材。
4. **输出结果：3 套结构化推荐方案**（单次生成展示 3 张卡片，每张包含 1~4 道菜）：
   - **方案一（现有食材直接做）**：100% 使用用户已选食材 + 基础常备调料即可完成，零额外采购。
   - **方案二（补充 1~2 样少量食材）**：高亮标注 `需补 1 样：如香菇`，通过补充极少常见食材大幅提升风味或凑成两菜一汤。
   - **方案三（换个口味创意搭配）**：避开最常规家常做法，给出不同味型（如酸甜/麻辣/蒸炖）或食材创意组合。
   - 每套方案卡片均展示：**总耗时（并行预估）**、**菜品列表**、**缺失食材标签**、以及两个核心操作按钮：`查看做饭顺序`（直达亮点页）与 `查看做法`（进菜谱详情）。

#### 2.2.2 菜谱详情页与三大特色按钮

1. **动态分量换算**：顶部提供 `1人份 / 2人份 / 3人份 / 4人份` 切换器，点击后页面内所有主料、辅料、调味克数实时在本地按系数换算（并按常见厨房粒度取整，如鸡蛋按 0.5/1 个取整，克数取 5g 倍数）。
2. **标准内容结构**：菜品概览（难度、耗时、适合人群）→ 食材清单（区分主料/辅料/调味）→ 分步制作流程（含每步耗时与火候标注）→ **关键操作（Success Key）** → **容易失败的原因（Pitfall）** → **食材搭配原理**。
3. **三大特色按钮精确路由**：
   - **为什么这样搭配？**：先查 `ingredient_pairings` 表中与当前菜谱主料匹配的关联记录；若存在则直接毫秒级弹出结构化原理卡片（不耗 AI 配额）；无匹配再走 RAG+LLM 生成并回写待审草稿。
   - **缺少一种食材怎么办？**：弹出当前菜谱食材列表供用户勾选「缺哪样」，优先查询 `ingredient_substitutions` 表返回替代品、换算比例及风味变化说明；若库内无记录再走 LLM 兜底。
   - **怎样做得更好吃？**：结合本菜谱的 `success_keys`、`pitfalls` 与 `knowledge_chunks` 向量检索结果，调用 LLM 输出 3 条具体可执行的进阶提味技巧（例如腌制锁水、下锅油温节点）。

#### 2.2.3 核心亮点：「做饭顺序规划」页

针对用户选中任意一套推荐方案（或自选 1~4 道菜）生成全局并行时间线，解决「多道菜手忙脚乱、炒好一道凉一道」的痛点：

1. **顶部设备与条件即时重排条**：支持直接切换 `单灶` / `双灶` / `仅电饭煲` 以及是否勾选 `电饭煲煮米饭`，切换后触发重算并刷新时间轴。
2. **总览概览卡**：展示 **串行总耗时 vs 并行节省时间**（例如：`原需 55 分钟 → 并行仅需 32 分钟，省时 23 分钟`）。
3. **泳道 / 时间轴视图**：
   - 每个时间节点包含：`起止时间（如 05:00 - 13:00）`、`归属菜品标签`、`占用的设备/工位（备菜台 / 灶具1 / 灶具2 / 电饭煲）`、`可执行动作描述`、`是否需要定时`。
   - **严格防冲突可视化**：同一时刻同一台灶具（如 `灶具1`）绝不会同时出现两个炒制任务；单灶模式下，炖煮或蒸制任务会与备菜台任务并行，但不会与另一个炒菜任务重叠。
4. **节点内置多任务计时器**：每个含时长属性的节点右侧提供 `[开始计时]` 按钮，点击后在页面底部悬浮条挂载活跃计时器（支持同时运行多个计时器，倒计时结束触发微信震动 + 音频提示）。
5. **完成做饭闭环**：底部提供 `我做好了，记录这次体验` 按钮，点击拉起轻量评价抽屉（👍全家喜欢 / 😐一般 / 👎不太行 / ⏱耗时比预期久 / 🥵步骤太复杂），写入 `cooking_feedbacks`。

#### 2.2.4 「今天吃什么」场景推荐页

1. **10 个预设场景卡片**：10 分钟快手菜、下班回家做饭（30 分钟内）、一个人吃饭、一家三口（两菜一汤）、周末改善生活、今天不想吃肉、经济实惠晚餐、冰箱清库存、孩子喜欢吃、清淡少油盐。
2. **结果交互动作**：
   - **换一道**：保持同桌其他菜不变，仅替换当前单道菜（避开同食材重复）。
   - **换一桌**：整套方案切换下一组同场景匹配组合。
   - **不喜欢这种食材**：长按或点击某食材标签标记为「本次/长期屏蔽」，立即从候选池剔除并重刷推荐。
   - **收藏菜单 / 微信分享**：生成带菜品清单的小程序分享卡片，方便发给家人确认今晚菜单。

#### 2.2.5 「食材档案」与「厨房科学」

1. **食材档案页（10 维度结构化说明书）**：
   - 展示：食材特性、如何挑选、如何保存（区分常温/冷藏/冷冻与天数建议）、如何处理、推荐搭配、推荐做法、烹饪科学、常见误区、替代食材、相关菜谱。
   - 底部固定三操作条：**用它做菜**（携带当前食材跳转首页推荐）｜ **看看怎么搭配**（定位至搭配关系列表）｜ **问问 AI**（带入食材上下文发起科学追问）。
2. **厨房科学页（6 大分类 + 7 段式统一卡片）**：
   - 6 大分类：烹饪科学、搭配科学、食材科学、厨房误区、储存保鲜、厨房实验。
   - 7 段式结构：一句话结论 → 对比图/示意图 → 科学原理 → 正确操作方法 → 适用条件与例外 → 关联食材与菜谱 → AI 继续追问。
   - **信任标识**：凡经过审核的内容均展示 `科学食研室·已审校` 徽章与参考依据来源。

#### 2.2.6 「厨房实用工具箱」（MVP-P1，优先 5 项本地工具）

| 工具名称 | 核心输入 | 确定性计算公式 / 规则（L0/L1，零 LLM 调用） |
|---|---|---|
| **1. 万能料汁计算器** | 料汁类型（糖醋汁/凉拌汁/鱼香汁/照烧汁/蒜蓉酱）+ 食材总重(g) | 基于基准配方表（如经典糖醋汁 1:2:3:4:5 = 料酒:生抽:糖:醋:水）按食材重量线性缩放，换算为 `克(g)` 与 `标准瓷勺(约10-15ml)` |
| **2. 腌肉计算器** | 肉类（猪里脊/鸡胸/牛肉片）+ 重量(g) + 烹饪方式（滑炒/煎烤） | 给出精确到克的盐、生抽、料酒、淀粉、蛋清/水比例（如滑炒肉丝每 250g 配 3g 盐 + 10ml 水淀粉 + 5ml 油锁水）与建议腌制分钟数 |
| **3. 食材替代查询** | 缺失食材 + 目标菜品类型（炒/炖/汤/凉拌） | 直接查询 `ingredient_substitutions` 表返回替代物、用量比例及口感差异提示 |
| **4. 蒸蛋比例计算器** | 鸡蛋个数或去壳净重(g) + 口感偏好（嫩滑/紧实） | 嫩滑 1 : 1.5（蛋液重量 × 1.5 倍温水约 40°C），普通 1 : 1.2；自动给出蒸制时间与火候提示 |
| **5. 菜谱分量换算** | 原菜谱份数（如 2人份）+ 目标份数（如 5人份） | 食材线性缩放，调味品采用非线性衰减系数 $k = r^{0.85}$（避免多人份直接等比放大导致过咸） |

### 2.3 异常与降级体验矩阵

| 异常场景 | 触发阈值 / 条件 | 用户侧降级表现 | 系统处理原则 |
|---|---|---|---|
| **LLM 超时或服务不可用** | Dify/LLM 请求超过 `8s` 或返回 `5xx` | 自动返回基于 L1 规则打分的 3 套菜谱方案，顶部提示浅黄条：`AI 思考较慢，已为您优先匹配经典数据库方案` | `degraded=true`，**不扣减用户当日 AI 配额** |
| **用户输入冷门/无匹配食材** | 候选菜谱交集覆盖度 `< 1` 道 | 方案一提示「暂无完全匹配」，自动降级展示「仅需补充 1-2 样常见主料即可完成」的候选方案 | 引导补充高频食材或点击「查看全部常见搭配」 |
| **过敏原冲突** | 用户既选了该食材又在档案设为其过敏原 | 阻断提交或明确标红提示：`您已设置对【花生】过敏，已为您自动排除含花生菜谱` | 后端强制二次过滤，确保零漏网 |
| **违规/无关文本输入** | `msgSecCheck` 不通过或非厨房问题 | 温和拒答：`小方目前只擅长处理食材搭配和做饭问题哦，换个厨房问题试试？` | 拦截不进 LLM，节省 token |
| **每日 AI 配额耗尽** | 当日配额剩余 `0` | 弹出温和限流卡：「今日 AI 智能次数已用完（明日 0 点恢复）」，同时提供一键切换 `使用基础规则推荐（不限次）` | 保障免费用户仍能完成基础做饭查询 |

---

## 第三章：系统总体架构与 AI 混合引擎设计

### 3.1 系统分层架构图

```mermaid
flowchart TD
    WX["微信小程序原生客户端<br/>WXML / WXSS / TypeScript"] -->|HTTPS + JWT| GW["Nginx / API 网关<br/>限流 / TLS / 日志"]
    GW --> API["FastAPI 业务服务层"]

    subgraph CoreServices["FastAPI 核心模块"]
        AUTH["微信登录与鉴权"]
        SAFE["微信内容安全 msgSecCheck"]
        QUOTA["Redis 配额与防刷中间件"]
        RULE["L1 规则与过敏原硬过滤引擎"]
        ORCH["L2/L3 AI 编排与校验器"]
        CACHE["组合方案规范化缓存"]
    end

    API --> AUTH & SAFE & QUOTA
    API --> CACHE
    CACHE -->|未命中| RULE
    RULE --> PG["PostgreSQL 16 + pgvector<br/>结构化八大库 + 向量块 + 业务表"]
    RULE -->|Top-N 候选集| ORCH
    ORCH --> DIFY["Dify / LLM Gateway<br/>主模型 + 轻量兜底模型"]
    API --> REDIS["Redis<br/>配额计数 / 热缓存 / 分布式锁"]
    API --> OSS["对象存储 OSS/COS<br/>菜谱图 / 科学对比图"]
```

### 3.2 L0 ~ L3 四层计算与成本路由策略

为达成 **「AI 调用成本占会员收入控制在 20% 以内」** 且 **「首开到出结果 ≤ 30 秒」** 的商业与体验目标，严格按以下四层分流：

| 层级 | 执行载体 | 负责场景 | 响应耗时目标 | 大模型成本 |
|---|---|---|---|---|
| **L0** | 小程序本地 TS 计算 | 工具箱计算器（除替代查询）、菜谱人数分量换算、多任务倒计时器、输入历史 | `< 10 ms` | `¥0` |
| **L1** | FastAPI + PostgreSQL + Redis | 食材联想与别名归一化、过敏原硬排除、食材覆盖率 SQL 召回、食材档案、科学卡片读取、DB 命中型搭配/替代查询 | `< 120 ms` | `¥0` |
| **L2** | FastAPI + 轻量 LLM（Strict JSON） | 将 L1 召回的 Top 12~15 道菜谱智能编排为 3 套最优组合 + 缺失补料建议 + 并行做饭顺序时间线生成 | `1.5s ~ 4.5s` | 低（输入 ≤1.5k tokens） |
| **L3** | `pgvector` 混合检索 + LLM | 菜谱「怎样做得更好吃」、科学卡片 AI 追问、无结构化命中的缺料/原理长尾问答 | `2.0s ~ 6.0s` | 中（按日配额限制） |

### 3.3 核心 AI 编排契约与确定性后置校验

#### 3.3.1 「我有食材 → 3 套方案」编排机制（严禁模型幻觉编造不存在菜谱）

1. **前置 L1 召回**：先通过 PostgreSQL 从已审核菜谱池（`review_status = 'approved'`）中排除用户过敏原，计算每道菜与用户输入食材的交集数量与覆盖率，选出 `Top 15` 候选菜谱（仅把 `recipe_id, title, cook_time_min, missing_ingredients, taste_profile` 压缩成精简 JSON 传给 LLM，不传冗长步骤文本）。
2. **L2 LLM Strict JSON 输出规范**：

```json
{
  "plans": [
    {
      "plan_type": "direct_make",
      "plan_title": "现有食材直接做 · 简单快手",
      "recipe_ids": [101, 108],
      "extra_ingredients_needed": [],
      "estimated_total_minutes": 20,
      "pairing_reason": "一荤一素口感互补，无需额外买菜，双灶20分钟内同时出锅。"
    },
    {
      "plan_type": "add_few",
      "plan_title": "补1样菜提鲜 · 清淡家常",
      "recipe_ids": [105, 112],
      "extra_ingredients_needed": [{"name": "嫩豆腐", "reason": "与番茄鸡蛋煮汤更鲜甜"}],
      "estimated_total_minutes": 25,
      "pairing_reason": "仅需顺路买一块豆腐即可凑成一菜一汤。"
    },
    {
      "plan_type": "creative",
      "plan_title": "换个口味新做法",
      "recipe_ids": [119, 101],
      "extra_ingredients_needed": [],
      "estimated_total_minutes": 25,
      "pairing_reason": "把青椒和鸡蛋改做虎皮风味，换种吃法不腻。"
    }
  ]
}
```

3. **后端确定性后置校验（Validator）**：
   - **ID 归属校验**：返回的每个 `recipe_id` 必须存在于本次传给 LLM 的 `Top 15` 候选集合中（杜绝幻觉 ID）。
   - **过敏原二次复检**：再查一次所选菜谱的 `allergen_tags`，有交集直接剔除该方案。
   - **方案一零缺料校验**：`direct_make` 类型方案内所有菜谱的缺失主辅料必须为空，否则自动回退给 L1 规则拼装的纯现有食材方案。

#### 3.3.2 「并行做饭顺序规划」Strict JSON 契约与资源冲突校验

1. **输入构造**：选中菜谱列表（每道菜的结构化步骤数组，含 `step_no, action, duration_min, resource_type[prep|stove|rice_cooker|steamer|oven], is_parallelizable`）+ 用户厨房硬件配置（`stove_count: 1|2`, `has_rice_cooker: bool`）。
2. **LLM 输出 Schema**：

```json
{
  "serial_total_minutes": 52,
  "parallel_total_minutes": 30,
  "saved_minutes": 22,
  "timeline_steps": [
    {
      "step_id": 1,
      "start_min": 0,
      "end_min": 5,
      "station": "rice_cooker",
      "recipe_id": 0,
      "recipe_title": "米饭",
      "instruction": "淘米下锅，按下标准煮饭键（全程约30分钟可自动焖好）",
      "need_timer": false
    },
    {
      "step_id": 2,
      "start_min": 0,
      "end_min": 6,
      "station": "prep",
      "recipe_id": 101,
      "recipe_title": "西红柿炒鸡蛋",
      "instruction": "洗切西红柿滚刀块，打散鸡蛋加几滴料酒和盐",
      "need_timer": false
    },
    {
      "step_id": 3,
      "start_min": 6,
      "end_min": 16,
      "station": "stove_1",
      "recipe_id": 112,
      "recipe_title": "番茄豆腐蛋汤",
      "instruction": "灶具1起锅炒香番茄加水烧开下豆腐，中小火煮8分钟",
      "need_timer": true
    },
    {
      "step_id": 4,
      "start_min": 8,
      "end_min": 16,
      "station": "stove_2",
      "recipe_id": 108,
      "recipe_title": "青椒肉丝",
      "instruction": "灶具2同步热锅滑炒肉丝，下青椒丝大火快炒出锅",
      "need_timer": false
    }
  ]
}
```

3. **确定性防冲突校验器**：
   - 检查 `station` 合法性：当 `stove_count == 1` 时，严禁出现 `stove_2`；若出现则拒绝或自动把时间线顺序顺延重排。
   - 检查时间区间重叠：对同一个硬件独占工位（`stove_1`, `stove_2`, `prep`），按 `start_min` 排序后校验是否满足 `next.start_min >= prev.end_min`；若检测到微小重叠，由 Python 调度算法直接修正平移 `start_min/end_min`，确保时间表 100% 物理可执行。

### 3.4 缓存与异步体验保障

- **组合规范化缓存（Redis）**：将用户输入食材 ID 升序排序 + 约束条件序列化为 Hash Key（如 `rec:ing:12,35,88:p2:t30:s2:alg_peanut`），TTL 设 `6 小时`。命中后 `50ms` 返回且不触发 LLM、不扣用户配额。
- **冷启动快速响应**：前端提交推荐请求后展示分段态进度提示（`1. 正在核对忌口与匹配知识库 → 2. 正在为您搭配三套家常方案 → 3. 计算预估时间`），后端设定 LLM 超时 `8s`，超时即刻熔断走 L1 规则兜底，保证全链路端到端 `< 10s`（远低于 `30s` 上限目标）。

---

## 第四章：PostgreSQL + pgvector 数据库与八大知识库 Schema（完整 DDL）

> [!NOTE]
> 以下 DDL 面向 **PostgreSQL 16**，依赖 `pgvector` 与 `pg_trgm` 扩展，覆盖用户与配额、八大知识库以及一至三期全部预留业务表，可直接执行初始化。

```sql
-- ============================================================
-- 0. 启用核心扩展
-- ============================================================
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ============================================================
-- 1. 用户、家庭与配额域（含 Phase 2/3 预留）
-- ============================================================

CREATE TABLE users (
    id                  BIGSERIAL PRIMARY KEY,
    wx_openid           VARCHAR(64) NOT NULL UNIQUE,
    wx_unionid          VARCHAR(64),
    nickname            VARCHAR(64) NOT NULL DEFAULT '厨房新朋友',
    avatar_url          TEXT,
    membership_tier     VARCHAR(16) NOT NULL DEFAULT 'free'
                        CHECK (membership_tier IN ('free', 'pro', 'family')),
    membership_expire_at TIMESTAMPTZ,
    default_servings    SMALLINT NOT NULL DEFAULT 2 CHECK (default_servings BETWEEN 1 AND 12),
    default_stove_count SMALLINT NOT NULL DEFAULT 2 CHECK (default_stove_count IN (1, 2)),
    has_rice_cooker     BOOLEAN NOT NULL DEFAULT TRUE,
    -- MVP 个人饮食偏好与过敏原，直接参与 L1 硬过滤
    allergen_tags       TEXT[] NOT NULL DEFAULT '{}',
    disliked_ingredients BIGINT[] NOT NULL DEFAULT '{}',
    status              SMALLINT NOT NULL DEFAULT 1, -- 1正常 0禁用
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Phase 3 预留：家庭主体表（MVP 阶段在用户首次登录时可隐式创建或二三期开启）
CREATE TABLE families (
    id                  BIGSERIAL PRIMARY KEY,
    owner_user_id       BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_name         VARCHAR(64) NOT NULL DEFAULT '我的家庭厨房',
    city_code           VARCHAR(32),
    monthly_budget_yuan INTEGER CHECK (monthly_budget_yuan IS NULL OR monthly_budget_yuan > 0),
    cooking_skill_level VARCHAR(16) NOT NULL DEFAULT 'beginner'
                        CHECK (cooking_skill_level IN ('beginner', 'home_cook', 'advanced')),
    kitchen_appliances  JSONB NOT NULL DEFAULT '{"stove_count": 2, "rice_cooker": true, "microwave": false, "oven": false}'::jsonb,
    pantry_seasonings   TEXT[] NOT NULL DEFAULT '{"盐","生抽","食用油","葱","姜","蒜"}',
    diet_mode           VARCHAR(32) NOT NULL DEFAULT 'daily_family',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Phase 3 预留：家庭成员档案（支持最多 6 人 + 隐私标记）
CREATE TABLE family_members (
    id                  BIGSERIAL PRIMARY KEY,
    family_id           BIGINT NOT NULL REFERENCES families(id) ON DELETE CASCADE,
    relation_label      VARCHAR(32) NOT NULL, -- 如：本人/爸爸/女儿/奶奶
    age_group           VARCHAR(16) CHECK (age_group IN ('child', 'teen', 'adult', 'elder')),
    is_minor            BOOLEAN NOT NULL DEFAULT FALSE,
    spice_tolerance     VARCHAR(16) NOT NULL DEFAULT 'mild' CHECK (spice_tolerance IN ('none', 'mild', 'medium', 'hot')),
    texture_preference  VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (texture_preference IN ('normal', 'soft', 'crispy')),
    allergen_tags       TEXT[] NOT NULL DEFAULT '{}',
    disliked_foods      TEXT[] NOT NULL DEFAULT '{}',
    favorite_foods      TEXT[] NOT NULL DEFAULT '{}',
    diet_goal           VARCHAR(64),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_family_members_family ON family_members(family_id);

-- 配额与 AI 成本追踪流水表
CREATE TABLE user_quota_logs (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    quota_type          VARCHAR(32) NOT NULL
                        CHECK (quota_type IN ('ai_meal_recommend', 'cooking_schedule', 'rag_ask', 'photo_recognize')),
    used_date           DATE NOT NULL DEFAULT CURRENT_DATE,
    tokens_input        INTEGER NOT NULL DEFAULT 0,
    tokens_output       INTEGER NOT NULL DEFAULT 0,
    estimated_cost_fen  NUMERIC(10,4) NOT NULL DEFAULT 0, -- 成本精确到厘(0.01分)
    is_degraded         BOOLEAN NOT NULL DEFAULT FALSE,   -- 降级请求不计入配额消耗
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_quota_user_type_date ON user_quota_logs(user_id, quota_type, used_date) WHERE is_degraded = FALSE;

-- ============================================================
-- 2. 八大知识库核心域
-- ============================================================

-- 2.1 食材知识库（300种目标 / MVP 100种）
CREATE TABLE ingredients (
    id                  BIGSERIAL PRIMARY KEY,
    name                VARCHAR(64) NOT NULL UNIQUE,
    aliases             TEXT[] NOT NULL DEFAULT '{}',     -- 如：{"洋芋","马铃薯"}
    pinyin_abbr         VARCHAR(32),                      -- 如：td
    category            VARCHAR(32) NOT NULL
                        CHECK (category IN ('vegetable','meat','seafood','egg_dairy','soy','mushroom','staple','seasoning','fruit')),
    is_common_pantry    BOOLEAN NOT NULL DEFAULT FALSE,   -- 是否默认常备调味品
    is_quick_pill       BOOLEAN NOT NULL DEFAULT FALSE,   -- 是否展示在首页快捷胶囊
    allergen_tag        VARCHAR(32),                      -- 如：peanut, shellfish, egg, milk, soy, wheat
    avg_price_per_500g  NUMERIC(8,2),
    -- 10 维度结构化食材档案
    characteristics     TEXT,                             -- 食材特性
    selection_tips      TEXT,                             -- 如何挑选
    storage_guide       JSONB NOT NULL DEFAULT '{}'::jsonb, -- {"room_days":3,"fridge_days":7,"freezer_days":0,"tips":"..."}
    prep_guide          TEXT,                             -- 如何处理
    cooking_science     TEXT,                             -- 烹饪科学
    common_pitfalls     TEXT,                             -- 常见误区
    recommended_methods TEXT[] NOT NULL DEFAULT '{}',     -- {"炒","炖","蒸"}
    image_url           TEXT,
    review_status       VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK (review_status IN ('draft', 'approved', 'archived')),
    reviewed_by         VARCHAR(64),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_ingredients_name_trgm ON ingredients USING GIN (name gin_trgm_ops);
CREATE INDEX idx_ingredients_aliases ON ingredients USING GIN (aliases);
CREATE INDEX idx_ingredients_category_status ON ingredients(category, review_status);

-- 2.2 菜谱知识库（500道目标 / MVP 200道）
CREATE TABLE recipes (
    id                  BIGSERIAL PRIMARY KEY,
    title               VARCHAR(100) NOT NULL UNIQUE,
    subtitle            VARCHAR(160),
    cuisine_type        VARCHAR(32) DEFAULT '家常菜',
    dish_role           VARCHAR(16) NOT NULL DEFAULT 'main'
                        CHECK (dish_role IN ('meat_main', 'veg_side', 'soup', 'staple', 'cold_dish')),
    base_servings       SMALLINT NOT NULL DEFAULT 2 CHECK (base_servings BETWEEN 1 AND 8),
    prep_time_min       SMALLINT NOT NULL DEFAULT 10,
    cook_time_min       SMALLINT NOT NULL DEFAULT 15,
    total_time_min      SMALLINT GENERATED ALWAYS AS (prep_time_min + cook_time_min) STORED,
    difficulty          SMALLINT NOT NULL DEFAULT 1 CHECK (difficulty BETWEEN 1 AND 5),
    estimated_cost_yuan NUMERIC(8,2) DEFAULT 15.00,
    spice_level         SMALLINT NOT NULL DEFAULT 0 CHECK (spice_level BETWEEN 0 AND 3), -- 0不辣 1微辣 2中辣 3重辣
    taste_tags          TEXT[] NOT NULL DEFAULT '{}',     -- {"家常","酸甜","下饭"}
    scene_tags          TEXT[] NOT NULL DEFAULT '{}',     -- {"quick_10m","dinner_30m","kids_fav","light_diet"}
    required_appliances TEXT[] NOT NULL DEFAULT '{"stove"}', -- {"stove","rice_cooker","steamer"}
    allergen_tags       TEXT[] NOT NULL DEFAULT '{}',     -- 由关联食材聚合冗余，保障 L1 秒级过滤
    -- 结构化烹饪步骤（直接服务做饭顺序规划引擎）
    -- 元素结构: [{"step_no":1,"action":"...","duration_min":5,"resource_type":"prep|stove|rice_cooker|steamer","heat":"大火|中小火","is_parallelizable":true}]
    steps_json          JSONB NOT NULL,
    seasoning_summary   TEXT,                             -- 调味比例一句话总结
    success_keys        TEXT[] NOT NULL DEFAULT '{}',     -- 关键操作
    pitfalls            TEXT[] NOT NULL DEFAULT '{}',     -- 容易失败的原因
    pairing_explanation TEXT,                             -- 食材搭配原理说明
    family_adapt_tips   JSONB DEFAULT '{}'::jsonb,        -- Phase 3 预留：一菜多口味调整建议
    cover_image_url     TEXT,
    review_status       VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK (review_status IN ('draft', 'approved', 'archived')),
    reviewed_by         VARCHAR(64),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_recipes_approved ON recipes(review_status, total_time_min, dish_role);
CREATE INDEX idx_recipes_allergens ON recipes USING GIN (allergen_tags);
CREATE INDEX idx_recipes_scenes ON recipes USING GIN (scene_tags);

-- 菜谱-食材多对多明细表（用于精确计算已有食材覆盖率与分量缩放）
CREATE TABLE recipe_ingredients (
    id                  BIGSERIAL PRIMARY KEY,
    recipe_id           BIGINT NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    ingredient_id       BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE RESTRICT,
    role                VARCHAR(16) NOT NULL CHECK (role IN ('main', 'sub', 'seasoning')),
    amount_value        NUMERIC(8,2),                     -- 基准人数下的数值，如 200
    amount_unit         VARCHAR(16),                      -- 如：克 / 个 / 勺 / 适量
    amount_text         VARCHAR(32) NOT NULL,             -- 展示文本，如：2个（约120克）
    is_optional         BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (recipe_id, ingredient_id, role)
);
CREATE INDEX idx_ri_ingredient ON recipe_ingredients(ingredient_id, role, recipe_id);

-- 2.3 食材搭配库（1500组目标 / MVP 300组）
CREATE TABLE ingredient_pairings (
    id                  BIGSERIAL PRIMARY KEY,
    ingredient_a_id     BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    ingredient_b_id     BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    pairing_score       SMALLINT NOT NULL DEFAULT 80 CHECK (pairing_score BETWEEN 1 AND 100),
    synergy_type        VARCHAR(32) NOT NULL DEFAULT 'flavor'
                        CHECK (synergy_type IN ('flavor', 'texture', 'nutrition', 'color', 'caution')),
    reason_summary      TEXT NOT NULL,                    -- 为什么这样搭配（面向前端直接弹出）
    science_basis       TEXT,                             -- 背后风味化学/烹饪科学依据
    suitable_methods    TEXT[] NOT NULL DEFAULT '{}',
    review_status       VARCHAR(16) NOT NULL DEFAULT 'approved',
    CHECK (ingredient_a_id < ingredient_b_id),            -- 规范顺序去重
    UNIQUE (ingredient_a_id, ingredient_b_id)
);
CREATE INDEX idx_pairings_a ON ingredient_pairings(ingredient_a_id);
CREATE INDEX idx_pairings_b ON ingredient_pairings(ingredient_b_id);

-- 2.4 食材替代库（300组目标）
CREATE TABLE ingredient_substitutions (
    id                      BIGSERIAL PRIMARY KEY,
    original_ingredient_id  BIGINT NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    substitute_ingredient_id BIGINT REFERENCES ingredients(id) ON DELETE SET NULL,
    substitute_name_fallback VARCHAR(64),                 -- 当替代物暂未建档时的文本名
    applicable_context      VARCHAR(64) NOT NULL DEFAULT '通用', -- 如：炒菜去腥/勾芡/提鲜
    ratio_hint              VARCHAR(64) NOT NULL,         -- 如：1:1 替换，减少盐用量
    flavor_impact           TEXT NOT NULL,                -- 对成品风味/口感的影响说明
    review_status           VARCHAR(16) NOT NULL DEFAULT 'approved',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_subs_orig ON ingredient_substitutions(original_ingredient_id);

-- 2.5 厨房科学库 / 厨房误区库 / 食品安全库（统一表管理 + 严格人工审核）
CREATE TABLE science_articles (
    id                  BIGSERIAL PRIMARY KEY,
    title               VARCHAR(120) NOT NULL,            -- 提问式标题：为什么炒肉丝又老又柴？
    library_type        VARCHAR(24) NOT NULL
                        CHECK (library_type IN ('cooking_science', 'pairing_science', 'ingredient_science', 'kitchen_myth', 'storage_safety', 'kitchen_lab')),
    -- 7 段式标准化内容结构
    one_line_conclusion VARCHAR(200) NOT NULL,
    comparison_media    JSONB DEFAULT '[]'::jsonb,
    scientific_principle TEXT NOT NULL,
    correct_method      TEXT NOT NULL,
    exceptions_and_limits TEXT,
    related_ingredient_ids BIGINT[] NOT NULL DEFAULT '{}',
    related_recipe_ids  BIGINT[] NOT NULL DEFAULT '{}',
    source_reference    VARCHAR(200),                     -- 文献/食品标准依据
    safety_level        VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (safety_level IN ('normal', 'food_safety_critical')),
    review_status       VARCHAR(16) NOT NULL DEFAULT 'draft' CHECK (review_status IN ('draft', 'approved', 'archived')),
    reviewed_by         VARCHAR(64),
    reviewed_at         TIMESTAMPTZ,
    view_count          INTEGER NOT NULL DEFAULT 0,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_science_type_status ON science_articles(library_type, review_status);

-- 2.6 调味配方库（支撑工具箱计算器与动态配方）
CREATE TABLE seasoning_formulas (
    id                  BIGSERIAL PRIMARY KEY,
    formula_code        VARCHAR(32) NOT NULL UNIQUE,      -- 如：sweet_sour_sauce, marinade_pork
    title               VARCHAR(64) NOT NULL,
    category            VARCHAR(24) NOT NULL CHECK (category IN ('sauce', 'marinade', 'steamed_egg')),
    base_weight_g       INTEGER NOT NULL DEFAULT 250,
    -- [{"name":"生抽","ratio_per_base":20,"unit":"ml","spoon_hint":"约1.5勺"}]
    items_json          JSONB NOT NULL,
    usage_tips          TEXT,
    review_status       VARCHAR(16) NOT NULL DEFAULT 'approved'
);

-- 2.7 RAG 统一向量知识块表（pgvector HNSW + 全文检索）
CREATE TABLE knowledge_chunks (
    id                  BIGSERIAL PRIMARY KEY,
    source_type         VARCHAR(24) NOT NULL
                        CHECK (source_type IN ('ingredient', 'recipe', 'science_article', 'pairing', 'food_safety')),
    source_id           BIGINT NOT NULL,
    title               VARCHAR(160) NOT NULL,
    chunk_text          TEXT NOT NULL,
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding           vector(1024) NOT NULL,            -- 适配 BGE-large-zh / text-embedding-v3 等 1024 维模型
    search_tsv          tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(title,'') || ' ' || chunk_text)) STORED,
    review_status       VARCHAR(16) NOT NULL DEFAULT 'approved',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_kc_embedding_hnsw ON knowledge_chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);
CREATE INDEX idx_kc_tsv ON knowledge_chunks USING GIN (search_tsv);
CREATE INDEX idx_kc_source ON knowledge_chunks(source_type, source_id);

-- ============================================================
-- 3. 业务方案、做饭顺序、反馈与二三期预留域
-- ============================================================

-- AI 推荐餐单记录（每次推荐生成的 3 套方案快照）
CREATE TABLE meal_plans (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source_entry        VARCHAR(24) NOT NULL CHECK (source_entry IN ('have_ingredients', 'today_what', 'weekly_plan')),
    input_ingredient_ids BIGINT[] NOT NULL DEFAULT '{}',
    constraints_json    JSONB NOT NULL DEFAULT '{}'::jsonb, -- {"servings":2,"max_minutes":30,"stove_count":2,"allergens":[]}
    plans_payload       JSONB NOT NULL,                     -- 存储 3 套方案完整结构快照
    is_degraded         BOOLEAN NOT NULL DEFAULT FALSE,
    ai_trace_id         VARCHAR(64),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_meal_plans_user ON meal_plans(user_id, created_at DESC);

-- 做饭顺序规划时间线快照
CREATE TABLE cooking_schedules (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    meal_plan_id        BIGINT REFERENCES meal_plans(id) ON DELETE SET NULL,
    recipe_ids          BIGINT[] NOT NULL,
    appliance_config    JSONB NOT NULL,                     -- {"stove_count":2,"has_rice_cooker":true}
    serial_minutes      SMALLINT NOT NULL,
    parallel_minutes    SMALLINT NOT NULL,
    timeline_steps      JSONB NOT NULL,                     -- 校验后的防冲突时间轴
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_schedules_user ON cooking_schedules(user_id, created_at DESC);

-- 用户收藏（菜谱 / 科学文章 / 组合菜单）
CREATE TABLE user_favorites (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_type         VARCHAR(24) NOT NULL CHECK (target_type IN ('recipe', 'science_article', 'meal_plan')),
    target_id           BIGINT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, target_type, target_id)
);

-- 烹饪后真实反馈（构成未来 Phase 3 家庭饮食记忆的数据底座）
CREATE TABLE cooking_feedbacks (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id           BIGINT REFERENCES families(id) ON DELETE SET NULL, -- Phase 3 关联
    meal_plan_id        BIGINT REFERENCES meal_plans(id) ON DELETE SET NULL,
    recipe_id           BIGINT REFERENCES recipes(id) ON DELETE SET NULL,
    rating_tag          VARCHAR(24) NOT NULL
                        CHECK (rating_tag IN ('loved', 'okay', 'disliked', 'too_complex', 'too_expensive', 'too_slow', 'make_again')),
    actual_minutes      SMALLINT,
    note                VARCHAR(240),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_feedback_user ON cooking_feedbacks(user_id, created_at DESC);

-- Phase 2 预留：智能冰箱库存表
CREATE TABLE fridge_items (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id           BIGINT REFERENCES families(id) ON DELETE SET NULL,
    ingredient_id       BIGINT REFERENCES ingredients(id) ON DELETE SET NULL,
    custom_name         VARCHAR(64) NOT NULL,
    quantity_level      VARCHAR(16) NOT NULL DEFAULT 'normal' CHECK (quantity_level IN ('little', 'normal', 'plenty')),
    quantity_text       VARCHAR(32),
    storage_zone        VARCHAR(16) NOT NULL DEFAULT 'fridge' CHECK (storage_zone IN ('fridge', 'freezer', 'room')),
    added_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    estimated_expire_at TIMESTAMPTZ,
    status              VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'consumed', 'discarded'))
);
CREATE INDEX idx_fridge_user_active ON fridge_items(user_id, status) WHERE status = 'active';

-- 关键商业漏斗埋点表
CREATE TABLE analytics_events (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             BIGINT REFERENCES users(id) ON DELETE SET NULL,
    session_id          VARCHAR(64) NOT NULL,
    event_name          VARCHAR(48) NOT NULL,
    event_props         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_analytics_name_time ON analytics_events(event_name, created_at DESC);
```

### 4.1 核心业务 SQL 查询示例

#### 示例 1：过敏原硬排除 + 现有食材覆盖度排序召回 Top 15 候选菜谱

```sql
-- 参数示例：
-- :user_ingredient_ids = ARRAY[1, 5, 8, 14]
-- :user_allergens = ARRAY['peanut', 'shellfish']
-- :max_minutes = 30
WITH candidate_stats AS (
    SELECT
        r.id AS recipe_id,
        r.title,
        r.dish_role,
        r.total_time_min,
        r.taste_tags,
        COUNT(*) FILTER (WHERE ri.role IN ('main', 'sub') AND NOT ri.is_optional) AS required_count,
        COUNT(*) FILTER (WHERE ri.role IN ('main', 'sub') AND NOT ri.is_optional AND ri.ingredient_id = ANY($1::bigint[])) AS matched_count,
        ARRAY_AGG(i.name) FILTER (
            WHERE ri.role IN ('main', 'sub')
              AND NOT ri.is_optional
              AND NOT (ri.ingredient_id = ANY($1::bigint[]))
        ) AS missing_ingredient_names
    FROM recipes r
    JOIN recipe_ingredients ri ON ri.recipe_id = r.id
    JOIN ingredients i ON i.id = ri.ingredient_id
    WHERE r.review_status = 'approved'
      AND r.total_time_min <= $3
      -- 硬性拦截：菜谱过敏原标签与用户过敏原无交集
      AND NOT (r.allergen_tags && $2::text[])
    GROUP BY r.id
)
SELECT
    recipe_id,
    title,
    dish_role,
    total_time_min,
    taste_tags,
    matched_count,
    required_count,
    COALESCE(missing_ingredient_names, '{}') AS missing_ingredient_names,
    ROUND(matched_count::numeric / GREATEST(required_count, 1), 3) AS match_ratio
FROM candidate_stats
WHERE matched_count >= 1
  AND (required_count - matched_count) <= 2 -- 最多允许缺 2 样主辅料用于“方案二：少补料”
ORDER BY (required_count - matched_count) ASC, match_ratio DESC, total_time_min ASC
LIMIT 15;
```

#### 示例 2：`knowledge_chunks` 混合检索（已审校筛选 + Cosine 向量相似度）

```sql
-- 参数示例：$1 = 查询文本向量 vector(1024)，$2 = 关键词文本，$3 = source_types 数组
SELECT
    id,
    source_type,
    source_id,
    title,
    chunk_text,
    1 - (embedding <=> $1::vector) AS cosine_similarity,
    ts_rank(search_tsv, plainto_tsquery('simple', $2)) AS keyword_rank
FROM knowledge_chunks
WHERE review_status = 'approved'
  AND ($3::text[] IS NULL OR source_type = ANY($3::text[]))
ORDER BY (0.75 * (1 - (embedding <=> $1::vector)) + 0.25 * LEAST(ts_rank(search_tsv, plainto_tsquery('simple', $2)), 1.0)) DESC
LIMIT 5;
```

---
## 第五章：FastAPI RESTful API 接口设计规范

### 5.1 通用协议规范与业务错误码

- **Base URL**：`https://api.shiyoufang.cn/api/v1`
- **认证方式**：`Authorization: Bearer <access_token>`（JWT HS256，有效期 7 天，支持无感续期）。
- **统一响应封装**：

```json
{
  "code": 0,
  "message": "ok",
  "data": {},
  "request_id": "req_9f2a81c4d7e0"
}
```

| 业务状态码 (`code`) | HTTP 状态码 | 含义 | 前端交互建议 |
|---|---|---|---|
| `0` | `200` | 请求成功 | 正常渲染 `data` |
| `40001` | `400` | 参数校验失败（如食材超过12个） | 轻提示具体参数限制 |
| `40003` | `400` | 微信 `msgSecCheck` 内容安全拦截 | 温和提示修改输入内容 |
| `40101` | `401` | Token 失效或未登录 | 静默重新调用 `wx.login` 换取新 Token |
| `42201` | `422` | 所选食材与本人过敏原直接冲突 | 弹窗高亮冲突过敏原并引导取消 |
| `42901` | `429` | 今日 AI 配额已用完 | 弹出「今日 AI 次数已用完」并引导切入规则推荐 |
| `50301` | `200` / `503` | LLM 超时降级（`data.degraded=true` 时返回 `200`） | 返回规则兜底结果并显示降级提示条，不扣配额 |

### 5.2 核心 API 清单总览

| Method | Path | 说明 | 阶段 | 扣减配额 | 限流 / 鉴权 |
|---|---|---|---|---|---|
| `POST` | `/auth/wx-login` | 微信 `code` 换取 JWT 与用户档案 | `MVP-P0` | 否 | 公开 / IP 限流 30/min |
| `PUT` | `/users/me/preferences` | 更新个人人数、灶具、过敏原标签 | `MVP-P0` | 否 | JWT |
| `GET` | `/ingredients/suggest` | 食材名称/别名/拼音模糊联想 + 快捷胶囊 | `MVP-P0` | 否 | 可选鉴权 |
| `GET` | `/ingredients/{ingredient_id}` | 10 维度食材档案详情 | `MVP-P0` | 否 | 可选鉴权 |
| `POST` | `/meals/recommend-by-ingredients` | **我有食材**：生成 3 套推荐方案 | `MVP-P0` | 是（命中缓存/降级除外） | JWT + 用户级 10/min |
| `POST` | `/meals/{plan_id}/cooking-schedule` | **亮点**：生成并行做饭顺序时间线 | `MVP-P0` | 是（按设备重排不重复扣） | JWT |
| `POST` | `/meals/recommend-by-scene` | **今天吃什么**：按场景推荐 + 换一道/换一桌 | `MVP-P0` | 否（规则池） | JWT |
| `GET` | `/recipes/{recipe_id}` | 获取菜谱详情（支持 `?servings=` 参数） | `MVP-P0` | 否 | 可选鉴权 |
| `POST` | `/recipes/{recipe_id}/ask` | 菜谱三特色按钮问答 | `MVP-P0` | 仅走 `rag_llm` 时扣减 | JWT + `msgSecCheck` |
| `GET` | `/science/articles` | 厨房科学文章列表（支持按 `library_type` 筛选） | `MVP-P0` | 否 | 可选鉴权 |
| `GET` | `/science/articles/{article_id}` | 7 段式厨房科学详情 | `MVP-P0` | 否 | 可选鉴权 |
| `POST` | `/science/articles/{article_id}/ask` | 基于科学文章继续追问小方 | `MVP-P0` | 是 (`rag_ask`) | JWT + `msgSecCheck` |
| `GET` | `/tools/formulas` | 获取调味/腌肉/蒸蛋基础配方表 | `MVP-P1` | 否 | 公开 |
| `GET` | `/tools/substitutions` | 食材替代查询 | `MVP-P1` | 否 | 公开 |
| `POST` | `/favorites` / `DELETE /favorites` | 收藏或取消收藏菜谱/方案/科学文章 | `MVP-P0` | 否 | JWT |
| `POST` | `/feedbacks` | 提交烹饪后评价与实际耗时 | `MVP-P0` | 否 | JWT |
| `POST` | `/analytics/events` | 批量上报前端漏斗埋点 | `MVP-P0` | 否 | 可选鉴权 |

### 5.3 六大核心接口 Request / Response 示例

#### 1. `POST /api/v1/auth/wx-login`

**Request:**
```json
{
  "code": "0c3xyz123abc"
}
```

**Response (`200 OK`):**
```json
{
  "code": 0,
  "message": "ok",
  "request_id": "req_auth_001",
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "expires_in": 604800,
    "is_new_user": true,
    "user": {
      "id": 10042,
      "nickname": "厨房新朋友",
      "membership_tier": "free",
      "default_servings": 2,
      "default_stove_count": 2,
      "has_rice_cooker": true,
      "allergen_tags": []
    },
    "daily_quota_remaining": {
      "ai_meal_recommend": 3,
      "cooking_schedule": 3,
      "rag_ask": 5
    }
  }
}
```

#### 2. `POST /api/v1/meals/recommend-by-ingredients`

**Request:**
```json
{
  "ingredient_ids": [1, 3, 12, 18, 25],
  "servings": 3,
  "max_minutes": 30,
  "stove_count": 2,
  "assume_common_pantry": true,
  "extra_exclude_allergens": []
}
```

**Response (`200 OK`):**
```json
{
  "code": 0,
  "message": "ok",
  "request_id": "req_rec_8831",
  "data": {
    "meal_plan_id": 5021,
    "degraded": false,
    "cache_hit": false,
    "quota_remaining": 2,
    "plans": [
      {
        "plan_key": "direct_make",
        "plan_title": "方案一：现有食材直接做 · 简单快手",
        "estimated_total_minutes": 20,
        "extra_ingredients_needed": [],
        "pairing_reason": "西红柿炒蛋酸甜开胃，青椒肉丝咸香下饭，双灶20分钟内全部上桌。",
        "recipes": [
          {
            "recipe_id": 101,
            "title": "西红柿炒鸡蛋",
            "dish_role": "veg_side",
            "cook_time_min": 10,
            "cover_image_url": "https://cdn.shiyoufang.cn/recipes/101.jpg"
          },
          {
            "recipe_id": 108,
            "title": "青椒肉丝",
            "dish_role": "meat_main",
            "cook_time_min": 15,
            "cover_image_url": "https://cdn.shiyoufang.cn/recipes/108.jpg"
          }
        ]
      },
      {
        "plan_key": "add_few",
        "plan_title": "方案二：补充1样食材 · 清淡家常",
        "estimated_total_minutes": 25,
        "extra_ingredients_needed": [
          {
            "ingredient_id": 44,
            "name": "嫩豆腐",
            "reason": "加入嫩豆腐做成番茄豆腐蛋汤，一炒一汤更解腻"
          }
        ],
        "pairing_reason": "一荤一汤搭配均衡，适合三口之家晚餐。",
        "recipes": [
          {"recipe_id": 108, "title": "青椒肉丝", "dish_role": "meat_main", "cook_time_min": 15, "cover_image_url": "..."},
          {"recipe_id": 112, "title": "番茄豆腐蛋汤", "dish_role": "soup", "cook_time_min": 12, "cover_image_url": "..."}
        ]
      },
      {
        "plan_key": "creative",
        "plan_title": "方案三：换个口味 · 创意下饭",
        "estimated_total_minutes": 25,
        "extra_ingredients_needed": [],
        "pairing_reason": "尝试虎皮青椒风味，换种做法避免家常菜吃腻。",
        "recipes": [
          {"recipe_id": 119, "title": "虎皮青椒炒肉末", "dish_role": "meat_main", "cook_time_min": 18, "cover_image_url": "..."},
          {"recipe_id": 101, "title": "西红柿炒鸡蛋", "dish_role": "veg_side", "cook_time_min": 10, "cover_image_url": "..."}
        ]
      }
    ]
  }
}
```

#### 3. `POST /api/v1/meals/{plan_id}/cooking-schedule`

**Request:**
```json
{
  "plan_key": "direct_make",
  "recipe_ids": [101, 108],
  "appliances": {
    "stove_count": 2,
    "has_rice_cooker": true,
    "cook_rice": true
  }
}
```

**Response (`200 OK`):**
```json
{
  "code": 0,
  "message": "ok",
  "request_id": "req_sch_9012",
  "data": {
    "schedule_id": 7104,
    "serial_total_minutes": 38,
    "parallel_total_minutes": 22,
    "saved_minutes": 16,
    "stations_used": ["rice_cooker", "prep", "stove_1", "stove_2"],
    "timeline_steps": [
      {
        "step_id": 1,
        "start_min": 0,
        "end_min": 4,
        "station": "rice_cooker",
        "station_label": "电饭煲",
        "recipe_id": 0,
        "recipe_title": "米饭",
        "instruction": "淘米加水入电饭煲，选择标准煮饭模式（约25分钟自动完成）",
        "duration_sec": 0,
        "need_timer": false
      },
      {
        "step_id": 2,
        "start_min": 0,
        "end_min": 8,
        "station": "prep",
        "station_label": "备菜台",
        "recipe_id": 108,
        "recipe_title": "青椒肉丝",
        "instruction": "猪里脊切丝，加盐、生抽、料酒、水淀粉抓匀腌制8分钟；同步切青椒丝与西红柿块",
        "duration_sec": 480,
        "need_timer": true
      },
      {
        "step_id": 3,
        "start_min": 8,
        "end_min": 15,
        "station": "stove_1",
        "station_label": "灶具1",
        "recipe_id": 101,
        "recipe_title": "西红柿炒鸡蛋",
        "instruction": "热锅凉油滑熟蛋液盛出，再炒软西红柿出汁后合炒调味出锅",
        "duration_sec": 420,
        "need_timer": false
      },
      {
        "step_id": 4,
        "start_min": 10,
        "end_min": 22,
        "station": "stove_2",
        "station_label": "灶具2",
        "recipe_id": 108,
        "recipe_title": "青椒肉丝",
        "instruction": "灶具2热锅冷油滑散腌好的肉丝盛出，下青椒炒至断生后倒回肉丝大火翻匀出锅",
        "duration_sec": 0,
        "need_timer": false
      }
    ],
    "quota_remaining": 2
  }
}
```

#### 4. `POST /api/v1/meals/recommend-by-scene`

**Request:**
```json
{
  "scene_code": "dinner_30m",
  "servings": 3,
  "exclude_ingredient_ids": [45],
  "replace_recipe_id": null,
  "current_recipe_ids": []
}
```

**Response (`200 OK`):**
```json
{
  "code": 0,
  "message": "ok",
  "request_id": "req_scn_4410",
  "data": {
    "meal_plan_id": 5022,
    "scene_code": "dinner_30m",
    "scene_title": "下班回家做饭 · 两菜一汤",
    "estimated_total_minutes": 28,
    "recipes": [
      {"recipe_id": 105, "title": "香菇滑鸡", "dish_role": "meat_main", "cook_time_min": 20},
      {"recipe_id": 122, "title": "蒜蓉生菜", "dish_role": "veg_side", "cook_time_min": 6},
      {"recipe_id": 112, "title": "番茄豆腐蛋汤", "dish_role": "soup", "cook_time_min": 12}
    ]
  }
}
```

#### 5. `POST /api/v1/recipes/{recipe_id}/ask`

**Request:**
```json
{
  "action": "missing_ingredient",
  "missing_ingredient_id": 31,
  "user_question": null
}
```

**Response (`200 OK`):**
```json
{
  "code": 0,
  "message": "ok",
  "request_id": "req_ask_3109",
  "data": {
    "action": "missing_ingredient",
    "source": "db",
    "quota_deducted": false,
    "answer_title": "缺少【料酒】的替代方案",
    "answer_markdown": "可用 **生姜汁+少量清水** 或 **黄酒 / 啤酒（1:1）** 替代用于肉丝去腥；若家中有米醋，可在滑炒时沿锅边淋入 **半茶匙**，利用高温挥发带走腥味且几乎不留酸味。",
    "substitutions": [
      {
        "name": "黄酒 / 啤酒",
        "ratio_hint": "1:1 替换",
        "flavor_impact": "去腥效果接近，啤酒可让肉质更嫩"
      },
      {
        "name": "米醋（高温炝锅）",
        "ratio_hint": "1:0.3 减量",
        "flavor_impact": "需沿锅边淋入靠锅气挥发，不可直接生拌腌制"
      }
    ],
    "citations": []
  }
}
```

#### 6. `GET /api/v1/ingredients/{ingredient_id}`

**Response (`200 OK`):**
```json
{
  "code": 0,
  "message": "ok",
  "request_id": "req_ing_001",
  "data": {
    "id": 2,
    "name": "土豆",
    "aliases": ["马铃薯", "洋芋"],
    "category": "vegetable",
    "review_status": "approved",
    "profile": {
      "characteristics": "淀粉含量约15%-20%，高淀粉粉糯适合炖烤，低淀粉脆嫩适合清炒。",
      "selection_tips": "选表皮光滑、芽眼浅、捏起来硬实无绿斑或发芽的土豆。",
      "storage_guide": {
        "room_days": 14,
        "fridge_days": 0,
        "freezer_days": 0,
        "tips": "避光阴凉通风保存，切勿冷藏（低温会促使淀粉转糖，炒制易发黑偏甜）。"
      },
      "prep_guide": "切丝后冷水浸泡10分钟洗去表面游离淀粉，炒制更脆爽不粘锅。",
      "cooking_science": "加热至60°C以上发生淀粉糊化；干煎/烤制发生美拉德反应产生焦香。",
      "common_pitfalls": "发芽或表皮变绿的土豆含龙葵素，即使削皮高温烹饪也不建议食用。"
    },
    "recommended_methods": ["炒", "炖", "蒸", "烤"],
    "top_pairings": [
      {"ingredient_id": 15, "name": "牛肉", "reason_summary": "土豆淀粉吸收肉汁，久炖绵软鲜香"},
      {"ingredient_id": 12, "name": "青椒", "reason_summary": "清脆与粉糯对比，维C与风味互补"}
    ],
    "substitutions": [
      {"name": "山药 / 芋头", "applicable_context": "炖菜", "ratio_hint": "1:1"}
    ],
    "related_recipes": [
      {"recipe_id": 130, "title": "酸辣土豆丝", "cook_time_min": 10},
      {"recipe_id": 145, "title": "土豆炖牛肉", "cook_time_min": 45}
    ]
  }
}
```

### 5.4 Phase 2 / Phase 3 预留接口契约

| 阶段 | Method & Path | 对应表 / 模块 | 核心输入输出定位 |
|---|---|---|---|
| `Phase 2` | `POST /api/v1/vision/recognize-fridge` | 多模态识别 + `ingredients` | 上传冰箱照片 → 返回待确认食材列表与置信度 |
| `Phase 2` | `GET / POST / PATCH /api/v1/fridge/items` | `fridge_items` | 轻量冰箱库存增删改查、做饭后一键扣减 |
| `Phase 2` | `POST /api/v1/weekly-plans/generate` | `meal_plans` (`weekly_plan`) | 生成一周 7 天晚餐菜单 + 自动合并生成去重采购清单 |
| `Phase 2` | `POST /api/v1/chat/xiaofang` | `knowledge_chunks` + LLM | 「小方」多轮私厨流式 SSE 对话（附引用来源） |
| `Phase 2` | `POST /api/v1/billing/wx-prepay` | `users.membership_tier` | 会员订阅下单与权益开通 |
| `Phase 3` | `GET / POST / PUT /api/v1/families/members` | `families` + `family_members` | 家庭最多 6 人档案管理（口味/软烂/过敏） |
| `Phase 3` | `GET /api/v1/families/reports/monthly` | `cooking_feedbacks` | 基于真实做饭记录生成饮食月报（标注统计范围） |

---

## 第六章：前后端工程目录规划与关键实现要点

### 6.1 微信小程序原生目录规划（主包 < 2MB）

```text
miniprogram/
├── app.ts / app.json / app.wxss       # 全局登录态初始化、4-Tab 导航配置、设计 Token
├── services/
│   ├── request.ts                     # 统一请求封装：JWT 注入、401 静默重登、trace_id
│   ├── auth.ts                        # 登录态与每日配额本地状态管理
│   └── tracker.ts                     # 埋点队列收集与批量上报
├── utils/
│   ├── calculator.ts                  # L0 工具箱公式（万能料汁/腌肉/蒸蛋/分量换算）
│   └── timer-manager.ts               # 多任务倒计时器（基于时间戳差值防止切后台漂移）
├── components/
│   ├── ai-disclaimer/                 # 生成式 AI 统一底部免责提示组件
│   ├── ingredient-picker/             # 食材搜索联想 + 常用胶囊选择器
│   ├── recipe-card/                   # 菜谱摘要卡
│   └── timer-floating-bar/            # 做饭顺序页底部悬浮多任务计时条
├── pages/                             # 主包核心 Tab 与高频主链路（控制在 1.2MB 内）
│   ├── index/                         # Tab1：首页（我有食材入口 + 4大快捷入口）
│   ├── recommend-result/              # 3套推荐方案对比页
│   ├── cooking-schedule/              # 核心亮点：并行做饭顺序时间线页
│   ├── recipe-detail/                 # 菜谱详情 + 分量换算 + 三特色按钮
│   ├── library/                       # Tab2：食材库 / 厨房科学 / 工具箱入口
│   ├── family/                        # Tab3：个人饮食/过敏原设置 + 家庭模块预告
│   └── profile/                       # Tab4：收藏 / 历史 / 配额与反馈
└── subpackages/                       # 分包预留（避免主包超限）
    ├── science/                       # 厨房科学 7 段式详情与食材档案详情页
    ├── tools/                         # 5 个厨房实用计算器独立页面
    └── scene/                         # 今天吃什么 10 场景页
```

### 6.2 FastAPI 后端分层目录规划

```text
backend/
├── app/
│   ├── main.py                        # FastAPI 启动、生命周期管理、CORS/异常处理
│   ├── core/
│   │   ├── config.py                  # Pydantic Settings（DB/Redis/WX/LLM Key）
│   │   ├── security.py                # JWT 签发与校验
│   │   └── redis.py                   # Redis 连接池与限流/缓存客户端
│   ├── middlewares/
│   │   ├── content_safety.py          # 微信 msgSecCheck v2 拦截器
│   │   └── quota.py                   # 会员等级与每日配额校验器
│   ├── models/                        # SQLAlchemy 2.0 Async 模型（对应第4章表）
│   ├── schemas/                       # Pydantic v2 请求/响应模型与 Strict LLM Schema
│   ├── api/v1/                        # 路由模块：auth, ingredients, meals, recipes, science, tools, feedback
│   ├── services/
│   │   ├── rule_engine/
│   │   │   ├── allergen_guard.py      # 过敏原硬过滤与冲突检测
│   │   │   ├── recipe_matcher.py      # L1 覆盖率召回与规则兜底组合
│   │   │   └── schedule_validator.py  # 并行时间线同工位防冲突确定性修正
│   │   ├── ai_orchestrator/
│   │   │   ├── client.py              # Dify / OpenAI 兼容网关（8s 超时 + 熔断）
│   │   │   └── prompts.py             # 搭配编排与时间线生成提示词模板
│   │   └── rag/
│   │       └── hybrid_search.py       # pgvector + tsvector 混合检索服务
│   └── scripts/
│       ├── init_db.sql                # 第4章 DDL 脚本
│       ├── seed_kb.py                 # 知识库 JSON 种子导入与自动切分向量化
│       └── check_integrity.py         # 上线前数据完整性和过敏原标签巡检脚本
├── tests/                             # pytest 单元测试（重点测防冲突校验、过敏原硬隔离、降级逻辑）
├── alembic/                           # 数据库迁移脚本
└── pyproject.toml
```

### 6.3 关键实现细节

1. **多任务计时器抗漂移设计**：微信小程序切入后台或锁屏后 `setInterval` 会暂停。计时器必须存储绝对截止时间戳 `targetTimestamp = Date.now() + durationSec * 1000`，每次 `onShow` 或每秒渲染通过 `Math.max(0, Math.ceil((targetTimestamp - Date.now()) / 1000))` 计算剩余秒数，确保做饭计时准确无误。
2. **微信登录态静默无感续期**：前端仅在本地 Token 过期或接口返回 `40101` 时触发并发锁（只发一次 `wx.login`），重刷 Token 后重放原业务请求，用户零感知。
3. **规则引擎与大模型双路幂等**：若 AI 请求触发 `8s` 超时降级，后端仍将规则生成的结果存入 `meal_plans`（标记 `is_degraded=true`），确保用户点击「查看做饭顺序」或「收藏」时拥有合法 `meal_plan_id`，链路不断裂。

---

## 第七章：首期知识库数据标准与审核红线

### 7.1 首期 MVP 内容建设体量目标

| 知识库模块 | MVP 上线最低可用目标 | 阶段一完整目标 | 数据导入方式 |
|---|---|---|---|
| **食材知识库 (`ingredients`)** | **100 种**（覆盖高频菜肉蛋奶调料） | 300 种 | JSON 种子校验后批量入库 |
| **菜谱知识库 (`recipes`)** | **200 道**（含结构化 `steps_json`） | 500 道 | JSON 种子入库 + 同步聚合 `allergen_tags` |
| **食材搭配库 (`ingredient_pairings`)** | **300 组** | 1500 组 | 结构化关系导入 |
| **食材替代库 (`ingredient_substitutions`)** | **80 组**（覆盖常用调料/配菜） | 300 组 | 结构化关系导入 |
| **厨房科学/误区/食安库 (`science_articles`)** | **50 篇**（直接复用小红书积累选题） | 200+ 条 | Markdown/JSON 入库 + 生成 `knowledge_chunks` 向量 |
| **调味配方库 (`seasoning_formulas`)** | **15 组**（支撑 5 大工具计算器） | 100 组 | JSON 种子导入 |

### 7.2 标准化数据种子模板（可直接用于 AI 辅助生成与导入）

#### 1. 食材档案种子 JSON 样本 (`ingredients_seed.json`)

```json
{
  "name": "鸡蛋",
  "aliases": ["鸡子", "笨鸡蛋", "草鸡蛋"],
  "pinyin_abbr": "jd",
  "category": "egg_dairy",
  "is_common_pantry": false,
  "is_quick_pill": true,
  "allergen_tag": "egg",
  "avg_price_per_500g": 6.50,
  "characteristics": "优质完全蛋白质来源，蛋黄含卵磷脂具备天然乳化性，蛋清打发与加热后凝固形成嫩滑凝胶网络。",
  "selection_tips": "拿在手里有沉坠感、摇晃无明显水声、蛋壳表面微带一层白霜（保护膜）说明较新鲜。",
  "storage_guide": {
    "room_days": 7,
    "fridge_days": 30,
    "freezer_days": 0,
    "tips": "大头朝上竖放于冰箱冷藏室（4°C左右），存放前不要用水清洗蛋壳以免洗掉天然保护膜导致细菌侵入。"
  },
  "prep_guide": "打散蒸蛋时沿同一方向搅拌减少大气泡，过筛一次口感更像布丁；炒制前加几滴料酒可去蛋腥。",
  "cooking_science": "蛋白约62°C开始凝固，蛋黄约68°C凝固；蒸蛋水温过高或火力太猛会导致蛋白快速收缩挤出水分形成蜂窝。",
  "common_pitfalls": "用刚烧开的沸水直接冲入蛋液蒸蛋，极易表面起泡、内部出现蜂窝且变老。",
  "recommended_methods": ["炒", "蒸", "煮", "煎", "炖汤"],
  "review_status": "approved"
}
```

#### 2. 结构化菜谱种子 JSON 样本 (`recipes_seed.json`)

```json
{
  "title": "西红柿炒鸡蛋",
  "subtitle": "酸甜开胃零失败国民家常菜",
  "cuisine_type": "家常菜",
  "dish_role": "veg_side",
  "base_servings": 2,
  "prep_time_min": 5,
  "cook_time_min": 8,
  "difficulty": 1,
  "estimated_cost_yuan": 8.00,
  "spice_level": 0,
  "taste_tags": ["家常", "酸甜", "下饭"],
  "scene_tags": ["quick_10m", "dinner_30m", "kids_fav", "budget_20"],
  "required_appliances": ["stove"],
  "ingredients": [
    {"name": "西红柿", "role": "main", "amount_value": 2, "amount_unit": "个", "amount_text": "2个（约300克）", "is_optional": false},
    {"name": "鸡蛋", "role": "main", "amount_value": 3, "amount_unit": "个", "amount_text": "3个", "is_optional": false},
    {"name": "葱", "role": "seasoning", "amount_value": 10, "amount_unit": "克", "amount_text": "1根切葱花", "is_optional": true},
    {"name": "盐", "role": "seasoning", "amount_value": 3, "amount_unit": "克", "amount_text": "约半茶匙", "is_optional": false},
    {"name": "白糖", "role": "seasoning", "amount_value": 5, "amount_unit": "克", "amount_text": "约1茶匙（提鲜中和酸度）", "is_optional": true}
  ],
  "steps_json": [
    {"step_no": 1, "action": "西红柿洗净切滚刀块，鸡蛋打入碗中加1克盐和几滴料酒搅匀", "duration_min": 5, "resource_type": "prep", "heat": "无", "is_parallelizable": true},
    {"step_no": 2, "action": "热锅下油，油微冒烟倒入蛋液，快速划散定型后立即盛出备用", "duration_min": 2, "resource_type": "stove", "heat": "中大火", "is_parallelizable": false},
    {"step_no": 3, "action": "锅补少许油下西红柿翻炒至出红汁，加盐和少许白糖翻匀", "duration_min": 4, "resource_type": "stove", "heat": "中火", "is_parallelizable": false},
    {"step_no": 4, "action": "倒回炒好的鸡蛋快速拌匀裹上番茄汁，撒葱花出锅", "duration_min": 2, "resource_type": "stove", "heat": "大火", "is_parallelizable": false}
  ],
  "seasoning_summary": "每2个中等西红柿配3克盐、5克白糖提鲜",
  "success_keys": ["鸡蛋炒至八分熟嫩滑即盛出，避免回锅后变老", "番茄炒出红汁后再下蛋，汤汁才能裹住蛋块"],
  "pitfalls": ["鸡蛋炒太久发干发硬", "冷油下蛋导致粘锅吸油"],
  "pairing_explanation": "番茄中的有机酸与谷氨酸配合鸡蛋蛋白质加热释放的鲜味物质，酸甜鲜香高度互补，且脂溶性番茄红素在炒蛋油脂中更易吸收。",
  "review_status": "approved"
}
```

### 7.3 数据审核门禁机制（上架红线）

所有入库数据遵循 **「AI 辅助初筛生成 → 自动化脚本强校验 → 人工核心复核上架」** 三级流程：

1. **脚本自动化强校验 (`scripts/check_integrity.py`)**：
   - 校验每道菜谱的 `steps_json` 中各步骤 `duration_min` 之和是否与 `prep_time_min + cook_time_min` 一致（允许 ±2 分钟误差）。
   - 自动根据 `recipe_ingredients` 关联食材的 `allergen_tag` 反向计算并覆写 `recipes.allergen_tags`，杜绝人为漏标过敏原。
   - 检查 `resource_type` 枚举值合法性，防止做饭顺序规划引擎解析失败。
2. **人工复核强制红线（必须 `review_status = 'approved'` 才对用户可见）**：
   - 涉及**食物中毒与安全处理**的条目（如：发芽土豆龙葵素、四季豆彻底煮熟、生熟案板分离、冰箱隔夜菜储存上限、海鲜过敏提示），必须由项目负责人人工核对权威资料（如《中国居民膳食指南》或食品安全国标）后签署 `reviewed_by` 才允许进入前端和 `knowledge_chunks` 向量库。

---

## 第八章：4 周 MVP 开发排期与核心验证指标

### 8.1 4 周敏捷开发排期（适配独立开发者 / 小团队节奏）

| 周期 | 核心目标 | 关键研发与数据任务 | 阶段验收标准（Definition of Done） |
|---|---|---|---|
| **第 1 周** | 工程底座与首批知识库建档 | 1. 搭建 FastAPI + PostgreSQL 16 (`pgvector`) + Redis 基础工程与 DDL 建表<br>2. 完成微信登录、JWT 鉴权、配额中间件与 `msgSecCheck` 接入<br>3. 录入并审校 **100 种食材 + 150 组搭配 + 50 种替代 + 5 个工具公式** | 数据库迁移脚本一键跑通；`/auth/wx-login` 与 `/ingredients/suggest` 联调成功；过敏原与校验脚本测试通过 |
| **第 2 周** | AI 混合引擎与核心主闭环 | 1. 完成 **200 道菜谱（含 `steps_json`）+ 50 篇科学卡片** 入库与向量化<br>2. 实现 L1 过敏原过滤召回 + L2「3套方案」编排 + 8s 降级机制<br>3. 实现核心亮点 **「做饭顺序防冲突调度器」** 及单元测试 | 输入任意 3-5 个常见食材，端到端 `<= 6s` 返回 3 套无过敏原冲突方案；单/双灶时间线零物理时间重叠 |
| **第 3 周** | 小程序前端核心链路联调 | 1. 搭建原生小程序 4 Tab 框架与组件库<br>2. 完成「我有食材 → 3套方案 → 做饭顺序(含多任务倒计时) → 菜谱详情(含分量换算与3特色按钮)」<br>3. 完成「今天吃什么」10场景页与「食材档案/厨房科学」展示 | 真机演示完整主线闭环无报错；切后台倒计时校准准确；主包体积 `< 1.5MB` |
| **第 4 周** | 工具箱完善、合规加固与提审上线 | 1. 完成 5 个 P1 厨房工具计算器与收藏/反馈页<br>2. 补充全量 AI 免责组件、食安提示、埋点统计与 Redis 压力测试<br>3. 提交微信小程序审核，同步在「科学食研室」小红书发首批引流笔记 | 微信官方审核通过；全链路 20 组边界测试用例 100% 通过；埋点看板正常接收事件 |

### 8.2 核心验证指标与埋点事件设计

对应原规划商业验证目标，MVP 上线前 30 天重点追踪以下 7 项核心指标：

| 核心指标 | 初期验证目标 | 对应埋点事件 (`analytics_events`) | 计算口径 |
|---|---|---|---|
| **首开到出结果耗时** | `≤ 30 秒` | `app_launch` → `recommend_result_shown` | 新用户首次打开至看到 3 套方案的中位数耗时（含输入时间） |
| **新用户首次搭配完成率** | `≥ 60%` | `recommend_submit` / `new_user_open` | 首次进入小程序当天成功触发至少 1 次推荐的新用户占比 |
| **方案采纳 / 收藏 / 顺序使用率** | `≥ 25%` | `schedule_generated` + `recipe_favorited` | 看到推荐结果后点击「查看做饭顺序」或「收藏/做完评价」的比例 |
| **7 日留存率** | `≥ 20%` | `session_start` | 首日活跃用户在第 7 天再次打开小程序的比例 |
| **30 日留存率** | `≥ 10%` | `session_start` | 首日活跃用户在第 30 天回访比例 |
| **规则/缓存拦截率（AI 降本）** | `≥ 45%` | `api_layer_hit` (`layer: L0/L1/cache/L2/L3`) | 总请求中不消耗付费 LLM Token（命中缓存、DB 结构化答案、L0 工具）的占比 |
| **单用户日均 AI 成本** | 预留测算 `≤ 收入 20%` | `user_quota_logs.estimated_cost_fen` | 按日统计真实 Token 费用，为二期定价（12元/月、88元/年）提供实测依据 |

---
*文档生成完毕。下一步可直接进入：**「第 1 步：初始化 FastAPI + PostgreSQL 工程脚手架与建表脚本」** 或 **「第 2 步：批量生成首批 100 种食材与 200 道结构化菜谱种子数据」**。*
