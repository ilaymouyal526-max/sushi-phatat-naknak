import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

from lead_agent import cli, rotation
from tests.test_cli import FAKE


def _run(argv):
    out = StringIO()
    with redirect_stdout(out):
        cli.main(argv)
    return json.loads(out.getvalue())


class Rotation(unittest.TestCase):
    def test_pick_rotates_types_then_cities(self):
        cfg = {"categories": ["food", "beauty"], "cities": ["Tel Aviv", "Haifa"], "limit": 10}
        self.assertEqual([rotation.pick(cfg, i) for i in range(5)],
                         [("Tel Aviv", "food"), ("Tel Aviv", "beauty"), ("Haifa", "food"),
                          ("Haifa", "beauty"), ("Tel Aviv", "food")])

    def test_default_config_is_valid(self):
        cfg = rotation.load_config(rotation.DEFAULT_CONFIG)
        self.assertEqual(cfg["categories"][0], "food")
        self.assertTrue(cfg["cities"])

    def test_bad_config_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "r.json")
            with open(p, "w") as f:
                json.dump({"categories": [], "cities": ["Haifa"]}, f)
            with self.assertRaises(ValueError):
                rotation.load_config(rotation.Path(p))

    def test_weekly_runs_without_questions_and_advances(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"LEAD_AGENT_HOME": tmp}):
            with open(os.path.join(tmp, "rotation.json"), "w") as f:
                json.dump({"categories": ["beauty", "food"], "cities": ["Tel Aviv"], "limit": 5}, f)

            dry = _run(["weekly", "--dry-run"])
            self.assertEqual((dry["city"], dry["category"]), ("Tel Aviv", "beauty"))
            self.assertFalse(os.path.exists(os.path.join(tmp, "rotation_state.json")))

            with mock.patch.object(cli.osm, "find_businesses",
                                   return_value=([dict(l) for l in FAKE], {})) as find:
                first = _run(["weekly"])
                self.assertEqual(find.call_args[0][1], "beauty")
                self.assertEqual(first["delivered"], 2)
                self.assertTrue(os.path.exists(first["files"]["xlsx"]))
                self.assertEqual(first["next"], {"city": "Tel Aviv", "category": "food"})

                second = _run(["weekly"])
                self.assertEqual(find.call_args[0][1], "food")
                self.assertEqual(second["step"], 1)

            with open(os.path.join(tmp, "weekly_runs.csv"), encoding="utf-8") as f:
                self.assertEqual(len(f.read().strip().splitlines()), 3)  # header + 2 runs
            with open(os.path.join(tmp, "weekly-latest.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["category"], "food")
            self.assertEqual(rotation.load_state()["step"], 2)

    def test_failed_run_does_not_advance(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"LEAD_AGENT_HOME": tmp}), \
                mock.patch.object(cli.osm, "find_businesses", side_effect=RuntimeError("overpass down")):
            with self.assertRaises(RuntimeError), redirect_stdout(StringIO()):
                cli.main(["weekly"])
            self.assertEqual(rotation.load_state()["step"], 0)


if __name__ == "__main__":
    unittest.main()
