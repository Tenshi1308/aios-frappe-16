"""Contract tests for Pet Fino in Finto Desk and glass desktop icons."""

import re
import struct
import unittest
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
BRANDING_DIR = REPO_ROOT / "frontend" / "src" / "assets" / "branding"
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"
TOKENS_CSS = FRONTEND_SRC / "styles" / "tokens.css"

PET_ASSET_FILES = (
    "fino-pet-idle.png",
    "fino-pet-thinking.png",
    "fino-pet-working.png",
    "fino-pet-celebration.png",
    "fino-pet-attention.png",
    "fino-pet-error.png",
    "fino-pet-fallen.png",
)


class TestPetFino(unittest.TestCase):
    def test_pet_assets_exist_and_are_valid_transparent_pngs(self) -> None:
        for name in PET_ASSET_FILES:
            path = BRANDING_DIR / name
            self.assertTrue(path.is_file(), f"Missing pet asset: {path}")
            raw = path.read_bytes()
            self.assertGreater(len(raw), 100_000, f"Asset {name} unexpectedly small")
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"), f"{name} invalid PNG header")
            width, height, _bit_depth, colour_type = struct.unpack(">IIBB", raw[16:26])
            self.assertEqual((width, height), (1024, 1024), f"{name} expected 1024x1024")
            self.assertEqual(colour_type, 6, f"{name} must be RGBA (colour_type=6)")

            with Image.open(path) as img:
                rgba = img.convert("RGBA")
                for cx, cy in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
                    self.assertEqual(rgba.getpixel((cx, cy))[3], 0, f"{name} corner ({cx},{cy}) not transparent")

    def test_pet_tokens_defined_in_tokens_css(self) -> None:
        src = TOKENS_CSS.read_text(encoding="utf-8")
        for token in ("--pet-size", "--pet-size-narrow", "--pet-z", "--pet-idle-dur", "--z-modal"):
            self.assertIn(token, src, f"Missing CSS token {token} in tokens.css")

        def parse_int_token(name: str) -> int:
            m = re.search(rf"{re.escape(name)}\s*:\s*(\d+)\s*;", src)
            self.assertIsNotNone(m, f"Token {name} must have an integer value in tokens.css")
            assert m is not None
            return int(m.group(1))

        z_flyout = parse_int_token("--z-flyout")
        z_modal = parse_int_token("--z-modal")
        z_toast = parse_int_token("--z-toast")
        pet_z = parse_int_token("--pet-z")
        self.assertLess(z_flyout, z_modal)
        self.assertLess(z_modal, z_toast)
        self.assertGreater(pet_z, z_toast)

    def test_pet_store_contract(self) -> None:
        pet_store = FRONTEND_SRC / "stores" / "pet.ts"
        self.assertTrue(pet_store.is_file(), f"Missing pet store: {pet_store}")
        src = pet_store.read_text(encoding="utf-8")
        for state in ("'idle'", "'thinking'", "'working'", "'done'", "'attention'", "'error'", "'fallen'"):
            self.assertIn(state, src, f"Missing PetState {state}")
        self.assertLess(src.index("'working'"), src.index("'attention'"))
        self.assertIn("1500", src)
        self.assertIn("aios.desk.pet.visible", src)
        self.assertIn("aios.desk.pet.position", src)
        for token in ("rescue", "poke", "setVisible", "setPosition", "PET_ASSETS"):
            self.assertIn(token, src)
        for asset in PET_ASSET_FILES:
            self.assertIn(asset, src, f"Pet store must import {asset}")
        for old_asset in ("fino-sales.png", "fino-finance.png", "fino-accounting.png", "fino-purchasing.png"):
            self.assertNotIn(old_asset, src, f"Pet store must not reference old outfit {old_asset}")

    def test_chat_api_calls_on_done_once(self) -> None:
        src = (FRONTEND_SRC / "api" / "chat.ts").read_text(encoding="utf-8")
        self.assertIn("doneCalled", src)
        self.assertIn("if (!doneCalled)", src)

    def test_chat_store_exposes_explicit_error_signal(self) -> None:
        src = (FRONTEND_SRC / "stores" / "chat.ts").read_text(encoding="utf-8")
        self.assertIn("lastTurn", src)
        self.assertIn("recordTurnOutcome", src)
        self.assertIn("error: true", src)

    def test_domain_window_clears_proactive_unread(self) -> None:
        insights_win = FRONTEND_SRC / "components" / "windows" / "InsightsWindow.vue"
        self.assertFalse(insights_win.exists(), "InsightsWindow.vue must be removed after Command Center absorption")
        src = (FRONTEND_SRC / "components" / "domain" / "DomainWindow.vue").read_text(encoding="utf-8")
        self.assertIn("useChatStore", src)
        self.assertIn("clearProactiveUnread", src)

    def test_pet_component_rules(self) -> None:
        comp = FRONTEND_SRC / "components" / "base" / "FinoPet.vue"
        self.assertTrue(comp.is_file(), f"Missing component: {comp}")
        src = comp.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", src), "Literal hex color found in FinoPet.vue")
        self.assertIsNone(re.search(r"\brgba?\(", src), "Literal rgb/rgba found in FinoPet.vue")
        stripped = re.sub(r"var\([^)]+\)", "", src)
        px_matches = re.findall(r":\s*\d+px", stripped)
        self.assertEqual(px_matches, [], f"Literal px found in FinoPet.vue: {px_matches}")
        self.assertIn("pointer-events: none", src)
        self.assertIn("pointer-events: auto", src)
        self.assertIn("prefers-reduced-motion", src)
        for token in ("pointerdown", "pointermove", "pointerup", "--pet-size", "--pet-size-narrow", "--pet-z", "--pet-idle-dur"):
            self.assertIn(token, src, f"Missing {token} in FinoPet.vue")
        self.assertTrue("ResizeObserver" in src or "resize" in src, "Missing resize clamping in FinoPet.vue")

    def test_pet_mounted_in_desktop_view(self) -> None:
        desk = (FRONTEND_SRC / "views" / "DesktopView.vue").read_text(encoding="utf-8")
        self.assertIn("FinoPet", desk)
        self.assertIn("isFintoBrand", desk)
        self.assertIn("<FinoPet", desk)
        self.assertGreater(desk.index("<FinoPet"), desk.index("<WindowHost"))
        self.assertLess(desk.index("<FinoPet"), desk.index("<Taskbar"))

    def test_desktop_icons_use_app_icon_and_glass(self) -> None:
        desk = (FRONTEND_SRC / "views" / "DesktopView.vue").read_text(encoding="utf-8")
        css = (FRONTEND_SRC / "styles" / "base.css").read_text(encoding="utf-8")
        self.assertNotIn("AgentAvatar", desk)
        self.assertIn("AppIcon", desk)
        self.assertIn(":root[data-brand='finto'] .desk-icon .tile", css)
        rule_start = css.index(":root[data-brand='finto'] .desk-icon .tile")
        rule_block = css[rule_start : css.index("}", rule_start) + 1]
        for token in ("var(--glass)", "var(--glass-blur-sm)", "var(--glass-line)", "var(--desk-fg"):
            self.assertIn(token, rule_block, f"Missing {token} in glass desktop icon rule")

    def test_settings_has_pet_tab(self) -> None:
        src = (FRONTEND_SRC / "components" / "windows" / "SettingsWindow.vue").read_text(encoding="utf-8")
        self.assertIn("pet", src.lower())
        self.assertTrue("setVisible" in src or "visible" in src)
        self.assertIn("'sparkle'", src)
        self.assertTrue("aios.desk.pet.visible" in src or "localStorage" in src)

    def test_settings_pet_tab_is_finto_only(self) -> None:
        src = (FRONTEND_SRC / "components" / "windows" / "SettingsWindow.vue").read_text(encoding="utf-8")
        mod_src = (FRONTEND_SRC / "stores" / "modules.ts").read_text(encoding="utf-8")
        self.assertTrue("isFintoBrand" in src or "currentBrand" in src)
        if "BASE_TABS" in src:
            base_tabs_block = src.split("BASE_TABS", 1)[1].split("]", 1)[0]
            self.assertNotIn("pet", base_tabs_block)
        self.assertIn("SettingsTabId", src)
        self.assertIn("SettingsTabId", mod_src)
