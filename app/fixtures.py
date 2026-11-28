from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path


def _set_mtime(path: Path, iso_date: str) -> None:
    timestamp = datetime.fromisoformat(iso_date).replace(tzinfo=timezone.utc).timestamp()
    os.utime(path, (timestamp, timestamp))


def generate_fixture_corpus(root: Path) -> None:
    """Create deterministic, synthetic, correctly formatted demo documents."""
    marker = root / ".fixture-version-4"
    if marker.exists():
        return

    from docx import Document
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas

    pdfs = {
        "Downloads/rp_1049.pdf": (
            "Sparse Attention for Long-Context Transformers",
            "This research paper evaluates local and global self-attention patterns for efficient transformer encoders. The method reduces quadratic memory while retaining retrieval accuracy.",
        ),
        "Downloads/rp_2931.pdf": (
            "Encoder Decoder Architecture Experiments",
            "This research paper studies multi-head attention, positional encoding, residual connections, and encoder-decoder transformer architecture.",
        ),
        "Downloads/rp_7710.pdf": (
            "Survey of Transformer Models",
            "A survey and literature review covering transformer architecture, attention mechanisms, and language models.",
        ),
        "Downloads/electrical_88.pdf": (
            "Power Transformer Service Manual",
            "Inspection of electrical transformer coils, oil temperature, substations, voltage ratio, and insulation resistance.",
        ),
        "Academics/quantum_07.pdf": (
            "Quantum Computing Notes",
            "Qubits, superposition, entanglement, Bloch spheres, and quantum error correction fundamentals.",
        ),
    }
    for relative, (title, body) in pdfs.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            canvas = Canvas(str(path), pagesize=A4)
            canvas.setTitle(title)
            canvas.setFont("Helvetica-Bold", 16)
            canvas.drawString(72, 790, title)
            text = canvas.beginText(72, 750)
            text.setFont("Helvetica", 11)
            for line in body.split(". "):
                text.textLine(line.strip() + ("." if not line.endswith(".") else ""))
            canvas.drawText(text)
            canvas.save()

    documents = {
        "Internship/x_220.docx": ["Internship application pack", "Resume checklist, cover letter, portfolio, interview preparation, and offer letter."],
        "Academics/sem_notes_13.docx": ["Attention mechanism notes", "Queries, keys, and values compute contextual token representations. Self-attention connects distant words."],
        "Receipts/invoice_739.docx": ["Synthetic hostel bill", "Hostel accommodation bill dated 12 November 2026. Amount: synthetic INR 8,500. No real identity."],
    }
    for relative, paragraphs in documents.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            document = Document()
            document.add_heading(paragraphs[0], 0)
            for paragraph in paragraphs[1:]:
                document.add_paragraph(paragraph)
            document.save(path)

    text_documents = {
        "Downloads/a91.txt": "Graph neural network notes about message passing, molecular graphs, and node classification.",
        "Downloads/b17.txt": "Convolutional neural networks for image classification, pooling, kernels, and augmentation.",
        "Downloads/c44.txt": "Database systems lecture covering transactions, serializability, indexes, and query planning.",
        "Downloads/d08.txt": "Operating systems notes about scheduling, virtual memory, synchronization, and deadlocks.",
        "Downloads/e63.txt": "A review article surveying large language model evaluation and hallucination benchmarks.",
        "Academics/notes_18.txt": "Compiler design: lexical analysis, parsing, intermediate representation, and optimization.",
        "Academics/notes_27.txt": "Computer networks: TCP congestion control, routing, DNS, and reliable transport.",
        "Academics/notes_32.txt": "Discrete mathematics: combinatorics, graph theory, recurrence relations, and proofs.",
        "Academics/notes_55.txt": "Machine learning optimization with gradient descent, regularization, and cross validation.",
        "Academics/notes_89.txt": "Natural language processing notes on tokenization, morphology, and named entity recognition.",
        "Receipts/bill_104.txt": "Synthetic electricity bill for October 2026. Energy usage and amount due. No real account.",
        "Receipts/bill_205.txt": "Synthetic internet service invoice for November 2026. No real customer information.",
        "Receipts/order_331.txt": "Synthetic bookstore purchase: algorithms textbook and notebooks. Paid receipt.",
        "Internship/company_a.txt": "Software engineering internship description covering Python APIs and automated testing.",
        "Internship/company_b.txt": "Data science internship description covering statistics, SQL, and visualization.",
        "Projects/voice_idea.txt": "Voice-first utility concept: concise speech, one confirmation, deterministic file actions, and undo.",
        "Projects/mobile_idea.txt": "Campus navigation mobile application with accessible maps and offline directions.",
        "Personal/travel_plan.txt": "Synthetic travel packing checklist for a train journey. No ticket or booking details.",
    }
    for relative, content in text_documents.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(content, encoding="utf-8")

    screenshots = {
        "Screenshots/img_4832.png": ["FLIGHT TICKET", "Bengaluru to Delhi", "Travel: 19 October 2026", "Synthetic demo only"],
        "Screenshots/img_9127.png": ["COLLEGE FEE RECEIPT", "Tuition fee paid", "Date: 02 November 2026", "Synthetic demo only"],
        "Screenshots/img_5520.png": ["RESTAURANT BILL", "Masala dosa and coffee", "Date: 14 November 2026", "Synthetic demo only"],
    }
    for relative, lines in screenshots.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            image = Image.new("RGB", (1100, 650), "white")
            draw = ImageDraw.Draw(image)
            font = ImageFont.load_default(size=38)
            for index, line in enumerate(lines):
                draw.text((80, 85 + index * 105), line, fill="#17221c", font=font)
            image.save(path)

    photo = root / "Photos/photo_3081.jpg"
    photo.parent.mkdir(parents=True, exist_ok=True)
    if not photo.exists():
        image = Image.new("RGB", (900, 600), "#b7d9ee")
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 380, 900, 600), fill="#5f9d59")
        draw.ellipse((330, 210, 560, 430), fill="#db504a", outline="#202020", width=10)
        draw.line((370, 320, 520, 320), fill="#202020", width=14)
        image.save(photo, quality=90)

    assets = Path(__file__).parent / "fixture_assets"
    for opaque_name in ("p_7f21.png", "p_a913.png", "p_c204.png"):
        target = root / "Photos" / opaque_name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(assets / opaque_name, target)

    _set_mtime(root / "Screenshots/img_4832.png", "2026-10-19T10:00:00")
    _set_mtime(root / "Screenshots/img_9127.png", "2026-11-02T10:00:00")
    marker.write_text("synthetic fixture corpus v4", encoding="utf-8")
