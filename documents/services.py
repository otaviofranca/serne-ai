"""Extração de texto dos PDFs com PyMuPDF."""
import logging

import pymupdf

logger = logging.getLogger(__name__)


class PDFExtractionError(Exception):
    pass


def extract_pdf(path):
    """Retorna (texto, número_de_páginas) do PDF no caminho informado.

    Se for PDF escaneado (só imagem) o texto volta vazio.
    """
    try:
        with pymupdf.open(path) as pdf:
            if pdf.needs_pass:
                raise PDFExtractionError("O PDF é protegido por senha.")
            pages = [page.get_text() for page in pdf]
            return "\n".join(pages).strip(), len(pages)
    except PDFExtractionError:
        raise
    except Exception as exc:  # arquivo corrompido, formato inesperado etc.
        logger.warning("Falha ao ler PDF %s: %s", path, exc)
        raise PDFExtractionError("Não foi possível ler o PDF (arquivo corrompido?).") from exc
