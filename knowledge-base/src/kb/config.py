"""全局路径、环境变量与运行时配置（全面支持 UTF-8 与 Windows 中文路径）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_KB_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TEXT_PDF = DEFAULT_KB_ROOT / "source_text" / "食物与厨艺-蔬果香料谷物-EPUB文本版.pdf"


@dataclass
class KBConfig:
    kb_root: Path = field(default_factory=lambda: DEFAULT_KB_ROOT)
    primary_pdf_path: Path = Path(r"f:\aifood\食物与厨艺-蔬果香料谷物-可搜索版-原版可搜索.pdf")
    text_pdf_path: Path = field(default_factory=lambda: DEFAULT_TEXT_PDF)
    book_id: str = "MCG_VEG_001"
    book_title: str = "食物与厨艺：蔬果、香料、谷物"

    # LLM 配置（Phase 1 默认关闭，绝不发起外部调用）
    llm_enabled: bool = False
    llm_api_base: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_api_key_env: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_reasoning_effort: str = ""
    llm_max_concurrency: int = 4
    llm_max_retries: int = 3
    llm_timeout_sec: float = 30.0
    llm_input_cost_per_1k_usd: float = 0.00015
    llm_output_cost_per_1k_usd: float = 0.00060
    llm_daily_budget_usd: float = 5.00

    @classmethod
    def from_env(cls, kb_root: Path | None = None) -> "KBConfig":
        root = Path(kb_root) if kb_root else Path(os.getenv("KB_ROOT", str(DEFAULT_KB_ROOT)))
        env_file = root / ".env"
        if env_file.exists():
            load_dotenv(env_file, override=False)

        key_env_name = os.getenv("LLM_API_KEY_ENV", "").strip()
        resolved_key = os.getenv("LLM_API_KEY", "").strip()
        if not resolved_key and key_env_name:
            resolved_key = os.getenv(key_env_name, "").strip()

        return cls(
            kb_root=root,
            primary_pdf_path=Path(os.getenv("PRIMARY_PDF_PATH", str(cls.primary_pdf_path))),
            text_pdf_path=Path(os.getenv("TEXT_PDF_PATH", str(DEFAULT_TEXT_PDF))),
            book_id=os.getenv("BOOK_ID", cls.book_id),
            book_title=os.getenv("BOOK_TITLE", cls.book_title),
            llm_enabled=os.getenv("LLM_ENABLED", "false").lower() == "true",
            llm_api_base=os.getenv("LLM_API_BASE", cls.llm_api_base),
            llm_api_key=resolved_key,
            llm_api_key_env=key_env_name,
            llm_model=os.getenv("LLM_MODEL", cls.llm_model),
            llm_reasoning_effort=os.getenv("LLM_REASONING_EFFORT", cls.llm_reasoning_effort).strip(),
            llm_max_concurrency=int(os.getenv("LLM_MAX_CONCURRENCY", str(cls.llm_max_concurrency))),
            llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", str(cls.llm_max_retries))),
            llm_timeout_sec=float(os.getenv("LLM_TIMEOUT_SEC", str(cls.llm_timeout_sec))),
            llm_input_cost_per_1k_usd=float(
                os.getenv("LLM_INPUT_COST_PER_1K_USD", str(cls.llm_input_cost_per_1k_usd))
            ),
            llm_output_cost_per_1k_usd=float(
                os.getenv("LLM_OUTPUT_COST_PER_1K_USD", str(cls.llm_output_cost_per_1k_usd))
            ),
            llm_daily_budget_usd=float(os.getenv("LLM_DAILY_BUDGET_USD", str(cls.llm_daily_budget_usd))),
        )

    @property
    def raw_dir(self) -> Path:
        return self.kb_root / "01_raw"

    @property
    def raw_images_dir(self) -> Path:
        return self.raw_dir / "images"

    @property
    def cleaned_dir(self) -> Path:
        return self.kb_root / "02_cleaned"

    @property
    def cleaned_chapters_dir(self) -> Path:
        return self.cleaned_dir / "chapters"

    @property
    def chunks_dir(self) -> Path:
        return self.kb_root / "03_chunks"

    @property
    def structured_dir(self) -> Path:
        return self.kb_root / "04_structured"

    @property
    def db_path(self) -> Path:
        return self.kb_root / "05_database" / "food_knowledge.db"

    @property
    def review_dir(self) -> Path:
        return self.kb_root / "07_review"

    @property
    def exports_dir(self) -> Path:
        return self.kb_root / "08_exports"

    @property
    def prompt_path(self) -> Path:
        return self.kb_root / "prompts" / "extract_knowledge.md"

    def ensure_dirs(self) -> None:
        for d in (
            self.raw_dir,
            self.raw_images_dir,
            self.cleaned_dir,
            self.cleaned_chapters_dir,
            self.chunks_dir,
            self.structured_dir,
            self.db_path.parent,
            self.kb_root / "06_vector",
            self.review_dir,
            self.review_dir / "sample_scans",
            self.exports_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)
