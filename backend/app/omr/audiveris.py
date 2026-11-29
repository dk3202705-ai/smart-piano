"""Audiveris integration (https://github.com/Audiveris/audiveris).

Audiveris is a Java application. We run it headless:

    Audiveris -batch -transcribe -export -output <dir> <input.pdf|png|jpg>

which writes a MusicXML (.mxl) file that `musicxml.parse_musicxml` converts to notes.
Nothing is faked: if Audiveris, Java or the output is missing, an explicit error is raised.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
from collections import deque
from pathlib import Path

from .base import (
    EngineAvailability,
    EngineUnavailableError,
    OmrEngine,
    ProgressCallback,
    RecognitionFailedError,
    RecognitionResult,
)
from .musicxml import parse_musicxml

CANDIDATES = [
    "/opt/audiveris/bin/Audiveris",
    "/usr/bin/audiveris",
    "/usr/local/bin/audiveris",
    "/usr/lib/audiveris/bin/Audiveris",
]
EXT = {"pdf": ".pdf", "png": ".png", "jpeg": ".jpg"}
INSTALL_HINT = (
    "Install Java 21+ (sudo apt install openjdk-21-jre) and the Audiveris .deb from "
    "https://github.com/Audiveris/audiveris/releases, or set AUDIVERIS_CMD to the Audiveris launcher "
    "(see README)."
)


def find_command() -> list[str] | None:
    env = os.environ.get("AUDIVERIS_CMD")
    if env:
        parts = shlex.split(env)
        if parts and (shutil.which(parts[0]) or Path(parts[0]).exists()):
            return parts
        return None
    home = os.environ.get("AUDIVERIS_HOME")
    paths = ([f"{home}/bin/Audiveris"] if home else []) + CANDIDATES
    for name in ("audiveris", "Audiveris"):
        w = shutil.which(name)
        if w:
            return [w]
    for p in paths:
        if Path(p).exists() and os.access(p, os.X_OK):
            return [p]
    return None


def java_version() -> str | None:
    java = shutil.which("java")
    if not java and os.environ.get("JAVA_HOME"):
        cand = Path(os.environ["JAVA_HOME"]) / "bin" / "java"
        java = str(cand) if cand.exists() else None
    if not java:
        return None
    try:
        out = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=15)
        m = re.search(r'version "([^"]+)"', out.stderr + out.stdout)
        return m.group(1) if m else "unknown"
    except Exception:
        return None


class AudiverisEngine(OmrEngine):
    id = "audiveris"
    display_name = "Audiveris"
    description = "Open-source optical music recognition (Java). Best accuracy for printed scores; reads PDF and images."

    def __init__(self, timeout: int | None = None):
        self.timeout = timeout or int(os.environ.get("AUDIVERIS_TIMEOUT", "600"))

    def availability(self) -> EngineAvailability:
        cmd = find_command()
        if cmd is None:
            return EngineAvailability(False, "Audiveris was not found on this machine.", hint=INSTALL_HINT)
        jv = java_version()
        # The Audiveris .deb bundles its own runtime; only warn if neither is present.
        bundled = Path(cmd[0]).resolve().parent.parent / "lib" / "runtime"
        if jv is None and not bundled.exists():
            return EngineAvailability(False, "Audiveris was found but no Java runtime is available.", hint=INSTALL_HINT)
        return EngineAvailability(True, version=f"java {jv}" if jv else "bundled runtime")

    def recognize(self, doc, progress: ProgressCallback) -> RecognitionResult:  # type: ignore[override]
        cmd = find_command()
        if cmd is None:
            raise EngineUnavailableError("Audiveris is not installed.", INSTALL_HINT)
        with tempfile.TemporaryDirectory(prefix="audiveris-") as tmp:
            tmp_dir = Path(tmp)
            inp = tmp_dir / f"score{EXT[doc.kind]}"
            shutil.copyfile(doc.path, inp)
            out = tmp_dir / "out"
            out.mkdir()
            args = [*cmd, "-batch", "-transcribe", "-export", "-output", str(out), str(inp)]
            progress("Starting Audiveris…", 0.05)
            tail: deque[str] = deque(maxlen=40)
            try:
                proc = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, cwd=tmp
                )
            except OSError as exc:
                raise EngineUnavailableError("Audiveris could not be started.", str(exc)) from exc

            timed_out = threading.Event()
            timer = threading.Timer(self.timeout, lambda: (timed_out.set(), proc.kill()))
            timer.start()
            frac = 0.1
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.rstrip()
                    if not line:
                        continue
                    tail.append(line)
                    stage = _stage_from_log(line)
                    if stage:
                        frac = min(0.9, frac + 0.04)
                        progress(stage, frac)
                    else:
                        progress("Audiveris is working…", frac)  # also lets the job manager cancel us
                proc.wait()
            except BaseException:
                proc.kill()
                raise
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()

            log_tail = "\n".join(tail)
            if timed_out.is_set():
                raise RecognitionFailedError(f"Audiveris took longer than {self.timeout} s and was stopped.", log_tail)
            files = sorted(p for p in out.rglob("*") if p.suffix.lower() in (".mxl", ".musicxml", ".xml") and p.is_file())
            if proc.returncode != 0 and not files:
                raise RecognitionFailedError(f"Audiveris failed (exit code {proc.returncode}).", log_tail)
            if not files:
                raise RecognitionFailedError(
                    "Audiveris finished but produced no MusicXML. It most likely found no recognizable music in this file.",
                    log_tail,
                )
            progress("Reading Audiveris output…", 0.95)
            result = _merge([parse_musicxml(f.read_bytes(), engine=self.id) for f in files])
            result.page_count = max(result.page_count, doc.page_count)
            result.warnings.insert(
                0,
                "Audiveris does not report note positions, so the sheet is not highlighted during playback.",
            )
            return result


def _stage_from_log(line: str) -> str | None:
    low = line.lower()
    if "sheet" in low and ("loading" in low or "#" in low):
        return "Analyzing sheet…"
    for key, msg in (
        ("scale", "Measuring staff scale…"),
        ("grid", "Detecting staves and barlines…"),
        ("heads", "Finding noteheads…"),
        ("stems", "Linking stems…"),
        ("rhythms", "Resolving rhythms…"),
        ("export", "Exporting MusicXML…"),
    ):
        if key in low:
            return msg
    return None


def _merge(results: list[RecognitionResult]) -> RecognitionResult:
    first = results[0]
    for nxt in results[1:]:
        offset = max((m.end_beat for m in first.measures), default=0.0)
        m_off = len(first.measures)
        for n in nxt.notes:
            n.start_beat += offset
            n.measure += m_off
        for m in nxt.measures:
            m.index += m_off
            m.start_beat += offset
            m.end_beat += offset
        first.notes += nxt.notes
        first.measures += nxt.measures
        first.warnings += nxt.warnings
        first.page_count += nxt.page_count
    return first
