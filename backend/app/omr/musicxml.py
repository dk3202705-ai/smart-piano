"""MusicXML (partwise, .xml/.musicxml/.mxl) -> RecognitionResult.

Used to read Audiveris output. Positions on the page are not part of MusicXML, so
bounding boxes are never set here (supports_highlight=False).
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field

from .base import (
    RecognitionFailedError,
    RecognitionResult,
    RecognizedMeasure,
    RecognizedNote,
)

_STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_DYNAMICS = {
    "ppp": 33, "pp": 49, "p": 64, "mp": 80, "mf": 96, "f": 112, "ff": 122, "fff": 127,
    "sf": 112, "sfz": 120, "fp": 100,
}
_UNIT_BEATS = {"whole": 4.0, "half": 2.0, "quarter": 1.0, "eighth": 0.5, "16th": 0.25, "32nd": 0.125}


def _strip_ns(root: ET.Element) -> None:
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def extract_xml(data: bytes) -> bytes:
    """Return raw MusicXML bytes from either plain XML or a compressed .mxl container."""
    if data[:2] == b"PK":
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise RecognitionFailedError("The MusicXML archive is corrupted.", str(exc)) from exc
        name = None
        if "META-INF/container.xml" in zf.namelist():
            cont = ET.fromstring(zf.read("META-INF/container.xml"))
            _strip_ns(cont)
            rf = cont.find(".//rootfile")
            if rf is not None:
                name = rf.get("full-path")
        if not name:
            cands = [n for n in zf.namelist() if n.lower().endswith((".xml", ".musicxml")) and not n.startswith("META-INF")]
            if not cands:
                raise RecognitionFailedError("The MusicXML archive contains no score file.")
            name = cands[0]
        return zf.read(name)
    return data


@dataclass
class _Open:
    note: RecognizedNote


@dataclass
class _State:
    warnings: list[str] = field(default_factory=list)
    grace: int = 0
    repeats: bool = False


def _int(el: ET.Element | None, default: int = 0) -> int:
    try:
        return int(float(el.text)) if el is not None and el.text else default
    except ValueError:
        return default


def _tempo_from_direction(d: ET.Element) -> float | None:
    sound = d.find("sound")
    if sound is not None and sound.get("tempo"):
        try:
            return float(sound.get("tempo"))
        except ValueError:
            pass
    met = d.find(".//metronome")
    if met is not None:
        unit = met.findtext("beat-unit", "quarter")
        pm = met.findtext("per-minute")
        if pm and re.fullmatch(r"\s*\d+(\.\d+)?\s*", pm):
            beats = _UNIT_BEATS.get(unit, 1.0) * (1.5 if met.find("beat-unit-dot") is not None else 1.0)
            return float(pm) * beats
    return None


def parse_musicxml(data: bytes, engine: str = "musicxml") -> RecognitionResult:
    xml = extract_xml(data)
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise RecognitionFailedError("The MusicXML output is not valid XML.", str(exc)) from exc
    _strip_ns(root)
    if root.tag == "score-timewise":
        raise RecognitionFailedError("Timewise MusicXML is not supported.")
    parts = root.findall("part")
    if not parts:
        raise RecognitionFailedError("The MusicXML file contains no parts.")

    st = _State()
    notes: list[RecognizedNote] = []
    measures: list[RecognizedMeasure] = []
    tempos: list[tuple[float, float]] = []
    sigs: list[tuple[float, int, int]] = []
    key_fifths: int | None = None
    staff_base = 0
    pages = 1

    for pi, part in enumerate(parts):
        divisions = 1
        beat_cursor = 0.0
        page = 0
        staves = 1
        for m in part.iter("staves"):
            staves = max(staves, _int(m, 1))
        for n in part.iter("staff"):
            staves = max(staves, _int(n, 1))
        open_ties: dict[tuple[int, int, int], RecognizedNote] = {}
        velocity = 80

        for mi, meas in enumerate(part.findall("measure"), start=1):
            if meas.find("print") is not None and meas.find("print").get("new-page") == "yes" and mi > 1:
                page += 1
                pages = max(pages, page + 1)
            pos = 0
            max_pos = 0
            last_start = 0
            m_start = beat_cursor

            for el in meas:
                tag = el.tag
                if tag == "attributes":
                    if el.find("divisions") is not None:
                        divisions = max(1, _int(el.find("divisions"), 1))
                    k = el.find("key/fifths")
                    if k is not None and key_fifths is None:
                        key_fifths = _int(k)
                    t = el.find("time")
                    if t is not None and pi == 0:
                        b = t.findtext("beats", "4")
                        num = sum(int(x) for x in re.findall(r"\d+", b)) or 4
                        den = _int(t.find("beat-type"), 4) or 4
                        at = m_start + pos / divisions
                        if not sigs or sigs[-1][1:] != (num, den):
                            sigs.append((at, num, den))
                elif tag == "direction" or tag == "sound":
                    d = el if tag == "direction" else ET.Element("direction")
                    if tag == "sound":
                        d.append(el)
                    bpm = _tempo_from_direction(d)
                    if bpm and pi == 0:
                        at = m_start + pos / divisions
                        if tempos and abs(tempos[-1][0] - at) < 1e-6:
                            tempos[-1] = (at, bpm)
                        elif not tempos or abs(tempos[-1][1] - bpm) > 1e-6:
                            tempos.append((at, bpm))
                    for dyn in d.findall(".//dynamics/*"):
                        if dyn.tag in _DYNAMICS:
                            velocity = _DYNAMICS[dyn.tag]
                    snd = d.find("sound")
                    if snd is not None and snd.get("dynamics"):
                        try:
                            velocity = max(20, min(127, int(float(snd.get("dynamics")) * 0.9)))
                        except ValueError:
                            pass
                elif tag == "backup":
                    pos -= _int(el.find("duration"))
                    pos = max(0, pos)
                elif tag == "forward":
                    pos += _int(el.find("duration"))
                    max_pos = max(max_pos, pos)
                elif tag == "barline":
                    if el.find("repeat") is not None:
                        st.repeats = True
                elif tag == "note":
                    if el.find("grace") is not None:
                        st.grace += 1
                        continue
                    dur = _int(el.find("duration"))
                    is_chord = el.find("chord") is not None
                    start = last_start if is_chord else pos
                    if not is_chord:
                        last_start = pos
                    if el.find("rest") is None and el.find("pitch") is not None and dur > 0:
                        p = el.find("pitch")
                        step = p.findtext("step", "C")
                        octave = _int(p.find("octave"), 4)
                        alter = p.findtext("alter")
                        midi = (octave + 1) * 12 + _STEP.get(step, 0) + (round(float(alter)) if alter else 0)
                        staff = _int(el.find("staff"), 1) - 1
                        voice = _int(el.find("voice"), 1)
                        start_beat = m_start + start / divisions
                        ties = {t.get("type") for t in el.findall("tie")}
                        key = (staff, voice, midi)
                        tied_to = open_ties.get(key) if "stop" in ties else None
                        if tied_to is not None and abs((tied_to.start_beat + tied_to.duration_beats) - start_beat) < 1e-3:
                            tied_to.duration_beats += dur / divisions
                            if "start" not in ties:
                                del open_ties[key]
                        else:
                            note = RecognizedNote(
                                midi=max(0, min(127, midi)),
                                start_beat=start_beat,
                                duration_beats=dur / divisions,
                                staff=staff_base + staff,
                                voice=voice,
                                velocity=velocity,
                                measure=mi,
                                page=page,
                            )
                            notes.append(note)
                            if "start" in ties:
                                open_ties[key] = note
                    if not is_chord:
                        pos += dur
                    max_pos = max(max_pos, pos)

            beat_cursor = m_start + max_pos / divisions
            if pi == 0:
                measures.append(RecognizedMeasure(index=mi, page=page, start_beat=m_start, end_beat=beat_cursor))
        staff_base += staves

    if not notes:
        raise RecognitionFailedError("The score was read but contains no notes.")
    if st.grace:
        st.warnings.append(f"{st.grace} grace note(s) were skipped.")
    if st.repeats:
        st.warnings.append("Repeat signs were found; the piece is played once without repeats.")

    notes.sort(key=lambda n: (n.start_beat, n.midi))
    tempo_source = "detected" if tempos else "default"
    if not tempos or tempos[0][0] > 1e-6:
        tempos.insert(0, (0.0, tempos[0][1] if tempos else 120.0))
    if not sigs:
        sigs.append((0.0, 4, 4))
        ts_source = "default"
    else:
        ts_source = "detected"
        if sigs[0][0] > 1e-6:
            sigs.insert(0, (0.0, sigs[0][1], sigs[0][2]))
    return RecognitionResult(
        engine=engine,
        notes=notes,
        measures=measures,
        tempos=tempos,
        time_signatures=sigs,
        tempo_source=tempo_source,
        time_signature_source=ts_source,
        key_fifths=key_fifths,
        page_count=pages,
        supports_highlight=False,
        warnings=st.warnings,
        stats={"parts": len(parts), "measures": len(measures)},
    )
