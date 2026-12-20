"""Settings loader, override switch, and disk persistence."""

from __future__ import annotations

import json
import logging
import os
from types import UnionType
from typing import TYPE_CHECKING, Any, Union, get_args, get_origin

from pydantic import AliasChoices, BaseModel

from strix.config.inference import InferenceError
from strix.config.settings import LlmSettings, Settings
from strix.core import storage
from strix.utils.secret_files import read_secret_object, write_secret_text


if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pydantic.fields import FieldInfo


logger = logging.getLogger(__name__)


_DEFAULT_PATH: Path = storage.settings_dir() / "cli-config.json"
_override: Path | None = None
_cached: Settings | None = None

# Model, API key, and API base describe one provider connection. When the shell
# changes any of them, the stored values of the others no longer belong together
# and are dropped rather than mixed with the new value.
_LINKED_LLM_FIELDS = ("model", "api_key", "api_base")


def load_settings() -> Settings:
    """Resolve settings from env + JSON file + defaults. Memoized.

    Precedence: env vars win, then the JSON file, then field defaults.
    """
    global _cached  # noqa: PLW0603
    if _cached is None:
        source_path = _override or _DEFAULT_PATH
        init_kwargs: dict[str, Any] = _read_json_overrides(source_path)
        _cached = Settings(**init_kwargs)
        logger.debug(
            "load_settings: resolved (override=%s, file_used=%s, json_keys=%d)",
            _override is not None,
            source_path.exists(),
            sum(len(v) for v in init_kwargs.values()),
        )
    return _cached


def apply_config_override(path: Path) -> None:
    """Switch the JSON source to ``path`` and invalidate the cache."""
    global _override, _cached  # noqa: PLW0603
    _override = storage.config_file(path)
    _cached = None
    logger.info("config override applied: %s", path)


def check_inference_aliases() -> None:
    """Reject ambiguous base URLs within a single source, preserving env precedence."""
    aliases = {key.upper() for key in _aliases_for(LlmSettings.model_fields["api_base"])}
    bases = {value for key, value in os.environ.items() if key.upper() in aliases}
    if not bases:
        saved = _read_env_block(_override or _DEFAULT_PATH)
        bases = {str(saved[key]) for key in aliases if key in saved}
    if len(bases) > 1:
        raise InferenceError("Conflicting model base aliases. Set a single API base.")


def persist_current() -> None:
    """Merge currently-set env vars into the active config file (0o600).

    Values already in the file survive when their env var is unset, so a
    run that gets its settings from the file does not erase them. An env
    var set to the empty string clears the field from the file. A change to
    any linked LLM connection var drops the whole stored connection first.
    """
    s = load_settings()
    target = storage.config_file(_override or _DEFAULT_PATH)
    data = read_secret_object(target)
    env_block = _drop_stale_llm_connection(_env_block(data))
    shell = {k.upper(): v for k, v in os.environ.items()}
    for sub_name in type(s).model_fields:
        sub_model = getattr(s, sub_name)
        if not isinstance(sub_model, BaseModel):
            continue
        for finfo in type(sub_model).model_fields.values():
            aliases = [alias.upper() for alias in _aliases_for(finfo)]
            active = next((alias for alias in aliases if alias in shell), None)
            if active is None:
                continue
            for alias in aliases:
                env_block.pop(alias, None)
            if shell[active]:
                env_block[active] = shell[active]

    data["env"] = env_block
    write_secret_text(target, json.dumps(data, indent=2))


def _aliases_for(finfo: FieldInfo) -> list[str]:
    """Collect every env-var name that should populate ``finfo``."""
    aliases: list[str] = []
    if finfo.alias:
        aliases.append(finfo.alias)
    va = finfo.validation_alias
    if isinstance(va, AliasChoices):
        aliases.extend(c for c in va.choices if isinstance(c, str))
    elif isinstance(va, str):
        aliases.append(va)
    return aliases


def _read_json_overrides(path: Path) -> dict[str, dict[str, Any]]:
    """Read ``{"env": {...}}`` from ``path`` and remap to nested kwargs.

    Only includes keys whose env var is NOT already set, so env always
    wins over the persisted file.
    """
    env_block_upper = _drop_stale_llm_connection(_read_env_block(path))
    if not env_block_upper:
        return {}
    env_present = {k.upper() for k in os.environ}

    nested: dict[str, dict[str, Any]] = {}
    for sub_name, sub_finfo in Settings.model_fields.items():
        sub_cls = sub_finfo.annotation
        if not (isinstance(sub_cls, type) and issubclass(sub_cls, BaseModel)):
            continue
        sub_data: dict[str, Any] = {}
        for fname, finfo in sub_cls.model_fields.items():
            aliases = [alias.upper() for alias in _aliases_for(finfo)]
            if any(alias in env_present for alias in aliases):
                continue  # env wins under some alias; skip the JSON file for this field
            for alias in aliases:
                if alias in env_block_upper:
                    sub_data[fname] = _decode_saved_value(finfo, env_block_upper[alias])
                    break
        if sub_data:
            nested[sub_name] = sub_data
    return nested


def _decode_saved_value(finfo: FieldInfo, value: Any) -> Any:
    """Decode a JSON string saved for a dict field, as pydantic does for env vars.

    ``persist_current`` saves env values verbatim, so a dict setting such as
    ``LLM_EXTRA_HEADERS`` lands in the file as JSON text. Values that are
    already objects, or aren't valid JSON, are left for validation to judge.
    """
    if not isinstance(value, str) or not _is_dict_field(finfo):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return value


def _is_dict_field(finfo: FieldInfo) -> bool:
    annotation = finfo.annotation
    candidates = (
        get_args(annotation) if get_origin(annotation) in (Union, UnionType) else (annotation,)
    )
    return any(c is dict or get_origin(c) is dict for c in candidates)


def _first_alias_value(aliases: list[str], source: Mapping[str, Any]) -> Any | None:
    return next((source[alias] for alias in aliases if alias in source), None)


def _drop_stale_llm_connection(env_block: dict[str, Any]) -> dict[str, Any]:
    """Remove every linked LLM var from ``env_block`` if the shell changed any of them."""
    linked_aliases = [
        [alias.upper() for alias in _aliases_for(LlmSettings.model_fields[name])]
        for name in _LINKED_LLM_FIELDS
    ]
    shell = {k.upper(): v for k, v in os.environ.items()}
    changed = any(
        (env_value := _first_alias_value(aliases, shell)) is not None
        and env_value != _first_alias_value(aliases, env_block)
        for aliases in linked_aliases
    )
    # A provider change can carry old custom credentials even when its API key is reset.
    model, _, base = linked_aliases
    old_base = _first_alias_value(base, env_block)
    new_base = _first_alias_value(base, shell) if changed else old_base
    switched = old_base != new_base or (
        not new_base
        and changed
        and _first_alias_value(model, shell) != _first_alias_value(model, env_block)
    )
    if switched:
        _require_fresh_options(env_block, shell, ("LLM_EXTRA_HEADERS", "LLM_EXTRA_BODY"))
    for prefix, model_name in (
        ("DEDUPE_LLM", "STRIX_DEDUPE_MODEL"),
        ("ACTION_APPROVAL", "STRIX_ACTION_APPROVAL_MODEL"),
    ):
        endpoint = f"{prefix}_API_BASE"
        inherited = not env_block.get(endpoint)
        if (
            (endpoint in shell and shell[endpoint] != env_block.get(endpoint))
            or (inherited and switched)
            or (model_name in shell and shell[model_name] != env_block.get(model_name))
        ):
            _require_fresh_options(
                env_block,
                shell,
                (f"{prefix}_API_KEY", f"{prefix}_EXTRA_HEADERS", f"{prefix}_EXTRA_BODY"),
            )
    if not changed:
        return env_block
    stale = {alias for aliases in linked_aliases for alias in aliases}
    # The saved effort models belonged to the old connection; the reverse does not hold.
    stale.update(a.upper() for a in _aliases_for(LlmSettings.model_fields["effort_models"]))
    return {k: v for k, v in env_block.items() if k not in stale}


def _require_fresh_options(
    saved: dict[str, Any], shell: dict[str, str], names: tuple[str, ...]
) -> None:
    for name in names:
        if saved.get(name) and name not in shell:
            raise InferenceError(
                f"Model route changed. Set {name} explicitly or use a separate config."
            )


def _read_env_block(path: Path) -> dict[str, Any]:
    return _env_block(read_secret_object(storage.config_file(path)))


def _env_block(data: dict[str, Any]) -> dict[str, Any]:
    env_block = data.get("env", {})
    if not isinstance(env_block, dict):
        raise TypeError("Expected an object for config env")
    normalized = {str(k).upper(): v for k, v in env_block.items()}
    if len(normalized) != len(env_block):
        raise ValueError("Config env contains duplicate names differing only in case")
    return normalized
