"""OMR engine contract.

Every recognizer (Audiveris, the built-in OpenCV engine, ...) implements
`OmrEngine` and returns a `RecognitionResult`. Nothing in here may fabricate
results: when recognition fails an `OmrError` subclass must be raised.

Coordinates: all `BBox` values are normalized (0..1) relative to the ORIGINAL
page image (top-left origin) so the frontend can draw overlays at any zoom.
Time: all musical positions are in quarter-note beats from the piece start.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Optional

ProgressCallback = Callable[[str, float], None]  # (stage message, fraction 0..1)


class OmrError(Exception):
    """Base class for user-presentable recognition errors."""

    code = "omr_error"

    def __init__(self, message: str, details: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.details = details


class CorruptFileError(OmrError):
    code = "corrupt_file"


class UnsupportedInputError(OmrError):
    """File type / content that cannot be handled (wrong format, too large...)."""

    code = "unsupported_input"


class UnsupportedSheetError(OmrError):
    """Readable image, but not engraved music this engine can read (no staves, handwriting, ...)."""

    code = "unsupported_sheet"


class RecognitionFailedError(OmrError):
    code = "recognition_failed"


class EngineUnavailableError(OmrError):
    code = "engine_unavailable"


@dataclass
class BBox:
    x: float
    y: float
    w: float
    h: float


@dataclass
class RecognizedNote:
    midi: int
    start_beat: float
    duration_beats: float
    staff: int = 0            # 0 = top staff of the system, 1 = next, ...
    voice: int = 1
    velocity: int = 80
    measure: int = 1          # 1-based index into RecognitionResult.measures
    page: int = 0             # 0-based
    bbox: Optional[BBox] = None


@dataclass
class RecognizedMeasure:
    index: int                # 1-based, global across pages
    page: int
    start_beat: float
    end_beat: float
    bbox: Optional[BBox] = None   # covers all staves of the system for that measure


@dataclass
class RecognitionResult:
    engine: str
    notes: list[RecognizedNote]
    measures: list[RecognizedMeasure]
    tempos: list[tuple[float, float]]                     # (beat, bpm); first entry at beat 0
    time_signatures: list[tuple[float, int, int]]         # (beat, numerator, denominator)
    tempo_source: str = "default"                         # "detected" | "default"
    time_signature_source: str = "default"                # "detected" | "inferred" | "default"
    key_fifths: Optional[int] = None
    page_count: int = 1
    supports_highlight: bool = False                      # notes/measures carry bboxes
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


@dataclass
class EngineAvailability:
    available: bool
    reason: Optional[str] = None      # why unavailable (shown to the user)
    version: Optional[str] = None
    hint: Optional[str] = None        # how to fix it


class OmrEngine(ABC):
    id: str = "base"
    display_name: str = "Base"
    description: str = ""

    @abstractmethod
    def availability(self) -> EngineAvailability: ...

    @abstractmethod
    def recognize(self, doc: "SourceDocument", progress: ProgressCallback) -> RecognitionResult:  # noqa: F821
        """Raise an OmrError subclass on failure. Never return invented notes."""
