"""API data transfer objects (camelCase JSON for the TypeScript frontend)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from .omr.base import RecognitionResult


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class BBoxDto(Camel):
    x: float
    y: float
    w: float
    h: float


class NoteDto(Camel):
    midi: int
    start_beat: float
    duration_beats: float
    staff: int
    voice: int
    velocity: int
    measure: int
    page: int
    bbox: Optional[BBoxDto] = None


class MeasureDto(Camel):
    index: int
    page: int
    start_beat: float
    end_beat: float
    bbox: Optional[BBoxDto] = None


class TempoDto(Camel):
    beat: float
    bpm: float


class TimeSigDto(Camel):
    beat: float
    numerator: int
    denominator: int


class ResultDto(Camel):
    engine: str
    engine_name: str
    page_count: int
    supports_highlight: bool
    tempos: list[TempoDto]
    tempo_source: str
    time_signatures: list[TimeSigDto]
    time_signature_source: str
    key_fifths: Optional[int] = None
    notes: list[NoteDto]
    measures: list[MeasureDto]
    warnings: list[str]
    stats: dict
    midi_url: Optional[str] = None


class ErrorDto(Camel):
    code: str
    message: str
    details: Optional[str] = None


class JobDto(Camel):
    job_id: str
    status: str
    stage: str
    progress: float
    engine: Optional[str] = None
    error: Optional[ErrorDto] = None
    result: Optional[ResultDto] = None


class EngineDto(Camel):
    id: str
    name: str
    description: str
    available: bool
    version: Optional[str] = None
    reason: Optional[str] = None
    hint: Optional[str] = None


class HealthDto(Camel):
    status: str
    version: str
    engines: list[EngineDto]


def result_to_dto(r: RecognitionResult, engine_name: str, midi_url: str | None) -> ResultDto:
    def bb(b):
        return BBoxDto(x=b.x, y=b.y, w=b.w, h=b.h) if b else None

    return ResultDto(
        engine=r.engine,
        engine_name=engine_name,
        page_count=r.page_count,
        supports_highlight=r.supports_highlight,
        tempos=[TempoDto(beat=b, bpm=t) for b, t in r.tempos],
        tempo_source=r.tempo_source,
        time_signatures=[TimeSigDto(beat=b, numerator=n, denominator=d) for b, n, d in r.time_signatures],
        time_signature_source=r.time_signature_source,
        key_fifths=r.key_fifths,
        notes=[
            NoteDto(
                midi=n.midi, start_beat=n.start_beat, duration_beats=n.duration_beats, staff=n.staff,
                voice=n.voice, velocity=n.velocity, measure=n.measure, page=n.page, bbox=bb(n.bbox),
            )
            for n in r.notes
        ],
        measures=[
            MeasureDto(index=m.index, page=m.page, start_beat=m.start_beat, end_beat=m.end_beat, bbox=bb(m.bbox))
            for m in r.measures
        ],
        warnings=r.warnings,
        stats=r.stats,
        midi_url=midi_url,
    )
