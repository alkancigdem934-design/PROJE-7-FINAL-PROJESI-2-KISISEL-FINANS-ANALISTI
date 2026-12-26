"""Turkish Unicode PDF financial report generator using fpdf2 (zero system deps)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from fpdf import FPDF

from app.core.config import Settings
from app.core.errors import ValidationAppError
from app.finance.money import format_money_tr
from app.repositories.sqlite_store import SQLiteStore
from app.repositories.supabase_store import SupabaseStore

_DISCLAIMER_TR = (
    "Önemli Bilgilendirme: Bu rapor yalnızca eğitim ve kişisel finans farkındalığı amaçlı "
    "olarak hazırlanmıştır. Lisanslı finansal danışmanlık, yatırım tavsiyesi, vergi veya "
    "hukuki danışmanlık niteliği taşımaz. Sayısal toplamlar ve oranlar deterministik finans "
    "motoru tarafından hesaplanır; yorum ve tasarruf önerileri AI tarafından oluşturulmuştur."
)

# Candidate TTF pairs (regular, bold) supporting Turkish glyphs (ğ ş ı İ ö ü ç)
_FONT_CANDIDATES: tuple[tuple[str, str], ...] = (
    (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    (r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\calibrib.ttf"),
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ),
)


def _find_turkish_font_pair() -> tuple[str, str] | None:
    for regular, bold in _FONT_CANDIDATES:
        if Path(regular).is_file():
            bold_path = bold if Path(bold).is_file() else regular
            return regular, bold_path
    return None


def _safe_ascii_fallback(text: str) -> str:
    trans = str.maketrans("ğĞşŞıİöÖüÜçÇ₺—–•", "gGsSiIoOuUcC---*")
    return text.translate(trans).encode("latin-1", errors="replace").decode("latin-1")


class _FinancePDF(FPDF):
    """Fintech-styled PDF with Turkish Unicode TTF font support and consistent footer."""

    def __init__(self) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_auto_page_break(auto=True, margin=18)
        self.font_family_name = "Helvetica"
        self.unicode_enabled = False
        pair = _find_turkish_font_pair()
        if pair is not None:
            regular_path, bold_path = pair
            self.add_font("TrSans", "", regular_path)
            self.add_font("TrSans", "B", bold_path)
            self.font_family_name = "TrSans"
            self.unicode_enabled = True

    def clean(self, text: str) -> str:
        return text if self.unicode_enabled else _safe_ascii_fallback(text)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font(self.font_family_name, "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            6,
            self.clean(f"AI Finance Agent  |  Sayfa {self.page_no()}/{{nb}}"),
            align="C",
        )


def _format_pct(ratio: str | None) -> str:
    if ratio is None:
        return "Hesaplanamadı"
    pct = (Decimal(ratio) * Decimal(100)).quantize(Decimal("0.1"))
    return f"%{str(pct).replace('.', ',')}"


def generate_financial_pdf_report(
    *,
    store: SQLiteStore | SupabaseStore,
    settings: Settings,
    user_id: str,
    title_tr: str,
    currency: str,
    metrics: dict[str, Any],
    period_start: str | None = None,
    period_end: str | None = None,
    job_id: str | None = None,
    summary_tr: str | None = None,
    risks: list[dict[str, Any]] | None = None,
    recommendations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a Turkish PDF report and persist metadata in the reports table."""
    pdf = _FinancePDF()
    pdf.alias_nb_pages()
    pdf.add_page()
    ff = pdf.font_family_name

    # Header band (Navy #0F172A)
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 38, style="F")
    pdf.set_xy(15, 9)
    pdf.set_font(ff, "B", 18)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(0, 9, pdf.clean(title_tr), new_x="LMARGIN", new_y="NEXT")

    period_label = (
        f"Dönem: {period_start} - {period_end}"
        if period_start and period_end
        else "Dönem: Tüm Seçili Kayıtlar"
    )
    created_label = datetime.now(UTC).strftime("%d.%m.%Y %H:%M UTC")
    pdf.set_x(15)
    pdf.set_font(ff, "", 9.5)
    pdf.set_text_color(203, 213, 225)
    pdf.cell(
        0,
        6,
        pdf.clean(
            f"{period_label}   |   Para Birimi: {currency}   |   Oluşturulma: {created_label}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )

    pdf.set_y(45)

    # Verified KPI Summary Table
    pdf.set_font(ff, "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(
        0,
        7,
        pdf.clean("1. Doğrulanmış Finansal Özet (Deterministik Motor)"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(1)

    kpis: list[tuple[str, str]] = [
        ("Toplam Gelir", format_money_tr(int(metrics.get("total_income_minor", 0)), currency)),
        ("Toplam Gider", format_money_tr(int(metrics.get("total_expense_minor", 0)), currency)),
        (
            "Borç & Kredi Ödemesi",
            format_money_tr(int(metrics.get("total_debt_payment_minor", 0)), currency),
        ),
        (
            "Toplam Nakit Çıkışı",
            format_money_tr(int(metrics.get("total_outflow_minor", 0)), currency),
        ),
        ("Net Nakit Akışı", format_money_tr(int(metrics.get("net_cashflow_minor", 0)), currency)),
        ("Toplam Tasarruf", format_money_tr(int(metrics.get("total_saving_minor", 0)), currency)),
        ("Tasarruf Oranı", _format_pct(metrics.get("savings_rate"))),
        ("Borç Yükü Oranı", _format_pct(metrics.get("debt_burden_ratio"))),
    ]

    col_w_label = 52
    col_w_val = 38
    for idx in range(0, len(kpis), 2):
        left_k, left_v = kpis[idx]
        right_k, right_v = kpis[idx + 1]
        fill = idx % 4 == 0
        pdf.set_fill_color(241, 245, 249) if fill else pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(226, 232, 240)
        pdf.set_font(ff, "", 9.5)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(col_w_label, 8, pdf.clean(left_k), border=1, fill=fill)
        pdf.set_font(ff, "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(col_w_val, 8, pdf.clean(left_v), border=1, fill=fill, align="R")

        pdf.set_font(ff, "", 9.5)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(col_w_label, 8, pdf.clean(right_k), border=1, fill=fill)
        pdf.set_font(ff, "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(
            col_w_val,
            8,
            pdf.clean(right_v),
            border=1,
            fill=fill,
            align="R",
            new_x="LMARGIN",
            new_y="NEXT",
        )

    pdf.ln(5)

    # Category Distribution with horizontal bar visualization
    categories: list[dict[str, Any]] = list(metrics.get("category_breakdowns") or [])
    pdf.set_font(ff, "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 7, pdf.clean("2. Kategori Dağılımı"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)

    if not categories:
        pdf.set_font(ff, "", 9.5)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(
            0,
            7,
            pdf.clean("Bu dönem için gider veya borç ödemesi kaydı bulunmamaktadır."),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    else:
        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font(ff, "B", 9)
        pdf.cell(58, 7, pdf.clean("Kategori"), border=1, fill=True)
        pdf.cell(35, 7, pdf.clean("Tutar"), border=1, fill=True, align="R")
        pdf.cell(22, 7, pdf.clean("Pay"), border=1, fill=True, align="R")
        pdf.cell(65, 7, pdf.clean("Dağılım"), border=1, fill=True, new_x="LMARGIN", new_y="NEXT")

        for idx, cat in enumerate(categories[:12]):
            row_fill = idx % 2 == 0
            pdf.set_fill_color(248, 250, 252) if row_fill else pdf.set_fill_color(255, 255, 255)
            pdf.set_draw_color(226, 232, 240)
            pdf.set_text_color(15, 23, 42)
            pdf.set_font(ff, "", 9)
            cat_name = str(cat.get("category_name_tr") or cat.get("category_slug") or "Diğer")
            amount_str = format_money_tr(int(cat.get("amount_minor", 0)), currency)
            share_str = cat.get("share_of_outflow")
            pct_text = _format_pct(share_str)

            y_start = pdf.get_y()
            pdf.cell(58, 7, pdf.clean(cat_name[:30]), border=1, fill=row_fill)
            pdf.cell(35, 7, pdf.clean(amount_str), border=1, fill=row_fill, align="R")
            pdf.cell(22, 7, pdf.clean(pct_text), border=1, fill=row_fill, align="R")
            x_bar = pdf.get_x()
            pdf.cell(65, 7, "", border=1, fill=row_fill, new_x="LMARGIN", new_y="NEXT")

            # Draw proportional bar inside cell using exact Decimal ratio clamped [0, 1]
            ratio_dec = Decimal(share_str) if share_str is not None else Decimal("0")
            if ratio_dec < 0:
                ratio_dec = Decimal("0")
            if ratio_dec > 1:
                ratio_dec = Decimal("1")
            bar_w = int((ratio_dec * Decimal("59")).to_integral_value())
            if bar_w > 0:
                pdf.set_fill_color(16, 185, 129) if cat.get("is_essential") else pdf.set_fill_color(
                    59, 130, 246
                )
                pdf.rect(x_bar + 3, y_start + 2, bar_w, 3, style="F")

    pdf.ln(5)

    # AI Summary section (labeled AI-generated)
    if summary_tr:
        pdf.set_font(ff, "B", 12)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(
            0,
            7,
            pdf.clean("3. Analiz Özeti (AI tarafından oluşturuldu)"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_font(ff, "", 9.5)
        pdf.set_text_color(51, 65, 85)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.5, pdf.clean(summary_tr), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # Risks section
    risk_list = list(risks or [])
    if risk_list:
        pdf.set_font(ff, "B", 12)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(
            0,
            7,
            pdf.clean("4. Riskler ve Dikkat Noktaları (AI tarafından oluşturuldu)"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(1)
        for item in risk_list[:6]:
            title = str(item.get("title_tr") or item.get("title") or "Risk")
            desc = str(
                item.get("description_tr")
                or item.get("description")
                or item.get("reason_tr")
                or item.get("evidence_tr")
                or ""
            )
            severity = str(item.get("severity") or "medium").upper()
            pdf.set_font(ff, "B", 9.5)
            pdf.set_text_color(185, 28, 28)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                pdf.epw, 5.5, pdf.clean(f"• [{severity}] {title}"), new_x="LMARGIN", new_y="NEXT"
            )
            if desc:
                pdf.set_font(ff, "", 9)
                pdf.set_text_color(71, 85, 105)
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(
                    pdf.epw, 5, pdf.clean(f"  {desc}"), new_x="LMARGIN", new_y="NEXT"
                )
        pdf.ln(3)

    # AI Savings Recommendations section
    rec_list = list(recommendations or [])
    if rec_list:
        sec_no = 5 if risk_list else 4
        pdf.set_font(ff, "B", 12)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(
            0,
            7,
            pdf.clean(f"{sec_no}. Tasarruf Önerileri (AI tarafından oluşturuldu)"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(1)
        for rec in rec_list[:8]:
            title = str(rec.get("title_tr") or "Tasarruf Önerisi")
            desc = str(rec.get("description_tr") or "")
            saving = rec.get("estimated_monthly_saving_minor")
            saving_note = (
                f" — Tahmini Aylık Tasarruf: {format_money_tr(int(saving), currency)}"
                if isinstance(saving, int) and saving > 0
                else ""
            )
            pdf.set_font(ff, "B", 9.5)
            pdf.set_text_color(6, 95, 70)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                pdf.epw,
                5.5,
                pdf.clean(f"• {title}{saving_note}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            if desc:
                pdf.set_font(ff, "", 9)
                pdf.set_text_color(71, 85, 105)
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(
                    pdf.epw, 5, pdf.clean(f"  {desc}"), new_x="LMARGIN", new_y="NEXT"
                )
            pdf.ln(1)

    pdf.ln(4)

    # Mandatory disclaimer box
    pdf.set_fill_color(254, 243, 199)
    pdf.set_draw_color(245, 158, 11)
    pdf.set_font(ff, "", 8.5)
    pdf.set_text_color(120, 53, 15)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw, 5, pdf.clean(_DISCLAIMER_TR), border=1, fill=True, new_x="LMARGIN", new_y="NEXT"
    )

    pdf_bytes = bytes(pdf.output())
    report_id = str(uuid4())
    storage_path_str: str
    if isinstance(store, SupabaseStore):
        storage_path_str = store.upload_report_pdf(user_id, report_id, pdf_bytes)
    else:
        user_dir = settings.reports_dir / user_id
        user_dir.mkdir(parents=True, exist_ok=True)
        storage_path = (user_dir / f"{report_id}.pdf").resolve()
        if not storage_path.is_relative_to(settings.reports_dir.resolve()):
            raise ValidationAppError("Geçersiz rapor yolu.", code="INVALID_PATH")
        storage_path.write_bytes(pdf_bytes)
        storage_path_str = str(storage_path)

    sha256_hash = hashlib.sha256(pdf_bytes).hexdigest()
    record = store.create_report(
        user_id,
        {
            "id": report_id,
            "job_id": job_id,
            "title_tr": title_tr,
            "period_start": period_start,
            "period_end": period_end,
            "currency": currency,
            "storage_path": storage_path_str,
            "file_size_bytes": len(pdf_bytes),
            "sha256_hash": sha256_hash,
            "status": "ready",
            "ai_generated": True,
            "disclaimer_version": "1.0",
        },
    )
    store.log_audit_event(
        user_id,
        "report.generated",
        entity_type="report",
        entity_id=report_id,
        metadata={"job_id": job_id, "bytes": len(pdf_bytes)},
    )
    return record
