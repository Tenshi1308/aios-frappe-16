"""Unit tests for dynamic marketing poster style catalog and Blueprint Layout (v1.2 prompt-only)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aios_v1.lib.workspace import WorkspaceError

EXPECTED_STYLE_KEYS = (
	"minimalist-clean",
	"promotional-pop",
	"luxury-premium",
	"lifestyle-ambient",
	"conceptual-creative",
	"vintage-retro",
	"futuristic-tech",
)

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


class TestMarketingStyles(unittest.TestCase):
	def test_list_poster_styles_loads_7_starters_with_blueprint_fields_and_no_image_file(self):
		import aios_v1.lib.marketing_styles as marketing_styles
		from aios_v1.lib.marketing_styles import list_poster_style_keys, list_poster_styles

		styles = list_poster_styles()
		self.assertEqual(len(styles), 7)
		self.assertEqual(tuple(item["key"] for item in styles), EXPECTED_STYLE_KEYS)
		self.assertEqual(tuple(list_poster_style_keys()), EXPECTED_STYLE_KEYS)
		self.assertFalse(hasattr(marketing_styles, "load_style_reference_image"))
		self.assertFalse(hasattr(marketing_styles, "_resolve_style_image_path"))
		self.assertEqual(list(marketing_styles.REFERENCES_DIR.glob("*.jpg")), [])
		for style in styles:
			self.assertNotIn("image_file", style)
			self.assertNotIn("pill badge", style.get("badge_placement", "").lower())
			self.assertNotIn("floating pill", style.get("badge_placement", "").lower())
			self.assertNotIn("ribbon badge", style.get("badge_placement", "").lower())
			for field in REQUIRED_STYLE_FIELDS:
				self.assertTrue(str(style.get(field) or "").strip(), f"Missing field {field} on {style.get('key')}")

	def test_list_poster_styles_rejects_missing_fields_and_duplicate_keys(self):
		from aios_v1.lib.marketing_styles import list_poster_styles

		with tempfile.TemporaryDirectory() as tmpdir:
			bad_path = Path(tmpdir) / "styles.json"
			bad_path.write_text(json.dumps([{"key": "only-key"}]), encoding="utf-8")
			with (
				patch("aios_v1.lib.marketing_styles.STYLES_PATH", bad_path),
				patch("aios_v1.lib.marketing_styles.log_exception") as mock_log_missing,
			):
				with self.assertRaises(WorkspaceError) as missing_ctx:
					list_poster_styles()
				self.assertEqual(missing_ctx.exception.code, "STYLES_CATALOG_INVALID")
				mock_log_missing.assert_called_once()

			valid_base = {field: f"val-{field}" for field in REQUIRED_STYLE_FIELDS}
			valid_base["key"] = "dup-style"
			bad_path.write_text(json.dumps([valid_base, dict(valid_base)]), encoding="utf-8")
			with (
				patch("aios_v1.lib.marketing_styles.STYLES_PATH", bad_path),
				patch("aios_v1.lib.marketing_styles.log_exception") as mock_log_dup,
			):
				with self.assertRaises(WorkspaceError) as dup_ctx:
					list_poster_styles()
				self.assertEqual(dup_ctx.exception.code, "STYLES_CATALOG_INVALID")
				mock_log_dup.assert_called_once()

	def test_format_style_blueprint_and_manager_prompts(self):
		from aios_v1.lib.marketing_styles import (
			format_poster_styles_prompt,
			format_style_blueprint_prompt,
			get_poster_style,
		)

		style = get_poster_style("promotional-pop")
		self.assertIsNotNone(style)
		full_blueprint = format_style_blueprint_prompt(style, include_text_zones=True)
		self.assertIn("Layout Pattern:", full_blueprint)
		self.assertIn("Product Placement:", full_blueprint)
		self.assertIn("Typography Zone:", full_blueprint)
		self.assertIn("Badge Placement:", full_blueprint)
		self.assertIn("Guidance:", full_blueprint)

		no_text_blueprint = format_style_blueprint_prompt(style, include_text_zones=False)
		self.assertIn("Layout Pattern:", no_text_blueprint)
		self.assertIn("Product Placement:", no_text_blueprint)
		self.assertNotIn("Typography Zone:", no_text_blueprint)
		self.assertNotIn("Badge Placement:", no_text_blueprint)

		manager_prompt = format_poster_styles_prompt()
		for key in EXPECTED_STYLE_KEYS:
			self.assertIn(key, manager_prompt)

	def test_merge_style_blueprint_overrides_only_valid_non_empty_slots_without_mutating_input(self):
		from aios_v1.lib.marketing_styles import (
			OVERRIDABLE_STYLE_FIELDS,
			get_poster_style,
			merge_style_blueprint,
		)

		self.assertEqual(
			OVERRIDABLE_STYLE_FIELDS,
			(
				"camera_angle",
				"lighting",
				"layout_pattern",
				"product_placement",
				"typography_zone",
				"badge_placement",
				"prompt_guidance",
			),
		)

		style = get_poster_style("minimalist-clean")
		self.assertIsNotNone(style)
		orig_angle = style["camera_angle"]
		orig_lighting = style["lighting"]
		orig_layout = style["layout_pattern"]
		orig_badge = style["badge_placement"]

		merged = merge_style_blueprint(
			style,
			{
				"camera_angle": "  Dynamic 30-degree low angle facing right  ",
				"lighting": "   ",
				"layout_pattern": None,
				"badge_placement": 123,
				"key": "hijacked-key",
				"unknown_slot": "ignored",
			},
		)
		self.assertEqual(merged["camera_angle"], "Dynamic 30-degree low angle facing right")
		self.assertEqual(merged["lighting"], orig_lighting)
		self.assertEqual(merged["layout_pattern"], orig_layout)
		self.assertEqual(merged["badge_placement"], orig_badge)
		self.assertEqual(merged["key"], "minimalist-clean")
		self.assertNotIn("unknown_slot", merged)
		self.assertEqual(style["camera_angle"], orig_angle)

		self.assertEqual(merge_style_blueprint(style, None), style)
		self.assertEqual(
			merge_style_blueprint({}, {"camera_angle": "Top-down flat lay", "unknown": "x"}),
			{"camera_angle": "Top-down flat lay"},
		)
		# Placeholder literals must never overwrite curated style defaults
		placeholder_merged = merge_style_blueprint(
			style,
			{
				"badge_placement": "None",
				"lighting": "N/A",
				"layout_pattern": "null",
				"typography_zone": "-",
			},
		)
		self.assertEqual(placeholder_merged["badge_placement"], orig_badge)
		self.assertEqual(placeholder_merged["lighting"], orig_lighting)
		self.assertEqual(placeholder_merged["layout_pattern"], orig_layout)
