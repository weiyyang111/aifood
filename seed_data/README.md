# 「食有方」首期 MVP 知识库种子数据

> **规格基准**：[食有方-MVP产品与技术落地方案.md](file:///f:/aifood/食有方-MVP产品与技术落地方案.md) 第四章 PostgreSQL DDL 与第七章数据标准  
> **巡检状态**：已通过 [validate_seeds.py](file:///f:/aifood/seed_data/validate_seeds.py) 全量自动化校验（`ALL CHECKS PASSED`）

---

## 一、种子文件统计总览（共 745 条结构化数据）

| 文件名 | 对应表 | 数量 | 分布与特点 |
|---|---|---:|---|
| [ingredients_seed.json](file:///f:/aifood/seed_data/ingredients_seed.json) | `ingredients` | **100** | `vegetable`: 28 / `seasoning`: 20 / `meat`: 11 / `staple`: 10 / `seafood`: 8 / `soy`: 7 / `mushroom`: 6 / `egg_dairy`: 5 / `fruit`: 5；其中常备调料 `is_common_pantry`: 20 项，首页快捷胶囊 `is_quick_pill`: 16 项 |
| [recipes_seed.json](file:///f:/aifood/seed_data/recipes_seed.json) | `recipes` + `recipe_ingredients` | **200** | `meat_main`: 81 / `veg_side`: 58 / `soup`: 26 / `staple`: 21 / `cold_dish`: 14；已精确校准 `steps_json` 耗时与 `allergen_tags` 聚合 |
| [pairings_seed.json](file:///f:/aifood/seed_data/pairings_seed.json) | `ingredient_pairings` | **300** | `flavor`: 179 / `texture`: 66 / `color`: 23 / `nutrition`: 17 / `caution`: 15；无序食材对零重复 |
| [substitutions_seed.json](file:///f:/aifood/seed_data/substitutions_seed.json) | `ingredient_substitutions` | **80** | 覆盖调料、豆制品、菌菇、肉类与水产替代关系及用量风味说明 |
| [science_articles_seed.json](file:///f:/aifood/seed_data/science_articles_seed.json) | `science_articles` | **50** | `cooking_science`: 12 / `pairing_science`: 8 / `ingredient_science`: 8 / `kitchen_myth`: 8 / `storage_safety`: 8 / `kitchen_lab`: 6 |
| [seasoning_formulas_seed.json](file:///f:/aifood/seed_data/seasoning_formulas_seed.json) | `seasoning_formulas` | **15** | `sauce`: 8（糖醋/鱼香/凉拌/照烧/蒜蓉/麻酱/红烧/宫保） / `marinade`: 5 / `steamed_egg`: 2 |

---

## 二、食安门禁：待人工复核上架清单（8 篇 `draft`）

根据第七章第 7.3 节红线，以下 8 篇 `storage_safety` 科普卡片已强制标记为 `safety_level: "food_safety_critical"` 与 `review_status: "draft"`，上线前端展示及向量入库前需人工签署复核 `reviewed_by` 并置为 `approved`：

1. `【食安红线】发芽或表皮变绿的土豆，挖掉芽眼和绿皮还能吃吗？`（龙葵素 / 茄碱热稳定性）
2. `【食安红线】为什么四季豆、豆角没炒熟透吃了会食物中毒？`（植物血球凝集素与皂苷灭活）
3. `【食安红线】干木耳、干银耳泡发多久会危险？隔夜泡发到底有多致命？`（米酵菌酸风险防控）
4. `【食安红线】冰箱生熟食材怎么摆？生肉血水滴到水果蔬菜上怎么办？`（上熟下生防交叉污染）
5. `【食安红线】「隔夜菜真的致癌吗？」吃剩饭剩菜真正要注意的3条底线`（危险温度带 4~60°C）
6. `【食安红线】冻肉怎么解冻最安全？直接放厨房台面泡水或解冻一整天有多危险？`（冷藏慢解冻规范）
7. `【食安红线】鲜鸡蛋买回家要洗一洗再放冰箱吗？为什么不能放冰箱门上？`（角质膜与沙门氏菌防护）
8. `【食安红线】发霉的花生米和表面带黑斑的红薯，削掉坏的地方能吃吗？`（黄曲霉毒素与甘薯酮）

---

## 三、自动化校验

随时在添加或修改任何种子条目前后运行以下命令，确认 0 报错且无临时文件残留：

```powershell
python f:\aifood\seed_data\validate_seeds.py
```
