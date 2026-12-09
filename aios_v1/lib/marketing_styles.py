"""Dynamic catalog loader and Blueprint Layout formatter for marketing poster styles."""

from __future__ import annotations

import json
from pathlib import Path

from aios_v1.lib.error_utils import log_exception
from aios_v1.lib.workspace import WorkspaceError

REFERENCES_DIR = Path(__file__).resolve().parents[1] / "skills" / "marketing" / "references"
STYLES_PATH = REFERENCES_DIR / "styles.json"

REQUIRED_STYLE_FIELDS = (
	"key",
	"label",
	"goal",
	"best_for",
	"avoid_when",
	"camera_angle",
	"lighting",
	"layout_pattern",
	"product_placement",
	"typography_zone",
	"badge_placement",
	"prompt_guidance",
)

OVERRIDABLE_STYLE_FIELDS = (
	"camera_angle",
	"lighting",
	"layout_pattern",
	"product_placement",
	"typography_zone",
	"badge_placement",
	"prompt_guidance",
)

_IGNORED_OVERRIDE_LITERALS = frozenset({"none", "null", "n/a", "na", "-", "--", "kosong", "tidak ada"})


def is_empty_override_value(value) -> bool:
	"""Return True when `scene_overrides` value is blank or a placeholder literal like `None` or `N/A`."""
	if not isinstance(value, str):
		return True
	cleaned = value.strip()
	return not cleaned or cleaned.lower() in _IGNORED_OVERRIDE_LITERALS


def list_poster_styles() -> list[dict]:
	"""Load and validate all poster styles dynamically from `styles.json`."""
	try:
		raw_text = STYLES_PATH.read_text(encoding="utf-8")
		parsed = json.loads(raw_text)
	except Exception as exc:
		log_exception("AIOS Marketing Styles Load", exc=exc)
		raise WorkspaceError(500, "STYLES_CATALOG_UNAVAILABLE", "Katalog gaya poster tidak dapat dibaca.") from exc

	if not isinstance(parsed, list) or not parsed:
		log_exception("AIOS Marketing Styles Validate", context="styles.json kosong atau bukan list")
		raise WorkspaceError(500, "STYLES_CATALOG_INVALID", "Format katalog gaya poster tidak valid.")

	styles: list[dict] = []
	seen_keys: set[str] = set()
	for entry in parsed:
		if not isinstance(entry, dict):
			log_exception("AIOS Marketing Styles Validate", context="entri styles.json bukan object")
			raise WorkspaceError(500, "STYLES_CATALOG_INVALID", "Entri katalog gaya poster tidak valid.")
		missing = [field for field in REQUIRED_STYLE_FIELDS if not str(entry.get(field) or "").strip()]
		if missing:
			log_exception(
				"AIOS Marketing Styles Validate",
				context=f"field wajib kosong pada {entry.get('key')}: {', '.join(missing)}",
			)
			raise WorkspaceError(500, "STYLES_CATALOG_INVALID", "Metadata katalog gaya poster belum lengkap.")
		key = str(entry["key"]).strip().lower()
		if key in seen_keys:
			log_exception("AIOS Marketing Styles Validate", context=f"duplikat style key: {key}")
			raise WorkspaceError(500, "STYLES_CATALOG_INVALID", f"Duplikat kunci gaya: {key}.")
		seen_keys.add(key)
		normalized = {field: str(entry[field]).strip() for field in REQUIRED_STYLE_FIELDS}
		normalized["key"] = key
		styles.append(normalized)
	return styles


def list_poster_style_keys() -> list[str]:
	"""Return ordered list of valid `style_key` values from `styles.json`."""
	return [item["key"] for item in list_poster_styles()]


def get_poster_style(style_key: str) -> dict | None:
	"""Return a single style definition by `style_key`, or None when not present."""
	target = str(style_key or "").strip().lower()
	if not target:
		return None
	for item in list_poster_styles():
		if str(item.get("key") or "").strip().lower() == target:
			return dict(item)
	return None


def format_poster_styles_prompt() -> str:
	"""Format a compact dynamic style routing matrix for `marketing-manager`."""
	styles = list_poster_styles()
	lines = [
		"KATALOG GAYA POSTER RESMI (pilih `style_key` paling pas dengan tujuan iklan, atau pakai `style_reference_file_id` bila client mengunggah foto inspirasi gaya):"
	]
	for item in styles:
		lines.append(
			f"- {item['key']} ({item['label']}): tujuan={item['goal']}; cocok={item['best_for']}; hindari={item['avoid_when']}"
		)
	return "\n".join(lines)


def merge_style_blueprint(style: dict | None, overrides: dict | None) -> dict:
	"""Return a shallow copy of `style` with non-empty, non-placeholder `OVERRIDABLE_STYLE_FIELDS` applied."""
	merged = dict(style) if isinstance(style, dict) else {}
	if not isinstance(overrides, dict):
		return merged
	for field, value in overrides.items():
		if field not in OVERRIDABLE_STYLE_FIELDS or is_empty_override_value(value):
			continue
		merged[field] = value.strip()
	return merged


def format_style_blueprint_prompt(style: dict, *, include_text_zones: bool = True) -> str:
	"""Format compact Blueprint Layout instructions for the image generator prompt."""
	if not isinstance(style, dict) or not style:
		return ""
	parts = [
		f"Layout Pattern: {style.get('layout_pattern', '')}",
		f"Product Placement: {style.get('product_placement', '')}",
	]
	if include_text_zones:
		parts.append(f"Typography Zone: {style.get('typography_zone', '')}")
		parts.append(f"Badge Placement: {style.get('badge_placement', '')}")
	parts.extend(
		[
			f"Camera Angle: {style.get('camera_angle', '')}",
			f"Lighting: {style.get('lighting', '')}",
			f"Guidance: {style.get('prompt_guidance', '')}",
		]
	)
	return "\n".join(part for part in parts if not part.endswith(": "))
