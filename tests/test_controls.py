"""Unit tests for madz_controls (Control Center + widgets backend). No Qt needed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
import madz_controls as mc  # noqa: E402


class Parsers(unittest.TestCase):
    def test_wpctl(self):
        self.assertEqual(mc.parse_wpctl_volume("Volume: 0.45\n"), (45, False))
        self.assertEqual(mc.parse_wpctl_volume("Volume: 0.30 [MUTED]\n"), (30, True))
        self.assertEqual(mc.parse_wpctl_volume(""), (None, False))

    def test_brightnessctl(self):
        self.assertEqual(mc.parse_brightnessctl("intel_backlight,backlight,400,40%,1000\n"), 40)
        self.assertIsNone(mc.parse_brightnessctl("Failed to read any devices"))

    def test_nmcli_devices(self):
        out = ("wifi:connected:Madz Home 5G\nethernet:connected:Wired connection 1\n"
               "loopback:connected (externally):lo\nwifi-p2p:disconnected:\n")
        self.assertEqual(mc.parse_nmcli_devices(out), {"wifi": "Madz Home 5G", "wired": "Wired connection 1"})
        self.assertEqual(mc.parse_nmcli_devices("wifi:connected:Cafe\\: Free\n")["wifi"], "Cafe: Free")
        self.assertEqual(mc.parse_nmcli_devices("wifi:disconnected:\n"), {"wifi": None, "wired": None})

    def test_radio_bt_vpn(self):
        self.assertTrue(mc.parse_enabled("enabled\n"))
        self.assertFalse(mc.parse_enabled("disabled\n"))
        self.assertTrue(mc.parse_bt_powered("Controller AA:BB\n\tPowered: yes\n"))
        self.assertFalse(mc.parse_bt_powered("\tPowered: no\n"))
        self.assertTrue(mc.parse_vpn_active("802-3-ethernet\nwireguard\n"))
        self.assertFalse(mc.parse_vpn_active("802-11-wireless\n"))

    def test_playerctl(self):
        self.assertEqual(mc.parse_playerctl("Playing\tA.R. Rahman\tJai Ho\n"),
                         {"playing": True, "artist": "A.R. Rahman", "title": "Jai Ho"})
        self.assertFalse(mc.parse_playerctl("Paused\t\tLecture\n")["playing"])
        self.assertIsNone(mc.parse_playerctl("Stopped\t\t\n"))
        self.assertIsNone(mc.parse_playerctl(""))

    def test_missing_tools_are_safe(self):
        rc, out = mc.sh("definitely-not-a-madz-tool")
        self.assertEqual((rc, out), (127, ""))


class Weather(unittest.TestCase):
    SAMPLE = {
        "current_condition": [{"temp_C": "29", "FeelsLikeC": "33", "weatherCode": "116",
                               "weatherDesc": [{"value": "Partly cloudy"}]}],
        "nearest_area": [{"areaName": [{"value": "Chennai"}]}],
        "weather": [
            {"maxtempC": "31", "mintempC": "24", "hourly": [
                {"time": "900", "tempC": "28", "weatherCode": "113"},
                {"time": "1200", "tempC": "30", "weatherCode": "113"},
                {"time": "1500", "tempC": "31", "weatherCode": "176"},
                {"time": "2100", "tempC": "27", "weatherCode": "113"}]},
            {"maxtempC": "30", "mintempC": "23", "hourly": [
                {"time": "0", "tempC": "25", "weatherCode": "389"},
                {"time": "300", "tempC": "24", "weatherCode": "143"}]},
        ],
    }

    def test_parse_wttr(self):
        d = mc.parse_wttr(self.SAMPLE, now_hour=10)
        self.assertEqual((d["place"], d["temp"], d["hi"], d["lo"], d["kind"]), ("Chennai", 29, 31, 24, "partly"))
        self.assertEqual([h["label"] for h in d["hours"]], ["12:00", "15:00", "21:00", "00:00", "03:00"])
        self.assertEqual([h["kind"] for h in d["hours"]], ["sun", "rain", "moon", "thunder", "fog"])

    def test_night_kinds(self):
        self.assertEqual(mc.weather_kind(113, night=True), "moon")
        self.assertEqual(mc.weather_kind(116, night=True), "partly-night")
        self.assertEqual(mc.weather_kind(338), "snow")

    def test_weather_privacy_off_uses_no_network(self):
        conf = Path(os.environ["HOME"]) / ".config/madz/madz.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text("[privacy]\nweather = no\n")
        mc.MADZ_CONF = conf
        mc.CACHE = Path(os.environ["HOME"]) / "cache-empty"
        try:
            self.assertIsNone(mc.weather())
        finally:
            conf.unlink()


class Vitals(unittest.TestCase):
    def test_vitals_ranges(self):
        self.assertTrue(0 <= mc.cpu_percent() <= 100)
        mem, total = mc.mem_percent()
        self.assertTrue(0 <= mem <= 100 and total > 0)
        disk, size = mc.disk_percent("/")
        self.assertTrue(0 <= disk <= 100 and size > 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
