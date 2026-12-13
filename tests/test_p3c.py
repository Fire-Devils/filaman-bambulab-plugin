import copy
import json
import unittest
from pathlib import Path

import test_driver
from test_driver import make_driver

FIXTURE = Path(__file__).parent / "fixtures" / "p3c_yandris_connect.json"


def message():
    return copy.deepcopy(json.loads(FIXTURE.read_text())["messages"][0]["payload"])


class P3CSlotTests(unittest.TestCase):
    def setUp(self):
        self.driver, self.events = make_driver(printer_model="P3C")
        self.driver._process_slots(message())

    def slots(self):
        return {s["slot_index"]: s for s in self.events[-1]["slots"]}

    def test_bays(self):
        slots = self.slots()
        ams = {k: v for k, v in slots.items() if k.startswith("33-")}
        self.assertEqual(sorted(ams), [f"33-{i}" for i in range(7)])
        for i in range(7):
            self.assertEqual(ams[f"33-{i}"]["slot_name"], f"AMS 3P - Slot {i + 1}")
        # Bays 1 and 2 report state 27 with an empty tray_type, but their tray
        # exist bits (37-43) are set, so they count as present like on the H3C.
        self.assertEqual([ams[f"33-{i}"]["present"] for i in range(7)], [True] * 7)
        self.assertEqual(ams["33-1"]["tray_type"], "")

    def test_external_inputs(self):
        ext = {k: v for k, v in self.slots().items() if k.startswith("255-")}
        self.assertEqual(sorted(ext), [f"255-{v}" for v in range(249, 256)])
        for v in range(249, 256):
            self.assertEqual(ext[f"255-{v}"]["slot_name"], f"External {256 - v}")

    def test_bit_helpers(self):
        bit = self.driver._ams_tray_bit_index
        self.assertEqual(bit(33, 0), 37)
        self.assertEqual(bit(33, 6), 43)
        self.assertEqual(bit(32, 8), 36)  # H3C regression
        self.assertEqual(bit(32, 0), 28)
        connected = self.driver._ams_unit_is_connected
        self.assertTrue(connected(33, 0x4000))
        self.assertFalse(connected(33, 0x2000))
        self.assertTrue(connected(32, 0x2000))  # H3C regression
        self.assertFalse(connected(32, 0x4000))


class P3CSendTests(unittest.TestCase):
    def setUp(self):
        test_driver.FilamentSettingTests.setUp(self)
        self.driver._printer_model = "P3C"

    def sent(self, ams_id, tray_id):
        self.client.publish.reset_mock()
        self.driver._do_send_filament_setting(ams_id, tray_id, {})
        return json.loads(self.client.publish.call_args.args[1])["print"]

    def test_ams_slot(self):
        msg = self.sent(33, 3)
        self.assertEqual((msg["ams_id"], msg["tray_id"], msg["slot_id"]), (33, 3, 3))

    def test_external_input(self):
        msg = self.sent(255, 250)
        self.assertEqual((msg["ams_id"], msg["tray_id"], msg["slot_id"]), (250, 0, 0))


class P3CDisplayTests(unittest.TestCase):
    def feed(self, model="P3C"):
        driver, _ = make_driver(printer_model=model)
        driver._update_display_state(message())
        return driver._display_state

    def test_sources(self):
        slots = self.feed()["extruder_slots"]
        self.assertEqual(len(slots), 7)
        self.assertEqual(slots["0"], {"ams_id": 33, "slot_id": 0, "has_filament": True})
        self.assertEqual(slots["3"], {"ams_id": 33, "slot_id": 3, "has_filament": True})
        self.assertEqual(slots["1"], {"ams_id": 254, "slot_id": 0, "has_filament": True})
        self.assertEqual(slots["2"]["ams_id"], 253)

    def test_detected_without_model(self):
        self.assertEqual(len(self.feed("P1S")["extruder_slots"]), 7)


if __name__ == "__main__":
    unittest.main()
