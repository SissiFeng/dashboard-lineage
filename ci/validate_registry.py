"""CI validation: check dashboard_registry.yaml for completeness and consistency.

Run as a pre-merge check:
    python ci/validate_registry.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

_REGISTRY_PATH = Path("configs/dashboard_registry.yaml")

_REQUIRED_WIDGET_KEYS = {"endpoint", "response_field", "maps_to"}

# maps_to must have exactly one of db_table or db_view (mutually exclusive)
_MAPS_TO_SOURCE_KEYS = {"db_table", "db_view"}

# These maps_to fields are required — absence is an error
_MAPS_TO_REQUIRED_KEYS = {"db_column", "grain", "aggregation_logic", "filter_conditions", "refresh_frequency", "owner"}

_VALID_REFRESH_FREQUENCIES = {"realtime", "on_etl", "hourly", "daily"}

_VALID_GRAINS = {
    "session", "experiment", "cycle", "measurement",
    "validation_check", "recipe", "step", "campaign",
}


def _check_widget(
    page_id: str,
    widget_id: str,
    widget: dict[str, Any],
    errors: list[str],
    warnings: list[str],
) -> None:
    loc = f"[{page_id}/{widget_id}]"

    # Required top-level keys
    for key in _REQUIRED_WIDGET_KEYS:
        if key not in widget:
            errors.append(f"{loc} missing required key: '{key}'")

    # endpoint format check: "METHOD /path"
    endpoint = widget.get("endpoint", "")
    if endpoint:
        parts = str(endpoint).split(" ", 1)
        if len(parts) != 2 or parts[0].upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
            errors.append(
                f"{loc} 'endpoint' format invalid: '{endpoint}' "
                "(expected 'METHOD /path')"
            )

    maps_to = widget.get("maps_to")
    if maps_to is None:
        # Already caught above as missing required key; skip further checks
        return

    if not isinstance(maps_to, dict):
        errors.append(f"{loc} 'maps_to' must be a mapping, got {type(maps_to).__name__}")
        return

    # Exactly one of db_table / db_view must be present
    source_keys_present = _MAPS_TO_SOURCE_KEYS & maps_to.keys()
    if len(source_keys_present) == 0:
        errors.append(f"{loc} maps_to must have 'db_table' or 'db_view'")
    elif len(source_keys_present) == 2:
        errors.append(f"{loc} maps_to must not have both 'db_table' and 'db_view' (mutually exclusive)")

    # Required maps_to fields
    for key in _MAPS_TO_REQUIRED_KEYS:
        if key not in maps_to:
            errors.append(f"{loc} maps_to missing required key: '{key}'")

    # Validate grain enum
    grain = maps_to.get("grain")
    if grain is not None and grain not in _VALID_GRAINS:
        errors.append(
            f"{loc} maps_to.grain invalid: '{grain}' "
            f"(expected one of: {', '.join(sorted(_VALID_GRAINS))})"
        )

    # Validate refresh_frequency enum
    freq = maps_to.get("refresh_frequency")
    if freq is not None and freq not in _VALID_REFRESH_FREQUENCIES:
        errors.append(
            f"{loc} maps_to.refresh_frequency invalid: '{freq}' "
            f"(expected one of: {', '.join(sorted(_VALID_REFRESH_FREQUENCIES))})"
        )

    # Warn if owner contains placeholder text (not yet confirmed)
    owner = maps_to.get("owner", "")
    if "<confirm>" in str(owner):
        warnings.append(f"{loc} maps_to.owner still contains placeholder '<confirm>'")


def validate(registry_path: Path = _REGISTRY_PATH) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) lists."""
    errors: list[str] = []
    warnings: list[str] = []

    if not registry_path.exists():
        errors.append(f"Registry file not found: {registry_path}")
        return errors, warnings

    try:
        data = _load_registry(registry_path)
    except yaml.YAMLError as exc:
        errors.append(f"YAML parse error: {exc}")
        return errors, warnings

    pages = data.get("pages")
    if not isinstance(pages, list):
        errors.append("Top-level 'pages' key must be a list")
        return errors, warnings

    page_ids: set[str] = set()
    for page in pages:
        if not isinstance(page, dict):
            errors.append(f"Page entry is not a mapping: {page!r}")
            continue

        page_id = page.get("id", "<unknown>")
        if page_id in page_ids:
            errors.append(f"Duplicate page id: '{page_id}'")
        page_ids.add(str(page_id))

        if "label" not in page:
            warnings.append(f"[{page_id}] page missing 'label'")

        widgets = page.get("widgets")
        if not isinstance(widgets, list):
            warnings.append(f"[{page_id}] no widgets list")
            continue

        widget_ids: set[str] = set()
        for widget in widgets:
            if not isinstance(widget, dict):
                errors.append(f"[{page_id}] widget entry is not a mapping")
                continue
            widget_id = widget.get("id", "<unknown>")
            if widget_id in widget_ids:
                errors.append(f"[{page_id}] duplicate widget id: '{widget_id}'")
            widget_ids.add(str(widget_id))
            _check_widget(str(page_id), str(widget_id), widget, errors, warnings)

    return errors, warnings


def _load_registry(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    errors, warnings = validate()

    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")

    print(
        f"\nValidation complete: {len(errors)} error(s), {len(warnings)} warning(s)"
    )

    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
