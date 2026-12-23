import json
import tempfile
import unittest
from pathlib import Path

from client.deck_sync import deck_main_count, parse_decklog, sync_user_decks

SANHONG = "AAECAc38BQ6H9gSCmAf0qgfSrgeosQePvgfQvwfqyQeb1AeE6Ael+gfb+ge3gAiLhggI2OUGgf0GupUHmsUH0MUHi/oH+/sHvYwIAAA="
WILD = "AAEBAcSaBgHzsgYAAAA="
CTHUN_RAFAAM = "AAECAaaaBhaxnwTnoATTngapiAeEmQeIpQeJpQeKpQeRpQeTpQeUpQeVpQeWpQeXpQeapQeb1Ae21we21wfd1wet2QfziQj6iQgJk74H2L4H4L4HsNkHsdkHt9kHjdwH6fkH+4kIAAA="


class DeckSyncTests(unittest.TestCase):
    def test_parse_decklog_reads_name_id_and_code(self):
        text = f"I 22:39:24.6546010 ### 三红\nI 22:39:24.6546010 # Deck ID: 9580692230\nI 22:39:24.6546010 {SANHONG}\n"
        self.assertEqual([{"name": "三红", "id": "9580692230", "code": SANHONG}], parse_decklog(text))

    def test_deck_main_count_handles_standard_and_forty_card_decks(self):
        self.assertEqual(30, deck_main_count(SANHONG))
        self.assertEqual(40, deck_main_count(CTHUN_RAFAAM))
        self.assertEqual(0, deck_main_count("not-a-deck"))

    def test_sync_filters_wild_and_rebuilds_profiles(self):
        text = (
            f"I ### 测试\nI # Deck ID: 1\nI {SANHONG}\n"
            f"I ### 狂野\nI # Deck ID: 2\nI {WILD}\n"
        )
        cfg = {"profiles": {}, "active_profile": None}
        with tempfile.TemporaryDirectory() as folder:
            session = Path(folder)
            (session / "Decks.log").write_text(text, encoding="utf-8")
            changed = sync_user_decks(
                cfg, session_dir=session, app_dir="client",
                lookup=lambda codes: {code: ["CARD"] * 30 for code in codes},
            )
        self.assertTrue(changed)
        self.assertEqual(["测试-HearthPilot"], list(cfg["profiles"]))
        self.assertEqual(30, len(cfg["profiles"]["测试-HearthPilot"]["own_deck_cards"]))
        self.assertEqual("测试-HearthPilot", cfg["active_profile"])

    def test_sync_rejects_decks_with_illegal_card_counts(self):
        text = (
            f"I ### 测试\nI # Deck ID: 1\nI {SANHONG}\n"
            f"I ### 拉法姆术\nI # Deck ID: 2\nI {CTHUN_RAFAAM}\n"
        )
        cfg = {"profiles": {}, "active_profile": None}
        with tempfile.TemporaryDirectory() as folder:
            session = Path(folder)
            (session / "Decks.log").write_text(text, encoding="utf-8")
            sync_user_decks(
                cfg, session_dir=session, app_dir="client",
                lookup=lambda codes: {SANHONG: ["CARD"] * 29,
                                      CTHUN_RAFAAM: ["CARD"] * 40},
            )
        self.assertEqual({}, cfg["profiles"])


if __name__ == "__main__":
    unittest.main()
