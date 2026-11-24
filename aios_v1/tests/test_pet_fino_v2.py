"""Contract tests for Pet Fino V2 — context anchoring, transitions, poses, poke escalation, motion switch, and domain-colored glass icons."""

import hashlib
import re
import struct
import unittest
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
BRANDING_DIR = REPO_ROOT / "frontend" / "src" / "assets" / "branding"
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"
TOKENS_CSS = FRONTEND_SRC / "styles" / "tokens.css"
BASE_CSS = FRONTEND_SRC / "styles" / "base.css"
PET_STORE = FRONTEND_SRC / "stores" / "pet.ts"
UI_STORE = FRONTEND_SRC / "stores" / "ui.ts"
WINDOW_MANAGER = FRONTEND_SRC / "composables" / "useWindowManager.ts"
FINO_PET = FRONTEND_SRC / "components" / "base" / "FinoPet.vue"
WINDOW_HOST = FRONTEND_SRC / "components" / "shell" / "WindowHost.vue"
AGENT_PANEL = FRONTEND_SRC / "components" / "agent" / "AgentPanel.vue"
START_MENU = FRONTEND_SRC / "components" / "shell" / "StartMenu.vue"
SEARCH_FLYOUT = FRONTEND_SRC / "components" / "shell" / "SearchFlyout.vue"
DESKTOP_VIEW = FRONTEND_SRC / "views" / "DesktopView.vue"
SETTINGS_WINDOW = FRONTEND_SRC / "components" / "windows" / "SettingsWindow.vue"

PET_V2_ASSETS = {
    "fino-pet-walk-left.png": "c7535a620d888919816380a86a0f3a5d",
    "fino-pet-walk-right.png": "7c526c03d69df8a4ada93ea225cce843",
    "fino-pet-annoyed.png": "4ce2eed0e0385a83b67c5db6ee587166",
    "fino-pet-angry.png": "b25a9fa98e4d90249d88e64cbf8d2dcf",
}


class TestPetFinoV2(unittest.TestCase):
    def test_pet_v2_assets_exist_and_are_valid_transparent_pngs(self) -> None:
        for name, expected_md5 in PET_V2_ASSETS.items():
            path = BRANDING_DIR / name
            self.assertTrue(path.is_file(), f"Missing V2 pet asset: {path}")
            raw = path.read_bytes()
            self.assertGreater(len(raw), 100_000, f"Asset {name} unexpectedly small")
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"), f"{name} invalid PNG header")
            actual_md5 = hashlib.md5(raw).hexdigest()
            self.assertEqual(actual_md5, expected_md5, f"{name} MD5 mismatch: {actual_md5} != {expected_md5}")
            width, height, _bit_depth, colour_type = struct.unpack(">IIBB", raw[16:26])
            self.assertEqual((width, height), (1024, 1024), f"{name} expected 1024x1024")
            self.assertEqual(colour_type, 6, f"{name} must be RGBA (colour_type=6)")

            with Image.open(path) as img:
                rgba = img.convert("RGBA")
                for cx, cy in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
                    self.assertEqual(rgba.getpixel((cx, cy))[3], 0, f"{name} corner ({cx},{cy}) not transparent")

    def test_pet_anchor_follows_active_window(self) -> None:
        src = PET_STORE.read_text(encoding="utf-8")
        wm_src = WINDOW_MANAGER.read_text(encoding="utf-8")
        ui_src = UI_STORE.read_text(encoding="utf-8")

        self.assertIn("PetAnchor", src)
        self.assertIn("currentAnchor", src)
        for kind in ("'default'", "'start'", "'window'", "'chat'", "'search'"):
            self.assertIn(kind, src, f"Missing anchor kind {kind} in pet.ts")
        self.assertIn("manualOverride", src)
        self.assertIn("PET_POSITION_STORAGE_KEY", src)
        self.assertIn("setDragPosition", src)
        self.assertIn("focusSeq", wm_src)
        self.assertIn("windowChangeSeq", wm_src)
        self.assertIn("agentFocusSeq", ui_src)
        self.assertIn("focusAgent", ui_src)

    def test_pet_anchor_priority_state_beats_position(self) -> None:
        src = PET_STORE.read_text(encoding="utf-8")
        self.assertIn("'fallen'", src)
        self.assertIn("'error'", src)
        self.assertIn("isAgentStreaming", src)
        self.assertIn("chat.streaming", src)
        self.assertIn("PetPose", src)
        self.assertIn("PET_POSE_ASSETS", src)
        self.assertLess(src.index("'working'"), src.index("glidingDirection"))
        self.assertLess(src.index("'done'"), src.index("glidingDirection"))

    def test_pet_docked_tokens_exist(self) -> None:
        css = TOKENS_CSS.read_text(encoding="utf-8")
        for token in ("--pet-size-docked-title", "--pet-size-docked-chat", "--pet-move-dur"):
            self.assertIn(token, css, f"missing token {token}")
        self.assertRegex(css, r"--pet-size-docked-title:\s*64px\s*;")
        self.assertRegex(css, r"--pet-size-docked-chat:\s*84px\s*;")
        self.assertRegex(css, r"--pet-move-dur:\s*(?:0\.4s|400ms)\s*;")

    def test_pet_glide_uses_walk_pose_and_smooth_scale(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        self.assertIn("walk", src, "glide must use a walk pose")
        self.assertIn("ease-in-out", src, "glide must ease in-out, not linear")
        self.assertIn("scale(", src, "size change must use transform scale")
        self.assertIn("var(--pet-move-dur)", src)
        self.assertIsNone(re.search(r"transition\s*:[^;]*\blinear\b", src), "linear easing forbidden on pet glide/scale")
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", src), "Literal hex color found in FinoPet.vue")
        self.assertIsNone(re.search(r"\brgba?\(", src), "Literal rgb/rgba found in FinoPet.vue")
        stripped = re.sub(r"var\([^)]+\)", "", src)
        px_matches = re.findall(r":\s*\d+px", stripped)
        self.assertEqual(px_matches, [], f"Literal px found in FinoPet.vue: {px_matches}")

    def test_pet_docks_beside_active_window_title(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        host_src = WINDOW_HOST.read_text(encoding="utf-8")
        self.assertIn("currentAnchor", src)
        self.assertIn("var(--pet-size-docked-title)", src)
        self.assertIn("resolveWindowAnchor", src)
        self.assertIn("win-ctrls", src)
        self.assertIn("data-win-id", host_src)
        self.assertIn("data-win-id", src)

    def test_pet_docks_beside_agent_reply(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        ap_src = AGENT_PANEL.read_text(encoding="utf-8")
        self.assertIn("var(--pet-size-docked-chat)", src)
        self.assertIn("resolveChatAnchor", src)
        self.assertIn("agentFullscreen", src)
        self.assertNotIn("addEventListener('scroll'", src)
        self.assertNotIn('addEventListener("scroll"', src)
        self.assertIn("ui.focusAgent()", ap_src)

    def test_pet_docks_at_start(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        start_src = START_MENU.read_text(encoding="utf-8")
        self.assertIn("'start'", src)
        self.assertIn("resolveStartAnchor", src)
        self.assertIn('data-flyout="start"', start_src)
        self.assertIn('data-flyout="start"', src)

    def test_pet_docks_at_search_with_search_poses(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        search_src = SEARCH_FLYOUT.read_text(encoding="utf-8")
        pet_src = PET_STORE.read_text(encoding="utf-8")
        self.assertIn("'search'", src)
        self.assertIn("resolveSearchAnchor", src)
        self.assertIn('data-flyout="search"', search_src)
        self.assertIn("setSearchQuery", search_src)
        self.assertIn("isSearchTyping", pet_src)
        for forbidden_asset in ("fino-pet-search", "fino-pet-ready"):
            self.assertNotIn(forbidden_asset, pet_src)

    def test_desktop_icon_glyph_uses_domain_color(self) -> None:
        src = DESKTOP_VIEW.read_text(encoding="utf-8")
        css = BASE_CSS.read_text(encoding="utf-8")
        self.assertIn("colorToken", src)
        self.assertIn("--tile-glyph", src)
        self.assertIn("!isFintoBrand && d.colorToken", src)
        self.assertIn("var(--glass)", css, "tile must stay glass")
        self.assertIn("var(--tile-glyph", css)

    def test_desktop_icon_colors_readable_both_themes(self) -> None:
        css = BASE_CSS.read_text(encoding="utf-8")
        self.assertIn("[data-brand='finto']", css, "domain color must be scoped to Finto brand")
        rule_start = css.index(":root[data-brand='finto'] .desk-icon .tile")
        rule_block = css[rule_start : css.index("}", rule_start) + 1]
        self.assertIn("var(--desk-fg", rule_block)
        self.assertIn("data-domain-key='sales'", css)
        self.assertIn("data-domain-key='crm'", css)
        self.assertIn("var(--warn)", css)

    def test_pet_poke_escalates_then_recovers(self) -> None:
        src = PET_STORE.read_text(encoding="utf-8")
        comp_src = FINO_PET.read_text(encoding="utf-8")
        for token in (
            "annoyed",
            "angry",
            "POKE_WINDOW_MS = 3000",
            "POKE_ANGRY_DURATION_MS = 2000",
            "POKE_ANNOYED_MIN = 4",
            "POKE_ANGRY_COUNT = 7",
            "pokeCount",
            "pokeMood",
            "clearPokeEscalation",
        ):
            self.assertIn(token, src, f"Missing {token} in pet.ts")
        pose_block = src[src.index("const pose = computed") : src.index("const assetSrc = computed")]
        self.assertLess(pose_block.index("pokeMood"), pose_block.index("glidingDirection"))
        self.assertIn("event.repeat", comp_src)
        self.assertIn("onKeyPoke", comp_src)

    def test_pet_settings_has_motion_switch(self) -> None:
        settings_src = SETTINGS_WINDOW.read_text(encoding="utf-8")
        pet_src = PET_STORE.read_text(encoding="utf-8")
        comp_src = FINO_PET.read_text(encoding="utf-8")
        self.assertIn("aios.desk.pet.motion", pet_src)
        self.assertIn("motionEnabled", pet_src)
        self.assertIn("setMotionEnabled", pet_src)
        self.assertIn("Gerakan halus", settings_src)
        self.assertIn("PET_MOTION_STORAGE_KEY", settings_src)
        self.assertIn("setMotionEnabled", settings_src)
        self.assertIn("allowMotion", comp_src)
        self.assertIn("is-motion-off", comp_src)
        self.assertNotIn("is-motion-off .fino-pet-breath", comp_src)

    def test_v2_synthetic_violation_detectors(self) -> None:
        linear_re = re.compile(r"transition\s*:[^;]*\blinear\b")
        self.assertIsNotNone(linear_re.search("transition: transform var(--pet-move-dur) linear;"))
        self.assertIsNone(linear_re.search("transition: transform var(--pet-move-dur) ease-in-out;"))
        px_re = re.compile(r":\s*\d+px")
        self.assertEqual(px_re.findall("width: 64px;"), [": 64px"])
        stripped_ok = re.sub(r"var\([^)]+\)", "", "width: var(--pet-size-docked-title);")
        self.assertEqual(px_re.findall(stripped_ok), [])

    def test_window_geometry_watcher_skips_anchor_changes(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        # Anchor watcher schedules smooth glide via nextTick
        self.assertRegex(
            src,
            r"watch\(\s*\(\)\s*=>\s*\[pet\.currentAnchor\.kind,\s*pet\.currentAnchor\.targetId,\s*pet\.currentAnchor\.size,\s*pet\.manualOverride\]\s*as\s*const,\s*\(\)\s*=>\s*\{\s*if\s*\(!hasInitializedLayout\.value\)\s*return;\s*void\s*nextTick\(\(\)\s*=>\s*syncAnchorLayout\(\{\s*animate:\s*true\s*\}\)\);",
        )
        # Active window geometry watcher must track window id and skip when prev is null or window id changes
        geom_match = re.search(
            r"watch\(\s*\(\)\s*=>\s*activeWindowRef\.value\s*\?\s*\(\[(?P<tuple>[^\]]+)\]\s*as\s*const\)\s*:\s*null,\s*\(next,\s*prev\)\s*=>\s*\{(?P<body>.*?)\n\s*\},\s*\);",
            src,
            re.DOTALL,
        )
        self.assertIsNotNone(geom_match, "Expected activeWindowRef geometry watcher in FinoPet.vue")
        assert geom_match is not None
        self.assertIn("activeWindowRef.value.id", geom_match.group("tuple"))
        body = geom_match.group("body")
        self.assertRegex(body, r"if\s*\(\s*!next\s*\|\|\s*!prev\s*\|\|\s*next\[0\]\s*!==\s*prev\[0\]\s*\|\|\s*!hasInitializedLayout\.value\s*\)\s*return;")
        self.assertIn("const maxChanged = next[5] !== prev[5];", body)
        self.assertIn("syncAnchorLayout({ animate: maxChanged && !wm.interacting.value });", body)

    def test_pet_docked_title_handles_wide_window_without_overlapping_controls(self) -> None:
        src = FINO_PET.read_text(encoding="utf-8")
        fn_start = src.index("function resolveWindowAnchor(")
        fn_end = src.index("function resolveChatAnchor(")
        anchor_fn = src[fn_start:fn_end]

        # Must dock on the left when wide window has room, clamped within layer bounds
        self.assertIn("!isFullscreenWin && winLeft >= effW + metrics.gap", anchor_fn)
        self.assertIn("Math.min(winLeft - effW - metrics.gap", anchor_fn)

        # Inside header: must account for ctrlsW, viewport right edge, and .win-name safe min X
        self.assertIn("ctrlsW", anchor_fn)
        self.assertIn(".win-name", anchor_fn)
        self.assertIn("beforeCtrlsX", anchor_fn)
        self.assertIn("safeMinX", anchor_fn)
        self.assertIn("layer.clientWidth - effW - metrics.gap", anchor_fn)

        # Must vertically center docked pet on .win-title (never uncentered y: Math.max(0, winTop))
        self.assertIn("const { w: effW, h: effH } = effectiveSize(scale, metrics);", anchor_fn)
        self.assertIn("Math.round((effH - titleH) / 2)", anchor_fn)
        self.assertNotIn("y: Math.max(0, winTop),", anchor_fn)

        # Fallback when header cannot fit Fino without hitting .win-ctrls or .win-name
        self.assertIn("winRight + metrics.gap + effW <= layer.clientWidth", anchor_fn)
        self.assertIn("winTop + titleH + metrics.gap", anchor_fn)

