
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader


def extract_text(file_bytes: bytes, filename: str) -> str:
    """
    Extract text from PDF or TXT documents.
    """

    file_extension = Path(filename).suffix.lower()

    # TXT file processing
    if file_extension == ".txt":
        text = file_bytes.decode("utf-8", errors="replace")

    # PDF file processing
    elif file_extension == ".pdf":
        pdf_file = BytesIO(file_bytes)
        reader = PdfReader(pdf_file)

        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")

        pages = []

        for page in reader.pages:
            page_text = page.extract_text() or ""
            pages.append(page_text)

        text = "\n".join(pages)

    else:
        raise ValueError("Only PDF and TXT files are supported.")

    text = text.strip()

    if not text:
        raise ValueError("No readable text found in the document.")

    return text
