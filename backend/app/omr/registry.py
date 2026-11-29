"""Engine registry. Order = preference for engine="auto"."""
from __future__ import annotations

import logging

from .audiveris import AudiverisEngine
from .base import EngineAvailability, OmrEngine

log = logging.getLogger(__name__)


class _Missing(OmrEngine):
    """Placeholder shown when an engine module cannot be imported."""

    def __init__(self, id: str, name: str, reason: str):
        self.id, self.display_name, self.description, self._reason = id, name, "Not loadable.", reason

    def availability(self) -> EngineAvailability:
        return EngineAvailability(False, self._reason)

    def recognize(self, doc, progress):  # pragma: no cover
        raise NotImplementedError


def build_engines() -> list[OmrEngine]:
    engines: list[OmrEngine] = [AudiverisEngine()]
    try:
        from .builtin.engine import BuiltinOpenCvEngine

        engines.append(BuiltinOpenCvEngine())
    except Exception as exc:  # noqa: BLE001
        log.warning("Built-in OMR engine unavailable: %s", exc)
        engines.append(_Missing("builtin", "Built-in OpenCV recognizer", f"Failed to load: {exc}"))
    return engines
