import unittest

from yt_music_telegram_sync.localization import (
    normalize_language,
    translate,
    translation_keys,
)


class LocalizationTests(unittest.TestCase):
    def test_catalogs_have_the_same_keys(self) -> None:
        self.assertEqual(translation_keys("ru"), translation_keys("en"))
        self.assertEqual(translation_keys("uk"), translation_keys("en"))

    def test_unknown_language_falls_back_to_english(self) -> None:
        self.assertEqual(normalize_language("de"), "en")
        self.assertEqual(
            translate("footer.save", "de"),
            translate("footer.save", "en"),
        )

    def test_runtime_language_is_resolved_when_a_message_is_rendered(self) -> None:
        language = "en"

        def selected() -> str:
            return language

        self.assertEqual(translate("footer.save", selected), "Save")
        language = "uk"
        self.assertEqual(translate("footer.save", selected), "Зберегти")

    def test_translation_formats_values(self) -> None:
        self.assertEqual(
            translate("window.title", "en", version="1.2.3"),
            "YT Music → Telegram · v1.2.3",
        )


if __name__ == "__main__":
    unittest.main()
