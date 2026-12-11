import json
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

import app as resume_app

client = TestClient(resume_app.app)


def test_profile_endpoint_and_index():
    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "Resume Tailor" in r_index.text

    r_prof = client.get("/api/profile")
    assert r_prof.status_code == 200
    body = r_prof.json()
    assert "profile" in body
    assert "ai_ready" in body
    assert body["profile"]["experience"]


def test_one_page_pdf_generation():
    local_path = Path(__file__).resolve().parent.parent / "profile.local.json"
    profile = json.loads(local_path.read_text(encoding="utf-8"))
    payload = {
        "name": profile["name"],
        "headline": profile["headline_general"],
        "contact_line": f"{profile['location']} | {profile['phone']} | {profile['email']}",
        "summary": profile["summaries"]["general"],
        "experience": [
            {
                "role": e["role"],
                "company": e["company"],
                "dates": e["dates"],
                "note": e.get("note", ""),
                "bullets": e["bullets_general"],
            }
            for e in profile["experience"]
        ],
        "projects": profile["projects"],
        "skills": profile["skills_general"],
        "education": profile["education"],
        "paper": "A4",
        "filename": "Test_Resume.pdf",
    }
    res = client.post("/api/pdf", json=payload)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    with pymupdf.open(stream=res.content, filetype="pdf") as doc:
        assert len(doc) == 1, f"Expected 1 page PDF, got {len(doc)}"
