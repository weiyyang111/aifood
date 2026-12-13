# 20 页代表性样本处理报告 (`sample_20pages_report.md`)

- **文本提取来源**：`E:\teachers\home-food-science\docs\source_text\食物与厨艺-蔬果香料谷物-EPUB文本版.pdf`
- **提取样本页数**：20 页
- **生成语义分块**：34 块
- **待审示范结构化条目**：3 条（`editorial_example`，未调用外部付费 LLM API）

## 一、逐页提取与清洗质量检查

| PDF页 | 印刷页 | 章节路径 | 原始字符 | 清洗后字符 | 表格 | 图注 | 跨页合并 | 质量标记 (`quality_flags`) |
|---:|---:|---|---:|---:|---:|---:|:---:|---|
| 6 | 6 | 正文 | 419 | 461 | 0 | 2 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 12 | 12 | 正文 | 1436 | 1347 | 0 | 2 | 否 | `contains_figure_caption, contains_unclassified_numbers` |
| 18 | 18 | 正文 | 679 | 652 | 0 | 1 | 否 | `contains_figure_caption, contains_unclassified_numbers` |
| 28 | 28 | 正文 | 1273 | 1454 | 0 | 4 | 是 | `contains_figure_caption, cross_page_merged` |
| 35 | 35 | 正文 | 1261 | 1304 | 0 | 4 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 36 | 36 | 正文 | 1369 | 1057 | 0 | 4 | 否 | `contains_figure_caption` |
| 40 | 40 | chapter 1 | 1665 | 1636 | 0 | 0 | 否 | `contains_unclassified_numbers` |
| 41 | 41 | 正文 | 1236 | 1213 | 0 | 3 | 否 | `contains_figure_caption` |
| 48 | 48 | 正文 | 1145 | 1145 | 0 | 5 | 是 | `contains_figure_caption, cross_page_merged` |
| 52 | 52 | 正文 | 1141 | 1088 | 0 | 3 | 否 | `contains_figure_caption` |
| 61 | 61 | 正文 | 1193 | 1509 | 0 | 2 | 是 | `contains_figure_caption, cross_page_merged` |
| 78 | 78 | 正文 | 1087 | 742 | 0 | 6 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 95 | 95 | 正文 | 1166 | 1177 | 0 | 4 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 110 | 110 | 正文 | 956 | 1009 | 0 | 3 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 121 | 121 | 常見果實| chapter 3 | 1451 | 1470 | 0 | 2 | 是 | `contains_figure_caption, cross_page_merged` |
| 145 | 145 | chapter 4 |以植物來調味：香草和香料、茶和咖啡 | 974 | 863 | 0 | 4 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 178 | 178 | 正文 | 939 | 870 | 0 | 5 | 是 | `contains_figure_caption, contains_unclassified_numbers, cross_page_merged` |
| 210 | 210 | 正文 | 1180 | 1155 | 0 | 2 | 是 | `contains_figure_caption, cross_page_merged` |
| 240 | 240 | 正文 | 1286 | 1343 | 0 | 2 | 是 | `contains_figure_caption, cross_page_merged` |
| 265 | 265 | 正文 | 1276 | 1192 | 0 | 0 | 否 | `contains_unclassified_numbers` |

## 二、语义分块质量概览

| Chunk ID | PDF 页码 | 字数 | 识别食材 | 识别主题 | 首尾链指针 |
|---|---|---:|---|---|---|
| `MCG_VEG_001_000001` | [6] | 461 | 番茄、洋葱、蒜、葱 | 风味 | `HEAD` → `MCG_VEG_001_000002` |
| `MCG_VEG_001_000002` | [6, 12] | 787 | 梨 | 烹饪、风味 | `MCG_VEG_001_000001` → `MCG_VEG_001_000003` |
| `MCG_VEG_001_000003` | [12] | 732 | - | 蛋白质、烹饪、风味 | `MCG_VEG_001_000002` → `MCG_VEG_001_000004` |
| `MCG_VEG_001_000004` | [12, 18] | 739 | 马铃薯、番茄、洋葱、葱 | - | `MCG_VEG_001_000003` → `MCG_VEG_001_000005` |
| `MCG_VEG_001_000005` | [18, 28] | 751 | 洋葱、葱、胡萝卜、萝卜 | 蛋白质、低温、毒素 | `MCG_VEG_001_000004` → `MCG_VEG_001_000006` |
| `MCG_VEG_001_000006` | [28] | 875 | 胡萝卜、萝卜 | 氧化、毒素 | `MCG_VEG_001_000005` → `MCG_VEG_001_000007` |
| `MCG_VEG_001_000007` | [28, 35] | 1100 | 马铃薯、洋葱、葱、胡萝卜 | 氧化、营养 | `MCG_VEG_001_000006` → `MCG_VEG_001_000008` |
| `MCG_VEG_001_000008` | [35, 36] | 1052 | 马铃薯、苹果、梨、香蕉 | 酵素、氧化、褐变、风味 | `MCG_VEG_001_000007` → `MCG_VEG_001_000009` |
| `MCG_VEG_001_000009` | [36] | 468 | 洋葱、葱、辣椒、苹果 | 酵素、氧化、褐变、风味 | `MCG_VEG_001_000008` → `MCG_VEG_001_000010` |
| `MCG_VEG_001_000010` | [36, 40] | 1392 | 番茄、洋葱、葱、黄瓜 | 淀粉、酵素、营养、风味 | `MCG_VEG_001_000009` → `MCG_VEG_001_000011` |
| `MCG_VEG_001_000011` | [40] | 416 | 青花菜、芹菜 | 酵素、酸度 | `MCG_VEG_001_000010` → `MCG_VEG_001_000012` |
| `MCG_VEG_001_000012` | [40, 41] | 736 | 胡萝卜、萝卜、苹果、梨 | 氧化、褐变、营养、酸度 | `MCG_VEG_001_000011` → `MCG_VEG_001_000013` |
| `MCG_VEG_001_000013` | [41, 48] | 856 | 番茄、黄瓜、苹果 | 果胶、氧化、褐变 | `MCG_VEG_001_000012` → `MCG_VEG_001_000014` |
| `MCG_VEG_001_000014` | [48] | 984 | 马铃薯 | 淀粉、果胶、低温、风味 | `MCG_VEG_001_000013` → `MCG_VEG_001_000015` |
| `MCG_VEG_001_000015` | [48, 52] | 771 | 柠檬 | 风味、酸度 | `MCG_VEG_001_000014` → `MCG_VEG_001_000016` |
| `MCG_VEG_001_000016` | [52, 61] | 837 | 黄瓜、梨、柠檬 | 果胶、酵素、风味、酸度 | `MCG_VEG_001_000015` → `MCG_VEG_001_000017` |
| `MCG_VEG_001_000017` | [61] | 707 | 番茄 | 酵素、毒素、酸度 | `MCG_VEG_001_000016` → `MCG_VEG_001_000018` |
| `MCG_VEG_001_000018` | [61, 78] | 690 | 洋葱、葱、萝卜、青花菜 | 风味 | `MCG_VEG_001_000017` → `MCG_VEG_001_000019` |
| `MCG_VEG_001_000019` | [78] | 806 | - | 酵素、风味 | `MCG_VEG_001_000018` → `MCG_VEG_001_000020` |
| `MCG_VEG_001_000020` | [78, 95] | 944 | 四季豆、南瓜、大豆、梨 | 淀粉、蛋白质、氧化、营养 | `MCG_VEG_001_000019` → `MCG_VEG_001_000021` |
| `MCG_VEG_001_000021` | [95, 110] | 962 | 四季豆、大豆、香蕉、柑橘 | 淀粉、酵素 | `MCG_VEG_001_000020` → `MCG_VEG_001_000022` |
| `MCG_VEG_001_000022` | [110] | 539 | 香蕉、柑橘 | 酵素、氧化、风味 | `MCG_VEG_001_000021` → `MCG_VEG_001_000023` |
| `MCG_VEG_001_000023` | [110, 121] | 794 | 柠檬 | 酵素、氧化、褐变 | `MCG_VEG_001_000022` → `MCG_VEG_001_000024` |
| `MCG_VEG_001_000024` | [121] | 636 | 胡萝卜、萝卜 | 淀粉、蛋白质、酵素、风味 | `MCG_VEG_001_000023` → `MCG_VEG_001_000025` |
| `MCG_VEG_001_000025` | [121] | 297 | - | 风味 | `MCG_VEG_001_000024` → `MCG_VEG_001_000026` |