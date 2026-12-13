# 《食物与厨艺：蔬果、香料、谷物》全书结构化抽取总结报告 (`fullbook_deepseek_v1`)

- **任务批次 ID**：`fullbook_deepseek_v1`
- **处理分块统计**：总记录 `512` 块 | 成功 `512` | 失败 `0`
- **实际 Token 消耗**：输入 `577,653` tokens | 输出 `1,271,108` tokens | 实测成本 **`$0.6956 USD`**
- **入库有效知识条目（去重后）**：**`3344`** 条（高风险/待核对证据 `high_risk`：`333` 条 | 商业发布已开启：`0` 条）

## 一、8 大类知识分布与导出文件 (`04_structured/`)

| 知识类别 (`type`) | 导出文件 | 条目数 |
|---|---|---:|
| `ingredient` | `04_structured/ingredients.jsonl` | 968 |
| `flavor` | `04_structured/flavors.jsonl` | 312 |
| `pairing` | `04_structured/pairings.jsonl` | 64 |
| `cooking` | `04_structured/cooking.jsonl` | 408 |
| `processing` | `04_structured/processing.jsonl` | 410 |
| `storage` | `04_structured/storage.jsonl` | 144 |
| `problem` | `04_structured/problems.jsonl` | 129 |
| `principle` | `04_structured/principles.jsonl` | 909 |