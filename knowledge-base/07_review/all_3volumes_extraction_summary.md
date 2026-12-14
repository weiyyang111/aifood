# 《食物与厨艺》全套结构化抽取总结报告 (`all_3volumes`)

- **统计范围**：`全部三卷合并`
- **处理分块统计**：总记录 `1490` 块 | 成功 `1490` | 失败 `0`
- **实际 Token 消耗**：输入 `1,662,301` tokens | 输出 `3,615,907` tokens | 实测估算成本 **`$1.9841 USD`**
- **入库有效知识条目（去重后）**：**`9976`** 条（高风险/待核对证据 `high_risk`：`966` 条 | 商业发布已开启：`0` 条）

## 一、分卷知识条目分布

| 来源书卷 (`source_book`) | 知识条目数 |
|---|---:|
| 食物与厨艺：蔬果、香料、谷物 | 3344 |
| 食物与厨艺：奶、蛋、肉、鱼 | 3325 |
| 食物与厨艺：面食、酱料、甜点、饮料 | 3307 |

## 二、8 大类知识分布与导出文件 (`04_structured/`)

| 知识类别 (`type`) | 导出文件 | 条目数 |
|---|---|---:|
| `ingredient` | `04_structured/ingredients.jsonl` | 2334 |
| `flavor` | `04_structured/flavors.jsonl` | 552 |
| `pairing` | `04_structured/pairings.jsonl` | 111 |
| `cooking` | `04_structured/cooking.jsonl` | 1545 |
| `processing` | `04_structured/processing.jsonl` | 1103 |
| `storage` | `04_structured/storage.jsonl` | 383 |
| `problem` | `04_structured/problems.jsonl` | 444 |
| `principle` | `04_structured/principles.jsonl` | 3504 |