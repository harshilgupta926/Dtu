"""Bounded, text-only document import for the private pitch workspace."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

MAX_FILE = 10 * 1024 * 1024
MAX_EXPANDED = 60 * 1024 * 1024
MAX_TEXT = 20000


def extract_document(name, data):
    if not data or len(data) > MAX_FILE:
        raise ValueError("Use a non-empty document up to 10 MB.")
    suffix = Path(name).suffix.lower()
    stream = BytesIO(data)
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(stream)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF files are not supported.")
        pieces = (page.extract_text() or "" for page in reader.pages[:50])
    elif suffix == ".pptx":
        from pptx import Presentation
        with ZipFile(stream) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_EXPANDED:
                raise ValueError("Expanded slide deck exceeds the extraction limit.")
        stream.seek(0)
        deck = Presentation(stream)
        pieces = (shape.text for slide in list(deck.slides)[:50] for shape in slide.shapes if shape.has_text_frame)
    else:
        raise ValueError("Use PDF or PPTX.")
    result = ""
    for piece in pieces:
        result += piece[:MAX_TEXT - len(result)] + "\n"
        if len(result) >= MAX_TEXT:
            break
    if not result.strip():
        raise ValueError("No readable text. Scanned documents require OCR.")
    return result.strip()[:MAX_TEXT]


GUIDE = {
    "Customer": "Who experiences the problem and pays for the solution?",
    "Problem": "What specific problem do customers face?",
    "Solution": "What do you provide and why is it different?",
    "Business model": "How will the business earn revenue?",
    "Evidence": "What evidence or traction can you verify?",
    "Funding": "How much do you need, in which currency, and for which funding instrument?",
    "Use of funds": "How would you use the requested funding?",
}
