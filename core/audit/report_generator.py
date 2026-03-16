"""
core/audit/report_generator.py
Court-ready bilingual (Hindi + English) PDF audit reports.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer,
    Table, TableStyle, HRFlowable,
)
from config.settings import settings

log = logging.getLogger(__name__)

C_BLUE  = colors.HexColor("#185FA5")
C_RED   = colors.HexColor("#E24B4A")
C_GREEN = colors.HexColor("#1D9E75")
C_GRAY  = colors.HexColor("#888780")
C_LGRAY = colors.HexColor("#F1EFE8")
C_AMBER = colors.HexColor("#BA7517")


class AuditReportGenerator:

    async def generate_khasra_report(
        self,
        khasra:      object,
        survey:      Optional[object],
        discrepancy: Optional[object],
        season:      str,
    ) -> Path:
        """Generate per-khasra PDF audit report."""
        pno      = str(khasra.parcel_no).replace("/", "_")
        filename = f"audit_{pno}_{season}.pdf"
        out_path = settings.reports_path / filename

        doc    = SimpleDocTemplate(
            str(out_path), pagesize=A4,
            topMargin=1.5*cm, bottomMargin=1.5*cm,
            leftMargin=2*cm, rightMargin=2*cm,
        )
        styles = getSampleStyleSheet()
        story  = []

        # Header
        story.append(Paragraph(
            "<font color='#185FA5'><b>खसरा ऑडिट रिपोर्ट / Khasra Audit Report</b></font>",
            ParagraphStyle("h", fontSize=16, alignment=1),
        ))
        story.append(Paragraph(
            "स्वतंत्र उपग्रह सर्वेक्षण — मध्य प्रदेश",
            ParagraphStyle("sub", fontSize=10, alignment=1, textColor=C_GRAY),
        ))
        story.append(HRFlowable(width="100%", thickness=1, color=C_BLUE, spaceAfter=12))

        # Identity
        v = getattr(khasra, "village", None)
        id_data = [
            ["खसरा संख्या",  khasra.parcel_no,  "पार्सल ID",  khasra.parcel_id or "—"],
            ["जिला",          getattr(v, "district_name", "—"),
             "तहसील",         getattr(v, "tehsil_name", "—")],
            ["ग्राम",          getattr(v, "village_name", "—"),
             "LGD Code",      khasra.village_lgd],
            ["क्षेत्रफल",     f"{khasra.area_hectares or 0:.3f} हे.",
             "मौसम",          season],
        ]
        self._table(story, id_data, [4.5*cm, 5.5*cm, 4.5*cm, 5.5*cm])
        story.append(Spacer(1, 10))

        # Satellite evidence
        story.append(Paragraph(
            "<b>🛰️ उपग्रह साक्ष्य / Satellite Evidence</b>",
            ParagraphStyle("s", fontSize=11, textColor=C_BLUE),
        ))
        if survey:
            sat_data = [
                ["संकेतक", "मूल्य", "व्याख्या"],
                ["NDVI",  f"{survey.ndvi_mean or 0:.4f}", "0.5+ = फसल / crop"],
                ["EVI",   f"{survey.evi_mean  or 0:.4f}", "Enhanced vegetation"],
                ["LSWI",  f"{survey.lswi_mean or 0:.4f}", "पत्ती नमी / Leaf water"],
                ["फसल",   survey.crop_type or "—",
                 f"विश्वसनीयता: {(survey.crop_confidence or 0)*100:.1f}%"],
                ["स्वास्थ्य", survey.health_label or "—",
                 f"Score: {(survey.health_score or 0)*100:.1f}%"],
                ["तारीख", survey.imagery_date or "—",
                 survey.satellite_source or "Sentinel-2"],
            ]
            self._table(story, sat_data, [4*cm, 4*cm, 11*cm], header_color=C_BLUE)
        story.append(Spacer(1, 10))

        # Verdict
        story.append(Paragraph(
            "<b>⚖️ ऑडिट निर्णय / Audit Verdict</b>",
            ParagraphStyle("v", fontSize=11, textColor=C_RED),
        ))
        if discrepancy:
            color = "#E24B4A" if discrepancy.is_mismatch else "#1D9E75"
            text  = ("⚠️ विसंगति पाई गई / DISCREPANCY DETECTED"
                     if discrepancy.is_mismatch
                     else "✓ कोई विसंगति नहीं / NO DISCREPANCY")
            story.append(Paragraph(
                f"<font color='{color}'><b>{text}</b></font>",
                ParagraphStyle("verdict", fontSize=12, alignment=1),
            ))
            v_data = [
                ["पटवारी घोषणा",  discrepancy.official_crop or "—"],
                ["उपग्रह पहचान",  discrepancy.satellite_crop or "—"],
                ["विसंगति प्रकार", discrepancy.mismatch_type or "—"],
                ["धोखाधड़ी स्कोर", f"{discrepancy.fraud_score * 100:.1f}%"],
                ["अनुमानित नुकसान",f"₹{discrepancy.estimated_fraud_inr:,.0f}"],
                ["जोखिम स्तर",    discrepancy.risk_level or "—"],
            ]
            self._table(story, v_data, [7*cm, 12*cm])
            if discrepancy.evidence_notes:
                story.append(Spacer(1, 6))
                story.append(Paragraph(
                    f"<b>नोट:</b> {discrepancy.evidence_notes}",
                    ParagraphStyle("n", fontSize=9, textColor=C_GRAY),
                ))

        # Footer
        story.append(Spacer(1, 20))
        story.append(HRFlowable(width="100%", thickness=0.5, color=C_GRAY))
        story.append(Paragraph(
            f"रिपोर्ट तारीख: {datetime.now().strftime('%d %B %Y %H:%M')} IST | "
            f"Sentinel-2 (ESA Copernicus) | v{settings.app_version}",
            ParagraphStyle("ft", fontSize=8, textColor=C_GRAY, alignment=1),
        ))

        doc.build(story)
        log.info(f"Report: {out_path}")
        return out_path

    def generate_summary_pdf(
        self, summary: dict, heatmap: list[dict], season: str,
        district: Optional[str] = None,
    ) -> Path:
        """Generate executive summary PDF for Lokayukta / CM Office."""
        name     = f"audit_summary_{district or 'MP'}_{season}.pdf"
        out_path = settings.reports_path / name

        doc    = SimpleDocTemplate(str(out_path), pagesize=A4)
        styles = getSampleStyleSheet()
        story  = []

        story.append(Paragraph(
            f"<b>MP Satellite Girdawari Audit — {season.upper()}</b>",
            styles["Title"],
        ))
        story.append(Paragraph(
            f"Region: {district or 'Madhya Pradesh (All 52 Districts)'} | "
            f"Generated: {datetime.now().strftime('%d %B %Y')}",
            styles["Normal"],
        ))
        story.append(Spacer(1, 12))

        stat_data = [
            ["Metric", "Value"],
            ["Khasras Analyzed",     f"{summary.get('total_discrepancies', 0):,}"],
            ["Discrepancies Found",  f"{summary.get('mismatch_count', 0):,}"],
            ["Estimated Fraud",      f"₹{summary.get('total_estimated_fraud_inr', 0):,.0f}"],
            ["Critical Patwaris",    str(summary.get("critical_patwaris", 0))],
            ["False Crop Declarations", str(summary.get("false_crop_count", 0))],
            ["Fallow Misreports",    str(summary.get("fallow_misreport_count", 0))],
            ["Crop Substitutions",   str(summary.get("crop_substitution_count", 0))],
        ]
        self._table(story, stat_data, [10*cm, 9*cm], header_color=C_BLUE)
        story.append(Spacer(1, 16))

        if heatmap:
            story.append(Paragraph("<b>Top Districts by Fraud Score</b>", styles["Heading2"]))
            dist_data = [["District", "Fraud Score", "Cases", "Est. Fraud (INR)"]]
            for d in heatmap[:10]:
                dist_data.append([
                    d.get("district_name", "—"),
                    f"{(d.get('avg_fraud_score') or 0)*100:.1f}%",
                    str(d.get("total_discrepancies", 0)),
                    f"₹{d.get('total_fraud_inr') or 0:,.0f}",
                ])
            self._table(story, dist_data, [6*cm, 4*cm, 4*cm, 5*cm], header_color=C_RED)

        doc.build(story)
        return out_path

    @staticmethod
    def _table(
        story: list,
        data:  list[list],
        widths:list[float],
        header_color = None,
    ):
        t = Table(data, colWidths=widths)
        style = [
            ("FONTSIZE",  (0, 0), (-1, -1), 9),
            ("GRID",      (0, 0), (-1, -1), 0.3, colors.HexColor("#D3D1C7")),
            ("PADDING",   (0, 0), (-1, -1), 5),
            ("BACKGROUND",(0, 0), (0, -1), C_LGRAY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1),
             [colors.white, C_LGRAY]),
        ]
        if header_color:
            style += [
                ("BACKGROUND", (0, 0), (-1, 0), header_color),
                ("TEXTCOLOR",  (0, 0), (-1, 0), colors.white),
                ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
                ("BACKGROUND", (0, 1), (0, -1), C_LGRAY),
            ]
        t.setStyle(TableStyle(style))
        story.append(t)
