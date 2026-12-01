import io
import json
import time

import pytest
from fastapi.testclient import TestClient

import fontis.app_config as app_config
from main import app


@pytest.fixture()
def stress_client(tmp_path, monkeypatch):
    fontis_dir = tmp_path / ".fontis"
    data_dir = tmp_path / "Fontis"
    fontis_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = fontis_dir / "config.json"

    monkeypatch.setattr(app_config, "HOME_DIR", str(tmp_path))
    monkeypatch.setattr(app_config, "DEFAULT_FONTIS_DIR", str(fontis_dir))
    monkeypatch.setattr(app_config, "DEFAULT_DATA_DIR", str(data_dir))
    monkeypatch.setattr(app_config, "CONFIG_FILE", str(cfg_file))

    db_path = data_dir / "stress_1000.db"
    app_config.set_active_db_path(str(db_path), create_if_missing=True, archive_name="Großarchiv Stress-Test")

    client = TestClient(app)
    yield client
    app_config.release_db_lock(str(db_path))


def test_large_dataset_1000_records_lifecycle(stress_client):
    """
    End-to-end stress test with 1,000 archival records:
    - Verifies no SQLITE_MAX_VARIABLE_NUMBER crashes on bulk record save / JSON / CSV import
    - Verifies fast tree listing, FTS search + date filter + pagination
    - Verifies JSON, CSV, EAD XML, Findbuch PDF, and backup/restore under load
    """
    client = stress_client
    roots = client.get("/api/nodes/root").json()
    root_id = roots[0]["id"]

    layout_fields = [
        {"id": "f_sig", "label": "Signatur", "x": 0, "y": 0},
        {"id": "f_title", "label": "Titel", "x": 100, "y": 0},
        {"id": "f_lz", "label": "Laufzeit", "x": 200, "y": 0},
        {"id": "f_sperr", "label": "Schutzfrist", "x": 300, "y": 0},
        {"id": "f_note", "label": "Bemerkung", "x": 0, "y": 120},
    ]

    # 1. Insert 1,000 records into a SINGLE node via PUT /api/nodes/{id}/records
    # (exercises bulk FTS delete + executemany insert beyond SQLite's legacy 999 variable limit)
    big_node = client.post(
        "/api/nodes",
        json={"parent_id": root_id, "label": "Hauptakten", "layoutFields": layout_fields},
    ).json()

    records_1000 = []
    for i in range(1000):
        year = 1800 + (i % 220)
        records_1000.append({
            "f_sig": f"HA-{i + 1:04d}",
            "f_title": f"Verwaltungsakte Nr. {i + 1} – Bereich {i % 10}",
            "f_lz": f"{year}–{year + 2}",
            "f_sperr": "31.12.2099" if i % 50 == 0 else "01.01.1960",
            "f_note": f"Protokoll und Schriftwechsel zu Vorgang {i + 1} im Archivbestand Hauptakten.",
        })

    t0 = time.monotonic()
    res_save = client.put(f"/api/nodes/{big_node['id']}/records", json=records_1000)
    assert res_save.status_code == 200
    assert len(res_save.json()) == 1000
    save_elapsed = time.monotonic() - t0
    assert save_elapsed < 15.0, f"Bulk save of 1,000 records took too long: {save_elapsed:.2f}s"

    # 2. Fast children count check (must use COUNT(*), not deserialize all 1,000 JSON blobs)
    children = client.get(f"/api/nodes/{root_id}/children").json()
    assert children[0]["recordCount"] == 1000

    # 3. Search + Pagination + Date Range over 1,000 records
    s_page1 = client.get("/api/search", params={"q": "Verwaltungsakte", "limit": 50, "offset": 0}).json()
    s_page2 = client.get("/api/search", params={"q": "Verwaltungsakte", "limit": 50, "offset": 50}).json()
    assert len(s_page1) == 50
    assert len(s_page2) == 50
    assert {r["id"] for r in s_page1}.isdisjoint({r["id"] for r in s_page2})

    s_unique = client.get("/api/search", params={"q": "HA-0777"}).json()
    assert len(s_unique) == 1
    assert s_unique[0]["metadata"]["signature"] == "HA-0777"

    s_date = client.get("/api/search", params={"from_year": 1950, "to_year": 1955, "limit": 100}).json()
    assert len(s_date) > 0

    # 4. JSON Export + Re-import of 1,000 records
    json_res = client.get("/api/export/json")
    assert json_res.status_code == 200
    json_bytes = json.dumps(json_res.json()).encode("utf-8")
    imp_json = client.post(
        "/api/import/json",
        files={"file": ("stress.json", io.BytesIO(json_bytes), "application/json")},
        data={"append": "false"},
    )
    assert imp_json.status_code == 200

    # 5. CSV Export + Re-import of 1,000 records
    csv_res = client.get("/api/export/csv")
    assert csv_res.status_code == 200
    csv_lines = csv_res.text.strip().splitlines()
    assert len(csv_lines) == 1001  # header + 1,000 rows

    imp_csv = client.post(
        "/api/import/csv",
        files={"file": ("stress.csv", io.BytesIO(csv_res.text.encode("utf-8")), "text/csv")},
        data={"append": "false"},
    )
    assert imp_csv.status_code == 200

    # 6. EAD XML Export of 1,000 records
    ead_res = client.post(
        "/api/export/ead",
        json={"unittitle": "titel", "unitid": "signatur", "unitdate": "laufzeit"},
    )
    assert ead_res.status_code == 200
    assert "HA-1000" in ead_res.text

    # 7. Findbuch PDF Export of 1,000 records (with hide_blocked=True)
    t_pdf = time.monotonic()
    pdf_res = client.get("/api/export/pdf", params={"hide_blocked": "true"})
    pdf_elapsed = time.monotonic() - t_pdf
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")
    assert len(pdf_res.content) > 20_000
    assert pdf_elapsed < 60.0, f"PDF generation for 1,000 records took too long: {pdf_elapsed:.2f}s"

    # 8. Backup & Restore
    b_res = client.post("/api/backups")
    assert b_res.status_code == 200
    b_name = b_res.json()["filename"]
    assert client.post(f"/api/backups/{b_name}/restore").status_code == 200
