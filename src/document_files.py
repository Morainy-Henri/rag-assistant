"""Lecture et empreintes des fichiers, sans dépendance au classifieur ni à l'API."""

from __future__ import annotations

import hashlib
import unicodedata
from io import BytesIO
from pathlib import Path

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MIME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}


class DocumentFileError(ValueError):
    """Fichier non exploitable ; son message peut être affiché à l'utilisateur."""


def safe_filename(filename: str) -> str:
    """N'accepte que des noms simples, jamais des chemins ni des caractères de contrôle."""
    if (
        not filename or filename in {".", ".."} or len(filename) > 220
        or "/" in filename or "\\" in filename
        or any(ord(char) < 32 or ord(char) == 127 for char in filename)
    ):
        raise DocumentFileError("Nom de fichier invalide.")
    return filename


def content_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def text_hash(text: str) -> str:
    """Ignore seulement les différences de normalisation Unicode et d'espacement."""
    normalized = " ".join(unicodedata.normalize("NFKC", text).split())
    return content_hash(normalized.encode("utf-8"))


def extract_text(filename: str, content: bytes) -> tuple[str, int]:
    extension = Path(filename).suffix.lower()
    try:
        if extension == ".pdf":
            import pymupdf
            with pymupdf.open(stream=content, filetype="pdf") as pdf:
                # Un saut de page (\x0c) entre chaque page : chunk.py s'en sert
                # pour numéroter les extraits (citations « p. X »).
                page_texts = [(page.get_text() or "").strip() for page in pdf]
                return "\n\x0c\n\n".join(text for text in page_texts if text), len(pdf)
        if extension == ".docx":
            from docx import Document
            document = Document(BytesIO(content))
            blocks = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        blocks.append(" | ".join(cells))
            return "\n\n".join(blocks), 0
        if extension == ".txt":
            try:
                return content.decode("utf-8-sig"), 1
            except UnicodeDecodeError:
                return content.decode("latin-1"), 1
    except Exception as exc:
        raise DocumentFileError(f"Fichier {extension.lstrip('.').upper()} illisible.") from exc
    raise DocumentFileError("Formats acceptés : PDF, TXT et DOCX.")
