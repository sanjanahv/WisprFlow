from __future__ import annotations

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import landscape, A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "pdf" / "FlowFiles_Pitch.pdf"
SCREENSHOT = ROOT / "docs" / "screenshots" / "desktop-results.png"
W, H = landscape(A4)
INK = HexColor("#1d211f")
MUTED = HexColor("#69716d")
ACCENT = HexColor("#4057c8")
PAPER = HexColor("#f4f3ee")
WHITE = HexColor("#ffffff")
LINE = HexColor("#dcdad2")


def paragraph(canvas: Canvas, text: str, x: float, y: float, width: float, size: int = 15, color=INK, leading: int | None = None) -> float:
    style = ParagraphStyle("pitch", fontName="Helvetica", fontSize=size, leading=leading or int(size * 1.35), textColor=color, alignment=TA_LEFT)
    item = Paragraph(text, style)
    _, height = item.wrap(width, H)
    item.drawOn(canvas, x, y - height)
    return y - height


def title(canvas: Canvas, number: str, heading: str, subheading: str) -> float:
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, W, H, fill=1, stroke=0)
    canvas.setFillColor(ACCENT)
    canvas.setFont("Helvetica-Bold", 10)
    canvas.drawString(54, H - 48, f"FLOWFILES  /  {number}")
    canvas.setFillColor(INK)
    canvas.setFont("Helvetica-Bold", 31)
    canvas.drawString(54, H - 91, heading)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 14)
    canvas.drawString(54, H - 116, subheading)
    return H - 148


def footer(canvas: Canvas, page: int) -> None:
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(54, 28, "Independent Wispr-inspired prototype - synthetic demo workspace")
    canvas.drawRightString(W - 54, 28, str(page))


def card(canvas: Canvas, x: float, y: float, width: float, height: float, label: str, value: str, note: str) -> None:
    canvas.setFillColor(WHITE)
    canvas.setStrokeColor(LINE)
    canvas.roundRect(x, y - height, width, height, 12, fill=1, stroke=1)
    canvas.setFillColor(ACCENT)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.drawString(x + 16, y - 24, label.upper())
    canvas.setFillColor(INK)
    canvas.setFont("Helvetica-Bold", 24)
    canvas.drawString(x + 16, y - 55, value)
    paragraph(canvas, note, x + 16, y - 69, width - 32, 9, MUTED, 12)


def make() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    canvas = Canvas(str(OUTPUT), pagesize=(W, H), pageCompression=1)
    canvas.setTitle("FlowFiles - Voice-first file automation")
    canvas.setAuthor("FlowFiles team")

    y = title(canvas, "01", "Speak once. Let the system do the work.", "Voice-first file retrieval and safe organization for multilingual India.")
    paragraph(canvas, "<b>The problem:</b> useful files disappear behind opaque names, screenshots, scattered notes and manual folder work.", 54, y, 365, 18)
    paragraph(canvas, "<b>The product:</b> one spoken request searches actual contents and photographs. Read actions happen immediately; modifications get one exact confirmation and undo.", 54, y - 108, 365, 18)
    canvas.setFillColor(INK)
    canvas.roundRect(470, 126, 300, 225, 20, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica-Bold", 23)
    canvas.drawString(500, 305, "FlowFiles")
    canvas.setFont("Helvetica", 13)
    canvas.drawString(500, 276, "Voice -> evidence -> action -> undo")
    canvas.setFillColor(HexColor("#d9594d"))
    canvas.circle(520, 212, 24, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(559, 215, "Move my transformer papers")
    canvas.drawString(559, 197, "to Research, except surveys.")
    footer(canvas, 1)
    canvas.showPage()

    y = title(canvas, "02", "Built for real file clutter", "Students, researchers and knowledge workers who think in meaning, not filenames.")
    paragraph(canvas, "<b>Opaque filenames:</b> find a concept inside PDF, DOCX or TXT without remembering where it lives.", 54, y, 330, 16)
    paragraph(canvas, "<b>Screenshots and receipts:</b> OCR makes dates, vendors and document text searchable.", 54, y - 92, 330, 16)
    paragraph(canvas, "<b>Ordinary photographs:</b> local CLIP vectors retrieve a red bicycle or mountain lake even when there is no text.", 54, y - 184, 330, 16)
    paragraph(canvas, "<b>Multilingual commands:</b> typed Hindi, Kannada and code-mixed intent are verified; Sarvam Saaras v4 is optional for stronger cloud STT with explicit consent.", 430, y, 330, 16)
    paragraph(canvas, "<b>Pilot plan:</b> start with consented student and workplace volunteers, measure correct voice-only completion and time saved, then expand only after evidence.", 430, y - 140, 330, 16)
    footer(canvas, 2)
    canvas.showPage()

    y = title(canvas, "03", "A complete, working voice-to-action loop", "Real microphone input, hybrid retrieval, exact operations and conflict-safe undo.")
    stages = [("1", "Speak", "Browser microphone"), ("2", "Understand", "Sarvam or local Whisper"), ("3", "Retrieve", "FTS5 + MiniLM + OCR + CLIP"), ("4", "Act safely", "One approval + journal + undo")]
    x = 54
    for number, name, note in stages:
        canvas.setFillColor(WHITE)
        canvas.setStrokeColor(LINE)
        canvas.roundRect(x, y - 108, 168, 96, 12, fill=1, stroke=1)
        canvas.setFillColor(ACCENT)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(x + 14, y - 35, number)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 15)
        canvas.drawString(x + 14, y - 57, name)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 9)
        canvas.drawString(x + 14, y - 76, note)
        x += 184
    if SCREENSHOT.exists():
        image = ImageReader(str(SCREENSHOT))
        canvas.drawImage(image, 54, 52, width=728, height=252, preserveAspectRatio=True, anchor="c", mask="auto")
    footer(canvas, 3)
    canvas.showPage()

    y = title(canvas, "04", "Measured evidence, stated honestly", "Synthetic fixture corpus on Windows / Python 3.11; final release candidate dated 28 Nov 2026.")
    card(canvas, 54, y, 215, 116, "Regression", "27 / 27", "Tests passed; 0 failed. Browser workflow also passed.")
    card(canvas, 285, y, 215, 116, "Visual retrieval", "5 / 5", "Success@5 across English, Hindi and Kannada labeled photo queries.")
    card(canvas, 516, y, 215, 116, "Search latency", "0.20 s", "Median indexed visual query; p95 0.215 s.")
    card(canvas, 54, y - 142, 215, 116, "Incremental index", "0.123 s", "Unchanged fixture refresh; persisted SQLite vectors reused.")
    card(canvas, 285, y - 142, 215, 116, "Browser flow", "12.363 s", "Includes a 4 s recording under concurrent local model load.")
    card(canvas, 516, y - 142, 215, 116, "Viewports", "3 passed", "1440x900, 1280x720 and 390x844.")
    paragraph(canvas, "Earlier clean-process warm voice runs reached 1.72-2.27 s. Sub-3 s is not consistent on this hardware, so it is not presented as a universal result.", 54, 76, 680, 10, MUTED)
    footer(canvas, 4)
    canvas.showPage()

    y = title(canvas, "05", "Privacy, reliability and graceful fallback", "The demo is useful without secrets, and optional cloud speech is never silent.")
    paragraph(canvas, "<b>No-key core:</b> Faster Whisper, MiniLM, RapidOCR, CLIP and SQLite run server-side. Typed input remains available if microphone or STT fails.", 54, y, 340, 15)
    paragraph(canvas, "<b>Cloud consent:</b> Sarvam receives audio only after an explicit browser choice. The API key remains server-side; local mode cannot select cloud STT.", 54, y - 112, 340, 15)
    paragraph(canvas, "<b>Safe operations:</b> server-owned file IDs, scoped synthetic roots, immutable plans, hash checks, collision refusal, idempotency, journaling and undo.", 430, y, 340, 15)
    paragraph(canvas, "<b>Known limits:</b> uncached CLIP indexing took 376 s on this CPU and is isolated below voice priority. Human Kannada speech and live Sarvam accuracy still need consented testing.", 430, y - 128, 340, 15)
    paragraph(canvas, "<b>Deployment:</b> one Docker service, non-root runtime, health check, port 3000, no required .env or API key. Public HTTPS availability depends on an authorized hosting account.", 54, 102, 716, 13)
    footer(canvas, 5)
    canvas.showPage()

    y = title(canvas, "06", "Launch small, learn quickly, expand responsibly", "A focused pilot before claiming scale.")
    paragraph(canvas, "<b>Week 1:</b> recruit consented college and workplace testers; capture English, Hindi, Kannada and code-mixed commands.", 54, y, 340, 16)
    paragraph(canvas, "<b>Weeks 2-3:</b> measure voice-only completion, retrieval precision, time saved and correction count against manual file-manager tasks.", 54, y - 95, 340, 16)
    paragraph(canvas, "<b>Week 4:</b> improve the highest-frequency failures, validate hosted privacy messaging and decide whether a local desktop integration is justified.", 54, y - 205, 340, 16)
    canvas.setFillColor(INK)
    canvas.roundRect(430, 122, 340, 232, 18, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica-Bold", 22)
    canvas.drawString(458, 313, "Try the verified build")
    paragraph(canvas, "Repository:<br/><b>github.com/sanjanahv/WisprFlow</b><br/><br/>Start locally:<br/><b>docker compose up --build -d</b><br/><br/>Then open:<br/><b>http://localhost:3000</b>", 458, 286, 276, 13, WHITE, 20)
    footer(canvas, 6)
    canvas.save()


if __name__ == "__main__":
    make()
