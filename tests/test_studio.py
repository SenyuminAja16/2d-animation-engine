"""Studio layer tests (no Blender, no network).  Run: .venv/bin/python -m unittest tests.test_studio -v"""
import ast
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from studio.core import compile as CC
from studio.core.result import Finding, ToolResult, worst_qc
from studio.registry import skills, styles, tools as T

ROOT = Path(__file__).resolve().parent.parent
CAP = yaml.safe_load((ROOT / "styles/hybrid_cartoon/capabilities.yaml").read_text())


def _engine_prop_kinds():
    """kinds kit.build_prop actually builds: its `kind == "x"` branches + modern_props.KINDS (PROP_KINDS, the error-
    message list, is incomplete in the Phase 4.2 source: bufet/tas_sekolah/sandal are built but not listed)"""
    import re
    src = (ROOT / "engine/sets/kit.py").read_text()
    body = src[src.index("def build_prop"):src.index("def hemi")]
    kinds = set(re.findall(r'kind == "([a-z_]+)"', body))
    mp = (ROOT / "engine/sets/modern_props.py").read_text()
    for node in ast.walk(ast.parse(mp)):
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "KINDS":
            kinds |= set(ast.literal_eval(node.value))
    return kinds


class Registry(unittest.TestCase):
    def setUp(self):
        T.load_all()

    def test_metadata_complete(self):
        for t in T.REGISTRY.values():
            self.assertIn(t.status, T.STATUSES, t.id)
            self.assertIn(t.cost, T.COSTS, t.id)
            self.assertTrue(t.purpose, t.id)
            if t.status in ("implemented", "partial"):
                self.assertIsNotNone(t.fn, f"{t.id} claims {t.status} but has no implementation")
            else:
                self.assertIsNone(t.fn, t.id)
                self.assertTrue(t.limits, f"{t.id}: placeholder without a reason")

    def test_placeholders_never_pass(self):
        for t in T.REGISTRY.values():
            if t.fn is None:
                r = T.run(t.id, project="x")
                self.assertEqual(r.status, "NOT_SUPPORTED", t.id)
                self.assertNotEqual(r.qc_status, "PASS", t.id)

    def test_argument_validation(self):
        self.assertEqual(T.run("timeline.resolve_cue").status, "ERROR")            # missing project
        self.assertEqual(T.run("style.list", bogus=1).status, "ERROR")
        self.assertEqual(T.run("no.such_tool").status, "ERROR")

    def test_skills_reference_real_tools(self):
        sk = skills.all_skills()
        self.assertGreaterEqual(len(sk), 10)
        for s in sk:
            self.assertTrue(s["covers"], s["name"])
            for t in s["tools_referenced"]:
                self.assertIn(t, T.REGISTRY, f"skill {s['name']} references unknown tool {t}")


class Results(unittest.TestCase):
    def test_worst(self):
        self.assertEqual(worst_qc(["PASS", "WARN"]), "WARN")
        self.assertEqual(worst_qc(["PASS", "FAIL", "WARN"]), "FAIL")
        self.assertNotEqual(worst_qc(["PASS", "NOT_TESTED"]), "PASS")

    def test_empty_result_is_not_pass(self):
        r = ToolResult(tool_id="x").finish_qc()
        self.assertNotEqual(r.qc_status, "PASS")

    def test_json_contract(self):
        r = ToolResult(tool_id="x")
        r.add(Finding("c", "WARN", "MINOR", "m", shot_ids=["shot_001"]))
        d = json.loads(r.to_json())
        for k in ("status", "tool_id", "project_id", "shot_ids", "build_id", "metrics", "findings", "artifacts",
                  "warnings", "errors", "suggested_repairs", "resource_usage"):
            self.assertIn(k, d)


class Styles(unittest.TestCase):
    def test_stickman_reserved(self):
        st = styles.get("stickman")
        self.assertFalse(st.available)
        r = T.run("style.inspect", style="stickman")
        self.assertEqual(r.status, "NOT_SUPPORTED")
        r = T.run("project.create", project="zz_should_not_exist", style="stickman")
        self.assertNotEqual(r.status, "OK")
        self.assertFalse((ROOT / "projects/zz_should_not_exist").exists())

    def test_capability_props_exist_in_engine(self):
        kinds = _engine_prop_kinds()
        for name, p in CAP["props"].items():
            self.assertIn(p["engine"], kinds, f"capabilities prop {name} -> {p['engine']} not in kit.PROP_KINDS")

    def test_capability_locations_exist_in_engine(self):
        src = (ROOT / "engine/locations.py").read_text()
        for name, loc in CAP["locations"].items():
            if loc.get("status") == "supported":
                self.assertIn(f'"{name}"', src, name)
                self.assertTrue((ROOT / f"engine/sets/{name}.py").exists(), name)

    def test_capability_actions_map_to_engine(self):
        from engine import plan
        engine_acts = set(plan.DO.values()) | set(plan.DO) | {"hadap", "menghadap"}   # facing handled in plan.Char
        for name, a in CAP["actions"].items():
            self.assertIn(a["engine"], engine_acts, f"action {name} -> {a['engine']}")

    def test_seat_and_table_props(self):
        from engine import seats
        for name, p in CAP["props"].items():
            if p.get("seat") and p["engine"] not in ("motor",):
                self.assertIn(p["engine"], seats.SEATS, name)

    def test_presets_compile(self):
        pre = styles.get("hybrid_cartoon").character_presets()
        self.assertGreaterEqual(len(pre), 8)
        skins = {p["look"].get("skin") for p in pre.values()}
        self.assertGreaterEqual(len(skins), 6, "presets should span skin tones")
        from engine import palette
        for n, p in pre.items():
            look = CC.Compiler().look(dict(p["look"]), n)
            palette.to_rgb(look["kulit"], kind="skin")


class Compile(unittest.TestCase):
    PROD = {"schema": CC.SCHEMA, "title": "T", "narration": [{"id": "n1", "text": "Hello there."},
                                                            {"id": "n2", "speaker": "a", "text": "Hi."}],
            "voices": {"a": {"voice": "en-US-EmmaNeural"}},
            "setting": {"location": "modern_apartment", "time": "morning", "weather": "clear",
                        "options": {"layout": "living"}, "props": [{"type": "table", "position": [0, 1]}]},
            "cast": {"a": {"preset": "urban_creative", "position": [0, 0], "facing": "camera"}},
            "shots": [{"start": "n1", "camera": "establishing"}],
            "actions": [{"who": "a", "do": "talk", "from": "n2", "mood": "happy"}]}

    def test_compile(self):
        st = styles.get("hybrid_cartoon")
        c = CC.Compiler(st)
        out = c.compile(json.loads(json.dumps(self.PROD)), st.character_presets())
        self.assertEqual(out["latar"]["waktu"], "pagi")
        self.assertEqual(out["latar"]["layout"], "living")
        self.assertEqual(out["latar"]["properti"][0]["jenis"], "meja")
        self.assertEqual(out["tokoh"]["a"]["hadap"], "kamera")
        self.assertEqual(out["narasi"][1]["suara"], "en-US-EmmaNeural")
        self.assertEqual(out["aksi"][0]["lakukan"], "bicara")
        self.assertEqual(out["shot"][0]["kamera"], "pembuka")

    def test_bad_schema(self):
        from engine.common import StoryError
        with self.assertRaises(StoryError):
            CC.Compiler().compile({"schema": "nope"})


class Validate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="studiotest_", dir=ROOT / "projects"))
        (self.tmp / "project.yaml").write_text(yaml.safe_dump({"id": self.tmp.name, "style": "hybrid_cartoon",
                                                               "locale": "en-US", "language": "en"}))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _validate(self, prod):
        (self.tmp / "production.yaml").write_text(yaml.safe_dump(prod))
        return T.run("story.validate", project=str(self.tmp))

    def test_unsupported_action_blocks_with_fallback(self):
        p = json.loads(json.dumps(Compile.PROD))
        p["actions"].append({"who": "a", "do": "hug", "from": "n1"})
        r = self._validate(p)
        self.assertEqual(r.qc_status, "FAIL")
        hug = [f for f in r.to_dict()["findings"] if "hug" in f["message"]]
        self.assertTrue(hug)
        self.assertTrue(any("fallback" in f["message"].lower() or f.get("data") for f in hug))

    def test_factual_needs_sources(self):
        p = json.loads(json.dumps(Compile.PROD))
        p["content_type"] = "factual"
        p["narration"][0]["claims"] = ["c1"]
        r = self._validate(p)
        self.assertEqual(r.qc_status, "FAIL")

    def test_valid_production(self):
        r = self._validate(json.loads(json.dumps(Compile.PROD)))
        self.assertNotEqual(r.qc_status, "FAIL", r.to_json())


class Determinism(unittest.TestCase):
    def test_kit_seed_is_stable(self):
        src = (ROOT / "engine/sets/kit.py").read_text()
        self.assertNotIn("random.Random(hash(", src, "Python hash() is randomized per process")

    def test_build_id_ignores_git_commit(self):
        from engine import manifest
        a = {"git_commit": "aaa", "source_hash": "s", "story_hash": "t"}
        b = dict(a, git_commit="bbb")
        self.assertEqual(manifest.build_id_of(a), manifest.build_id_of(b))

    def test_recompile_keeps_story_bytes(self):
        """Recompiling an unchanged production must not touch story.yaml (its hash is part of the build id)."""
        import time
        from studio.core.project import Project
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / "p"
            shutil.copytree(ROOT / "projects/pilot_spare_cup", dst,
                            ignore=shutil.ignore_patterns("build", "output", "studio", "deliveries"))
            pr = Project(str(dst))
            CC.compile_project(pr)
            first, mtime = pr.story_file.read_bytes(), pr.story_file.stat().st_mtime_ns
            time.sleep(1.1)
            CC.compile_project(pr)
            self.assertEqual(pr.story_file.read_bytes(), first)
            self.assertEqual(pr.story_file.stat().st_mtime_ns, mtime)


if __name__ == "__main__":
    unittest.main()
