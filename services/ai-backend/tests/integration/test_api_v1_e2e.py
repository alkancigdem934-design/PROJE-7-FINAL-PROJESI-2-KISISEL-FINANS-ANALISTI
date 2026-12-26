"""End-to-end integration tests for the FastAPI v1 API using isolated SQLite & local_free."""

from __future__ import annotations

import re
import zlib
from datetime import date

from fastapi.testclient import TestClient
from tests.conftest import register_user


def _extract_pdf_streams_text(pdf_bytes: bytes) -> str:
    """Extract Latin-1 text, FlateDecode streams, and ToUnicode CMap glyphs from PDF bytes."""
    chunks: list[str] = [pdf_bytes.decode("latin-1", errors="ignore")]
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.S):
        raw_stream = match.group(1)
        header_ctx = pdf_bytes[max(0, match.start() - 160) : match.start()]
        if b"FlateDecode" in header_ctx:
            try:
                text = zlib.decompress(raw_stream).decode("utf-8", errors="ignore")
            except zlib.error:
                continue
        else:
            text = raw_stream.decode("latin-1", errors="ignore")
        chunks.append(text)
        if "beginbfchar" in text or "beginbfrange" in text:
            glyph_chars = "".join(
                chr(int(hex_code, 16))
                for hex_code in re.findall(r"<[0-9a-fA-F]+>\s*<([0-9a-fA-F]{4})>", text)
            )
            if glyph_chars:
                chunks.append(glyph_chars)
    return "\n".join(chunks)


class TestApiV1EndToEnd:
    """Full-journey integration tests across all /api/v1 endpoints."""

    def test_health_auth_profile_and_categories(self, client: TestClient) -> None:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        h_data = health.json()
        assert h_data["status"] == "ok"
        assert h_data["database_ok"] is True
        assert h_data["storage_mode"] == "local"
        assert h_data["default_llm_provider"] == "local_free"

        # Register & Login
        reg = register_user(client, email="ali.yilmaz@example.test", display_name="Ali Yılmaz")
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "ali.yilmaz@example.test", "password": reg["password"]},
        )
        assert login.status_code == 200
        assert login.json()["user"]["email"] == "ali.yilmaz@example.test"

        # Profile GET & PATCH
        me = client.get("/api/v1/auth/me", headers=reg["headers"])
        assert me.status_code == 200
        assert me.json()["display_name"] == "Ali Yılmaz"

        upd = client.patch(
            "/api/v1/auth/profile",
            headers=reg["headers"],
            json={
                "display_name": "Ali K. Yılmaz",
                "preferred_currency": "TRY",
                "monthly_income_target_minor": 5_200_000,
                "onboarding_completed": True,
            },
        )
        assert upd.status_code == 200
        assert upd.json()["display_name"] == "Ali K. Yılmaz"
        assert upd.json()["onboarding_completed"] is True

        # 15 seeded Turkish categories
        cats = client.get("/api/v1/categories", headers=reg["headers"])
        assert cats.status_code == 200
        cat_list = cats.json()
        assert len(cat_list) == 15
        slugs = {c["slug"] for c in cat_list}
        assert {"konut_kira", "market_gida", "borc_kredi", "tasarruf", "diger"}.issubset(slugs)

    def test_transactions_dashboard_demo_budgets_and_goals_crud(
        self, client: TestClient, user_a: dict[str, object]
    ) -> None:
        headers = user_a["headers"]  # type: ignore[assignment]
        today_str = date.today().isoformat()
        month_str = date.today().replace(day=1).isoformat()

        # Create income & expense transactions
        tx1 = client.post(
            "/api/v1/transactions",
            headers=headers,
            json={
                "type": "income",
                "amount_minor": 5_000_000,
                "currency": "TRY",
                "occurred_on": today_str,
                "description": "Aylık Maaş",
                "category_slug": "diger",
            },
        )
        assert tx1.status_code == 201
        tx1_id = tx1.json()["id"]

        tx2 = client.post(
            "/api/v1/transactions",
            headers=headers,
            json={
                "type": "expense",
                "amount_minor": 650_000,
                "currency": "TRY",
                "occurred_on": today_str,
                "description": "Market alışverişi",
                "category_slug": "market_gida",
            },
        )
        assert tx2.status_code == 201
        tx2_id = tx2.json()["id"]

        # List & Patch transaction
        listed = client.get("/api/v1/transactions", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["total"] == 2

        patched = client.patch(
            f"/api/v1/transactions/{tx2_id}",
            headers=headers,
            json={"amount_minor": 700_000, "description": "Haftalık Market"},
        )
        assert patched.status_code == 200
        assert patched.json()["amount_minor"] == 700_000

        # Budget CRUD
        budget = client.post(
            "/api/v1/budgets",
            headers=headers,
            json={
                "category_slug": "market_gida",
                "period_month": month_str,
                "limit_minor": 1_000_000,
                "currency": "TRY",
                "alert_threshold_pct": 80,
            },
        )
        assert budget.status_code == 201
        b_data = budget.json()
        assert b_data["spent_minor"] == 700_000
        assert b_data["remaining_minor"] == 300_000
        assert b_data["status"] == "ok"

        budgets_list = client.get("/api/v1/budgets", headers=headers)
        assert budgets_list.status_code == 200
        assert len(budgets_list.json()) == 1

        # Goal CRUD
        goal = client.post(
            "/api/v1/goals",
            headers=headers,
            json={
                "name": "Acil Durum Fonu",
                "target_minor": 2_000_000,
                "current_minor": 500_000,
                "monthly_contribution_minor": 500_000,
                "currency": "TRY",
            },
        )
        assert goal.status_code == 201
        goal_id = goal.json()["id"]
        assert goal.json()["remaining_minor"] == 1_500_000
        assert goal.json()["estimated_months_to_goal"] == 3

        goal_upd = client.patch(
            f"/api/v1/goals/{goal_id}",
            headers=headers,
            json={"current_minor": 1_000_000},
        )
        assert goal_upd.status_code == 200
        assert goal_upd.json()["remaining_minor"] == 1_000_000

        # Dashboard Summary
        summary = client.get("/api/v1/dashboard/summary", headers=headers)
        assert summary.status_code == 200
        s_data = summary.json()
        assert s_data["total_income_minor"] == 5_000_000
        assert s_data["total_expense_minor"] == 700_000
        assert s_data["net_cashflow_minor"] == 4_300_000
        assert s_data["has_previous_period"] is False

        # Delete resources + Demo seed
        assert client.delete(f"/api/v1/transactions/{tx1_id}", headers=headers).status_code == 204
        assert client.delete(f"/api/v1/budgets/{b_data['id']}", headers=headers).status_code == 204
        assert client.delete(f"/api/v1/goals/{goal_id}", headers=headers).status_code == 204

        seeded = client.post("/api/v1/demo/seed?currency=TRY", headers=headers)
        assert seeded.status_code == 200
        assert seeded.json()["transactions_created"] > 0
        assert seeded.json()["budgets_created"] > 0
        assert seeded.json()["goals_created"] == 1

    def test_full_multi_agent_analysis_commit_and_recommendation(
        self, client: TestClient, user_a: dict[str, object]
    ) -> None:
        headers = user_a["headers"]  # type: ignore[assignment]
        plan_text = (
            "Aylık net gelirim 52.000 TL. Kiraya 15.000 TL, markete 6.500 TL, "
            "ulaşıma 2.000 TL, dışarıda yemeğe 3.000 TL harcadım. Kredi taksidim "
            "5.000 TL. İki aboneliğe toplam 450 TL ödüyorum. Önümüzdeki üç ay "
            "içinde 20.000 TL biriktirmek istiyorum."
        )
        create_resp = client.post(
            "/api/v1/analysis",
            headers=headers,
            json={
                "input_text": plan_text,
                "input_mode": "text",
                "currency": "TRY",
                "include_existing_transactions": False,
            },
        )
        assert create_resp.status_code == 202
        create_data = create_resp.json()
        assert create_data["status"] == "completed"
        job_id = create_data["job_id"]

        detail_resp = client.get(f"/api/v1/analysis/{job_id}", headers=headers)
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["status"] == "completed"
        assert detail["provider_used"] == "local_free"
        assert len(detail["agent_runs"]) >= 6

        result = detail["result"]
        assert result is not None
        metrics = result["metrics_json"]
        assert metrics["total_income_minor"] == 5_200_000
        assert metrics["total_outflow_minor"] == 3_195_000
        assert metrics["net_cashflow_minor"] == 2_005_000
        assert len(metrics["goal_projections"]) == 1
        assert metrics["goal_projections"][0]["target_minor"] == 2_000_000

        # Insights, risks, recommendations, narrative
        assert len(result["key_findings_json"]) >= 1
        assert len(result["risks_json"]) >= 1
        assert len(detail["recommendations"]) >= 1
        assert result["report_narrative_tr"]

        # Commit pending extracted transactions explicitly
        commit_resp = client.post(
            f"/api/v1/analysis/{job_id}/commit",
            headers=headers,
            json={"approve_all_pending": True},
        )
        assert commit_resp.status_code == 200
        assert commit_resp.json()["committed_transactions"] == 7

        # Update first recommendation status
        rec_id = detail["recommendations"][0]["id"]
        rec_patch = client.patch(
            f"/api/v1/analysis/{job_id}/recommendations/{rec_id}",
            headers=headers,
            json={"status": "accepted"},
        )
        assert rec_patch.status_code == 200
        assert rec_patch.json()["status"] == "accepted"

    def test_hitl_clarification_pause_resume_and_cancel(
        self, client: TestClient, user_a: dict[str, object]
    ) -> None:
        headers = user_a["headers"]  # type: ignore[assignment]

        # Missing currency triggers needs_input pause
        pause_resp = client.post(
            "/api/v1/analysis",
            headers=headers,
            json={
                "input_text": "Aylık gelirim 40.000, kiraya 12.000 harcadım.",
                "input_mode": "text",
                "currency": "TRY",
                "include_existing_transactions": False,
            },
        )
        assert pause_resp.status_code == 202
        assert pause_resp.json()["status"] == "needs_input"
        job_id = pause_resp.json()["job_id"]

        detail = client.get(f"/api/v1/analysis/{job_id}", headers=headers).json()
        assert detail["status"] == "needs_input"
        assert len(detail["clarification_questions"]) >= 1

        # Resume with clarification answer
        resume_resp = client.post(
            f"/api/v1/analysis/{job_id}/clarifications",
            headers=headers,
            json={"answers": {"q_currency_missing": "Aylık gelirim 40.000 TL, kiram 12.000 TL"}},
        )
        assert resume_resp.status_code == 200
        assert resume_resp.json()["status"] == "completed"

        # Second job paused and cancelled
        pause_2 = client.post(
            "/api/v1/analysis",
            headers=headers,
            json={
                "input_text": "Merhaba sadece sohbet etmek istiyorum.",
                "input_mode": "text",
                "currency": "TRY",
                "include_existing_transactions": False,
            },
        )
        assert pause_2.status_code == 202
        assert pause_2.json()["status"] == "needs_input"
        job2_id = pause_2.json()["job_id"]

        cancel_resp = client.post(f"/api/v1/analysis/{job2_id}/cancel", headers=headers)
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"

    def test_csv_import_preview_utf8_and_windows1254_and_confirm(
        self, client: TestClient, user_a: dict[str, object]
    ) -> None:
        headers = user_a["headers"]  # type: ignore[assignment]

        # Windows-1254 CSV with ';' delimiter, Turkish chars, formula injection, bad row & dup
        csv_text = (
            "tarih;tutar;tur;aciklama;kategori;isyeri\n"
            "05.12.2026;1.250,50;gider;=CMD|'/C calc'!A0;market;Şok Market\n"
            "05.12.2026;1.250,50;gider;=CMD|'/C calc'!A0;market;Şok Market\n"
            "gecersiz-tarih;500,00;gider;Hatalı Satır;market;Market\n"
            "06.12.2026;52.000,00;gelir;Aralık Maaşı;diger;Örnek Şirket\n"
        )
        cp1254_bytes = csv_text.encode("cp1254")
        preview = client.post(
            "/api/v1/imports/preview",
            headers=headers,
            data={"currency": "TRY"},
            files={"file": ("ekstre.csv", cp1254_bytes, "text/csv")},
        )
        assert preview.status_code == 200
        p_data = preview.json()
        assert p_data["encoding"] == "windows-1254"
        assert p_data["delimiter"] == ";"
        assert p_data["total_rows"] == 4
        assert p_data["valid_rows"] == 2
        assert p_data["duplicate_rows"] == 1
        assert p_data["error_rows"] == 1
        assert p_data["preview_rows"][0]["description"].startswith("'=CMD")

        confirm = client.post(f"/api/v1/imports/{p_data['id']}/confirm", headers=headers)
        assert confirm.status_code == 200
        c_data = confirm.json()
        assert c_data["status"] == "committed"
        assert c_data["committed_transactions"] == 2
        assert c_data["skipped_duplicates"] == 1

        # UTF-8 CSV preview also works cleanly
        utf8_csv = b"tarih,tutar,tur,aciklama\n2026-12-10,250.00,gider,Kahve\n"
        preview_utf8 = client.post(
            "/api/v1/imports/preview",
            headers=headers,
            data={"currency": "TRY"},
            files={"file": ("utf8.csv", utf8_csv, "text/csv")},
        )
        assert preview_utf8.status_code == 200
        assert preview_utf8.json()["encoding"] == "utf-8"
        assert preview_utf8.json()["delimiter"] == ","

    def test_pdf_report_privacy_consents_export_and_account_deletion(
        self, client: TestClient, user_a: dict[str, object]
    ) -> None:
        headers = user_a["headers"]  # type: ignore[assignment]
        client.post("/api/v1/demo/seed?currency=TRY", headers=headers)

        # PDF report creation & download
        rep_create = client.post(
            "/api/v1/reports",
            headers=headers,
            json={"title_tr": "Aylık Finans Özeti Raporu", "currency": "TRY"},
        )
        assert rep_create.status_code == 201
        report_id = rep_create.json()["id"]
        assert rep_create.json()["file_size_bytes"] > 1000

        rep_dl = client.get(f"/api/v1/reports/{report_id}/download", headers=headers)
        assert rep_dl.status_code == 200
        assert rep_dl.headers["content-type"].startswith("application/pdf")
        assert rep_dl.content.startswith(b"%PDF")
        extracted_text = _extract_pdf_streams_text(rep_dl.content)
        assert "Finans" in extracted_text or "Aylık" in extracted_text
        assert any(ch in extracted_text for ch in ("ğ", "ş", "ı", "ö", "ü", "ç"))

        # Privacy consents
        c_post = client.post(
            "/api/v1/privacy/consents",
            headers=headers,
            json={"consent_type": "ai_processing", "version": "1.0", "granted": True},
        )
        assert c_post.status_code == 200
        assert c_post.json()["granted"] is True

        c_list = client.get("/api/v1/privacy/consents", headers=headers)
        assert c_list.status_code == 200
        assert len(c_list.json()) >= 1

        # JSON Export (zero password_hash)
        exp = client.post("/api/v1/privacy/export", headers=headers)
        assert exp.status_code == 200
        exp_text = str(exp.json())
        assert "password_hash" not in exp_text

        # Atomic account deletion
        deleted = client.delete("/api/v1/privacy/account", headers=headers)
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True
        assert deleted.json()["removed_files"] >= 1
