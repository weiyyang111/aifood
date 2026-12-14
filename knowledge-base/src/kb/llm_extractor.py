"""可配置大模型批量结构化抽取框架（含重试、并发、成本预估、断点续传、证据核对与去重）。

Phase 1 默认 `dry_run=True` 且 `llm_enabled=False`，绝不向任何外部服务发送原文或调用付费 API。
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from .checkpoint import CheckpointManager
from .config import KBConfig
from .database import KnowledgeDatabase, compute_item_fingerprint
from .schemas import EvidenceType, KnowledgeItemSchema, ReviewStatus, RightsStatus, RiskLevel


PromptCaller = Callable[[str, str], Awaitable[dict[str, Any]]]


@dataclass
class CostEstimate:
    chunk_count: int
    estimated_input_tokens: int
    estimated_output_tokens: int
    estimated_cost_usd: float
    within_budget: bool


def estimate_tokens(text: str) -> int:
    """粗略估算中英混排 token 数（中文约 1.5 char/token）。"""
    return max(1, int(len(text) / 1.4))


def verify_evidence_in_chunk(evidence_text: str, chunk_content: str) -> bool:
    """核对抽取出的原文证据是否真实存在于对应 chunk 原文中（防止模型幻觉）。"""
    ev = re.sub(r"\s+", "", evidence_text or "")
    src = re.sub(r"\s+", "", chunk_content or "")
    if not ev:
        return True
    if ev in src:
        return True
    # 若超过 16 字，允许至少有连续 10 字窗口精确命中（兼容标点轻微差异）
    if len(ev) >= 10:
        for i in range(0, len(ev) - 9, 4):
            if ev[i : i + 10] in src:
                return True
    return False


class OpenAICompatibleCaller:
    """基于环境变量的可配置 OpenAI-Compatible API 调用器。"""

    def __init__(self, config: KBConfig) -> None:
        self.config = config

    async def __call__(self, prompt_text: str, system_prompt: str = "") -> dict[str, Any]:
        if not self.config.llm_enabled:
            raise RuntimeError("LLM_ENABLED=false：当前处于本地离线阶段，禁止调用外部付费大模型 API。")
        if not self.config.llm_api_key:
            raise RuntimeError("未配置 LLM_API_KEY 环境变量。")

        url = self.config.llm_api_base.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.llm_api_key}",
            "Content-Type": "application/json",
        }
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt_text})

        payload = {
            "model": self.config.llm_model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 8192,
            "stream": True,
        }
        if self.config.llm_reasoning_effort:
            payload["reasoning_effort"] = self.config.llm_reasoning_effort
        chunks_out: list[str] = []
        usage_info: dict[str, Any] = {}
        async with httpx.AsyncClient(timeout=self.config.llm_timeout_sec) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for raw_line in resp.aiter_lines():
                    line = raw_line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        evt = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(evt.get("usage"), dict):
                        usage_info = evt["usage"]
                    choices = evt.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        piece = delta.get("content")
                        if piece:
                            chunks_out.append(piece)

        content = "".join(chunks_out)
        if not content:
            raise RuntimeError("流式响应未返回有效 content")
        return {
            "content": content,
            "prompt_tokens": int(usage_info.get("prompt_tokens", estimate_tokens(prompt_text))),
            "completion_tokens": int(usage_info.get("completion_tokens", estimate_tokens(content))),
        }


class LLMKnowledgeExtractor:
    def __init__(
        self,
        config: KBConfig,
        db: KnowledgeDatabase,
        caller: PromptCaller | None = None,
    ) -> None:
        self.config = config
        self.db = db
        self.caller = caller or OpenAICompatibleCaller(config)

    def estimate_batch_cost(self, chunks: list[dict[str, Any]], avg_output_tokens: int = 450) -> CostEstimate:
        prompt_overhead = 600
        in_tokens = sum(estimate_tokens(c.get("content", "")) + prompt_overhead for c in chunks)
        out_tokens = len(chunks) * avg_output_tokens
        cost = (in_tokens / 1000.0) * self.config.llm_input_cost_per_1k_usd + (
            out_tokens / 1000.0
        ) * self.config.llm_output_cost_per_1k_usd
        cost = round(cost, 6)
        return CostEstimate(
            chunk_count=len(chunks),
            estimated_input_tokens=in_tokens,
            estimated_output_tokens=out_tokens,
            estimated_cost_usd=cost,
            within_budget=(cost <= self.config.llm_daily_budget_usd),
        )

    def render_prompt(self, chunk: dict[str, Any]) -> str:
        template = self.config.prompt_path.read_text(encoding="utf-8")
        pages = chunk.get("printed_pages") or chunk.get("pdf_pages") or []
        page_str = str(pages[0]) if pages else "未知"
        return (
            template.replace("{{chunk_id}}", chunk["chunk_id"])
            .replace("{{source_page}}", page_str)
            .replace("{{chapter_path}}", chunk.get("chapter_path", ""))
            .replace("{{content}}", chunk.get("content", ""))
        )

    def _parse_and_validate(self, raw_json_text: str, chunk: dict[str, Any]) -> list[KnowledgeItemSchema]:
        cleaned = raw_json_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
        if not cleaned.startswith("["):
            l_idx = cleaned.find("[")
            r_idx = cleaned.rfind("]")
            if l_idx != -1 and r_idx > l_idx:
                cleaned = cleaned[l_idx : r_idx + 1]
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            # 若输出尾部被截断或末尾引号未闭合，用 raw_decode 挽救已完整输出的前置 JSON 对象
            decoder = json.JSONDecoder()
            parsed = []
            pos = cleaned.find("{")
            while pos != -1 and pos < len(cleaned):
                try:
                    obj, end_pos = decoder.raw_decode(cleaned, pos)
                    if isinstance(obj, dict):
                        parsed.append(obj)
                    pos = cleaned.find("{", end_pos)
                except json.JSONDecodeError:
                    next_pos = cleaned.find("},{", pos + 1)
                    if next_pos == -1:
                        break
                    pos = next_pos + 2
            if not parsed:
                raise
        if not isinstance(parsed, list):
            raise ValueError("LLM 返回必须是 JSON 数组")

        valid_types = {"ingredient", "flavor", "pairing", "cooking", "processing", "storage", "problem", "principle"}
        list_fields = (
            "ingredients",
            "aliases",
            "operation_steps",
            "conditions",
            "exceptions",
            "related_ingredients",
            "related_principles",
            "user_questions",
            "keywords",
        )

        valid_items: list[KnowledgeItemSchema] = []
        pages = chunk.get("printed_pages") or chunk.get("pdf_pages") or []
        default_page = int(pages[0]) if pages else None

        for obj in parsed:
            if not isinstance(obj, dict):
                continue

            raw_type = str(obj.get("type", "")).strip().lower()
            if raw_type in ("food_safety", "safety", "myth", "mistake"):
                obj["type"] = "problem"
                obj["risk_level"] = RiskLevel.HIGH_RISK.value
            elif raw_type not in valid_types:
                obj["type"] = "principle"

            if not str(obj.get("title") or "").strip() or not str(obj.get("knowledge") or "").strip():
                continue
            obj["title"] = str(obj["title"]).strip()[:200]
            obj["knowledge"] = str(obj["knowledge"]).strip()

            for lf in list_fields:
                val = obj.get(lf)
                if val is None:
                    obj[lf] = []
                elif isinstance(val, str):
                    obj[lf] = [val.strip()] if val.strip() else []
                elif isinstance(val, list):
                    obj[lf] = [str(x).strip() for x in val if x is not None and str(x).strip()]
                else:
                    obj[lf] = []

            for opt_str_field in ("scientific_mechanism", "temperature", "duration"):
                val = obj.get(opt_str_field)
                if val is not None and not isinstance(val, str):
                    obj[opt_str_field] = str(val)

            sp = obj.get("source_page")
            if isinstance(sp, str):
                obj["source_page"] = int(sp) if sp.strip().isdigit() else default_page
            elif sp is None:
                obj["source_page"] = default_page

            obj["source_book"] = self.config.book_title
            obj["source_chunk_id"] = chunk["chunk_id"]
            # 强制商业治理安全默认值
            obj["rights_status"] = RightsStatus.UNVERIFIED.value
            obj["review_status"] = ReviewStatus.PENDING.value
            obj["commercial_publish"] = False

            ev_text = obj.get("evidence_text")
            obj["evidence_text"] = str(ev_text) if ev_text is not None else ""
            if not verify_evidence_in_chunk(obj["evidence_text"], chunk.get("content", "")):
                obj["risk_level"] = RiskLevel.HIGH_RISK.value
                obj["evidence_type"] = EvidenceType.DERIVED.value
            elif obj.get("evidence_type") not in {"explicit", "derived", "recipe_verified", "ai_creative", "editorial_example"}:
                obj["evidence_type"] = EvidenceType.EXPLICIT.value

            if obj.get("risk_level") not in {"normal", "high_risk"}:
                obj["risk_level"] = RiskLevel.NORMAL.value

            try:
                item = KnowledgeItemSchema.model_validate(obj)
                valid_items.append(item)
            except Exception:
                continue
        return valid_items

    async def extract_batch(
        self,
        chunks: list[dict[str, Any]],
        job_id: str,
        dry_run: bool = True,
        resume: bool = True,
    ) -> dict[str, Any]:
        """并发批量抽取，支持断点续传、失败重试、成本记录、Pydantic 校验与指纹去重。"""
        ckpt = CheckpointManager(self.config.structured_dir / f"checkpoint_{job_id}.json")
        sem = asyncio.Semaphore(max(1, self.config.llm_max_concurrency))
        seen_fingerprints: set[str] = set()

        summary: dict[str, Any] = {
            "job_id": job_id,
            "dry_run": dry_run,
            "total_chunks": len(chunks),
            "processed": 0,
            "skipped_resume": 0,
            "failed": 0,
            "items_saved": 0,
            "duplicates_skipped": 0,
            "total_cost_usd": 0.0,
            "items": [],
        }

        if dry_run:
            est = self.estimate_batch_cost(chunks)
            for ch in chunks:
                self.db.log_extraction_job(
                    job_id=job_id,
                    chunk_id=ch["chunk_id"],
                    model_name=self.config.llm_model,
                    status="dry_run",
                    prompt_tokens=estimate_tokens(ch.get("content", "")),
                    completion_tokens=0,
                    estimated_cost_usd=0.0,
                    items_extracted=0,
                )
            summary["cost_estimate"] = est.__dict__
            return summary

        lock = asyncio.Lock()

        async def process_one(ch: dict[str, Any]) -> None:
            cid = ch["chunk_id"]
            if resume and ckpt.is_done(cid):
                async with lock:
                    summary["skipped_resume"] += 1
                return

            prompt = self.render_prompt(ch)
            last_err: Exception | None = None
            async with sem:
                for attempt in range(1, self.config.llm_max_retries + 1):
                    try:
                        resp = await self.caller(prompt, "")
                        items = self._parse_and_validate(resp["content"], ch)
                        ptok = int(resp.get("prompt_tokens", 0))
                        ctok = int(resp.get("completion_tokens", 0))
                        cost = (ptok / 1000.0) * self.config.llm_input_cost_per_1k_usd + (
                            ctok / 1000.0
                        ) * self.config.llm_output_cost_per_1k_usd

                        saved_cnt = 0
                        dup_cnt = 0
                        async with lock:
                            for it in items:
                                fp = compute_item_fingerprint(it)
                                if fp in seen_fingerprints:
                                    dup_cnt += 1
                                    continue
                                seen_fingerprints.add(fp)
                                row_id = self.db.insert_knowledge_item(it)
                                if row_id is not None:
                                    saved_cnt += 1
                                    summary["items"].append(it.model_dump(mode="json"))
                                else:
                                    dup_cnt += 1
                            summary["processed"] += 1
                            summary["items_saved"] += saved_cnt
                            summary["duplicates_skipped"] += dup_cnt
                            summary["total_cost_usd"] = round(summary["total_cost_usd"] + cost, 6)

                        self.db.log_extraction_job(
                            job_id=job_id,
                            chunk_id=cid,
                            model_name=self.config.llm_model,
                            status="success",
                            prompt_tokens=ptok,
                            completion_tokens=ctok,
                            estimated_cost_usd=cost,
                            items_extracted=saved_cnt,
                        )
                        ckpt.mark_done(cid, {"items_saved": saved_cnt})
                        return
                    except Exception as exc:
                        last_err = exc
                        if attempt < self.config.llm_max_retries:
                            await asyncio.sleep(1.5 * attempt)

            err_msg = str(last_err) if last_err else "unknown error"
            ckpt.mark_failed(cid, err_msg)
            self.db.log_extraction_job(
                job_id=job_id,
                chunk_id=cid,
                model_name=self.config.llm_model,
                status="failed",
                error_message=err_msg,
            )
            async with lock:
                summary["failed"] += 1

        await asyncio.gather(*(process_one(c) for c in chunks))
        return summary
