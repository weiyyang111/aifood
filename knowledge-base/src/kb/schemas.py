"""Pydantic v2 八类结构化知识 Schema 与第十章商业版权治理字段。"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class KnowledgeType(str, Enum):
    INGREDIENT = "ingredient"
    FLAVOR = "flavor"
    PAIRING = "pairing"
    COOKING = "cooking"
    PROCESSING = "processing"
    STORAGE = "storage"
    PROBLEM = "problem"
    PRINCIPLE = "principle"


class EvidenceType(str, Enum):
    EXPLICIT = "explicit"
    DERIVED = "derived"
    RECIPE_VERIFIED = "recipe_verified"
    AI_CREATIVE = "ai_creative"
    EDITORIAL_EXAMPLE = "editorial_example"


class RightsStatus(str, Enum):
    UNVERIFIED = "unverified"
    INTERNAL_ONLY = "internal_only"
    LICENSED = "licensed"
    ORIGINAL = "original"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REEXTRACT = "reextract"


class RiskLevel(str, Enum):
    NORMAL = "normal"
    HIGH_RISK = "high_risk"


class KnowledgeItemSchema(BaseModel):
    type: KnowledgeType
    title: str = Field(..., min_length=1, max_length=200)
    ingredients: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    knowledge: str = Field(..., min_length=1)
    scientific_mechanism: Optional[str] = None
    operation_steps: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    temperature: Optional[str] = None
    duration: Optional[str] = None
    related_ingredients: list[str] = Field(default_factory=list)
    related_principles: list[str] = Field(default_factory=list)
    user_questions: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)

    # 来源追溯与商业版权治理字段（第七章 & 第十章）
    source_book: str = ""
    source_page: Optional[int] = None
    source_chunk_id: str = Field(..., min_length=1)
    evidence_text: str = Field(default="")
    evidence_type: EvidenceType = EvidenceType.EXPLICIT
    risk_level: RiskLevel = RiskLevel.NORMAL
    rights_status: RightsStatus = RightsStatus.UNVERIFIED
    review_status: ReviewStatus = ReviewStatus.PENDING
    commercial_publish: bool = False

    @field_validator("commercial_publish")
    @classmethod
    def check_commercial_publish_gate(cls, v: bool, info) -> bool:
        """只有版权状态为 licensed/original 且审核通过才允许开放商业发布。"""
        if v:
            rights = info.data.get("rights_status", RightsStatus.UNVERIFIED)
            review = info.data.get("review_status", ReviewStatus.PENDING)
            if rights not in (RightsStatus.LICENSED, RightsStatus.ORIGINAL) or review != ReviewStatus.APPROVED:
                raise ValueError("commercial_publish=True 仅在 rights_status 为 licensed/original 且 review_status=approved 时允许")
        return v
