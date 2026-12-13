"""Streamlit 知识人工审核台（左原文与页码 / 右结构化表单 / 修改、通过、拒绝、重提 + 审核历史）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

KB_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = KB_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from kb.config import KBConfig
from kb.database import KnowledgeDatabase
from kb.schemas import ReviewStatus, RightsStatus, RiskLevel


st.set_page_config(page_title="科学食研室 · 知识审核台", layout="wide")
cfg = KBConfig.from_env(KB_ROOT)
db = KnowledgeDatabase(cfg.db_path)

st.title("食品科学知识库 · 人工审核台")
st.caption(f"数据库：`{cfg.db_path}` | 商业发布门禁：仅 `rights_status` 为 `licensed`/`original` 且 `review_status=approved` 才允许商业上线")

col_f1, col_f2 = st.columns([1, 2])
with col_f1:
    status_filter = st.selectbox("按审核状态筛选", ["all", "pending", "approved", "rejected", "reextract"], index=0)
with col_f2:
    reviewer_name = st.text_input("审核人标识", value="yang_admin")

items = db.list_knowledge_items(None if status_filter == "all" else status_filter)
if not items:
    st.info("当前筛选条件下暂无待审知识条目。请先运行 `scripts/run_phase1.ps1` 或批量抽取任务。")
    st.stop()

options = {f"[{it['id']}] ({it['review_status']} | {it['type']}) {it['title']}": it for it in items}
selected_label = st.selectbox("选择一条知识条目进行核验", list(options.keys()))
item = options[selected_label]
chunk = db.get_chunk(item["source_chunk_id"])

left_col, right_col = st.columns([1, 1], gap="large")

with left_col:
    st.subheader("来源原文与溯源核对")
    st.markdown(
        f"- **来源书籍**：{item['source_book'] or '-'}\n"
        f"- **来源页码**：第 `{item['source_page'] or '未知'}` 页\n"
        f"- **Chunk ID**：`{item['source_chunk_id']}`\n"
        f"- **证据类型**：`{item['evidence_type']}`"
    )
    if chunk:
        flags = json.loads(chunk.get("quality_flags_json") or "[]")
        pdf_pages = json.loads(chunk.get("pdf_pages_json") or "[]")
        printed_pages = json.loads(chunk.get("printed_pages_json") or "[]")
        st.caption(f"PDF页: {pdf_pages} | 印刷页: {printed_pages} | 质量标记: {flags or ['clean']}")
        st.text_area("对应语义块原文", value=chunk["content"], height=360, disabled=True)
    else:
        st.warning("未在 chunks 表中找到对应原文块。")

    st.text_area("AI / 编辑引用原文证据片段 (`evidence_text`)", value=item["evidence_text"], height=120, disabled=True)

with right_col:
    st.subheader("结构化知识与版权治理编辑")
    new_title = st.text_input("标题 (`title`)", value=item["title"])
    new_knowledge = st.text_area("核心知识 (`knowledge`)", value=item["knowledge"], height=120)
    new_mech = st.text_area("科学机制 (`scientific_mechanism`)", value=item["scientific_mechanism"] or "", height=80)
    new_ings = st.text_input("关联食材（逗号分隔）", value=", ".join(json.loads(item["ingredients_json"] or "[]")))
    new_conds = st.text_input("适用条件（分号分隔）", value="; ".join(json.loads(item["conditions_json"] or "[]")))

    c1, c2, c3 = st.columns(3)
    with c1:
        risk_opts = [r.value for r in RiskLevel]
        new_risk = st.selectbox("风险等级", risk_opts, index=risk_opts.index(item["risk_level"]))
    with c2:
        rights_opts = [r.value for r in RightsStatus]
        new_rights = st.selectbox("版权授权状态", rights_opts, index=rights_opts.index(item["rights_status"]))
    with c3:
        new_comm = st.checkbox("允许商业发布", value=bool(item["commercial_publish"]))

    comment = st.text_input("审核备注", placeholder="填写修改原因、拒绝理由或复核依据...")

    updated_payload = {
        "title": new_title.strip(),
        "knowledge": new_knowledge.strip(),
        "scientific_mechanism": new_mech.strip() or None,
        "ingredients_json": json.dumps([s.strip() for s in new_ings.split(",") if s.strip()], ensure_ascii=False),
        "conditions_json": json.dumps([s.strip() for s in new_conds.split(";") if s.strip()], ensure_ascii=False),
        "risk_level": new_risk,
        "rights_status": new_rights,
        "commercial_publish": 1 if new_comm else 0,
    }

    b1, b2, b3, b4 = st.columns(4)
    if b1.button("保存修改", use_container_width=True):
        db.review_knowledge_item(
            item["id"],
            action="edit",
            new_status=ReviewStatus(item["review_status"]),
            reviewer=reviewer_name,
            comment=comment or "编辑保存",
            updated_fields=updated_payload,
        )
        st.success("已保存修改并记录历史。")
        st.rerun()
    if b2.button("通过", type="primary", use_container_width=True):
        db.review_knowledge_item(
            item["id"],
            action="approve",
            new_status=ReviewStatus.APPROVED,
            reviewer=reviewer_name,
            comment=comment or "人工复核通过",
            updated_fields=updated_payload,
        )
        st.success("已审核通过。")
        st.rerun()
    if b3.button("拒绝", use_container_width=True):
        db.review_knowledge_item(
            item["id"],
            action="reject",
            new_status=ReviewStatus.REJECTED,
            reviewer=reviewer_name,
            comment=comment or "不符合规范拒绝",
            updated_fields=updated_payload,
        )
        st.warning("已标记拒绝。")
        st.rerun()
    if b4.button("重新提取", use_container_width=True):
        db.review_knowledge_item(
            item["id"],
            action="reextract",
            new_status=ReviewStatus.REEXTRACT,
            reviewer=reviewer_name,
            comment=comment or "标记需重新抽取",
            updated_fields=updated_payload,
        )
        st.info("已标记重新提取。")
        st.rerun()

st.divider()
st.subheader("审核历史记录 (`review_records`)")
history = db.get_review_history(item["id"])
if history:
    st.dataframe(
        [
            {
                "记录ID": h["id"],
                "操作": h["action"],
                "原状态": h["previous_status"],
                "新状态": h["new_status"],
                "审核人": h["reviewer"],
                "备注": h["comment"],
                "时间": h["created_at"],
            }
            for h in history
        ],
        use_container_width=True,
    )
else:
    st.caption("该条目尚无审核操作记录。")
