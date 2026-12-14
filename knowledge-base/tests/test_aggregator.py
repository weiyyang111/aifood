"""测试 100 高频食材聚合、同义词映射、防误报反碰撞、去重、高风险三层分级与工作台产物。"""

from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

from kb.aggregator import IngredientMatcher, aggregate_100_ingredients, classify_high_risk_tier, load_canonical_ingredients
from kb.database import KnowledgeDatabase
from kb.schemas import EvidenceType, KnowledgeItemSchema, KnowledgeType, RiskLevel


def _make_item(
    *,
    item_type: KnowledgeType = KnowledgeType.INGREDIENT,
    title: str,
    ingredients: list[str],
    knowledge: str = "测试科学知识点描述。",
    evidence_text: str = "原文测试证据句子。",
    evidence_type: EvidenceType = EvidenceType.EXPLICIT,
    risk_level: RiskLevel = RiskLevel.NORMAL,
    source_book: str = "食物与厨艺：蔬果、香料、谷物",
    source_page: int = 83,
    source_chunk_id: str = "CHK_001",
) -> KnowledgeItemSchema:
    return KnowledgeItemSchema(
        type=item_type,
        title=title,
        ingredients=ingredients,
        aliases=[],
        knowledge=knowledge,
        scientific_mechanism="测试科学机制",
        source_book=source_book,
        source_page=source_page,
        source_chunk_id=source_chunk_id,
        evidence_text=evidence_text,
        evidence_type=evidence_type,
        risk_level=risk_level,
        commercial_publish=False,
    )


def test_synonym_mapping_anticollision_dedup_and_outputs(tmp_path: Path) -> None:
    db_path = tmp_path / "test_kb.db"
    db = KnowledgeDatabase(db_path)

    # 插入覆盖同义词、反碰撞、重复标题、高风险分级的样本
    samples = [
        # 1. 台版同义词命中：马铃薯 -> 土豆；带 P0 龙葵素关键词
        _make_item(
            item_type=KnowledgeType.PROBLEM,
            title="发芽马铃薯的龙葵素中毒风险",
            ingredients=["马铃薯"],
            knowledge="发芽与变绿部位含高浓度龙葵素（茄碱），普通烹煮难以破坏。",
            evidence_text="光照使马铃薯产生有毒生物碱龙葵素。",
            risk_level=RiskLevel.HIGH_RISK,
            source_page=88,
            source_chunk_id="CHK_010",
        ),
        # 2. 同食材同槽位重复标题去重：这条为 normal，应被上一条 high_risk 胜出替代
        _make_item(
            item_type=KnowledgeType.PROBLEM,
            title="发芽马铃薯的龙葵素中毒风险！",
            ingredients=["土豆"],
            knowledge="较低完整度重复描述",
            evidence_text="短证据",
            risk_level=RiskLevel.NORMAL,
            source_page=89,
            source_chunk_id="CHK_011",
        ),
        # 3. 同义词：牛乳 -> 牛奶；蛋白 -> 鸡蛋；夏南瓜 -> 西葫芦；白木耳 -> 银耳；奶油 -> 黄油
        _make_item(
            title="牛乳酪蛋白与乳清加热反应",
            ingredients=["牛乳"],
            source_book="食物与厨艺：奶、蛋、肉、鱼",
            source_chunk_id="CHK_020",
        ),
        _make_item(
            title="蛋白打发泡沫稳定性",
            ingredients=["蛋白"],
            source_book="食物与厨艺：奶、蛋、肉、鱼",
            source_chunk_id="CHK_021",
        ),
        _make_item(
            title="夏南瓜水分与软化温度",
            ingredients=["夏南瓜"],
            source_chunk_id="CHK_022",
        ),
        _make_item(
            title="白木耳胶质煮制",
            ingredients=["白木耳"],
            source_chunk_id="CHK_023",
        ),
        _make_item(
            title="奶油焦化美拉德香气",
            ingredients=["奶油"],
            source_book="食物与厨艺：面食、酱料、甜点、饮料",
            source_chunk_id="CHK_024",
        ),
        # 4. 反碰撞验证：以下均不应误匹配到 带鱼 / 葱 / 粉丝 / 红枣 / 盐 / 苹果 / 雪梨 / 木耳 / 郫县豆瓣酱
        _make_item(title="热带鱼肌肉组织特性", ingredients=["热带鱼"], source_chunk_id="CHK_030"),
        _make_item(title="洋葱切丝催泪硫化物", ingredients=["洋葱"], source_chunk_id="CHK_031"),
        _make_item(title="含淀粉丝绒浓酱做法", ingredients=["含淀粉丝绒浓酱"], source_chunk_id="CHK_032"),
        _make_item(title="海枣风味物质", ingredients=["海枣"], source_chunk_id="CHK_033"),
        _make_item(
            title="亚硝酸盐与腌肉发色及抗癌机制讨论",
            ingredients=["亚硝酸盐"],
            knowledge="高剂量亚硝酸盐与健康风险讨论。",
            risk_level=RiskLevel.HIGH_RISK,
            source_chunk_id="CHK_034",
        ),
        _make_item(title="苹果酸调节果酱酸度", ingredients=["苹果酸"], source_chunk_id="CHK_035"),
        _make_item(title="凤梨蛋白酶嫩肉", ingredients=["凤梨", "酪梨"], source_chunk_id="CHK_036"),
        _make_item(title="豆瓣菜叶片营养", ingredients=["豆瓣菜"], source_chunk_id="CHK_037"),
        # 5. P1 营养宣称 & P2 一般 high_risk
        _make_item(
            item_type=KnowledgeType.PRINCIPLE,
            title="深色蔬菜抗氧化物预防癌症潜力",
            ingredients=["菠菜"],
            knowledge="抗氧化分子有助于预防慢性心血管疾病与癌症风险。",
            risk_level=RiskLevel.HIGH_RISK,
            source_chunk_id="CHK_040",
        ),
        _make_item(
            item_type=KnowledgeType.COOKING,
            title="鸡胸肉低温慢煮推测曲线",
            ingredients=["鸡胸肉"],
            knowledge="按经验推测低温水浴耗时差异。",
            evidence_type=EvidenceType.DERIVED,
            risk_level=RiskLevel.HIGH_RISK,
            source_chunk_id="CHK_041",
        ),
        # 6. editorial_example 应当被过滤
        _make_item(
            title="示范样例条目",
            ingredients=["带鱼"],
            evidence_type=EvidenceType.EDITORIAL_EXAMPLE,
            source_chunk_id="CHK_DEMO",
        ),
    ]
    for idx, it in enumerate(samples, 1):
        db.insert_knowledge_item(it, item_uid=f"TEST_UID_{idx:03d}")

    review_dir = tmp_path / "07_review"
    exports_dir = tmp_path / "08_exports"
    res = aggregate_100_ingredients(db_path, review_dir, exports_dir)

    assert res["source_items_scanned"] == len(samples) - 1  # 已排除 editorial_example
    dossier = json.loads(Path(res["outputs"]["dossier_json"]).read_text(encoding="utf-8"))
    ings = dossier["ingredients"]
    assert len(ings) == 100

    # 同义词正向验证
    assert ings["土豆"]["stats"]["total_items"] == 1  # 去重后仅保留 high_risk 那 1 条
    assert ings["土豆"]["slots"]["problems_and_safety"][0]["review_priority"] == "P0_食安红线"
    assert ings["牛奶"]["stats"]["total_items"] == 1
    assert ings["鸡蛋"]["stats"]["total_items"] == 1
    assert ings["西葫芦"]["stats"]["total_items"] == 1
    assert ings["银耳"]["stats"]["total_items"] == 1
    assert ings["黄油"]["stats"]["total_items"] == 1

    # 反碰撞验证（未命中任何误报）
    assert ings["带鱼"]["stats"]["total_items"] == 0
    assert ings["葱"]["stats"]["total_items"] == 0
    assert ings["粉丝"]["stats"]["total_items"] == 0
    assert ings["红枣"]["stats"]["total_items"] == 0
    assert ings["盐"]["stats"]["total_items"] == 0
    assert ings["苹果"]["stats"]["total_items"] == 0
    assert ings["雪梨"]["stats"]["total_items"] == 0
    assert ings["木耳"]["stats"]["total_items"] == 0  # 白木耳只进银耳，不进木耳
    assert ings["郫县豆瓣酱"]["stats"]["total_items"] == 0

    # 版权发布门控全部为 False
    assert dossier["metadata"]["commercial_publish_enabled_count"] == 0
    for cname, cdata in ings.items():
        for slist in cdata["slots"].values():
            for item in slist:
                assert item["commercial_publish"] is False

    # 高风险三层分级验证
    assert classify_high_risk_tier(
        {"risk_level": "high_risk", "title": "生鸡肉沙门氏菌风险", "knowledge": "", "scientific_mechanism": "", "evidence_text": ""}
    ) == "P0_食安红线"
    assert classify_high_risk_tier(
        {"risk_level": "high_risk", "title": "花青素抗氧化与心血管健康", "knowledge": "有助于预防疾病", "scientific_mechanism": "", "evidence_text": ""}
    ) == "P1_营养健康宣称核查"
    assert classify_high_risk_tier(
        {"risk_level": "high_risk", "title": "风味挥发比例推算", "knowledge": "仅作工艺参考", "scientific_mechanism": "", "evidence_text": ""}
    ) == "P2_证据与参数待核对"

    # 4 份输出与 Excel 5-Sheet 校验
    for p in res["outputs"].values():
        assert Path(p).exists()
    wb = load_workbook(res["outputs"]["review_workbench_xlsx"])
    assert wb.sheetnames == [
        "01_100食材覆盖总览",
        "02_高风险食安优先审核队列",
        "03_16首页高频食材精选",
        "04_跨卷十大核心科学原理",
        "05_待补齐中式食材清单",
    ]
    assert wb["01_100食材覆盖总览"].max_row == 101

    # 校验 100 食材全部合法同义词均不会被自身反碰撞词误屏蔽
    canon_items = load_canonical_ingredients()
    matcher = IngredientMatcher(canon_items)
    for item in canon_items:
        for syn in item["synonyms"]:
            assert not matcher._has_collision(syn, item["name"]), f"Self-blocked: {item['name']} -> {syn}"
