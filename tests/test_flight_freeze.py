"""Detect accidental drift even when files and the manifest are regenerated together."""
import hashlib
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    # 92f8aa5b777a7ed29c5d9a9b1f3660dea5739580
    "series/flight-01/plan.md": "7c95c2f1ac5941cedc76821909bcbb62e09ab14c19eafb57bc72d15c01952e3c",
    "series/flight-01/design.json": "2188be084bdd53246640bd3fb8ba3bbc6a03f49bf19995c4c3ad6700cc9f3fde",
    "series/flight-01/prepare.py": "fd49032e99837ff43948bc2bef3c13fe4ac56a5a824befc625813ff1119bfa87",
    "series/flight-01/launcher.py": "7182522dd0c9adb23cc441e8e3039ce1389a07f4ac4fc9a27868e5836f89965f",
    "scripts/battle.py": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
    "scripts/isolate.py": "3b3b79484ce4bfbfd95b81f391f0622a853410e818376503d3b288db50c81252",
    "docs/pack/pack-01.json": "ed41abfb15946da534c4fc16e5dc35be0658d692be649981b2776ea62ec787b2",
    "docs/pack/pack-02.json": "1410a1ae137e8878dbd9fdd99964e29cccaee9556c1d4eb611d2c57c25dbef40",
    # 8a8ca9e75ee06fb3cf10cb33b2ad28d1c12b7229
    "series/flight-01/roster.json": "706d0e58a634b4622c7de0c5485df963e5bff4d9869a33e5831696c4828dccb3",
    "series/flight-01/amendment.md": "56564e31f28ffd9e190ac30cea69d3913462d4510443f0bd00e1d24911c31c56",
    # fe18219f08b5ec832e282cbad179b35bbc911b2e
    "series/flight-02/plan.md": "4760da799d96a2d3fa591a70005f31076a36138e2a7881f3bc986814be2a7b70",
    "series/flight-02/design.json": "8c8788bd346fb10afb6365b436cf53a167a0c2b958a862ae56081ac9ed6a6331",
    "series/flight-02/prepare.py": "bdf0ad12a6127cb6e1309a8a0bdd77dee0a1bab8e4c4a1858744971896210f79",
    "series/flight-02/launcher.py": "de4010347b8039ce400238f28a5c301bd9853b518f5cb018501a9b84f524ac13",
    "scripts/hard.py": "c8e8eee6bc082c1ad538890abcdbc5769169050b4077efcb067d36ae927ce79f",
    "docs/pack/pack-03.json": "fb74d6adf6f66da996154626e824b044aec9304b0ff269a09c4ee1af63596cd9",
}


class FreezeTests(unittest.TestCase):
    def test_published_protocol_unchanged(self):
        for name, digest in PINS.items():
            with self.subTest(path=name):
                path = ROOT / name
                self.assertFalse(path.is_symlink())
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
