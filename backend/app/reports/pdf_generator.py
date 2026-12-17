"""Phase 15: PDF analysis report generation using ReportLab."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.generation.models import DEFAULT_LEGAL_DISCLAIMER
from app.legal_analysis.models import (
    ClauseExtractionResult,
    ContractComparisonResult,
    RiskAnalysisResult,
)
from app.pipeline.models import DocumentRecord
from app.reports.exceptions import ReportGenerationError
from app.security.guards import redact_secrets


def _safe_xml(text: str | None) -> str:
    """Escape XML special characters and redact any secret patterns before ReportLab rendering."""
    if not text:
        return ""
    cleaned = redact_secrets(str(text)).replace("\r\n", "\n").replace("\r", "\n")
    return escape(cleaned).replace("\n", "<br/>")


def _draw_footer(canvas, doc) -> None:  # type: ignore[no-untyped-def]
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748b"))
    canvas.drawString(
        0.75 * inch,
        0.45 * inch,
        "AI Legal Document Analyzer — Automated Screening Report (Not Legal Advice)",
    )
    canvas.drawRightString(
        LETTER[0] - 0.75 * inch,
        0.45 * inch,
        f"Page {doc.page}",
    )
    canvas.restoreState()


class PDFReportGenerator:
    """Generates professional downloadable PDF reports from grounded analysis outputs."""

    def generate_document_report_bytes(
        self,
        *,
        document: DocumentRecord,
        clause_extraction: ClauseExtractionResult | None,
        risk_analysis: RiskAnalysisResult | None,
        comparison: ContractComparisonResult | None = None,
    ) -> bytes:
        """Render a complete PDF analysis report and return raw PDF bytes."""
        try:
            buffer = BytesIO()
            doc = SimpleDocTemplate(
                buffer,
                pagesize=LETTER,
                leftMargin=0.75 * inch,
                rightMargin=0.75 * inch,
                topMargin=0.75 * inch,
                bottomMargin=0.75 * inch,
                title=f"Legal Analysis Report - {document.filename}",
                author="AI Legal Document Analyzer",
            )

            base_styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                "ReportTitle",
                parent=base_styles["Title"],
                fontName="Helvetica-Bold",
                fontSize=18,
                textColor=colors.HexColor("#0f172a"),
                spaceAfter=6,
            )
            h1_style = ParagraphStyle(
                "SectionHeader",
                parent=base_styles["Heading2"],
                fontName="Helvetica-Bold",
                fontSize=13,
                textColor=colors.HexColor("#1e3a8a"),
                spaceBefore=14,
                spaceAfter=6,
            )
            h2_style = ParagraphStyle(
                "SubHeader",
                parent=base_styles["Heading3"],
                fontName="Helvetica-Bold",
                fontSize=10.5,
                textColor=colors.HexColor("#0f172a"),
                spaceBefore=8,
                spaceAfter=3,
            )
            body_style = ParagraphStyle(
                "BodyTextClean",
                parent=base_styles["Normal"],
                fontName="Helvetica",
                fontSize=9.5,
                leading=13.5,
                textColor=colors.HexColor("#1e293b"),
                spaceAfter=4,
            )
            meta_style = ParagraphStyle(
                "MetaText",
                parent=base_styles["Normal"],
                fontName="Helvetica",
                fontSize=8.5,
                leading=12,
                textColor=colors.HexColor("#475569"),
                spaceAfter=4,
            )
            quote_style = ParagraphStyle(
                "QuoteBox",
                parent=base_styles["Normal"],
                fontName="Helvetica-Oblique",
                fontSize=8.5,
                leading=12,
                leftIndent=10,
                textColor=colors.HexColor("#334155"),
                spaceAfter=6,
            )

            story: list[object] = []

            # Title Banner
            story.append(Paragraph("AI Legal Document Analysis Report", title_style))
            story.append(
                Paragraph(
                    f"<b>Document:</b> {_safe_xml(document.filename)} &nbsp;|&nbsp; "
                    f"<b>Document ID:</b> {_safe_xml(document.document_id)}",
                    meta_style,
                )
            )
            story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#cbd5e1")))
            story.append(Spacer(1, 8))

            # 1. Document Summary
            story.append(Paragraph("1. Document Summary", h1_style))
            pagination_label = (
                f"{document.total_pages} page(s)"
                if document.has_reliable_pagination
                else f"Unpaginated {document.file_type.upper()} (paragraph/section locators used)"
            )
            clauses_count = len(clause_extraction.clauses) if clause_extraction else 0
            risks_count = len(risk_analysis.findings) if risk_analysis else 0

            summary_rows = [
                ["Filename", _safe_xml(document.filename), "Format", document.file_type.upper()],
                ["Pagination", pagination_label, "Indexed Chunks", str(document.total_chunks)],
                ["Extracted Clauses", str(clauses_count), "Risk Findings", str(risks_count)],
            ]
            summary_table = Table(
                [
                    [Paragraph(cell, body_style) for cell in row]
                    for row in summary_rows
                ],
                colWidths=[1.35 * inch, 2.35 * inch, 1.35 * inch, 1.95 * inch],
            )
            summary_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(summary_table)
            story.append(Spacer(1, 6))

            if risk_analysis and risk_analysis.overall_screening_note:
                story.append(
                    Paragraph(
                        f"<b>Screening Summary:</b> {_safe_xml(risk_analysis.overall_screening_note)}",
                        body_style,
                    )
                )

            # 2. Extracted Legal Clauses
            story.append(Paragraph("2. Extracted Legal Clauses", h1_style))
            if clause_extraction and clause_extraction.clauses:
                for idx, clause in enumerate(clause_extraction.clauses, start=1):
                    loc = (
                        f"Page {clause.page_number}"
                        if clause.page_number is not None
                        else clause.page_locator
                    )
                    heading_txt = f" ({_safe_xml(clause.section_heading)})" if clause.section_heading else ""
                    story.append(
                        Paragraph(
                            f"{idx}. [{_safe_xml(clause.category.replace('_', ' ').title())}] "
                            f"{_safe_xml(clause.title)}",
                            h2_style,
                        )
                    )
                    story.append(
                        Paragraph(
                            f"<b>Reference:</b> {_safe_xml(loc)}{heading_txt} &nbsp;|&nbsp; "
                            f"<b>Chunk:</b> {_safe_xml(clause.chunk_id)}",
                            meta_style,
                        )
                    )
                    story.append(Paragraph(f"<b>Summary:</b> {_safe_xml(clause.summary)}", body_style))
                    story.append(
                        Paragraph(
                            f"<b>Supporting Evidence:</b> &ldquo;{_safe_xml(clause.supporting_text)}&rdquo;",
                            quote_style,
                        )
                    )
            else:
                story.append(
                    Paragraph(
                        "No categorized clauses were extracted or available for this report.",
                        body_style,
                    )
                )

            # 3. Risk Screening Findings
            story.append(Paragraph("3. Legal Risk Screening Findings", h1_style))
            if risk_analysis and risk_analysis.findings:
                story.append(
                    Paragraph(
                        f"<b>Severity Breakdown:</b> High: {risk_analysis.high_risk_count} &nbsp;|&nbsp; "
                        f"Medium: {risk_analysis.medium_risk_count} &nbsp;|&nbsp; "
                        f"Low: {risk_analysis.low_risk_count}",
                        meta_style,
                    )
                )
                for idx, finding in enumerate(risk_analysis.findings, start=1):
                    loc = (
                        f"Page {finding.page_number}"
                        if finding.page_number is not None
                        else (finding.page_locator or "Document-wide screening")
                    )
                    story.append(
                        Paragraph(
                            f"{idx}. [{_safe_xml(finding.severity.upper())}] {_safe_xml(finding.title)} "
                            f"({_safe_xml(finding.category.replace('_', ' '))})",
                            h2_style,
                        )
                    )
                    story.append(
                        Paragraph(
                            f"<b>Page/Location Reference:</b> {_safe_xml(loc)}"
                            + (
                                f" &nbsp;|&nbsp; <b>Chunk:</b> {_safe_xml(finding.chunk_id)}"
                                if finding.chunk_id
                                else ""
                            ),
                            meta_style,
                        )
                    )
                    story.append(
                        Paragraph(f"<b>Explanation:</b> {_safe_xml(finding.explanation)}", body_style)
                    )
                    story.append(
                        Paragraph(
                            f"<b>Reason for Human Review:</b> {_safe_xml(finding.reason_for_human_review)}",
                            body_style,
                        )
                    )
                    questions_html = "<br/>".join(
                        f"&bull; {_safe_xml(q)}" for q in finding.questions_for_lawyer
                    )
                    story.append(
                        Paragraph(
                            f"<b>Questions to Discuss with a Lawyer:</b><br/>{questions_html}",
                            body_style,
                        )
                    )
                    story.append(
                        Paragraph(
                            f"<b>Supporting Evidence:</b> &ldquo;{_safe_xml(finding.supporting_text)}&rdquo;",
                            quote_style,
                        )
                    )
            else:
                story.append(
                    Paragraph("No risk screening findings were recorded.", body_style)
                )

            # 4. Missing or Unclear Provisions
            story.append(Paragraph("4. Potentially Missing or Unobserved Provisions", h1_style))
            missing_cats = (
                clause_extraction.categories_not_found if clause_extraction else []
            )
            missing_risks = (
                risk_analysis.potentially_missing_clauses if risk_analysis else []
            )
            if missing_cats or missing_risks:
                if missing_cats:
                    formatted = ", ".join(c.replace("_", " ").title() for c in missing_cats)
                    story.append(
                        Paragraph(
                            f"<b>Standard Categories Not Observed in Extracted Excerpts:</b> {_safe_xml(formatted)}",
                            body_style,
                        )
                    )
                if missing_risks:
                    formatted_r = ", ".join(c.replace("_", " ").title() for c in missing_risks)
                    story.append(
                        Paragraph(
                            f"<b>Potentially Missing Clauses Flagged During Screening:</b> {_safe_xml(formatted_r)}",
                            body_style,
                        )
                    )
                story.append(
                    Paragraph(
                        "Note: An unobserved category does not conclusively prove its absence across schedules or external addenda; verify the complete contract manually.",
                        meta_style,
                    )
                )
            else:
                story.append(
                    Paragraph("All tracked standard clause categories were observed.", body_style)
                )

            # 5. Optional Contract Comparison Section
            if comparison is not None:
                story.append(Paragraph("5. Contract Comparison Summary", h1_style))
                story.append(
                    Paragraph(
                        f"<b>Contract A:</b> {_safe_xml(comparison.document_a_filename)} &nbsp;vs.&nbsp; "
                        f"<b>Contract B:</b> {_safe_xml(comparison.document_b_filename)}",
                        meta_style,
                    )
                )
                story.append(Paragraph(_safe_xml(comparison.summary), body_style))
                for diff in comparison.differences:
                    loc_a = (
                        f"Page {diff.contract_a_evidence.page_number}"
                        if diff.contract_a_evidence and diff.contract_a_evidence.page_number is not None
                        else (diff.contract_a_evidence.page_locator if diff.contract_a_evidence else "N/A")
                    )
                    loc_b = (
                        f"Page {diff.contract_b_evidence.page_number}"
                        if diff.contract_b_evidence and diff.contract_b_evidence.page_number is not None
                        else (diff.contract_b_evidence.page_locator if diff.contract_b_evidence else "N/A")
                    )
                    story.append(
                        Paragraph(
                            f"[{_safe_xml(diff.change_type.upper())}] {_safe_xml(diff.title)} "
                            f"(A: {_safe_xml(loc_a)} | B: {_safe_xml(loc_b)})",
                            h2_style,
                        )
                    )
                    story.append(
                        Paragraph(
                            f"<b>Observed Difference:</b> {_safe_xml(diff.observed_difference)}<br/>"
                            f"<b>AI Interpretation:</b> {_safe_xml(diff.ai_interpretation)}",
                            body_style,
                        )
                    )

            # 6. Important Limitations & Legal Disclaimer
            section_num = 6 if comparison is not None else 5
            story.append(Paragraph(f"{section_num}. Important Limitations & Legal Disclaimer", h1_style))
            disclaimer_box = Table(
                [
                    [
                        Paragraph(
                            f"<b>NOTICE:</b> {_safe_xml(DEFAULT_LEGAL_DISCLAIMER)}<br/><br/>"
                            "Automated analysis depends on text extraction quality and retrieved chunks. "
                            "Verify all citations, missing clauses, and legal obligations against original signed documents with qualified legal counsel.",
                            body_style,
                        )
                    ]
                ],
                colWidths=[7.0 * inch],
            )
            disclaimer_box.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fef2f2")),
                        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#dc2626")),
                        ("PADDING", (0, 0), (-1, -1), 8),
                    ]
                )
            )
            story.append(disclaimer_box)

            doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
            return buffer.getvalue()
        except Exception as exc:
            raise ReportGenerationError("Failed to render PDF analysis report.") from exc
