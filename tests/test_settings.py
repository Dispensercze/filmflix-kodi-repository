import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SETTINGS = Path(__file__).resolve().parents[1] / "src" / "plugin.video.websharecinema" / "resources" / "settings.xml"


class AddonSettingsFormatTest(unittest.TestCase):
    def setUp(self):
        self.root = ET.parse(SETTINGS).getroot()

    def test_uses_current_kodi_settings_schema(self):
        self.assertEqual(self.root.tag, "settings")
        self.assertEqual(self.root.attrib.get("version"), "1")
        section = self.root.find("section")
        self.assertIsNotNone(section)
        self.assertEqual(section.attrib.get("id"), "plugin.video.websharecinema")

    def test_all_runtime_settings_are_defined(self):
        ids = {node.attrib["id"] for node in self.root.findall(".//setting")}
        self.assertTrue({
            "webshare_username", "webshare_password", "username", "password",
            "broker_pin", "keep_logged_in", "tmdb_api_key",
            "cloud_email", "cloud_password", "language",
            "force_https", "page_size", "language_filter"
        }.issubset(ids))

    def test_password_fields_are_hidden(self):
        for setting_id in ("webshare_password", "cloud_password"):
            setting = self.root.find(".//setting[@id='%s']" % setting_id)
            self.assertIsNotNone(setting)
            self.assertEqual(setting.find("control/hidden").text, "true")

    def test_page_size_is_bounded(self):
        setting = self.root.find(".//setting[@id='page_size']")
        self.assertEqual(setting.attrib.get("type"), "integer")
        self.assertEqual(setting.findtext("default"), "30")
        self.assertEqual(setting.findtext("constraints/minimum"), "10")
        self.assertEqual(setting.findtext("constraints/maximum"), "500")

    def test_language_filter_has_five_choices(self):
        setting = self.root.find(".//setting[@id='language_filter']")
        options = setting.findall("constraints/options/option")
        self.assertEqual(len(options), 5)
        self.assertEqual([x.text for x in options], ["0", "1", "2", "3", "4"])


if __name__ == "__main__":
    unittest.main()
