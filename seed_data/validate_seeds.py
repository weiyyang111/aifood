#!/usr/bin/env python3
r"""
「食知方」首期 MVP 知识库种子数据自动化校验与巡检脚本（零外部依赖）
===================================================================
校验内容：
  1. 文件存在性、合法 JSON、严禁残留 `_tmp_*` 临时文件
  2. 数量目标：100 食材 / 200 菜谱 / 300 搭配 / 80 替代 / 50 科学卡片 / 15 调味配方
  3. 第四章 PostgreSQL DDL 枚举值、数值范围与 VARCHAR 长度约束
  4. 跨表引用完整性（菜谱食材、搭配双方、替代原/目标食材、科普关联食材/菜谱 100% 闭合）
  5. 菜谱步骤 `step_no` 连续性、`duration_min` 之和与 `prep_time_min + cook_time_min` 一致性
  6. 菜谱 `allergen_tags` 与食材库 `allergen_tag` 聚合 100% 一致性
  7. 搭配无序对 `(A, B)` 零重复
  8. 食安门禁红线：`safety_level == 'food_safety_critical'` 必须处于 `review_status == 'draft'`
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


SEED_DIR = Path(__file__).resolve().parent

VALID_ING_CATEGORIES = {
    "vegetable", "meat", "seafood", "egg_dairy", "soy",
    "mushroom", "staple", "seasoning", "fruit",
}
VALID_DISH_ROLES = {"meat_main", "veg_side", "soup", "staple", "cold_dish"}
VALID_STEP_RESOURCES = {"prep", "stove", "rice_cooker", "steamer"}
VALID_RI_ROLES = {"main", "sub", "seasoning"}
VALID_SYNERGY_TYPES = {"flavor", "texture", "nutrition", "color", "caution"}
VALID_LIBRARY_TYPES = {
    "cooking_science", "pairing_science", "ingredient_science",
    "kitchen_myth", "storage_safety", "kitchen_lab",
}
VALID_SAFETY_LEVELS = {"normal", "food_safety_critical"}
VALID_FORMULA_CATEGORIES = {"sauce", "marinade", "steamed_egg"}
VALID_REVIEW_STATUS = {"draft", "approved", "archived"}

EXPECTED_COUNTS = {
    "ingredients_seed.json": 100,
    "recipes_seed.json": 200,
    "pairings_seed.json": 300,
    "substitutions_seed.json": 80,
    "science_articles_seed.json": 50,
    "seasoning_formulas_seed.json": 15,
}


def load_json(name: str) -> list[dict]:
    path = SEED_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"缺少种子文件: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{name} 顶层必须是 JSON 数组")
    return data


def validate() -> int:
    errors: list[str] = []

    # 0. 检查无临时文件残留
    leftover_tmps = sorted(p.name for p in SEED_DIR.glob("_tmp_*"))
    if leftover_tmps:
        errors.append(f"存在未清理临时文件: {leftover_tmps}")

    # 1. 加载与数量检查
    datasets: dict[str, list[dict]] = {}
    for fname, expected in EXPECTED_COUNTS.items():
        try:
            rows = load_json(fname)
            datasets[fname] = rows
            if len(rows) != expected:
                errors.append(f"{fname} 数量不符: 期望 {expected}, 实际 {len(rows)}")
        except Exception as exc:
            errors.append(f"加载 {fname} 失败: {exc}")

    if len(datasets) != len(EXPECTED_COUNTS):
        for err in errors:
            print(f"[ERROR] {err}")
        return 1

    # 2. 校验 ingredients_seed.json
    ingredients = datasets["ingredients_seed.json"]
    ing_by_name: dict[str, dict] = {}
    for idx, ing in enumerate(ingredients):
        name = ing.get("name", "")
        if not name or len(name) > 64:
            errors.append(f"ingredients[{idx}] name 非法或超 64 字符: {name!r}")
        if name in ing_by_name:
            errors.append(f"ingredients 存在重复名称: {name}")
        ing_by_name[name] = ing

        if len(ing.get("pinyin_abbr") or "") > 32:
            errors.append(f"ingredients[{name}] pinyin_abbr 超 32 字符")
        if ing.get("category") not in VALID_ING_CATEGORIES:
            errors.append(f"ingredients[{name}] category 非法: {ing.get('category')}")
        if ing.get("review_status") not in VALID_REVIEW_STATUS:
            errors.append(f"ingredients[{name}] review_status 非法: {ing.get('review_status')}")
        sg = ing.get("storage_guide")
        if not isinstance(sg, dict) or not all(k in sg for k in ("room_days", "fridge_days", "freezer_days", "tips")):
            errors.append(f"ingredients[{name}] storage_guide 缺少必要字段")
        for field in ("characteristics", "selection_tips", "prep_guide", "cooking_science", "common_pitfalls"):
            if not (ing.get(field) or "").strip():
                errors.append(f"ingredients[{name}] 缺少维度文案: {field}")

    # 3. 校验 recipes_seed.json
    recipes = datasets["recipes_seed.json"]
    recipe_titles: set[str] = set()
    for idx, r in enumerate(recipes):
        title = r.get("title", "")
        if not title or len(title) > 100:
            errors.append(f"recipes[{idx}] title 非法或超 100 字符: {title!r}")
        if title in recipe_titles:
            errors.append(f"recipes 存在重复菜名: {title}")
        recipe_titles.add(title)

        if r.get("dish_role") not in VALID_DISH_ROLES:
            errors.append(f"recipes[{title}] dish_role 非法: {r.get('dish_role')}")
        if not (1 <= int(r.get("base_servings", 0)) <= 8):
            errors.append(f"recipes[{title}] base_servings 超出 1~8")
        if not (1 <= int(r.get("difficulty", 0)) <= 5):
            errors.append(f"recipes[{title}] difficulty 超出 1~5")
        if not (0 <= int(r.get("spice_level", -1)) <= 3):
            errors.append(f"recipes[{title}] spice_level 超出 0~3")
        if r.get("review_status") not in VALID_REVIEW_STATUS:
            errors.append(f"recipes[{title}] review_status 非法")

        # 食材引用 + 过敏原一致性
        expected_allergens: set[str] = set()
        r_ings = r.get("ingredients", [])
        if not r_ings:
            errors.append(f"recipes[{title}] ingredients 为空")
        for ri in r_ings:
            iname = ri.get("name")
            if iname not in ing_by_name:
                errors.append(f"recipes[{title}] 引用了未建档食材: {iname!r}")
            else:
                tag = ing_by_name[iname].get("allergen_tag")
                if tag:
                    expected_allergens.add(tag)
            if ri.get("role") not in VALID_RI_ROLES:
                errors.append(f"recipes[{title}] 食材 {iname} role 非法: {ri.get('role')}")

        actual_allergens = set(r.get("allergen_tags", []))
        if actual_allergens != expected_allergens:
            errors.append(
                f"recipes[{title}] allergen_tags 不一致: 声明={sorted(actual_allergens)}, 推导={sorted(expected_allergens)}"
            )

        # 步骤与耗时一致性
        steps = r.get("steps_json", [])
        if not steps:
            errors.append(f"recipes[{title}] steps_json 为空")
        step_sum = 0
        for s_idx, step in enumerate(steps, start=1):
            if step.get("step_no") != s_idx:
                errors.append(f"recipes[{title}] step_no 不连续: 期望 {s_idx}, 实际 {step.get('step_no')}")
            if step.get("resource_type") not in VALID_STEP_RESOURCES:
                errors.append(f"recipes[{title}] step {s_idx} resource_type 非法: {step.get('resource_type')}")
            dur = int(step.get("duration_min", 0))
            if dur <= 0:
                errors.append(f"recipes[{title}] step {s_idx} duration_min 须 > 0")
            step_sum += dur

        total_declared = int(r.get("prep_time_min", 0)) + int(r.get("cook_time_min", 0))
        if abs(step_sum - total_declared) > 0:
            errors.append(
                f"recipes[{title}] 耗时不一致: steps_sum={step_sum} vs prep+cook={total_declared}"
            )

    # 4. 校验 pairings_seed.json
    pairings = datasets["pairings_seed.json"]
    seen_pairs: set[tuple[str, str]] = set()
    for idx, p in enumerate(pairings):
        a = p.get("ingredient_a", "")
        b = p.get("ingredient_b", "")
        if a not in ing_by_name:
            errors.append(f"pairings[{idx}] ingredient_a 不在食材库: {a!r}")
        if b not in ing_by_name:
            errors.append(f"pairings[{idx}] ingredient_b 不在食材库: {b!r}")
        if a == b:
            errors.append(f"pairings[{idx}] 自配对: {a}")
        key = tuple(sorted((a, b)))
        if key in seen_pairs:
            errors.append(f"pairings[{idx}] 存在重复无序食材对: {key}")
        seen_pairs.add(key)
        if not (1 <= int(p.get("pairing_score", 0)) <= 100):
            errors.append(f"pairings[{idx}] pairing_score 超出 1~100")
        if p.get("synergy_type") not in VALID_SYNERGY_TYPES:
            errors.append(f"pairings[{idx}] synergy_type 非法: {p.get('synergy_type')}")
        if p.get("review_status") not in VALID_REVIEW_STATUS:
            errors.append(f"pairings[{idx}] review_status 非法")

    # 5. 校验 substitutions_seed.json
    subs = datasets["substitutions_seed.json"]
    for idx, s in enumerate(subs):
        orig = s.get("original_ingredient", "")
        sub_ing = s.get("substitute_ingredient")
        fallback = s.get("substitute_name_fallback")
        if orig not in ing_by_name:
            errors.append(f"substitutions[{idx}] original_ingredient 不在食材库: {orig!r}")
        if sub_ing is not None and sub_ing not in ing_by_name:
            errors.append(f"substitutions[{idx}] substitute_ingredient 不在食材库: {sub_ing!r}")
        if sub_ing is None and not (fallback or "").strip():
            errors.append(f"substitutions[{idx}] substitute_ingredient 与 fallback 不可同时为空")
        if sub_ing == orig:
            errors.append(f"substitutions[{idx}] 原食材与替代食材相同: {orig}")

    # 6. 校验 science_articles_seed.json
    articles = datasets["science_articles_seed.json"]
    art_titles: set[str] = set()
    for idx, art in enumerate(articles):
        t = art.get("title", "")
        if not t or len(t) > 120:
            errors.append(f"science_articles[{idx}] title 非法或超 120 字符: {t!r}")
        if t in art_titles:
            errors.append(f"science_articles 重复标题: {t}")
        art_titles.add(t)

        if art.get("library_type") not in VALID_LIBRARY_TYPES:
            errors.append(f"science_articles[{t}] library_type 非法: {art.get('library_type')}")
        if len(art.get("one_line_conclusion") or "") > 200:
            errors.append(f"science_articles[{t}] one_line_conclusion 超 200 字符")
        if art.get("safety_level") not in VALID_SAFETY_LEVELS:
            errors.append(f"science_articles[{t}] safety_level 非法")
        if art.get("review_status") not in VALID_REVIEW_STATUS:
            errors.append(f"science_articles[{t}] review_status 非法")
        if art.get("safety_level") == "food_safety_critical" and art.get("review_status") != "draft":
            errors.append(f"science_articles[{t}] 违反食安门禁: food_safety_critical 必须为 draft 状态")

        for ri in art.get("related_ingredients", []):
            if ri not in ing_by_name:
                errors.append(f"science_articles[{t}] 引用未建档食材: {ri!r}")
        for rr in art.get("related_recipes", []):
            if rr not in recipe_titles:
                errors.append(f"science_articles[{t}] 引用未建档菜谱: {rr!r}")

    # 7. 校验 seasoning_formulas_seed.json
    formulas = datasets["seasoning_formulas_seed.json"]
    codes: set[str] = set()
    for idx, fm in enumerate(formulas):
        code = fm.get("formula_code", "")
        if not code or len(code) > 32:
            errors.append(f"formulas[{idx}] formula_code 非法或超 32 字符: {code!r}")
        if code in codes:
            errors.append(f"formulas 重复 formula_code: {code}")
        codes.add(code)
        if fm.get("category") not in VALID_FORMULA_CATEGORIES:
            errors.append(f"formulas[{code}] category 非法: {fm.get('category')}")
        if fm.get("review_status") not in VALID_REVIEW_STATUS:
            errors.append(f"formulas[{code}] review_status 非法")
        if not fm.get("items_json"):
            errors.append(f"formulas[{code}] items_json 为空")

    if errors:
        print(f"=== 校验失败，共 {len(errors)} 处错误 ===")
        for e in errors[:50]:
            print(f"  [FAIL] {e}")
        return 1

    print("=== ALL CHECKS PASSED ===")
    print(f"1. ingredients_seed.json      : {len(ingredients)} 条 | 分类={dict(Counter(x['category'] for x in ingredients))}")
    print(f"2. recipes_seed.json          : {len(recipes)} 条 | 角色={dict(Counter(x['dish_role'] for x in recipes))}")
    print(f"3. pairings_seed.json         : {len(pairings)} 条 | 类型={dict(Counter(x['synergy_type'] for x in pairings))}")
    print(f"4. substitutions_seed.json    : {len(subs)} 条 | 全部跨表闭合")
    print(f"5. science_articles_seed.json : {len(articles)} 条 | 分类={dict(Counter(x['library_type'] for x in articles))}")
    print(f"   - food_safety_critical(draft): {sum(1 for a in articles if a['safety_level'] == 'food_safety_critical')} 条")
    print(f"6. seasoning_formulas_seed.json: {len(formulas)} 条 | 分类={dict(Counter(x['category'] for x in formulas))}")
    return 0


if __name__ == "__main__":
    sys.exit(validate())
