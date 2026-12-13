from io import BytesIO
from pathlib import Path
from pypdf import PdfReader

MAX_PDF_PAGES = 250


def extract_pages(file_bytes: bytes, filename: str) -> list[dict]:
    """Extract readable text while preserving exact 1-based page numbers for PDFs."""
    extension = Path(filename).suffix.lower()
    if extension == '.txt':
        try:
            text = file_bytes.decode('utf-8-sig').strip()
        except UnicodeDecodeError as exc:
            raise ValueError('TXT files must use UTF-8 encoding.') from exc
        if not text:
            raise ValueError('No readable text found in the document. Scanned PDFs need OCR, which is not enabled.')
        return [{'page_number': None, 'text': text}]

    if extension == '.pdf':
        try:
            reader = PdfReader(BytesIO(file_bytes), strict=True)
            if reader.is_encrypted:
                raise ValueError('Password-protected PDFs are not supported.')
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(f'PDFs are limited to {MAX_PDF_PAGES} pages.')
            pages = []
            for p_idx, page in enumerate(reader.pages, start=1):
                raw = (page.extract_text() or '').strip()
                if raw:
                    pages.append({'page_number': p_idx, 'text': raw})
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError('The PDF could not be read. Check that it is a valid, text-based PDF.') from exc

        if not pages:
            raise ValueError('No readable text found in the document. Scanned PDFs need OCR, which is not enabled.')
        return pages

    raise ValueError('Only PDF and TXT files are supported.')


def extract_text(file_bytes: bytes, filename: str) -> str:
    pages = extract_pages(file_bytes, filename)
    return '\n'.join(p['text'] for p in pages).strip()
