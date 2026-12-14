"""测试 28 种中式稀疏/缺失规范食材补充库的构建、治理门控、幂等入库及与聚合器的联调效果。"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from kb.aggregator import CN_SUPPLEMENT_SOURCE, aggregate_100_ingredients
from kb.cn_supplement import TARGET_28_INGREDIENTS, build_cn_supplement_items, import_cn_supplement
from kb.schemas import ReviewStatus, RightsStatus, RiskLevel


def test_build_cn_supplement_items_completeness_and_governance() -> None:
    items = build_cn_supplement_items()
    assert len(items) == 168

    per_ing = Counter(it.ingredients[0] for it in items)
    assert set(per_ing.keys()) == set(TARGET_28_INGREDIENTS)
    assert all(cnt == 6 for cnt in per_ing.values())

    high_risk_cnt = 0
    combined_text = []
    for it in items:
        assert it.rights_status == RightsStatus.ORIGINAL
        assert it.review_status == ReviewStatus.PENDING
        assert it.commercial_publish is False
        assert it.source_book == CN_SUPPLEMENT_SOURCE
        if it.risk_level == RiskLevel.HIGH_RISK:
            high_risk_cnt += 1
        combined_text.append(f"{it.title} {it.knowledge}")

    assert high_risk_cnt >= 25
    blob = "\n".join(combined_text)
    for kw in ("米酵菌酸", "华支睾吸虫", "黄曲霉毒素", "中心温度", "草酸钙针晶"):
        assert kw in blob


def test_import_cn_supplement_idempotent_and_aggregation_bridge(tmp_path: Path) -> None:
    db_path = tmp_path / "supp_test.db"
    structured_dir = tmp_path / "04_structured"
    review_dir = tmp_path / "07_review"
    exports_dir = tmp_path / "08_exports"

    res1 = import_cn_supplement(db_path, structured_dir, review_dir)
    assert res1["total_items_built"] == 168
    assert res1["ingredients_covered"] == 28
    assert res1["inserted_count"] == 168
    assert res1["skipped_existing_count"] == 0
    assert Path(res1["outputs"]["jsonl"]).exists()
    assert Path(res1["outputs"]["report_md"]).exists()

    jsonl_lines = Path(res1["outputs"]["jsonl"]).read_text(encoding="utf-8").splitlines()
    assert len(jsonl_lines) == 168

    # 二次幂等校验
    res2 = import_cn_supplement(db_path, structured_dir, review_dir)
    assert res2["inserted_count"] == 0
    assert res2["skipped_existing_count"] == 168

    # 与 100 食材聚合器联调校验：全部 28 种中式食材命中数均 >= 6，且不再落入缺口清单
    agg = aggregate_100_ingredients(db_path, review_dir, exports_dir)
    dossier = json.loads(Path(agg["outputs"]["dossier_json"]).read_text(encoding="utf-8"))
    ings = dossier["ingredients"]
    for name in TARGET_28_INGREDIENTS:
        assert ings[name]["stats"]["total_items"] >= 6
        assert ings[name]["stats"]["by_volume"][CN_SUPPLEMENT_SOURCE] == 6

    sparse_names = {sp["name"] for sp in dossier["missing_or_sparse_ingredients"]}
    assert not (sparse_names & set(TARGET_28_INGREDIENTS))
