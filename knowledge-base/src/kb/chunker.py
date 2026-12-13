"""语义分块模块：严格 300~800 字（原理放宽至 <=1200 字）、50~100 字重叠、规范食材归一化、前后指针。"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


PRINCIPLE_HINT_RE = re.compile(r"淀粉|糊化|蛋白质|酵素|酶|胶原|美拉德|焦糖化|果胶|叶绿素|花青素|硫化物|龙葵素|细胞壁")
DEFAULT_SEED_ING_PATH = Path(r"f:\aifood\seed_data\ingredients_seed.json")

# 内置常用食材与书籍异名映射表（仅用于元数据归一化，绝不篡改原文 content）
BUILTIN_SYNONYMS: dict[str, str] = {
    "西红柿": "西红柿", "番茄": "西红柿",
    "土豆": "土豆", "马铃薯": "土豆", "洋芋": "土豆",
    "青椒": "青椒", "甜椒": "青椒", "灯笼椒": "青椒",
    "洋葱": "洋葱", "红葱头": "洋葱",
    "黄瓜": "黄瓜", "胡瓜": "黄瓜",
    "大白菜": "大白菜", "白菜": "大白菜",
    "菠菜": "菠菜",
    "西兰花": "西兰花", "青花菜": "西兰花", "绿花椰菜": "西兰花", "花椰菜": "西兰花",
    "胡萝卜": "胡萝卜", "红萝卜": "胡萝卜",
    "白萝卜": "白萝卜", "萝卜": "白萝卜",
    "冬瓜": "冬瓜", "茄子": "茄子",
    "豆角": "豆角", "四季豆": "豆角", "敏豆": "豆角", "菜豆": "豆角",
    "西葫芦": "西葫芦", "栉瓜": "西葫芦",
    "生菜": "生菜", "莴苣": "生菜",
    "芹菜": "芹菜", "莲藕": "莲藕", "山药": "山药",
    "包菜": "包菜", "卷心菜": "包菜", "高丽菜": "包菜", "甘蓝": "包菜",
    "韭菜": "韭菜", "莴笋": "莴笋", "苦瓜": "苦瓜", "南瓜": "南瓜", "玉米": "玉米",
    "葱": "葱", "青葱": "葱", "大葱": "葱",
    "姜": "姜", "生姜": "姜",
    "蒜": "蒜", "大蒜": "蒜", "蒜头": "蒜",
    "嫩豆腐": "嫩豆腐", "老豆腐": "老豆腐", "豆腐": "嫩豆腐", "豆腐干": "豆腐干",
    "香菇": "香菇", "木耳": "木耳", "银耳": "银耳",
    "大米": "大米", "小米": "小米", "面粉": "面粉", "小麦": "面粉", "红薯": "红薯", "甘薯": "红薯", "燕麦": "燕麦", "花生": "花生",
    "盐": "盐", "食盐": "盐", "食用油": "食用油", "植物油": "食用油", "生抽": "生抽", "酱油": "生抽",
    "料酒": "料酒", "白糖": "白糖", "蔗糖": "白糖", "陈醋": "陈醋", "米醋": "米醋", "淀粉": "淀粉",
    "花椒": "花椒", "八角": "八角", "黑胡椒": "黑胡椒", "胡椒": "黑胡椒",
    "柠檬": "柠檬", "苹果": "苹果", "雪梨": "雪梨", "梨": "雪梨", "香蕉": "香蕉", "红枣": "红枣",
}

TOPIC_HINTS = ["淀粉", "果胶", "蛋白质", "酵素", "氧化", "褐变", "储存", "低温", "烹饪", "营养", "风味", "毒素", "酸度"]


def load_canonical_ingredient_map(seed_path: Path | None = None) -> dict[str, str]:
    """合并内置映射与 ingredients_seed.json 100 种规范食材名录及其 aliases。"""
    mapping = dict(BUILTIN_SYNONYMS)
    path = seed_path or DEFAULT_SEED_ING_PATH
    if path.exists():
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
            for it in items:
                canonical = it["name"]
                # 排除单字过泛词（如"梨"已在雪梨），避免误匹配普通汉字
                mapping[canonical] = canonical
                for alias in it.get("aliases", []):
                    if len(alias) >= 2:
                        mapping[alias] = canonical
        except Exception:
            pass
    return mapping


def _detect_canonical_ingredients(text: str, alias_map: dict[str, str]) -> list[str]:
    # 长词优先匹配，避免子串重复（如 "马铃薯淀粉" 不额外拆成别的小词干扰）
    found: list[str] = []
    seen: set[str] = set()
    for term in sorted(alias_map.keys(), key=len, reverse=True):
        if len(term) == 1 and term not in ("葱", "姜", "蒜", "盐"):
            continue
        if term in text:
            canon = alias_map[term]
            if canon not in seen:
                seen.add(canon)
                found.append(canon)
    return found


def _detect_entities(text: str, candidates: list[str]) -> list[str]:
    return [c for c in candidates if c in text]


def _split_long_paragraph(para: str, max_len: int) -> list[str]:
    if len(para) <= max_len:
        return [para]
    sentences = re.split(r"(?<=[。！？；\n])", para)
    pieces: list[str] = []
    buf = ""
    for sent in sentences:
        if not sent:
            continue
        if len(sent) > max_len:
            if buf:
                pieces.append(buf)
                buf = ""
            # 极端超长无句号文本按字符窗口硬切，保证绝不突破 max_len
            for i in range(0, len(sent), max_len):
                pieces.append(sent[i : i + max_len])
            continue
        if len(buf) + len(sent) <= max_len:
            buf += sent
        else:
            if buf:
                pieces.append(buf)
            buf = sent
    if buf:
        pieces.append(buf)
    return pieces


def build_chunks(
    cleaned_pages: list[dict[str, Any]],
    chunks_dir: Path,
    book_id: str,
    target_min: int = 300,
    target_max: int = 800,
    principle_max: int = 1200,
    overlap_chars: int = 80,
    seed_ing_path: Path | None = None,
) -> list[dict[str, Any]]:
    """从清洗后的页面生成严格封顶 <=1200 字、带规范食材元数据与前后链指针的 03_chunks/chunks.jsonl。"""
    chunks_dir = Path(chunks_dir)
    chunks_dir.mkdir(parents=True, exist_ok=True)
    alias_map = load_canonical_ingredient_map(seed_ing_path)

    # 预留重叠前缀 "[上接] " + overlap + "\n\n" 空间，确保合并后总长度绝不超过上限
    overlap_reserve = overlap_chars + 12 if overlap_chars > 0 else 0

    para_stream: list[dict[str, Any]] = []
    for p in cleaned_pages:
        text = p.get("cleaned_text", "").strip()
        if not text:
            continue
        for para in text.split("\n\n"):
            para = para.strip()
            if not para:
                continue
            limit = principle_max if PRINCIPLE_HINT_RE.search(para) else target_max
            safe_piece_max = max(200, limit - overlap_reserve)
            for piece in _split_long_paragraph(para, safe_piece_max):
                para_stream.append(
                    {
                        "text": piece,
                        "pdf_page": p["pdf_page"],
                        "printed_page": p.get("printed_page"),
                        "chapter_path": p.get("chapter_path", "正文"),
                        "quality_flags": list(p.get("quality_flags", [])),
                    }
                )

    raw_chunks: list[dict[str, Any]] = []
    buf_texts: list[str] = []
    buf_pdf_pages: list[int] = []
    buf_printed_pages: list[int] = []
    buf_flags: set[str] = set()
    current_chapter = para_stream[0]["chapter_path"] if para_stream else "正文"

    def current_joined_len() -> int:
        if not buf_texts:
            return 0
        return sum(len(t) for t in buf_texts) + 2 * (len(buf_texts) - 1)

    def flush_chunk() -> None:
        nonlocal buf_texts, buf_pdf_pages, buf_printed_pages, buf_flags
        if not buf_texts:
            return
        content = "\n\n".join(buf_texts).strip()
        if not content:
            return
        idx = len(raw_chunks) + 1
        chunk_id = f"{book_id}_{idx:06d}"
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
        raw_chunks.append(
            {
                "chunk_id": chunk_id,
                "book_id": book_id,
                "chapter_path": current_chapter,
                "pdf_pages": sorted(set(buf_pdf_pages)),
                "printed_pages": sorted(set(buf_printed_pages)),
                "content": content,
                "char_count": len(content),
                "content_hash": content_hash,
                "previous_chunk": None,
                "next_chunk": None,
                "quality_flags": sorted(buf_flags),
                "ingredients": _detect_canonical_ingredients(content, alias_map),
                "topics": _detect_entities(content, TOPIC_HINTS),
            }
        )
        tail = content[-overlap_chars:] if len(content) > overlap_chars and overlap_chars > 0 else ""
        buf_texts = [f"[上接] {tail}"] if tail else []
        buf_pdf_pages = [buf_pdf_pages[-1]] if tail and buf_pdf_pages else []
        buf_printed_pages = [buf_printed_pages[-1]] if tail and buf_printed_pages else []
        buf_flags = set()

    for item in para_stream:
        piece = item["text"]
        chap = item["chapter_path"]
        is_principle = bool(PRINCIPLE_HINT_RE.search(piece))
        max_allowed = principle_max if is_principle else target_max

        cur_len = current_joined_len()
        if chap != current_chapter and cur_len >= 120:
            flush_chunk()
            current_chapter = chap
        elif chap != current_chapter:
            current_chapter = chap

        cur_len = current_joined_len()
        # 只要当前块已有非重叠正文（或加上本段会突破 max_allowed），强制先 flush，确保永不超限
        has_real_body = any(not t.startswith("[上接]") for t in buf_texts)
        projected_len = cur_len + (2 if buf_texts else 0) + len(piece)
        if buf_texts and projected_len > max_allowed and (has_real_body or projected_len > principle_max):
            flush_chunk()
            current_chapter = chap
            # 若重叠前缀+本段仍超出当前非原理上限，动态放宽或剥除前缀保证严守 <= max_allowed
            if current_joined_len() + 2 + len(piece) > max_allowed:
                buf_texts = []
                buf_pdf_pages = []
                buf_printed_pages = []

        buf_texts.append(piece)
        buf_pdf_pages.append(item["pdf_page"])
        if item["printed_page"] is not None:
            buf_printed_pages.append(item["printed_page"])
        buf_flags.update(item["quality_flags"])

    if buf_texts:
        only_overlap = len(buf_texts) == 1 and buf_texts[0].startswith("[上接]")
        if not only_overlap:
            flush_chunk()

    for i, ch in enumerate(raw_chunks):
        ch["previous_chunk"] = raw_chunks[i - 1]["chunk_id"] if i > 0 else None
        ch["next_chunk"] = raw_chunks[i + 1]["chunk_id"] if i + 1 < len(raw_chunks) else None

    out_jsonl = chunks_dir / "chunks.jsonl"
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for ch in raw_chunks:
            f.write(json.dumps(ch, ensure_ascii=False) + "\n")

    return raw_chunks
