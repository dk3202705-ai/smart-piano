"""Built-in OpenCV optical music recognizer.

Scope: clean, printed (engraved) piano / single-staff music at >=150 dpi.
It is a classical image-processing pipeline (staff lines -> symbols -> pitch/rhythm);
it is NOT a general-purpose OMR system. See README / `limitations` below.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

import cv2
import numpy as np

from ...documents import SourceDocument
from ..base import (
    BBox, EngineAvailability, OmrEngine, ProgressCallback, RecognitionFailedError,
    RecognitionResult, RecognizedMeasure, RecognizedNote, UnsupportedSheetError,
)
from . import analyze as A
from .layout import TARGET_UNIT, detect_staves, group_systems, leftover_staff_line_runs, normalize_page
from .symbols import CLEF_BASE, diatonic_to_midi, key_alters, label_components, remove_staff_lines

LIMITATIONS = (
    "Ties, slurs, ornaments, dynamics, articulations, tuplets, grace notes, repeats, "
    "multiple voices per staff and tempo markings are not interpreted."
)


@dataclass
class _Measure:
    page: int
    x0: float
    x1: float
    nz: object
    staves: list                      # StaffAnalysis per staff in the system
    y0: float
    y1: float
    events: list = field(default_factory=list)   # per staff: list of chords/rests
    clefs: list = field(default_factory=list)          # clef at the START of the measure, per staff
    clef_ev: list = field(default_factory=list)        # per staff: [(x, clef)] changes inside the measure
    fifths: int = 0
    time: tuple[int, int] | None = None   # time signature printed at the start of this measure


class BuiltinOpenCvEngine(OmrEngine):
    id = "builtin-opencv"
    display_name = "Built-in OpenCV recognizer"
    description = (
        "Classical image-processing recognizer for clean printed sheet music. "
        "Reads treble/bass clefs, key and time signatures, notes, chords, rests and accidentals."
    )

    def availability(self) -> EngineAvailability:
        return EngineAvailability(True, version=f"opencv {cv2.__version__}")

    # ------------------------------------------------------------------
    def recognize(self, doc: SourceDocument, progress: ProgressCallback) -> RecognitionResult:
        progress("Rendering pages", 0.02)
        pages = doc.render_pages()
        warnings: list[str] = []
        measures: list[_Measure] = []
        stats = {"pages": len(pages), "systems": 0, "staves": 0}
        first_error: Exception | None = None
        angles = []
        low_res = False

        for pi, gray in enumerate(pages):
            frac0 = 0.05 + 0.85 * pi / len(pages)
            progress(f"Analysing page {pi + 1}/{len(pages)}", frac0)
            try:
                nz = normalize_page(gray)
                staves = detect_staves(nz)
            except UnsupportedSheetError as exc:
                first_error = first_error or exc
                warnings.append(f"Page {pi + 1}: no staves found; skipped.")
                continue
            angles.append(nz.angle)
            gaps = [(b.top - a.bottom) / a.unit for a, b in zip(staves, staves[1:])]
            if gaps and min(gaps) < 1.8:
                raise UnsupportedSheetError(
                    "The staves touch each other: there is no gap between the staff-line groups "
                    f"(smallest gap {min(gaps):.1f} staff spaces; real scores leave at least ~3). This looks like "
                    "ruled staff paper or a graphic, not a score the recognizer can read reliably.",
                    f"staff gap {min(gaps):.2f} u",
                )
            missed = leftover_staff_line_runs(nz, staves)
            if missed >= 3:
                raise RecognitionFailedError(
                    f"Page {pi + 1}: some staves could not be detected ({missed} unassigned staff-line bands). "
                    "Reading only part of the page would give wrong music, so nothing was generated. "
                    "Try a larger, sharper scan or install Audiveris.",
                    f"{len(staves)} staves detected, {missed} leftover line bands",
                )
            if TARGET_UNIT / nz.scale < 6.0:
                low_res = True
            systems = group_systems(nz, staves)
            stats["systems"] += len(systems)
            stats["staves"] += len(staves)
            nl = remove_staff_lines(nz, staves)
            ps = label_components(nl, nz.thickness)
            u = float(np.median([s.unit for s in staves]))
            d = max(3, int(round(0.7 * u)) | 1)
            opened = cv2.morphologyEx(nl, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d)))
            assigned = A._assign_ccs(ps, staves)
            for si, system in enumerate(systems):
                progress(f"Page {pi + 1}: reading system {si + 1}/{len(systems)}", frac0 + 0.8 * (si + 1) / len(systems) / len(pages))
                analyses = [A.analyze_staff(nz, ps, s, assigned[s.index], opened) for s in system]
                measures.extend(self._system_measures(pi, nz, system, analyses, warnings))

        if not measures:
            if first_error:
                raise first_error
            raise UnsupportedSheetError("No staves were found in this document.")

        n_staves = max(1, stats["staves"])
        no_clef = sum(1 for w in warnings if "clef not recognised" in w)
        if n_staves >= 3 and no_clef / n_staves > 0.5:
            raise RecognitionFailedError(
                f"No clef could be read on {no_clef} of {n_staves} staves, so the pitches cannot be trusted. "
                "Every system of a real score starts with a clef; this looks like staff paper, a graphic, or a scan "
                "that is too poor to read.",
                f"{no_clef}/{n_staves} staves without a recognised clef",
            )
        progress("Building timeline", 0.93)
        if low_res and any("clef not recognised" in w for w in warnings):
            raise RecognitionFailedError(
                "The image is very small (staff lines less than ~6 px apart) and the clefs could not be read, so the "
                "notes cannot be trusted. Upload a larger version of the score (about 150 dpi or more).",
                "low resolution + unreadable clef",
            )
        result = self._build_result(measures, warnings, stats, len(pages))
        if not result.notes:
            raise RecognitionFailedError(
                "Staves were found but no notes could be read. The scan may be too low-quality, "
                "handwritten, or use notation the built-in recognizer does not support. "
                "Try a cleaner/higher-resolution file or install Audiveris.",
            )
        progress("Done", 1.0)
        if angles:
            stats["max_skew_deg"] = round(float(max(angles, key=abs)), 2)
        return result

    # ------------------------------------------------------------------
    def _system_measures(self, page, nz, system, analyses, warnings) -> list[_Measure]:
        u = system[0].unit
        hx = max(a.header.end_x for a in analyses)
        # clefs
        clefs = []
        for a in analyses:
            clef = a.header.clef
            if clef is None:
                clef = "G" if a.staff.pos_in_system == 0 and len(system) <= 2 else "F" if a.staff.pos_in_system == 1 else "G"
                warnings.append(f"Page {page + 1}: clef not recognised on a staff; assumed {'treble' if clef == 'G' else 'bass'}.")
            clefs.append(clef)
        for an in analyses:                     # staff-level notices (e.g. an unsupported 15ma bracket)
            for w in an.warnings:
                note = f"Page {page + 1}: {w}"
                if note not in warnings:
                    warnings.append(note)
        fifths_votes = [a.header.fifths for a in analyses]
        fifths = Counter(fifths_votes).most_common(1)[0][0]
        if len(set(fifths_votes)) > 1:
            warnings.append(f"Page {page + 1}: staves disagree on key signature; using {fifths:+d}.")
        time = next((a.header.time for a in analyses if a.header.time), None)
        # shared barlines
        xs = sorted(x for a in analyses for x in a.barlines)
        bounds: list[float] = []
        for x in xs:
            if bounds and x - bounds[-1] < 0.8 * u:
                continue
            bounds.append(x)
        x_end = max(a.staff.x1 for a in analyses)
        starts = [hx] + bounds
        ends = bounds + [x_end + 1]
        if bounds and x_end - bounds[-1] < 1.5 * u:   # last barline is the system end
            starts = starts[:-1]
            ends = ends[:-1]
        out: list[_Measure] = []
        y0 = system[0].top - 2.2 * u
        y1 = system[-1].bottom + 2.2 * u
        for k, (a, b) in enumerate(zip(starts, ends)):
            # clef in force at the start of this measure (changes are carried from earlier measures)
            start_clefs = []
            inside = []
            for si, an in enumerate(analyses):
                cur = clefs[si]
                for cx, cl in an.clef_changes:
                    if cx < a:
                        cur = cl
                start_clefs.append(cur)
                inside.append([(cx, cl) for cx, cl in an.clef_changes if a <= cx < b])
            m = _Measure(page, a, b, nz, analyses, y0, y1, clefs=start_clefs, clef_ev=inside, fifths=fifths,
                         time=time if k == 0 else None)
            for an in analyses:
                evs = [c for c in an.chords if a <= c.x < b] + [r for r in an.rests if a <= r.x < b]
                evs.sort(key=lambda e: e.x)
                m.events.append(evs)
            out.append(m)
        return out

    # ------------------------------------------------------------------
    @staticmethod
    def _repair_triplets(m, si, evs, nominal, index, warnings) -> None:
        """Interpret beamed groups of three eighths as triplets (duration x 2/3) ONLY if that is the one
        combination that makes the staff add up to the time signature. Evidence = arithmetic, not the '3'
        digit (that digit is often printed only on the first group and looks like a fingering number)."""
        if not evs:
            return
        total = sum(e.duration for e in evs)
        if abs(total - nominal) < 0.03:
            return
        ids = {id(e) for e in evs}
        groups = [g for g in m.staves[si].tgroups if all(id(c) in ids for c in g)]
        if not groups or len(groups) > 8:
            return
        best = None
        for mask in range(1, 1 << len(groups)):
            chosen = [groups[i] for i in range(len(groups)) if mask >> i & 1]
            t = total - sum(c.duration for g in chosen for c in g) / 3.0      # each chord 1/3 shorter
            if abs(t - nominal) < 0.03 and (best is None or len(chosen) > len(best)):
                best = chosen
        if best:
            for g in best:
                for c in g:
                    c.duration *= 2.0 / 3.0
            warnings.append(
                f"Measure {index}: {len(best)} group(s) of three beamed eighth notes were read as triplets "
                "(the bar only adds up that way; the '3' sign itself is not read)."
            )

    # ------------------------------------------------------------------
    def _build_result(self, measures: list[_Measure], warnings: list[str], stats: dict, page_count: int):
        # --- time signature
        detected = [m.time for m in measures if m.time]
        first_time = detected[0] if detected else None

        def staff_sums(m: _Measure) -> list[float]:
            return [sum(e.duration for e in evs) for evs in m.events if evs]

        nominal_src = "detected"
        if first_time:
            nominal = first_time[0] * 4.0 / first_time[1]
            ts0 = first_time
        else:
            sums = [round(max(s) * 4) / 4 for m in measures if (s := staff_sums(m))]
            cnt = Counter(sums).most_common(1)
            if cnt and cnt[0][1] >= max(2, 0.4 * len(sums)):
                nominal = cnt[0][0]
                nominal_src = "inferred"
                if abs(nominal - round(nominal)) < 1e-6:
                    ts0 = (int(round(nominal)), 4)
                else:
                    ts0 = (int(round(nominal * 2)), 8)
                warnings.append(
                    f"No time signature was recognised; inferred {ts0[0]}/{ts0[1]} from the measure contents."
                )
            else:
                nominal = 4.0
                ts0 = (4, 4)
                nominal_src = "default"
                warnings.append("No time signature was recognised and none could be inferred; assuming 4/4.")

        notes: list[RecognizedNote] = []
        out_measures: list[RecognizedMeasure] = []
        time_sigs: list[tuple[float, int, int]] = [(0.0, ts0[0], ts0[1])]
        beat = 0.0
        n_mismatch = 0
        n_huge = 0
        n_uncertain = 0
        n_rests = 0
        for mi, m in enumerate(measures):
            index = mi + 1
            if m.time and mi > 0 and m.time != time_sigs[-1][1:]:
                time_sigs.append((beat, m.time[0], m.time[1]))
                nominal = m.time[0] * 4.0 / m.time[1]
            # eighth-note triplets: scale beamed groups of three by 2/3 only when the bar adds up that way
            for si, evs in enumerate(m.events):
                self._repair_triplets(m, si, evs, nominal, index, warnings)
            sums = staff_sums(m)
            matched = any(abs(s - nominal) < 0.03 for s in sums)
            # whole-measure rests
            for evs in m.events:
                if len(evs) == 1 and isinstance(evs[0], A.RestEv) and evs[0].kind == "rest1":
                    evs[0].duration = nominal
            sums = staff_sums(m)
            matched = any(abs(s - nominal) < 0.03 for s in sums)
            if matched or not sums:
                mlen = nominal
            elif mi == 0 and max(sums) < nominal:
                mlen = max(sums)          # probably a pick-up measure (anacrusis)
            elif max(sums) < nominal:
                mlen = nominal            # notes missing: a bar is still a bar, do not shift everything after it
            else:
                mlen = max(sums)
            if sums and not matched:
                n_mismatch += 1
                if max(sums) >= 2.0 * nominal:
                    n_huge += 1
                warnings.append(
                    f"Measure {index} (page {m.page + 1}): note values add up to {max(sums):g} beats, "
                    f"expected {nominal:g}; rhythm there may be wrong."
                )
            key = key_alters(m.fifths)
            for si, evs in enumerate(m.events):
                clef = m.clefs[si]
                acc_state: dict[int, int] = {}
                tracks = [evs]
                total = sum(e.duration for e in evs)
                if total > nominal + 0.03 and evs and not any(isinstance(e, A.RestEv) for e in evs):
                    up = [e for e in evs if e.up]
                    dn = [e for e in evs if not e.up]
                    if up and dn and sum(e.duration for e in up) <= nominal + 0.03 and sum(e.duration for e in dn) <= nominal + 0.03:
                        tracks = [up, dn]
                        warnings.append(f"Measure {index}: two voices on one staff split by stem direction.")
                for vi, track in enumerate(tracks):
                    off = 0.0
                    for e in track:
                        if isinstance(e, A.RestEv):
                            off += e.duration
                            n_rests += 1
                            continue
                        for h in e.heads:
                            hclef = clef
                            for cx, cl in m.clef_ev[si]:
                                if cx <= h.cx:
                                    hclef = cl
                            d = CLEF_BASE[hclef] + h.pos
                            if h.acc:
                                alter = {"sharp": 1, "flat": -1, "natural": 0}[h.acc]
                                acc_state[d] = alter
                            else:
                                alter = acc_state.get(d, key.get(d % 7, 0))
                            midi = diatonic_to_midi(d, alter)
                            for ox0, ox1, osh in m.staves[si].ottava:
                                if ox0 <= h.cx <= ox1:
                                    midi += osh
                            if not 0 <= midi <= 127:
                                continue
                            if h.pos_err > 0.3 or e.low_conf:
                                n_uncertain += 1
                            bx, by, bw, bh = m.nz.to_orig_bbox(h.x0, h.y0, h.x1, h.y1)
                            notes.append(RecognizedNote(
                                midi=midi, start_beat=round(beat + off, 4), duration_beats=round(e.duration, 4),
                                staff=m.staves[si].staff.pos_in_system, voice=vi + 1, velocity=80,
                                measure=index, page=m.page, bbox=BBox(bx, by, bw, bh),
                            ))
                        off += e.duration
            bx, by, bw, bh = m.nz.to_orig_bbox(m.x0, m.y0, m.x1, m.y1)
            out_measures.append(RecognizedMeasure(index, m.page, round(beat, 4), round(beat + mlen, 4), BBox(bx, by, bw, bh)))
            beat += mlen

        cells = [bool(evs) for m in measures for evs in m.events]
        n_empty = cells.count(False)
        if len(measures) >= 4 and cells and n_empty / len(cells) > 0.25:
            raise RecognitionFailedError(
                f"The result is not reliable: {n_empty} of {len(cells)} staff measures contain neither notes nor rests, "
                "so a large part of the music was not read. This usually means the image is too small, blurry or "
                "uneven. Try a larger / cleaner scan, or install Audiveris.",
                f"{n_empty}/{len(cells)} empty staff measures",
            )
        # (a bar that holds twice its nominal length usually means its barlines were not found)
        if len(measures) >= 2 and (n_mismatch / len(measures) > 0.5 or n_huge * 2 > len(measures)):
            raise RecognitionFailedError(
                f"The result is not reliable: in {n_mismatch} of {len(measures)} measures the note values do not add up "
                "to the time signature. This usually means the image is too small or blurry, or the music uses notation "
                "the built-in recognizer cannot read. Try a larger / cleaner scan or install Audiveris.",
                f"{n_mismatch}/{len(measures)} measures inconsistent",
            )
        if len(measures) >= 3 and n_mismatch / len(measures) >= 0.2:
            warnings.insert(0, (
                f"{n_mismatch} of {len(measures)} measures do not add up to the time signature: notes are missing or "
                "mis-timed there, so treat this transcription as INCOMPLETE and check it against the score."
            ))
        if n_uncertain:
            warnings.append(f"{n_uncertain} note(s) had uncertain pitch or stem detection.")
        warnings.append("Tempo markings are not read; playback uses 120 BPM (change speed in the player).")
        warnings.append(LIMITATIONS)
        stats.update({"notes": len(notes), "rests": n_rests, "measures": len(out_measures),
                      "mismatched_measures": n_mismatch})
        key0 = measures[0].fifths if measures else None
        return RecognitionResult(
            engine=self.id,
            notes=notes,
            measures=out_measures,
            tempos=[(0.0, 120.0)],
            time_signatures=time_sigs,
            tempo_source="default",
            time_signature_source=nominal_src,
            key_fifths=key0,
            page_count=page_count,
            supports_highlight=True,
            warnings=warnings,
            stats=stats,
        )
