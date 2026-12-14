#!/usr/bin/env python3
r"""
《食物与厨艺》三卷 EPUB 知识库 ETL 清洗与导出管线
=================================================
输入：
  E:\teachers\home-food-science\docs\knowledge_base_epub_v2\
    - chunks_v2.jsonl
    - embedding_ids.json
    - embeddings.npy

输出（默认 f:\aifood\knowledge_processed\）：
  1. knowledge_chunks_clean.jsonl   -- 对齐 PostgreSQL `knowledge_chunks` 表结构
  2. knowledge_embeddings_clean.npy -- 与 JSONL 行号 1:1 严格对齐的 (N, 1024) float32 矩阵
  3. dify_export/*.md               -- 可直接上传 Dify 知识库的干净简体分段 Markdown
  4. etl_report.json                -- 清洗、过滤、食材覆盖率与食安待审统计报告
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from opencc import OpenCC


DEFAULT_INPUT_DIR = Path(r"E:\teachers\home-food-science\docs\knowledge_base_epub_v2")
DEFAULT_OUTPUT_DIR = Path(r"f:\aifood\knowledge_processed")

# ---------------------------------------------------------------------------
# 1. 「食知方」规范食材词表 & 台湾/书籍术语 -> 大陆家庭厨房术语映射
#    注意：长词优先，且使用负向断言避免误伤专业词（如「番茄红素」不改为「西红柿红素」）
# ---------------------------------------------------------------------------
TERM_NORMALIZATION_RULES: list[tuple[str, str]] = [
    (r"马铃薯淀粉", "土豆淀粉"),
    (r"马铃薯", "土豆"),
    (r"洋芋", "土豆"),
    (r"青花菜", "西兰花"),
    (r"绿花椰菜", "西兰花"),
    (r"高丽菜", "包菜"),
    (r"甘蓝菜", "包菜"),
    (r"大白菜", "大白菜"),
    (r"小白菜", "小白菜"),
    (r"四季豆", "豆角"),
    (r"敏豆", "豆角"),
    (r"栉瓜", "西葫芦"),
    (r"夏南瓜", "西葫芦"),
    (r"胡瓜", "黄瓜"),
    (r"小黄瓜", "黄瓜"),
    (r"红萝卜", "胡萝卜"),
    (r"太白粉", "淀粉"),
    (r"沙拉油", "食用油"),
    (r"色拉油", "食用油"),
    (r"里肌肉", "猪里脊"),
    (r"板豆腐", "老豆腐"),
    (r"传统豆腐", "老豆腐"),
    (r"豆干", "豆腐干"),
    (r"腐皮", "千张"),
    (r"青葱", "葱"),
    (r"黑木耳", "木耳"),
    (r"鲜香菇", "香菇"),
    (r"雪白菇", "平菇"),
    (r"西红柿", "西红柿"),
    # 保护「番茄红素」「番茄酱」「番茄糊」等专有名词，其余「番茄」保留或作为别名共存
]

# 食知方 100 高频食材规范名及其在《食物与厨艺》中常见的匹配词
CANONICAL_INGREDIENT_KEYWORDS: dict[str, list[str]] = {
    "西红柿": ["西红柿", "番茄"],
    "土豆": ["土豆", "马铃薯"],
    "青椒": ["青椒", "甜椒", "灯笼椒", "辣椒"],
    "洋葱": ["洋葱"],
    "黄瓜": ["黄瓜", "胡瓜"],
    "大白菜": ["大白菜", "白菜"],
    "菠菜": ["菠菜"],
    "西兰花": ["西兰花", "青花菜", "花椰菜"],
    "胡萝卜": ["胡萝卜", "红萝卜"],
    "白萝卜": ["白萝卜", "萝卜"],
    "冬瓜": ["冬瓜"],
    "茄子": ["茄子"],
    "豆角": ["豆角", "四季豆", "菜豆"],
    "西葫芦": ["西葫芦", "栉瓜"],
    "生菜": ["生菜", "莴苣"],
    "芹菜": ["芹菜"],
    "莲藕": ["莲藕", "藕"],
    "山药": ["山药"],
    "包菜": ["包菜", "卷心菜", "甘蓝"],
    "韭菜": ["韭菜"],
    "苦瓜": ["苦瓜"],
    "南瓜": ["南瓜"],
    "玉米": ["玉米"],
    "葱": ["大葱", "小葱", "青葱", "葱白"],
    "姜": ["生姜", "老姜", "姜片"],
    "蒜": ["大蒜", "蒜头", "蒜瓣", "蒜素"],
    "猪里脊": ["猪里脊", "猪肉", "里脊"],
    "五花肉": ["五花肉", "猪腩"],
    "猪排骨": ["排骨", "猪骨"],
    "鸡胸肉": ["鸡胸", "鸡肉", "家禽"],
    "鸡腿肉": ["鸡腿", "鸡肉"],
    "牛肉": ["牛肉", "牛排", "肌红蛋白"],
    "羊肉": ["羊肉"],
    "鲜虾": ["鲜虾", "虾仁", "甲壳类", "虾类"],
    "鲈鱼": ["鲈鱼", "鱼肉", "鱼类"],
    "蛤蜊": ["蛤蜊", "贝类"],
    "鱿鱼": ["鱿鱼", "乌贼", "头足类"],
    "紫菜": ["紫菜", "海藻"],
    "鸡蛋": ["鸡蛋", "蛋白", "蛋黄", "蛋液"],
    "牛奶": ["牛奶", "牛乳", "乳制品", "酪蛋白"],
    "黄油": ["黄油", "奶油"],
    "嫩豆腐": ["嫩豆腐", "豆腐"],
    "老豆腐": ["老豆腐", "豆腐"],
    "香菇": ["香菇", "蘑菇", "蕈类", "菌菇"],
    "木耳": ["木耳"],
    "大米": ["大米", "稻米", "米饭", "白米"],
    "面粉": ["面粉", "面筋", "小麦"],
    "面条": ["面条", "意大利面"],
    "红薯": ["红薯", "甘薯", "番薯"],
    "燕麦": ["燕麦"],
    "花生": ["花生"],
    "盐": ["食盐", "氯化钠", "盐分"],
    "食用油": ["食用油", "植物油", "油脂", "烟点"],
    "生抽": ["酱油", "生抽"],
    "料酒": ["料酒", "米酒", "绍兴酒", "酒精"],
    "白糖": ["蔗糖", "白糖", "焦糖化"],
    "陈醋": ["食醋", "醋酸", "陈醋", "香醋"],
    "淀粉": ["淀粉", "糊化", "勾芡"],
    "花椒": ["花椒"],
    "八角": ["八角"],
    "黑胡椒": ["黑胡椒", "胡椒"],
    "柠檬": ["柠檬", "柑橘"],
    "苹果": ["苹果"],
    "雪梨": ["梨子", "西洋梨", "雪梨"],
    "香蕉": ["香蕉"],
}

# 版权页 / 目录 / 封面 / 元信息噪音判定模式
FRONT_MATTER_PATTERNS = [
    re.compile(r"ISBN\s*978", re.IGNORECASE),
    re.compile(r"大家出版|譯\s*者|原書名|出版日期|定價\s*NT|www\.sinobook", re.IGNORECASE),
    re.compile(r"^- title:\s*食物", re.MULTILINE),
    re.compile(r"國家圖書館出版品預行編目|版權所有"),
    re.compile(r"On Food and Cooking[:：]\s*The S[ci]+ence", re.IGNORECASE),
]

# 食安红线关键词（触发 safety_level = 'food_safety_critical' 且 review_status = 'draft'）
FOOD_SAFETY_KEYWORDS = [
    "龙葵素", "茄碱", "发芽土豆", "发芽的土豆",
    "皂苷", "植物血球凝集素", "未煮熟", "生豆角",
    "米酵菌酸", "肉毒杆菌", "沙门氏菌", "李斯特菌", "大肠杆菌", "金黄色葡萄球菌",
    "寄生虫", "旋毛虫", "异尖线虫",
    "亚硝酸盐", "亚硝胺", "黄曲霉", "霉菌毒素",
    "食物中毒", "交叉污染", "危险温度带", "安全中心温度", "解冻",
]

BOOK_LABELS = {
    "vegetables_fruits_spices_grains": "食物与厨艺·蔬果香料谷物",
    "milk_eggs_meat_fish": "食物与厨艺·奶蛋肉鱼",
    "dough_sauces_desserts_drinks": "食物与厨艺·面食酱料甜点饮料",
}


def count_cjk(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def is_front_matter(text: str) -> bool:
    for pat in FRONT_MATTER_PATTERNS:
        if pat.search(text):
            return True
    return False


def clean_and_convert(text: str, cc: OpenCC) -> str:
    # 1. 移除 [图片] 占位与多余空白
    cleaned = re.sub(r"\[圖?片\]", "", text)
    cleaned = re.sub(r"\r\n?", "\n", cleaned)
    cleaned = re.sub(r"[ \t\u00a0\u3000]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    # 2. 台湾繁体 -> 大陆简体（tw2sp）
    simplified = cc.convert(cleaned)

    # 3. 大陆厨房术语归一化
    for pattern, repl in TERM_NORMALIZATION_RULES:
        simplified = re.sub(pattern, repl, simplified)

    # 4. 清理残余 OCR/排版乱码孤立符号
    simplified = re.sub(r"^[•·\*]+\s*", "", simplified, flags=re.MULTILINE).strip()
    return simplified


def detect_canonical_ingredients(text: str, entities: list[str]) -> list[str]:
    haystack = text + " " + " ".join(entities)
    matched: list[str] = []
    for canonical, kws in CANONICAL_INGREDIENT_KEYWORDS.items():
        if any(kw in haystack for kw in kws):
            matched.append(canonical)
    return matched


def detect_safety_keywords(text: str) -> list[str]:
    return [kw for kw in FOOD_SAFETY_KEYWORDS if kw in text]


def derive_title(book_label: str, chapter: str, content: str, canonical_ings: list[str]) -> str:
    first_line = content.split("\n", 1)[0].strip()
    if 4 <= len(first_line) <= 36 and not first_line.endswith(("。", "，", "；")):
        head = first_line
    elif canonical_ings:
        head = "、".join(canonical_ings[:3]) + "科学原理"
    else:
        head = chapter[:28] if chapter else "烹饪科学"
    title = f"{book_label} | {head}"
    return title[:160]


def run_etl(input_dir: Path, output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    dify_dir = output_dir / "dify_export"
    dify_dir.mkdir(parents=True, exist_ok=True)

    cc = OpenCC("tw2sp")

    chunks_path = input_dir / "chunks_v2.jsonl"
    ids_path = input_dir / "embedding_ids.json"
    embs_path = input_dir / "embeddings.npy"

    embedding_id_map: dict[str, int] = json.loads(ids_path.read_text(encoding="utf-8"))
    raw_embeddings: np.ndarray = np.load(embs_path)

    dropped_reasons: Counter[str] = Counter()
    dropped_samples: list[dict[str, str]] = []
    kept_records: list[dict[str, Any]] = []
    kept_vectors: list[np.ndarray] = []

    book_stats: Counter[str] = Counter()
    content_type_stats: Counter[str] = Counter()
    source_type_stats: Counter[str] = Counter()
    ingredient_coverage: Counter[str] = Counter()
    dify_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)

    seen_hashes: set[str] = set()
    total_raw = 0

    with open(chunks_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            total_raw += 1
            raw = json.loads(line)
            chunk_id = raw["id"]
            raw_content = raw.get("content", "")
            content_type = raw.get("content_type", "scientific_principle")

            # 过滤 1：纯历史文化段
            if content_type == "cultural_history":
                dropped_reasons["cultural_history"] += 1
                continue

            # 过滤 2：版权页 / ISBN / 出版信息 / 目录噪音
            if is_front_matter(raw_content):
                dropped_reasons["front_matter_or_isbn"] += 1
                if len(dropped_samples) < 10:
                    dropped_samples.append({"id": chunk_id, "reason": "front_matter_or_isbn", "preview": raw_content[:80]})
                continue

            # 繁转简 + 术语归一化
            clean_text = clean_and_convert(raw_content, cc)

            # 过滤 3：有效中文过短（无实质知识）
            if count_cjk(clean_text) < 60:
                dropped_reasons["too_short_cjk"] += 1
                if len(dropped_samples) < 15:
                    dropped_samples.append({"id": chunk_id, "reason": "too_short_cjk", "preview": clean_text[:80]})
                continue

            # 过滤 4：精确内容去重
            content_key = raw.get("content_hash") or str(hash(clean_text))
            if content_key in seen_hashes:
                dropped_reasons["duplicate"] += 1
                continue
            seen_hashes.add(content_key)

            # 校验向量对齐
            if chunk_id not in embedding_id_map:
                dropped_reasons["missing_embedding"] += 1
                continue
            vec = raw_embeddings[embedding_id_map[chunk_id]]

            book_id = raw.get("book_id", "unknown")
            book_label = BOOK_LABELS.get(book_id, cc.convert(raw.get("book", book_id)))
            chapter_clean = clean_and_convert(raw.get("chapter", ""), cc)
            entities_clean = [clean_and_convert(e, cc) for e in raw.get("entities", [])]
            tags_clean = [clean_and_convert(t, cc) for t in raw.get("tags", [])]
            compounds_clean = [clean_and_convert(c, cc) for c in raw.get("compounds", [])]
            reactions_clean = [clean_and_convert(r, cc) for r in raw.get("reactions", [])]

            canonical_ings = detect_canonical_ingredients(clean_text, entities_clean)
            for ing in canonical_ings:
                ingredient_coverage[ing] += 1

            safety_hits = detect_safety_keywords(clean_text)
            if safety_hits:
                source_type = "food_safety"
                safety_level = "food_safety_critical"
                review_status = "draft"  # 第 7.3 节食安门禁：必须人工复核后上架
            else:
                source_type = "pairing" if content_type == "pairing_logic" else "science_article"
                safety_level = "normal"
                review_status = "approved"

            title = derive_title(book_label, chapter_clean, clean_text, canonical_ings)
            new_row_idx = len(kept_records)

            record = {
                "external_id": chunk_id,
                "embedding_row_idx": new_row_idx,
                "source_type": source_type,
                "source_id": new_row_idx + 1,  # 外部书籍基准流水号，导入 DB 时可映射
                "title": title,
                "chunk_text": clean_text,
                "review_status": review_status,
                "metadata": {
                    "book_id": book_id,
                    "book": book_label,
                    "chapter": chapter_clean,
                    "content_type": content_type,
                    "dimension": raw.get("dimension", "general"),
                    "difficulty_level": raw.get("difficulty_level", "basic"),
                    "teaching_applicability": raw.get("teaching_applicability", "medium"),
                    "is_scientific_core": bool(raw.get("is_scientific_core", True)),
                    "canonical_ingredients": canonical_ings,
                    "entities": entities_clean,
                    "tags": tags_clean,
                    "compounds": compounds_clean,
                    "reactions": reactions_clean,
                    "safety_level": safety_level,
                    "safety_keywords": safety_hits,
                    "copyright_notice": "INTERNAL_RAG_ONLY_DO_NOT_DISPLAY_VERBATIM",
                },
            }

            kept_records.append(record)
            kept_vectors.append(vec)
            book_stats[book_id] += 1
            content_type_stats[content_type] += 1
            source_type_stats[source_type] += 1
            dify_buckets[book_id].append(record)

    # 写出清洗后 JSONL
    out_jsonl = output_dir / "knowledge_chunks_clean.jsonl"
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for rec in kept_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # 写出 1:1 对齐的 float32 向量矩阵
    out_npy = output_dir / "knowledge_embeddings_clean.npy"
    aligned_matrix = np.vstack(kept_vectors).astype(np.float32) if kept_vectors else np.zeros((0, 1024), dtype=np.float32)
    np.save(out_npy, aligned_matrix)

    # 写出 Dify 友好型简体 Markdown（仅含 review_status == 'approved' 块，食安待审单独隔离导出）
    dify_files_written: list[dict[str, Any]] = []
    food_safety_drafts: list[dict[str, Any]] = []

    for book_id, recs in dify_buckets.items():
        approved_recs = [r for r in recs if r["review_status"] == "approved"]
        draft_recs = [r for r in recs if r["review_status"] != "approved"]
        food_safety_drafts.extend(draft_recs)

        md_path = dify_dir / f"{book_id}_dify_clean.md"
        parts = [
            f"# {BOOK_LABELS.get(book_id, book_id)}（食知方清洗版 · 仅供内部 RAG 检索）\n",
            f"> 共 {len(approved_recs)} 条已去噪科学/工艺知识块；已剔除版权页、目录及纯历史段；食安红线块已隔离至 `food_safety_pending_review.md`。\n",
        ]
        for r in approved_recs:
            meta = r["metadata"]
            ings_str = "、".join(meta["canonical_ingredients"]) if meta["canonical_ingredients"] else "通用"
            parts.append(
                f"\n---\n"
                f"## [{r['external_id']}] {r['title']}\n"
                f"- **分类**：`{meta['content_type']}` | **维度**：`{meta['dimension']}` | **关联食材**：{ings_str}\n\n"
                f"{r['chunk_text']}\n"
            )
        md_path.write_text("".join(parts), encoding="utf-8")
        dify_files_written.append({"file": str(md_path), "approved_chunks": len(approved_recs)})

    # 单独导出食安待人工审核清单
    safety_md = dify_dir / "food_safety_pending_review.md"
    s_parts = [
        "# 食安红线知识块（待人工复核清单 · `review_status = draft`）\n",
        f"> 共 {len(food_safety_drafts)} 条命中食品安全敏感词（如龙葵素、皂苷、米酵菌酸、解冻、安全温度等），按第 7.3 节门禁需人工复核后方可上架。\n",
    ]
    for r in food_safety_drafts:
        meta = r["metadata"]
        s_parts.append(
            f"\n---\n"
            f"## [{r['external_id']}] {r['title']}\n"
            f"- **触发食安词**：`{', '.join(meta['safety_keywords'])}`\n"
            f"- **出处**：{meta['book']} / {meta['chapter']}\n\n"
            f"{r['chunk_text'][:420]}{'...' if len(r['chunk_text']) > 420 else ''}\n"
        )
    safety_md.write_text("".join(s_parts), encoding="utf-8")

    report = {
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "total_raw_chunks": total_raw,
        "total_kept_chunks": len(kept_records),
        "embedding_matrix_shape": list(aligned_matrix.shape),
        "dropped_total": sum(dropped_reasons.values()),
        "dropped_breakdown": dict(dropped_reasons),
        "dropped_samples": dropped_samples,
        "kept_by_book": dict(book_stats),
        "kept_by_content_type": dict(content_type_stats),
        "kept_by_source_type": dict(source_type_stats),
        "approved_chunks": sum(1 for r in kept_records if r["review_status"] == "approved"),
        "food_safety_draft_chunks": len(food_safety_drafts),
        "top_30_ingredient_coverage": ingredient_coverage.most_common(30),
        "dify_export_files": dify_files_written,
        "food_safety_review_file": str(safety_md),
    }

    (output_dir / "etl_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="《食物与厨艺》EPUB 知识库清洗与导出管线")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    report = run_etl(args.input_dir, args.output_dir)
    print("=== ETL 完成 ===")
    print(f"原始分块: {report['total_raw_chunks']} -> 清洗保留: {report['total_kept_chunks']} (过滤: {report['dropped_total']})")
    print(f"向量矩阵对齐: {report['embedding_matrix_shape']} (float32)")
    print(f"过滤明细: {report['dropped_breakdown']}")
    print(f"按书分布: {report['kept_by_book']}")
    print(f"直接上架 (approved): {report['approved_chunks']} | 食安待人工复核 (draft): {report['food_safety_draft_chunks']}")
    print("高频食材覆盖 Top 15:", report["top_30_ingredient_coverage"][:15])


if __name__ == "__main__":
    main()
