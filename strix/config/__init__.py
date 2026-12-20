"""Strix application settings.

Public surface:

- :class:`Settings` — composite model. Get via :func:`load_settings`.
- :class:`LlmSettings`, :class:`RuntimeSettings`, :class:`RecordingSettings`,
  :class:`IntegrationSettings` — sub-models, attribute-accessed off
  ``Settings``.
- :func:`load_settings` — memoized resolve (env > JSON file > defaults).
- :func:`apply_config_override` — switch the JSON source to a custom path.
- :func:`persist_current` — write currently-set env vars to the active file.
"""

from strix.config.loader import (
    apply_config_override,
    load_settings,
    persist_current,
)
from strix.config.settings import (
    ActionApprovalSettings,
    ContextSettings,
    DedupeSettings,
    IntegrationSettings,
    LlmSettings,
    RecordingSettings,
    RuntimeSettings,
    Settings,
)


__all__ = [
    "ActionApprovalSettings",
    "ContextSettings",
    "DedupeSettings",
    "IntegrationSettings",
    "LlmSettings",
    "RecordingSettings",
    "RuntimeSettings",
    "Settings",
    "apply_config_override",
    "load_settings",
    "persist_current",
]
