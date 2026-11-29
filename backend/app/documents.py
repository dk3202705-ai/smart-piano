"""Input document validation and page rasterization (PDF / PNG / JPEG)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .omr.base import CorruptFileError, UnsupportedInputError

MAX_PAGES = 20
PDF_DPI = 200


def sniff_kind(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


@dataclass
class SourceDocument:
    path: Path
    kind: str          # "pdf" | "png" | "jpeg"
    page_count: int

    @classmethod
    def open(cls, path: Path) -> "SourceDocument":
        data = path.read_bytes()
        kind = sniff_kind(data[:16])
        if kind is None:
            raise UnsupportedInputError(
                "Unsupported file format. Upload a PDF, PNG or JPEG file.",
            )
        if kind == "pdf":
            import pymupdf

            try:
                doc = pymupdf.open(stream=data, filetype="pdf")
                if doc.needs_pass:
                    raise CorruptFileError("This PDF is password protected.")
                n = doc.page_count
                doc.close()
            except CorruptFileError:
                raise
            except Exception as exc:  # pymupdf raises various errors on corrupt files
                raise CorruptFileError("The PDF file is corrupted or unreadable.", str(exc)) from exc
            if n == 0:
                raise CorruptFileError("The PDF has no pages.")
            if n > MAX_PAGES:
                raise UnsupportedInputError(f"The PDF has {n} pages; the limit is {MAX_PAGES}.")
            return cls(path, kind, n)
        arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        if arr is None:
            raise CorruptFileError("The image file is corrupted or unreadable.")
        return cls(path, kind, 1)

    def render_pages(self, dpi: int = PDF_DPI) -> list[np.ndarray]:
        """Return pages as grayscale uint8 arrays (white background)."""
        if self.kind != "pdf":
            raw = cv2.imdecode(np.fromfile(str(self.path), np.uint8), cv2.IMREAD_UNCHANGED)
            if raw is None:
                raise CorruptFileError("The image file is corrupted or unreadable.")
            if raw.ndim == 3 and raw.shape[2] == 4:  # composite alpha on white
                alpha = raw[:, :, 3:4].astype(np.float32) / 255.0
                rgb = raw[:, :, :3].astype(np.float32) * alpha + 255.0 * (1 - alpha)
                raw = rgb.astype(np.uint8)
            if raw.ndim == 3:
                raw = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
            if raw.dtype != np.uint8:
                raw = cv2.convertScaleAbs(raw, alpha=255.0 / max(1, int(raw.max())))
            return [raw]
        import pymupdf

        pages: list[np.ndarray] = []
        try:
            doc = pymupdf.open(str(self.path))
            for page in doc:
                pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
                pages.append(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width).copy())
            doc.close()
        except Exception as exc:
            raise CorruptFileError("Could not render the PDF pages.", str(exc)) from exc
        return pages
