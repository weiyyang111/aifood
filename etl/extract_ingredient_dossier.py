#!/usr/bin/env python3
r"""
以「食知方」高频食材名录为驱动，从清洗后的《食物与厨艺》知识库中
定向检索每个食材的 Top-K 科学依据块，输出可用于 LLM 结构化提炼的证据包。

输出：
  f:\aifood\knowledge_processed\sample_ingredient_evidence.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


DEFAULT_CLEAN_JSONL = Path(r"f:\aifood\knowledge_processed\knowledge_chunks_clean.jsonl")
DEFAULT_OUT_JSON = Path(r"f:\aifood\knowledge_processed\sample_ingredient_evidence.json")

# 首批 10 种高频核心食材及其加权检索词（精确词权重高，泛化词权重低）
TARGET_INGREDIENTS: dict[str, dict[str, Any]] = {
    "土豆": {"primary": ["土豆", "马铃薯", "龙葵素"], "secondary": ["淀粉", "糊化", "块茎"]},
    "西红柿": {"primary": ["西红柿", "番茄"], "secondary": ["番茄红素", "果胶", "有机酸"]},
    "洋葱": {"primary": ["洋葱"], "secondary": ["硫化合物", "催泪", "焦糖化"]},
    "蒜": {"primary": ["大蒜", "蒜素", "蒜瓣"], "secondary": ["蒜氨酸", "硫化合物"]},
    "鸡蛋": {"primary": ["鸡蛋", "蛋白", "蛋黄"], "secondary": ["凝固", "卵磷脂", "发泡"]},
    "牛奶": {"primary": ["牛奶", "牛乳", "酪蛋白"], "secondary": ["乳清", "均质", "巴氏"]},
    "牛肉": {"primary": ["牛肉", "牛排"], "secondary": ["肌红蛋白", "结缔组织", "胶原蛋白"]},
    "猪里脊": {"primary": ["猪肉", "里脊"], "secondary": ["肌纤维", "腌制", "嫩度"]},
    "嫩豆腐": {"primary": ["豆腐", "豆浆"], "secondary": ["凝固剂", "大豆蛋白", "石膏", "盐卤"]},
    "香菇": {"primary": ["香菇", "蘑菇", "蕈类"], "secondary": ["鸟苷酸", "鲜味", "细胞壁"]},
}


def score_chunk(rec: dict[str, Any], primary: list[str], secondary: list[str]) -> float:
    text = rec["chunk_text"]
    title = rec["title"]
    meta = rec["metadata"]

    score = 0.0
    for kw in primary:
        cnt = text.count(kw)
        if cnt > 0:
            score += min(cnt, 6) * 4.0
        if kw in title:
            score += 6.0
        if kw in meta.get("entities", []):
            score += 5.0

    if score == 0.0:
        return 0.0

    for kw in secondary:
        if kw in text:
            score += 2.0

    if meta.get("content_type") in ("scientific_principle", "practical_technique"):
        score += 2.0
    if meta.get("dimension") in ("cooking", "properties", "flavor"):
        score += 1.5
    return round(score, 2)


def extract_evidence(clean_jsonl: Path, top_k: int = 5) -> dict[str, Any]:
    records = [json.loads(line) for line in open(clean_jsonl, encoding="utf-8") if line.strip()]
    result: dict[str, Any] = {
        "source_jsonl": str(clean_jsonl),
        "total_scanned_chunks": len(records),
        "top_k_per_ingredient": top_k,
        "ingredients": {},
    }

    for ing_name, cfg in TARGET_INGREDIENTS.items():
        scored: list[tuple[float, dict[str, Any]]] = []
        for rec in records:
            s = score_chunk(rec, cfg["primary"], cfg["secondary"])
            if s > 0:
                scored.append((s, rec))
        scored.sort(key=lambda x: x[0], reverse=True)

        evidence_list = []
        for s, rec in scored[:top_k]:
            meta = rec["metadata"]
            evidence_list.append(
                {
                    "external_id": rec["external_id"],
                    "score": s,
                    "book": meta["book"],
                    "chapter": meta["chapter"],
                    "content_type": meta["content_type"],
                    "safety_level": meta["safety_level"],
                    "review_status": rec["review_status"],
                    "excerpt": rec["chunk_text"][:500],
                }
            )
        result["ingredients"][ing_name] = {
            "matched_total": len(scored),
            "top_evidence": evidence_list,
        }

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="从《食物与厨艺》清洗库中按食材抽取科学依据包")
    parser.add_argument("--input", type=Path, default=DEFAULT_CLEAN_JSONL)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT_JSON)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    dossier = extract_evidence(args.input, args.top_k)
    args.output.write_text(json.dumps(dossier, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"=== 食材科学依据抽取完成 -> {args.output} ===")
    for ing, info in dossier["ingredients"].items():
        top_books = list({e["book"] for e in info["top_evidence"]})
        print(f"  - {ing}: 命中 {info['matched_total']} 块，已导出 Top {len(info['top_evidence'])}（来源: {', '.join(top_books)}）")


if __name__ == "__main__":
    main()
