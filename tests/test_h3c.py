import copy
import json
import unittest
from pathlib import Path

import test_driver
from test_driver import make_driver

FIXTURE = Path(__file__).parent / "fixtures" / "h3c_beauvr_slot8.json"


def load_messages():
    return [m["payload"] for m in json.loads(FIXTURE.read_text())["messages"]]


class H3CSlotTests(unittest.TestCase):
    def setUp(self):
        self.messages = load_messages()
        self.driver, self.events = make_driver(printer_model="H3C")

    def slots(self):
        return {s["slot_index"]: s for s in self.events[-1]["slots"]}

    def feed(self, count):
        for payload in self.messages[:count]:
            self.driver._process_slots(payload)

    def test_base_state(self):
        self.feed(1)
        slots = self.slots()
        ams = {k: v for k, v in slots.items() if k.startswith("32-")}
        self.assertEqual(sorted(ams), [f"32-{i}" for i in range(9)])
        for i in range(9):
            self.assertEqual(ams[f"32-{i}"]["slot_name"], f"AMS 3H - Slot {i + 1}")
            self.assertEqual(ams[f"32-{i}"]["present"], i not in (5, 7))

    def test_unit_humidity_from_zones(self):
        self.feed(1)
        units = self.driver._current_ams_units
        unit = next(u for u in units if u["ams_id"] == 32)
        self.assertEqual(str(unit["humidity"]), "26")

    def test_external_inputs(self):
        self.feed(1)
        slots = self.slots()
        ext = {k: v for k, v in slots.items() if k.startswith("255-")}
        self.assertEqual(sorted(ext), [f"255-{v}" for v in range(247, 256)])
        for v in range(247, 256):
            self.assertEqual(ext[f"255-{v}"]["slot_name"], f"External {256 - v}")
            self.assertEqual(ext[f"255-{v}"]["present"], v == 247)

    def duplicate_message(self, loaded_first):
        payload = copy.deepcopy(self.messages[0])
        vir_slot = payload["print"]["vir_slot"]
        loaded = {**vir_slot[0], "tray_uuid": "B6B281BEE25E459F85D899067B6FD60E"}
        empty = {**loaded, "tray_type": "", "tray_uuid": "0" * 32}
        vir_slot[:1] = [loaded, empty] if loaded_first else [empty, loaded]
        return payload, loaded["tray_uuid"]

    def test_duplicate_external_input_keeps_loaded_tray(self):
        for loaded_first in (True, False):
            with self.subTest(loaded_first=loaded_first):
                self.driver, self.events = make_driver(printer_model="H3C")
                payload, uuid = self.duplicate_message(loaded_first)
                self.driver._process_slots(payload)
                matches = [s for s in self.events[-1]["slots"] if s["slot_index"] == "255-247"]
                self.assertEqual(len(matches), 1)
                self.assertTrue(matches[0]["present"])
                self.assertEqual(matches[0]["tray_uuid"], uuid)

    def test_repeated_duplicate_keeps_spool_mapping(self):
        payload, uuid = self.duplicate_message(loaded_first=True)
        self.driver._spool_ids_by_tray_uuid[uuid] = 5
        for _ in range(3):
            self.driver._process_slots(copy.deepcopy(payload))
            self.assertEqual(self.driver._slot_spool_ids.get("255-247"), 5)
        self.assertEqual([e["event_type"] for e in self.events], ["slots_update"])

    def test_remove_and_insert(self):
        self.feed(2)
        self.assertFalse(self.slots()["32-8"]["present"])
        self.feed(5)
        slot = self.slots()["32-8"]
        self.assertTrue(slot["present"])
        self.assertEqual(slot["tray_type"], "PLA")
        self.assertEqual(slot["tray_uuid"], "42F23B2D4F6D425C9210252FBCC745BD")


class H3CSendTests(unittest.TestCase):
    def setUp(self):
        test_driver.FilamentSettingTests.setUp(self)
        self.driver._printer_model = "H3C"

    def sent(self, ams_id, tray_id):
        self.client.publish.reset_mock()
        self.driver._do_send_filament_setting(ams_id, tray_id, {})
        return json.loads(self.client.publish.call_args.args[1])["print"]

    def test_ams_slot(self):
        msg = self.sent(32, 4)
        self.assertEqual((msg["ams_id"], msg["tray_id"], msg["slot_id"]), (32, 4, 4))

    def test_external_input(self):
        msg = self.sent(255, 248)
        self.assertEqual((msg["ams_id"], msg["tray_id"], msg["slot_id"]), (248, 0, 0))

    def test_other_model_has_no_slot_id(self):
        self.driver._printer_model = "P1S"
        self.assertNotIn("slot_id", self.sent(0, 1))

    def test_wire_address_keeps_real_ids_only_for_h3c(self):
        self.assertEqual(self.driver._wire_tray_address(255, 248), (255, 248))
        self.driver._printer_model = "P1S"
        self.assertEqual(self.driver._wire_tray_address(255, 248), (255, 254))

if __name__ == "__main__":
    unittest.main()
