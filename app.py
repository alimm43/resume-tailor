from __future__ import annotations

import html
import json
import os
import socket
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pymupdf
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
INDEX_FILE = BASE_DIR / "index.html"
LOCAL_PROFILE = BASE_DIR / "profile.local.json"
EXAMPLE_PROFILE = BASE_DIR / "profile.example.json"
ENV_FILE = BASE_DIR / ".env"


def load_local_env() -> None:
    if not ENV_FILE.exists():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_local_env()

BROWSER_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
]

app = FastAPI(title="Resume Tailor")


class ExperienceItem(BaseModel):
    role: str
    company: str
    dates: str
    note: str = ""
    bullets: list[str] = Field(default_factory=list)


class ProjectItem(BaseModel):
    name: str
    description: str


class EducationItem(BaseModel):
    degree: str
    certs: str = ""


class PdfPayload(BaseModel):
    name: str
    headline: str
    contact_line: str
    summary: str
    experience: list[ExperienceItem]
    projects: list[ProjectItem]
    skills: list[str]
    education: EducationItem
    paper: str = "A4"  # A4 or Letter
    filename: str = "Tailored_Resume.pdf"


class AiTailorPayload(BaseModel):
    profile: dict[str, Any]
    jd: str
    country_label: str
    country_rules: str
    track: str = "general"
    role_override: str = ""
    emphasis: list[str] = Field(default_factory=list)
    brag_mode: bool = True
    api_key: str = ""


def find_browser() -> Path:
    for path in BROWSER_CANDIDATES:
        if path.exists():
            return path
    raise RuntimeError("Neither Microsoft Edge nor Google Chrome was found.")


def render_resume_html(data: PdfPayload, scale: float = 1.0) -> str:
    """Render an ATS-clean, single-page resume matching the user's PDF layout."""
    e = html.escape
    page_size = "Letter" if data.paper.lower() == "letter" else "A4"
    body_pt = round(9.7 * scale, 2)
    name_pt = round(19.5 * scale, 2)
    headline_pt = round(10.6 * scale, 2)
    section_pt = round(9.8 * scale, 2)
    margin_v = round(0.46 * scale, 3)
    margin_h = round(0.55 * scale, 3)

    exp_html = []
    for item in data.experience:
        note_str = f" ({e(item.note)})" if item.note.strip() else ""
        bullets_html = "".join(f"<li>{e(b)}</li>" for b in item.bullets if b.strip())
        exp_html.append(
            f"""
            <div class="exp-block">
              <div class="exp-header">{e(item.role)} | {e(item.company)} | {e(item.dates)}{note_str}</div>
              <ul>{bullets_html}</ul>
            </div>
            """
        )

    proj_html = "".join(
        f"<li><strong>{e(p.name)}:</strong> {e(p.description)}</li>"
        for p in data.projects
        if p.name.strip() and p.description.strip()
    )

    skills_line = " | ".join(e(s) for s in data.skills if s.strip())
    certs_html = f'<div class="certs">{e(data.education.certs)}</div>' if data.education.certs.strip() else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{e(data.name)} - Resume</title>
<style>
  @page {{
    size: {page_size};
    margin: {margin_v}in {margin_h}in;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Calibri", "Segoe UI", Arial, sans-serif;
    font-size: {body_pt}pt;
    line-height: 1.32;
    color: #111827;
  }}
  .name {{
    font-size: {name_pt}pt;
    font-weight: 700;
    letter-spacing: 0.4px;
    color: #1e3a4c;
    margin: 0 0 2px 0;
  }}
  .headline {{
    font-size: {headline_pt}pt;
    font-weight: 700;
    color: #111827;
    margin: 0 0 2px 0;
  }}
  .contact {{
    font-size: {round(body_pt * 0.96, 2)}pt;
    color: #1f2937;
    margin: 0 0 9px 0;
  }}
  h2 {{
    font-size: {section_pt}pt;
    font-weight: 700;
    color: #1e3a4c;
    letter-spacing: 0.3px;
    margin: 8px 0 3px 0;
    text-transform: uppercase;
  }}
  p {{
    margin: 0 0 4px 0;
  }}
  .exp-block {{
    margin-bottom: 5px;
  }}
  .exp-header {{
    font-weight: 700;
    margin-bottom: 2px;
  }}
  ul {{
    margin: 0 0 3px 0;
    padding-left: 15px;
  }}
  li {{
    margin-bottom: 1.5px;
  }}
  .degree {{
    font-weight: 700;
    margin-bottom: 1px;
  }}
  .certs {{
    color: #1f2937;
  }}
</style>
</head>
<body>
  <div class="name">{e(data.name)}</div>
  <div class="headline">{e(data.headline)}</div>
  <div class="contact">{e(data.contact_line)}</div>

  <h2>Professional Summary</h2>
  <p>{e(data.summary)}</p>

  <h2>Professional Experience</h2>
  {"".join(exp_html)}

  <h2>Key Projects</h2>
  <ul>{proj_html}</ul>

  <h2>Core Skills</h2>
  <p>{skills_line}</p>

  <h2>Education &amp; Professional Development</h2>
  <div class="degree">{e(data.education.degree)}</div>
  {certs_html}
</body>
</html>"""


def export_one_page_pdf(data: PdfPayload) -> bytes:
    """Export HTML to PDF via headless Edge/Chrome, auto-scaling to guarantee 1 page."""
    browser = find_browser()
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        html_path = tmp / "resume.html"
        pdf_path = tmp / "resume.pdf"
        last_bytes = b""

        for scale in (1.0, 0.94, 0.89, 0.84):
            html_path.write_text(render_resume_html(data, scale=scale), encoding="utf-8")
            if pdf_path.exists():
                pdf_path.unlink()
            cmd = [
                str(browser),
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={pdf_path}",
                html_path.as_uri(),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if proc.returncode != 0 or not pdf_path.exists():
                raise RuntimeError(f"Browser PDF export failed: {proc.stderr.strip()}")
            last_bytes = pdf_path.read_bytes()
            with pymupdf.open(stream=last_bytes, filetype="pdf") as doc:
                if len(doc) == 1:
                    return last_bytes

        return last_bytes


@app.get("/")
def index() -> FileResponse:
    return FileResponse(INDEX_FILE)


@app.get("/api/profile")
def get_profile() -> JSONResponse:
    path = LOCAL_PROFILE if LOCAL_PROFILE.exists() else EXAMPLE_PROFILE
    data = json.loads(path.read_text(encoding="utf-8"))
    ai_ready = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    return JSONResponse({"profile": data, "is_local": LOCAL_PROFILE.exists(), "ai_ready": ai_ready})


@app.post("/api/pdf")
def create_pdf(payload: PdfPayload) -> Response:
    try:
        pdf_bytes = export_one_page_pdf(payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    safe_name = "".join(c for c in payload.filename if c.isalnum() or c in ("-", "_", ".")).strip(".")
    if not safe_name.lower().endswith(".pdf"):
        safe_name = f"{safe_name or 'Tailored_Resume'}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@app.post("/api/tailor-ai")
def tailor_with_ai(payload: AiTailorPayload) -> JSONResponse:
    key = payload.api_key.strip() or os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise HTTPException(status_code=400, detail="No Gemini API key provided; use built-in local tailoring.")

    try:
        from google import genai
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"google-genai unavailable: {exc}") from exc

    brag_instruction = (
        "Position the candidate decisively as an absolute, no-doubt top fit for this exact role. "
        "Lead with strong ownership verbs (Spearheaded, Architected, Scaled, Engineered, Owned), "
        "mirror the JD's exact terminology, spotlight all quantifiable wins and metrics present in Candidate Profile JSON, "
        "and highlight deep capability across all matching skills—while NEVER inventing fake employers, fake degrees, or fabricated metrics."
        if payload.brag_mode
        else "Keep framing sharp, confident, ATS-aligned, and strictly grounded in the candidate's real background without fabricating employers, degrees, or metrics."
    )
    role_hint = (
        f"Requested Target Title: {payload.role_override.strip()}"
        if payload.role_override.strip()
        else "Extract the exact job title/position from the Job Description."
    )
    prompt = f"""You are an elite executive resume strategist and ATS optimization specialist.
Rewrite the candidate's entire resume so that a recruiter or hiring manager reading the JD feels without any doubt that this candidate was built for this exact role.

Rules:
1. Keep strictly to real facts from Candidate Profile JSON (same employers, roles/titles—you may add brief parenthetical focus if helpful, exact dates, exact education, and real numbers). Do NOT fabricate employers, degrees, or fake numbers.
2. Mirror the Job Description's exact keywords, tools, KPIs, and phrasing naturally across Headline, Summary, ALL Experience entries, Key Projects, and Core Skills.
3. Headline format MUST connect the exact JD position directly to the candidate's core identity and specialisation, like:
   "<Exact JD Job Title> | Digital Marketing & AI Automation Specialist (Specialised in <top 2-3 JD focus areas>)"
   (Use "Specialised" for AU/UK/SG/NZ/MY/HK and "Specialized" for US/JP/KR/India/SEA; keep it concise to 1-2 clean lines.)
4. Keep it crisp enough to fit on ONE single page:
   - summary: 3-4 high-density sentences.
   - experience: array preserving all experience entries from Candidate Profile JSON in reverse chronological order (keeping each role's original note, e.g. Part-Time Project): 5-6 punchy impact bullets for the most recent role and 1-2 bullets for earlier roles.
   - projects: all 3 projects rewritten to connect directly to JD needs.
   - skills: 14-18 high-signal skills ordered by JD priority.
   - fit_pitch: 2 short sentences explaining why this tailored resume makes the candidate an undeniable fit for this JD.
5. Follow the Target Market & Country Standards (spelling, tone, remote readiness).

Return ONLY valid JSON with exact keys:
{{
  "headline": "...",
  "summary": "...",
  "experience": [{{"role": "...", "company": "...", "dates": "...", "note": "...", "bullets": ["..."]}}],
  "projects": [{{"name": "...", "description": "..."}}],
  "skills": ["..."],
  "fit_pitch": "..."
}}

Track: {payload.track}
{role_hint}
Target Market: {payload.country_label}
Country Standards: {payload.country_rules}
Emphasis Areas: {", ".join(payload.emphasis) or "Full JD Alignment"}
Framing Style: {brag_instruction}

Candidate Profile JSON:
{json.dumps(payload.profile, ensure_ascii=False)}

Job Description:
{payload.jd[:8000]}
"""
    client = genai.Client(api_key=key)
    last_err = None
    resp = None
    for model_name in ("gemini-3.5-flash", "gemini-flash-latest"):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            break
        except Exception as exc:
            last_err = exc
    if resp is None:
        raise HTTPException(status_code=502, detail=f"Gemini request failed: {last_err}") from last_err

    try:
        parsed = json.loads(resp.text)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="AI returned invalid JSON.") from exc
    return JSONResponse(parsed)


def get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "786"))
    lan_ip = get_lan_ip()
    print(f"\nResume Tailor running:")
    print(f"  Desktop: http://localhost:{port}")
    print(f"  Phone (same Wi-Fi): http://{lan_ip}:{port}\n")
    uvicorn.run(app, host="0.0.0.0", port=port)
