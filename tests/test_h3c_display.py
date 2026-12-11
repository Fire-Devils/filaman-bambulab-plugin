import copy
import importlib
import json
import unittest
from pathlib import Path

from test_driver import make_driver

FIXTURE = Path(__file__).parent / "fixtures" / "h3c_beauvr_slot8.json"


def message():
    data = json.loads(FIXTURE.read_text())
    return copy.deepcopy(data["messages"][0]["payload"])


class H3CDisplayTests(unittest.TestCase):
    def feed(self, *payloads, model="H3C"):
        driver, _ = make_driver(printer_model=model)
        for p in payloads:
            driver._update_display_state(p)
        return driver._display_state

    def test_sources(self):
        state = self.feed(message())
        slots = state["extruder_slots"]
        self.assertEqual(len(slots), 9)
        self.assertEqual(slots["4"], {"ams_id": 32, "slot_id": 4, "has_filament": True})
        self.assertEqual(slots["1"]["ams_id"], 254)
        self.assertEqual(slots["1"]["slot_id"], 0)
        self.assertEqual(slots["7"]["ams_id"], 248)
        self.assertNotIn("active_extruder", state)
        self.assertNotIn("tray_now", state["ams"])

    def test_detected_without_model(self):
        state = self.feed(message(), model="P1S")
        self.assertEqual(len(state["extruder_slots"]), 9)

    def test_mounted_hotend(self):
        p = message()
        n = p["print"]["device"]["nozzle"]
        n["info"][2]["id"] = 0
        n["src_id"] = n["tar_id"] = 18
        self.assertEqual(self.feed(p)["active_extruder"], 2)

    def test_src_tar_without_id_zero(self):
        p = message()
        n = p["print"]["device"]["nozzle"]
        n["src_id"] = n["tar_id"] = 19
        self.assertEqual(self.feed(p)["active_extruder"], 3)

    def test_mid_change(self):
        p = message()
        n = p["print"]["device"]["nozzle"]
        n["src_id"], n["tar_id"] = 18, 19
        self.assertNotIn("active_extruder", self.feed(p))

    def test_partial_message_keeps_slots(self):
        state = self.feed(message(), {"print": {"gcode_state": "RUNNING"}})
        self.assertEqual(len(state["extruder_slots"]), 9)
        self.assertEqual(state["gcode_state"], "RUNNING")


if __name__ == "__main__":
    unittest.main()
