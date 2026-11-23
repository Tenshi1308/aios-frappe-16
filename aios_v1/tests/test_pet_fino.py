"""Contract tests for Pet Fino in Finto Desk and glass desktop icons."""

import struct
import unittest
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
BRANDING_DIR = REPO_ROOT / "frontend" / "src" / "assets" / "branding"
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"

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
