"""PDF report generation, listing, authorized download, and deletion endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import FileResponse

from app.api.deps import get_current_claims, get_store
from app.core.config import Settings, get_settings
from app.core.errors import NotFoundError
from app.finance.currency import normalize_currency
from app.finance.metrics import compute_finance_metrics
from app.repositories.sqlite_store import SQLiteStore
from app.repositories.supabase_store import SupabaseStore
from app.schemas.api import ReportCreateRequest, ReportRecordResponse
from app.security.csv_safe import sanitize_filename
from app.security.jwt import TokenClaims
from app.services.pdf_report import generate_financial_pdf_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("", response_model=list[ReportRecordResponse])
def list_reports(
    claims: TokenClaims = Depends(get_current_claims),
    store: SQLiteStore = Depends(get_store),
) -> list[ReportRecordResponse]:
    rows = store.list_reports(str(claims.user_id))
    return [ReportRecordResponse.model_validate(row) for row in rows]


@router.post("", response_model=ReportRecordResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportCreateRequest,
    claims: TokenClaims = Depends(get_current_claims),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore = Depends(get_store),
) -> ReportRecordResponse:
    user_id = str(claims.user_id)
    currency = normalize_currency(payload.currency)
    period_start = payload.period_start.isoformat() if payload.period_start else None
    period_end = payload.period_end.isoformat() if payload.period_end else None

    summary_tr: str | None = None
    risks: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = []
    metrics: dict[str, Any]
    job_id: str | None = None

    if payload.job_id:
        detail = store.get_analysis_job_detail(user_id, payload.job_id)
        if detail is None:
            raise NotFoundError("Belirtilen analiz kaydı bulunamadı.")
        job_id = str(detail["id"])
        currency = normalize_currency(str(detail["currency"]))
        period_start = period_start or detail.get("period_start")
        period_end = period_end or detail.get("period_end")
        result = detail.get("result") or {}
        metrics = dict(result.get("metrics_json") or {})
        summary_tr = result.get("report_narrative_tr") or result.get("summary_tr")
        risks = list(result.get("risks_json") or [])
        recommendations = list(detail.get("recommendations") or [])
    else:
        txs, _ = store.list_transactions(
            user_id,
            start_date=period_start,
            end_date=period_end,
            currency=currency,
            limit=5000,
            offset=0,
        )
        budgets = store.list_budgets(user_id, currency=currency)
        goals = store.list_goals(user_id, currency=currency)
        metrics = compute_finance_metrics(
            txs,
            currency=currency,
            budgets=budgets,
            goals=goals,
            period_start=period_start,
            period_end=period_end,
        )

    record = generate_financial_pdf_report(
        store=store,
        settings=settings,
        user_id=user_id,
        title_tr=payload.title_tr,
        currency=currency,
        metrics=metrics,
        period_start=period_start,
        period_end=period_end,
        job_id=job_id,
        summary_tr=summary_tr,
        risks=risks,
        recommendations=recommendations,
    )
    return ReportRecordResponse.model_validate(record)


@router.get("/{report_id}/download")
def download_report(
    report_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore | SupabaseStore = Depends(get_store),
) -> Response:
    record = store.get_report(str(claims.user_id), report_id)
    if record is None:
        raise NotFoundError("Rapor bulunamadı.")

    safe_name = sanitize_filename(f"finans_raporu_{report_id[:8]}.pdf")
    raw_storage_path = str(record["storage_path"])
    if isinstance(store, SupabaseStore) and raw_storage_path.startswith("supabase://"):
        pdf_bytes = store.download_report_pdf(raw_storage_path)
        if pdf_bytes is None:
            raise NotFoundError("Rapor dosyası bulunamadı.")
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
        )

    file_path = Path(raw_storage_path).resolve()
    base_dir = settings.reports_dir.resolve()
    if not file_path.is_relative_to(base_dir) or not file_path.is_file():
        raise NotFoundError("Rapor dosyası bulunamadı.")

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=safe_name,
    )


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(
    report_id: str,
    claims: TokenClaims = Depends(get_current_claims),
    settings: Settings = Depends(get_settings),
    store: SQLiteStore | SupabaseStore = Depends(get_store),
) -> Response:
    storage_path = store.delete_report(str(claims.user_id), report_id)
    if storage_path is None:
        raise NotFoundError("Rapor bulunamadı.")

    if isinstance(store, SupabaseStore) and storage_path.startswith("supabase://"):
        store.delete_report_pdf(storage_path)
    else:
        file_path = Path(storage_path).resolve()
        if file_path.is_relative_to(settings.reports_dir.resolve()) and file_path.is_file():
            file_path.unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
