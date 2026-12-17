"""Citation extraction, verification, and hallucinated-reference checks."""

import json
import re
from dataclasses import dataclass
from typing import Any

from app.generation.models import Citation, SupportingEvidenceItem
from app.retrieval.models import RetrievedChunk

_INLINE_SOURCE_RE = re.compile(r"\b(S\d+)\b")
_PAGE_REF_RE = re.compile(r"\b(?:pages?|p\.?)\s+(\d{1,4})\b", re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


@dataclass
class CitationValidationResult:
    """Result of validating model-produced citations and claims against supplied chunks."""

    answer: str
    citations: list[Citation]
    supporting_evidence: list[SupportingEvidenceItem]
    insufficient_evidence: bool
    conflicting_evidence_detected: bool
    unsupported_claims_flagged: list[str]
    rejected_citation_ids: list[str]
    warnings: list[str]


def parse_structured_llm_output(raw_text: str) -> tuple[dict[str, Any], list[str]]:
    """Parse JSON response from the LLM, stripping markdown fences or falling back safely."""
    warnings: list[str] = []
    stripped = (raw_text or "").strip()
    if not stripped:
        return {
            "answer": "The model returned an empty response. Please try again or review the retrieved excerpts directly.",
            "cited_source_ids": [],
            "claims": [],
            "insufficient_evidence": True,
            "conflicting_evidence": False,
        }, ["Model returned an empty response."]

    fence_match = _CODE_FENCE_RE.match(stripped)
    candidate = fence_match.group(1).strip() if fence_match else stripped

    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, dict) and isinstance(parsed.get("answer"), str):
            return parsed, warnings
    except json.JSONDecodeError:
        pass

    # Fallback: extract first JSON object if surrounding prose exists
    start_idx = candidate.find("{")
    end_idx = candidate.rfind("}")
    if start_idx != -1 and end_idx > start_idx:
        try:
            parsed = json.loads(candidate[start_idx : end_idx + 1])
            if isinstance(parsed, dict) and isinstance(parsed.get("answer"), str):
                return parsed, warnings
        except json.JSONDecodeError:
            pass

    # Plain-text fallback
    warnings.append("Model output was not valid JSON; citations were extracted conservatively.")
    inline_ids = list(dict.fromkeys(_INLINE_SOURCE_RE.findall(stripped)))
    return {
        "answer": stripped,
        "cited_source_ids": inline_ids,
        "claims": [],
        "insufficient_evidence": False,
        "conflicting_evidence": False,
    }, warnings


def validate_and_build_citations(
    parsed: dict[str, Any],
    source_map: dict[str, RetrievedChunk],
    chunk_id_to_source_id: dict[str, str],
) -> CitationValidationResult:
    """
    Validate all cited IDs, claims, and page references strictly against supplied chunks.

    Rejects fabricated source IDs, preserves unpaginated DOCX/TXT locators without inventing
    page numbers, and flags unsupported claims or hallucinated page references.
    """
    answer = str(parsed.get("answer") or "").strip()
    insufficient = bool(parsed.get("insufficient_evidence", False))
    conflicting = bool(parsed.get("conflicting_evidence", False))
    conflict_summary = str(parsed.get("conflict_summary") or "").strip()
    uncertainty_notes = str(parsed.get("uncertainty_notes") or "").strip()

    warnings: list[str] = []
    if conflict_summary and conflict_summary not in answer:
        answer = f"{answer}\n\nConflicting Evidence Note: {conflict_summary}".strip()
    if uncertainty_notes and uncertainty_notes not in answer:
        answer = f"{answer}\n\nUncertainty Note: {uncertainty_notes}".strip()

    # Collect candidate citation IDs from structured fields + inline references
    raw_candidates: list[str] = []
    for cid in parsed.get("cited_source_ids") or []:
        if isinstance(cid, str) and cid.strip():
            raw_candidates.append(cid.strip())

    claims_list = parsed.get("claims") or []
    if isinstance(claims_list, list):
        for claim in claims_list:
            if isinstance(claim, dict):
                for cid in claim.get("source_ids") or []:
                    if isinstance(cid, str) and cid.strip():
                        raw_candidates.append(cid.strip())

    for inline_id in _INLINE_SOURCE_RE.findall(answer):
        raw_candidates.append(inline_id)

    # Deduplicate while preserving order
    ordered_candidates = list(dict.fromkeys(raw_candidates))

    valid_source_ids: list[str] = []
    rejected_ids: list[str] = []
    for raw_id in ordered_candidates:
        if raw_id in source_map:
            if raw_id not in valid_source_ids:
                valid_source_ids.append(raw_id)
        elif raw_id in chunk_id_to_source_id:
            mapped = chunk_id_to_source_id[raw_id]
            if mapped not in valid_source_ids:
                valid_source_ids.append(mapped)
        else:
            rejected_ids.append(raw_id)

    if rejected_ids:
        warnings.append(
            f"Removed invalid or nonexistent citation references: {', '.join(rejected_ids)}."
        )

    # Validate per-claim grounding
    unsupported_claims: list[str] = []
    if isinstance(claims_list, list):
        for claim in claims_list:
            if not isinstance(claim, dict):
                continue
            stmt = str(claim.get("statement") or "").strip()
            if not stmt:
                continue
            claim_sources = [str(s).strip() for s in (claim.get("source_ids") or []) if str(s).strip()]
            valid_for_claim = [
                s for s in claim_sources if s in source_map or s in chunk_id_to_source_id
            ]
            if not valid_for_claim and not insufficient:
                unsupported_claims.append(stmt)

    if unsupported_claims:
        warnings.append(
            "One or more generated statements lacked verified source citations and were flagged."
        )

    # Check for hallucinated page numbers not present in any supplied chunk
    valid_pages = {
        page for chunk in source_map.values() for page in chunk.page_numbers
    }
    mentioned_pages = {int(m) for m in _PAGE_REF_RE.findall(answer)}
    hallucinated_pages = sorted(p for p in mentioned_pages if p not in valid_pages)
    if hallucinated_pages:
        page_str = ", ".join(str(p) for p in hallucinated_pages)
        if not valid_pages:
            warnings.append(
                f"Answer mentioned page number(s) ({page_str}) even though supplied sources are unpaginated; rely on paragraph/section locators instead."
            )
            unsupported_claims.append(
                f"Unverified page reference(s) in unpaginated document: {page_str}"
            )
        else:
            warnings.append(
                f"Answer mentioned page number(s) ({page_str}) not present in retrieved sources."
            )
            unsupported_claims.append(
                f"Unverified page reference(s) outside retrieved pages: {page_str}"
            )

    # Build verified Citations directly from source_map metadata (never trusting LLM-supplied metadata)
    citations: list[Citation] = []
    for sid in valid_source_ids:
        chunk = source_map[sid]
        citations.append(
            Citation(
                source_id=sid,
                document_id=chunk.document_id,
                filename=chunk.filename,
                chunk_id=chunk.chunk_id,
                page_number=chunk.page_number,
                page_locator=chunk.page_locator,
                section_heading=chunk.section_heading,
                supporting_text=chunk.raw_text or chunk.text,
            )
        )

    supporting_evidence = [
        SupportingEvidenceItem(
            source_id=sid,
            document_id=chunk.document_id,
            filename=chunk.filename,
            chunk_id=chunk.chunk_id,
            page_number=chunk.page_number,
            page_locator=chunk.page_locator,
            section_heading=chunk.section_heading,
            excerpt=chunk.raw_text or chunk.text,
            retrieval_score=chunk.score,
        )
        for sid, chunk in source_map.items()
    ]

    return CitationValidationResult(
        answer=answer,
        citations=citations,
        supporting_evidence=supporting_evidence,
        insufficient_evidence=insufficient,
        conflicting_evidence_detected=conflicting,
        unsupported_claims_flagged=unsupported_claims,
        rejected_citation_ids=rejected_ids,
        warnings=warnings,
    )
