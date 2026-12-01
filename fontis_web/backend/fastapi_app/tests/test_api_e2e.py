import io
import json
import os
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

import fontis.app_config as app_config
from main import app


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    """Provides a FastAPI TestClient completely isolated from ~/.fontis and ~/Fontis."""
    fontis_dir = tmp_path / ".fontis"
    data_dir = tmp_path / "Fontis"
    fontis_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = fontis_dir / "config.json"

    monkeypatch.setattr(app_config, "HOME_DIR", str(tmp_path))
    monkeypatch.setattr(app_config, "DEFAULT_FONTIS_DIR", str(fontis_dir))
    monkeypatch.setattr(app_config, "DEFAULT_DATA_DIR", str(data_dir))
    monkeypatch.setattr(app_config, "CONFIG_FILE", str(cfg_file))

    db_path = data_dir / "e2e_archiv.db"
    app_config.set_active_db_path(str(db_path), create_if_missing=True, archive_name="E2E Testarchiv")

    client = TestClient(app)
    yield client, tmp_path, db_path

    # Clean up lock file
    app_config.release_db_lock(str(db_path))


def _make_minimal_pdf_bytes() -> bytes:
    """Creates a minimal valid 1-page PDF using fpdf2 for upload/thumbnail tests."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.cell(0, 10, "Test PDF Digitalisat")
    return bytes(pdf.output())


def test_database_selection_and_validation(isolated_client):
    client, tmp_path, _ = isolated_client

    # Active DB info
    res = client.get("/api/system/database")
    assert res.status_code == 200
    body = res.json()
    assert body["active_db_path"].endswith("e2e_archiv.db")
    assert body["is_locked_by_other"] is False

    # Archive info
    info = client.get("/api/archives/current")
    assert info.status_code == 200
    assert info.json()["name"] == "E2E Testarchiv"

    # Opening a non-existent DB with create_if_missing=False must fail with 400
    missing_path = str(tmp_path / "does_not_exist.db")
    res_missing = client.post(
        "/api/system/database/select",
        json={"db_path": missing_path, "create_if_missing": False},
    )
    assert res_missing.status_code == 400
    assert not os.path.exists(missing_path)

    # Opening a non-SQLite file must fail with 400
    fake_db = tmp_path / "not_a_db.db"
    fake_db.write_text("definitely not sqlite", encoding="utf-8")
    res_invalid = client.post(
        "/api/system/database/select",
        json={"db_path": str(fake_db), "create_if_missing": False},
    )
    assert res_invalid.status_code == 400

    # Creating a brand-new DB with create_if_missing=True succeeds
    new_db = tmp_path / "zweites_archiv.db"
    res_create = client.post(
        "/api/system/database/select",
        json={
            "db_path": str(new_db),
            "create_if_missing": True,
            "archive_name": "Stadtarchiv Neustadt",
        },
    )
    assert res_create.status_code == 200
    assert os.path.isfile(new_db)
    roots = client.get("/api/nodes/root").json()
    assert len(roots) == 1
    assert roots[0]["label"] == "Stadtarchiv Neustadt"


def test_full_archive_lifecycle_nodes_records_search_pdf_backup(isolated_client):
    client, tmp_path, _ = isolated_client

    # 1. Root & child nodes
    roots = client.get("/api/nodes/root").json()
    assert len(roots) == 1
    root_id = roots[0]["id"]

    layout_fields = [
        {"id": "f_sig", "label": "Signatur", "x": 0, "y": 0, "width": 256, "height": 96},
        {"id": "f_title", "label": "Titel", "x": 288, "y": 0, "width": 320, "height": 96},
        {"id": "f_lz", "label": "Laufzeit (von-bis)", "x": 0, "y": 128, "width": 256, "height": 96},
        {"id": "f_sperr", "label": "Schutzfrist", "x": 288, "y": 128, "width": 256, "height": 96},
        {"id": "f_note", "label": "Bemerkung", "x": 0, "y": 256, "width": 512, "height": 160},
        {"id": "f_media", "label": "Digitalisat", "x": 544, "y": 0, "width": 256, "height": 224},
    ]

    node_a = client.post(
        "/api/nodes",
        json={"parent_id": root_id, "label": "Urkunden", "layoutFields": layout_fields},
    ).json()
    node_b = client.post(
        "/api/nodes",
        json={"parent_id": root_id, "label": "Karten", "layoutFields": layout_fields},
    ).json()
    sub_a1 = client.post(
        "/api/nodes",
        json={"parent_id": node_a["id"], "label": "Privilegien", "layoutFields": layout_fields},
    ).json()

    # Cycle move protection: cannot move node_a inside its own descendant sub_a1
    res_cycle = client.put(
        f"/api/nodes/{node_a['id']}",
        json={"targetId": sub_a1["id"], "position": "inside"},
    )
    assert res_cycle.status_code == 400

    # Duplicate sibling rename rejected
    res_dup = client.put(f"/api/nodes/{node_b['id']}", json={"label": "Urkunden"})
    assert res_dup.status_code == 400

    # Node path check
    path = client.get(f"/api/nodes/{sub_a1['id']}/path").json()
    assert [p["label"] for p in path] == ["E2E Testarchiv", "Urkunden", "Privilegien"]

    # Empty node returns []
    assert client.get(f"/api/nodes/{node_b['id']}/records").json() == []

    # 2. Digital asset upload (with Windows path prefix + German umlauts) & download
    fake_jpg = b"\xff\xd8\xff\xe0" + b"JFIF_TEST_DATA" * 10
    res_upload = client.post(
        "/api/cloud/files",
        files={"file": ("C:\\Scans\\Überblick_München_1912.jpg", io.BytesIO(fake_jpg), "image/jpeg")},
        data={"folder_id": sub_a1["id"]},
    )
    assert res_upload.status_code == 200
    uploaded_img = res_upload.json()
    assert uploaded_img["name"] == "Überblick_München_1912.jpg"
    assert "\\" not in uploaded_img["storage_path"]
    assert "/" not in uploaded_img["storage_path"]

    res_dl = client.get(f"/api/cloud/files/{uploaded_img['id']}")
    assert res_dl.status_code == 200
    assert res_dl.content == fake_jpg
    assert "inline" in res_dl.headers.get("content-disposition", "")

    # Upload PDF -> verify thumbnail generation & download
    pdf_sample = _make_minimal_pdf_bytes()
    res_pdf_up = client.post(
        "/api/cloud/files",
        files={"file": ("Urkunde_1648.pdf", io.BytesIO(pdf_sample), "application/pdf")},
        data={"folder_id": sub_a1["id"]},
    )
    assert res_pdf_up.status_code == 200
    uploaded_pdf = res_pdf_up.json()
    assert uploaded_pdf["thumbnail_id"] is not None

    res_thumb = client.get(f"/api/cloud/files/{uploaded_pdf['id']}?thumbnail=true")
    assert res_thumb.status_code == 200
    assert res_thumb.headers["content-type"].startswith("image/jpeg")

    # Reject disallowed extension
    res_bad_ext = client.post(
        "/api/cloud/files",
        files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert res_bad_ext.status_code == 400

    # Usage endpoint
    usage = client.get("/api/cloud/usage").json()
    assert usage["used_bytes"] >= len(fake_jpg) + len(pdf_sample)

    # 3. Save records (normal, blocked, very long text, pipe char, asset ref, empty record)
    long_note = ("Ausführliche Regestenbeschreibung mit Sonderzeichen äöüß – Band 1 | S. 42. " * 140)
    asset_str = f"asset:{uploaded_img['id']}|image/jpeg|{uploaded_img['name']}|"

    records_payload = [
        {
            "f_sig": "U1",
            "f_title": "Marktrechtsprivileg Lindental",
            "f_lz": "1890–1910",  # Unicode en-dash!
            "f_sperr": "01.01.1950",
            "f_note": long_note,
            "f_media": asset_str,
        },
        {
            "f_sig": "U2",
            "f_title": "Vertrauliche Personalakte Geheim",
            "f_lz": "2020",
            "f_sperr": "31.12.2099",
            "f_note": "Sensibler Inhalt muss im Findbuch verborgen sein.",
        },
    ]
    saved_recs = client.put(f"/api/nodes/{sub_a1['id']}/records", json=records_payload).json()
    assert len(saved_recs) == 2
    assert all("id" in r for r in saved_recs)

    # Also save an empty record in node_b to test empty-record PDF filtering
    client.put(f"/api/nodes/{node_b['id']}/records", json=[{}])

    # Children endpoint reflects accurate record count
    children_a = client.get(f"/api/nodes/{node_a['id']}/children").json()
    assert children_a[0]["recordCount"] == 2

    # Node asset link endpoint validation
    res_bad_link = client.post(f"/api/nodes/{sub_a1['id']}/assets", json={"label": "NoFileId"})
    assert res_bad_link.status_code == 400

    # 4. Search tests
    # Classic FTS
    s_res = client.get("/api/search", params={"q": "Marktrechtsprivileg"}).json()
    assert len(s_res) == 1
    assert s_res[0]["metadata"]["signature"] == "U1"
    assert s_res[0]["metadata"]["preview"] == "Marktrechtsprivileg Lindental"

    # Short 2-char search ("U1") via LIKE fallback
    s_short = client.get("/api/search", params={"q": "U1"}).json()
    assert len(s_short) == 1
    assert s_short[0]["metadata"]["signature"] == "U1"

    # Quote-only search must not crash
    s_quote = client.get("/api/search", params={"q": '"'})
    assert s_quote.status_code == 200
    assert s_quote.json() == []

    # Compound Laufzeit label + en-dash range search
    s_date = client.get("/api/search", params={"from_year": 1895, "to_year": 1905}).json()
    assert len(s_date) == 1
    assert s_date[0]["metadata"]["signature"] == "U1"

    # Subtree scoping via root_node_id
    s_scoped_hit = client.get(
        "/api/search", params={"q": "Marktrechtsprivileg", "root_node_id": node_a["id"]}
    ).json()
    assert len(s_scoped_hit) == 1
    s_scoped_miss = client.get(
        "/api/search", params={"q": "Marktrechtsprivileg", "root_node_id": node_b["id"]}
    ).json()
    assert len(s_scoped_miss) == 0

    # Rename node -> FTS updated so searching by new label works
    assert client.put(f"/api/nodes/{sub_a1['id']}", json={"label": "Kaiserliche Privilegien"}).status_code == 200
    s_renamed = client.get("/api/search", params={"q": "Kaiserliche"}).json()
    assert len(s_renamed) == 2

    # 5. Findbuch PDF export (full, hide_blocked=True, scoped, empty record ignored)
    import pymupdf

    pdf_res = client.get("/api/export/pdf", params={"hide_blocked": "true"})
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF")

    doc = pymupdf.open(stream=pdf_res.content, filetype="pdf")
    full_pdf_text = "\n".join(page.get_text() for page in doc)
    doc.close()
    assert "Marktrechtsprivileg Lindental" in full_pdf_text
    assert "Sensibler Inhalt muss im Findbuch verborgen sein." not in full_pdf_text
    assert "gesperrt" in full_pdf_text
    # Empty node_b record with only "id" must show empty-node notice, not bogus empty Nr. 1
    assert "Keine Datensätze in diesem Gliederungspunkt vorhanden." in full_pdf_text

    # Non-existent node_id -> 404
    assert client.get("/api/export/pdf", params={"node_id": "nonexistent_node"}).status_code == 404

    # 6. Backup & Restore lifecycle
    b_create = client.post("/api/backups")
    assert b_create.status_code == 200
    backup_filename = b_create.json()["filename"]

    b_list = client.get("/api/backups").json()
    assert any(b["filename"] == backup_filename for b in b_list)

    b_dl = client.get(f"/api/backups/{backup_filename}/download")
    assert b_dl.status_code == 200
    assert b_dl.content.startswith(b"SQLite format 3\x00")

    # Path traversal blocked on backup download & restore
    assert client.get("/api/backups/..%2F..%2Fetc%2Fpasswd/download").status_code in (400, 404)
    assert client.post("/api/backups/..%2Fevil.db/restore").status_code in (400, 404, 405)
    assert client.post("/api/backups/not_a_real_backup.db/restore").status_code == 400

    # Delete node_a, confirm gone, then restore backup and confirm node_a & records return
    assert client.delete(f"/api/nodes/{node_a['id']}").status_code == 200
    assert client.get(f"/api/nodes/{sub_a1['id']}/records").json() == []

    assert client.post(f"/api/backups/{backup_filename}/restore").status_code == 200
    restored_recs = client.get(f"/api/nodes/{sub_a1['id']}/records").json()
    assert len(restored_recs) == 2

    # 7. Delete uploaded file
    assert client.delete(f"/api/cloud/files/{uploaded_img['id']}").status_code == 200
    assert client.get(f"/api/cloud/files/{uploaded_img['id']}").status_code == 404


def test_import_export_roundtrips_json_csv_ead(isolated_client):
    client, _, _ = isolated_client

    roots = client.get("/api/nodes/root").json()
    root_id = roots[0]["id"]
    layout_fields = [
        {"id": "f_sig", "label": "Signatur", "x": 0, "y": 0},
        {"id": "f_title", "label": "Titel", "x": 100, "y": 0},
        {"id": "f_lz", "label": "Laufzeit", "x": 200, "y": 0},
        {"id": "f_extra", "label": "Herkunft", "x": 300, "y": 0},
    ]
    node = client.post(
        "/api/nodes",
        json={"parent_id": root_id, "label": "Aktenbestand", "layoutFields": layout_fields},
    ).json()
    client.put(
        f"/api/nodes/{node['id']}/records",
        json=[
            {"f_sig": "A-01", "f_title": "Gemeinderat Protokoll", "f_lz": "1920", "f_extra": "Rathaus"},
            {"f_sig": "A-02", "f_title": "Gemeinderat Protokoll", "f_lz": "1921", "f_extra": "Rathaus"},
        ],
    )

    # --- JSON Export & Import (with UTF-8 BOM) ---
    json_export = client.get("/api/export/json")
    assert json_export.status_code == 200
    exported_data = json_export.json()
    assert "treeData" in exported_data

    bom_json_bytes = ("\ufeff" + json.dumps(exported_data, ensure_ascii=False)).encode("utf-8")
    res_json_imp = client.post(
        "/api/import/json",
        files={"file": ("backup.json", io.BytesIO(bom_json_bytes), "application/json")},
        data={"append": "false"},
    )
    assert res_json_imp.status_code == 200

    # Invalid JSON -> 400
    res_bad_json = client.post(
        "/api/import/json",
        files={"file": ("broken.json", io.BytesIO(b"{invalid"), "application/json")},
        data={"append": "true"},
    )
    assert res_bad_json.status_code == 400

    # --- CSV Export (single BOM!) & Import ---
    csv_export = client.get("/api/export/csv")
    assert csv_export.status_code == 200
    csv_text = csv_export.text
    assert csv_text.startswith("\ufeffOrdner;")
    assert not csv_text.startswith("\ufeff\ufeff")
    assert "Gemeinderat Protokoll" in csv_text

    res_csv_imp = client.post(
        "/api/import/csv",
        files={"file": ("export.csv", io.BytesIO(csv_text.encode("utf-8")), "text/csv")},
        data={"append": "true", "node_id": root_id},
    )
    assert res_csv_imp.status_code == 200

    # --- EAD XML Export with default frontend label mapping & Import ---
    default_mapping = {"unittitle": "titel", "unitid": "signatur", "unitdate": "laufzeit"}
    ead_export = client.post("/api/export/ead", json=default_mapping)
    assert ead_export.status_code == 200
    xml_text = ead_export.text
    assert "<unittitle>Gemeinderat Protokoll</unittitle>" in xml_text
    assert "<unitid>A-01</unitid>" in xml_text
    assert "<unitdate>1920</unitdate>" in xml_text
    assert "[Datensatz 0]" not in xml_text
    ET.fromstring(xml_text)

    # Re-import EAD XML (including duplicate titles & UTF-8 BOM)
    res_ead_imp = client.post(
        "/api/import/ead",
        files={"file": ("archiv.xml", io.BytesIO(("\ufeff" + xml_text).encode("utf-8")), "application/xml")},
        data={"mapping": json.dumps(default_mapping), "append": "false"},
    )
    assert res_ead_imp.status_code == 200

    # Invalid XML -> 400 (not 500)
    res_bad_xml = client.post(
        "/api/import/ead",
        files={"file": ("broken.xml", io.BytesIO(b"<ead><unclosed>"), "application/xml")},
        data={"mapping": json.dumps(default_mapping), "append": "true"},
    )
    assert res_bad_xml.status_code == 400


def test_custom_dictionary_and_api_404(isolated_client):
    client, _, _ = isolated_client

    assert client.get("/api/system/dictionary").json() == {"words": []}
    assert client.post("/api/system/dictionary", json={"word": "Lindental"}).json() == {
        "words": ["Lindental"]
    }
    assert client.delete("/api/system/dictionary/Lindental").json() == {"words": []}

    # Unknown API route must return 404, not SPA index.html
    assert client.get("/api/does-not-exist").status_code == 404


def test_regression_pdf_unicode_toc_umlaut_search_csv_and_ead_append(isolated_client):
    """Regression suite for Unicode TOC PDF crash, short umlaut search, single-col CSV, EAD append & backup collisions."""
    client, tmp_path, _ = isolated_client

    roots = client.get("/api/nodes/root").json()
    root_id = roots[0]["id"]

    layout_fields = [
        {"id": "f_alt_sig", "label": "Standort / Altsignatur", "x": 0, "y": 0},
        {"id": "f_sig", "label": "Signatur", "x": 100, "y": 0},
        {"id": "f_betreff", "label": "Betreff / Urkundentitel", "x": 200, "y": 0},
        {"id": "f_lz", "label": "Laufzeit", "x": 300, "y": 0},
    ]

    # Node label with non-Latin-1 German typography (en-dash, quotes, Euro) — previously crashed TOC get_string_width!
    unicode_node = client.post(
        "/api/nodes",
        json={
            "parent_id": root_id,
            "label": "Bestand „Altstadt“ – 1900–1950 (100 €)",
            "layoutFields": layout_fields,
        },
    ).json()

    client.put(
        f"/api/nodes/{unicode_node['id']}/records",
        json=[
            {
                "f_alt_sig": "Kiste 9",
                "f_sig": "U-01",
                "f_betreff": "Ölberg und Überwachung der Äpfel",
                "f_lz": "1905–1912",
            }
        ],
    )

    # 1. PDF export with Unicode typography in TOC must return 200
    pdf_res = client.get("/api/export/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # 2. Short (<3 char) German umlaut search must work case-insensitively (both lowercase & uppercase)
    for q in ("öl", "Öl", "üb", "Üb", "äp"):
        res = client.get("/api/search", params={"q": q})
        assert res.status_code == 200
        hits = res.json()
        assert len(hits) == 1, f"Expected 1 hit for umlaut query {q!r}, got {len(hits)}"
        # Exact 'Signatur' must beat earlier 'Standort / Altsignatur'
        assert hits[0]["metadata"]["signature"] == "U-01"

    # 3. EAD export resolves compound 'Betreff / Urkundentitel' under default 'titel' mapping + XML declaration
    default_mapping = {"unittitle": "titel", "unitid": "signatur", "unitdate": "laufzeit"}
    ead_res = client.post("/api/export/ead", json=default_mapping)
    assert ead_res.status_code == 200
    ead_xml = ead_res.text
    assert ead_xml.startswith("<?xml")
    assert "<unittitle>Ölberg und Überwachung der Äpfel</unittitle>" in ead_xml
    assert "[Datensatz 0]" not in ead_xml

    # 4. Appending same EAD XML twice must not drop records or create duplicate FTS5 entries
    for _ in range(2):
        imp = client.post(
            "/api/import/ead",
            files={"file": ("append_test.xml", io.BytesIO(ead_xml.encode("utf-8")), "application/xml")},
            data={"mapping": json.dumps(default_mapping), "append": "true"},
        )
        assert imp.status_code == 200

    # Original + 2 appends = 3 distinct records, and search must return 3 distinct record IDs (no FTS duplicates)
    s_all = client.get("/api/search", params={"q": "Ölberg"}).json()
    assert len(s_all) == 3
    assert len({r["id"] for r in s_all}) == 3

    # 5. Single-column CSV with spaces must NOT mis-detect letter 'l' as delimiter
    single_col_csv = "Titel\nAkte mit Leerzeichen im Titel\nZweite Akte mit vielen Woertern\n"
    imp_csv = client.post(
        "/api/import/csv",
        files={"file": ("single.csv", io.BytesIO(single_col_csv.encode("utf-8")), "text/csv")},
        data={"append": "false"},
    )
    assert imp_csv.status_code == 200
    roots_after = client.get("/api/nodes/root").json()
    assert roots_after[0]["layoutFields"][0]["label"] == "Titel"
    recs_after = client.get(f"/api/nodes/{roots_after[0]['id']}/records").json()
    assert len(recs_after) == 2
    field_id = roots_after[0]["layoutFields"][0]["id"]
    assert recs_after[0][field_id] == "Akte mit Leerzeichen im Titel"

    # 6. Same-second consecutive backups produce distinct files & backslash/cross-prefix downloads are rejected
    b1 = client.post("/api/backups").json()["filename"]
    b2 = client.post("/api/backups").json()["filename"]
    assert b1 != b2
    assert client.get("/api/backups/other_archive_2026-01-01_00-00-00.db/download").status_code == 404
    assert client.get("/api/backups/..%5Csecret.db/download").status_code in (400, 404)

    # 7. Upload filename containing '|' or ';;' is sanitized
    res_pipe = client.post(
        "/api/cloud/files",
        files={"file": ("foto|1;;test.jpg", io.BytesIO(b"\xff\xd8\xff\xe0TEST"), "image/jpeg")},
    )
    assert res_pipe.status_code == 200
    assert "|" not in res_pipe.json()["name"]
    assert ";;" not in res_pipe.json()["name"]
