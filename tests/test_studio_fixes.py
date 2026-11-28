"""CPU regression tests for the generic bugs found by the moved_mug fresh-session validation (2026-11-28).

No Blender, no TTS, no rendering: every test builds a throwaway project dir with synthetic plan / timeline /
interaction records shaped like the engine's.
"""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from engine.common import ROOT
from studio.core import policy
from studio.core.project import Project
from studio.registry import tools as T
from studio.tools import creative
from studio.tools import qc as QC
from tests.test_studio import Compile


def _tmp_project(prefix):
    d = Path(tempfile.mkdtemp(prefix=prefix, dir=ROOT / "projects"))
    (d / "project.yaml").write_text(yaml.safe_dump({"id": d.name, "style": "hybrid_cartoon", "locale": "en-US",
                                                    "language": "en"}))
    (d / "build" / "audio").mkdir(parents=True)
    return d


def _findings(res, check):
    return [f for f in res.to_dict()["findings"] if f["check"] == check]


class ValidateVisibleAndWalk(unittest.TestCase):
    """story.validate: `visible: false` passed level 1 and crashed the plan stage; a walk without `until` silently
    lasted to the last frame (engine plan.py: walk f1 = until or END)."""

    def setUp(self):
        self.tmp = _tmp_project("studiofix_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _validate(self, mutate):
        p = json.loads(json.dumps(Compile.PROD))
        mutate(p)
        (self.tmp / "production.yaml").write_text(yaml.safe_dump(p))
        return T.run("story.validate", project=str(self.tmp))

    def test_visible_false_is_a_blocker(self):
        r = self._validate(lambda p: p["cast"]["a"].update(visible=False))
        bad = _findings(r, "cast_visible")
        self.assertEqual(r.qc_status, "FAIL")
        self.assertTrue(bad and bad[0]["severity"] == "BLOCKER" and "[from, until]" in bad[0]["message"])

    def test_visible_needs_two_cues(self):
        for v in (["n2"], "n2", [True, "end"], ["n1", "n2", "end"]):
            r = self._validate(lambda p, v=v: p["cast"]["a"].update(visible=v))
            self.assertTrue(_findings(r, "cast_visible"), v)

    def test_visible_cue_range_is_accepted_and_cues_checked(self):
        r = self._validate(lambda p: p["cast"]["a"].update(visible=["n2", "end"]))
        self.assertFalse(_findings(r, "cast_visible"))
        self.assertNotEqual(r.qc_status, "FAIL", r.to_json())
        r = self._validate(lambda p: p["cast"]["a"].update(visible=["n2:nope", "end"]))
        self.assertTrue(_findings(r, "cue_word"))

    def test_walk_without_until_warns(self):
        r = self._validate(lambda p: p["actions"].append({"who": "a", "do": "walk", "from": "n1", "to": [1, 1]}))
        w = _findings(r, "walk_until")
        self.assertTrue(w and w[0]["status"] == "WARN" and w[0]["severity"] == "MAJOR", r.to_json())
        self.assertIn("LAST frame", w[0]["message"])

    def test_walk_with_until_is_silent(self):
        r = self._validate(lambda p: p["actions"].append({"who": "a", "do": "walk", "from": "n1", "until": "n2",
                                                          "to": [1, 1]}))
        self.assertFalse(_findings(r, "walk_until"))


class CreativeInteractionVisibility(unittest.TestCase):
    """creative:interaction_visibility compared the action's `at` (a table anchor) with shot start cues, never found
    the shot and always returned PASS."""

    TL = {"total": 6.0, "total_ms": 6000, "lines": [
        {"id": "n1", "text": "One two three.", "start": 0.0, "dur": 3.0, "start_ms": 0, "end_ms": 3000,
         "words": [{"w": "One", "t0": 0.2, "t1": 0.6}, {"w": "two", "t0": 0.7, "t1": 1.0}, {"w": "three", "t0": 1.1, "t1": 1.5}]},
        {"id": "n2", "text": "Four five.", "start": 3.0, "dur": 3.0, "start_ms": 3000, "end_ms": 6000,
         "words": [{"w": "Four", "t0": 3.2, "t1": 3.6}, {"w": "five", "t0": 3.7, "t1": 4.1}]}]}
    PLAN = {"fps": 30, "end": 180, "shots": [{"n": 1, "f0": 1, "f1": 90, "kamera": "wide", "mulai": "n1"},
                                             {"n": 2, "f0": 91, "f1": 180, "kamera": "medium", "mulai": "n2"}]}

    def setUp(self):
        self.tmp = _tmp_project("studiofix_")
        (self.tmp / "build" / "audio" / "timeline.json").write_text(json.dumps(self.TL))
        (self.tmp / "build" / "plan.json").write_text(json.dumps(self.PLAN))
        self.prof = creative.load("cinematic_narrative")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _check(self, actions):
        p = json.loads(json.dumps(Compile.PROD))
        p["actions"] = actions
        (self.tmp / "production.yaml").write_text(yaml.safe_dump(p))
        fs = creative.evaluate(Project(str(self.tmp)), self.prof)
        return next(f for f in fs if f.check == "creative:interaction_visibility")

    def test_pick_starting_in_a_wide_shot_is_flagged(self):
        f = self._check([{"who": "a", "do": "pick", "from": "n1:two", "object": "cup", "at": "island.meja2"}])
        self.assertEqual((f.status, f.severity), ("WARN", "MAJOR"), f.message)
        self.assertIn("shot 1", f.message)

    def test_pick_starting_in_a_medium_shot_passes(self):
        f = self._check([{"who": "a", "do": "pick", "from": "n2:four", "object": "cup", "at": "island.meja2"}])
        self.assertEqual(f.status, "PASS", f.message)

    def test_unresolvable_cue_is_not_tested_not_pass(self):
        f = self._check([{"who": "a", "do": "pick", "from": "n9", "object": "cup", "at": "island.meja2"}])
        self.assertEqual(f.status, "NOT_TESTED", f.message)


class DefectIdentityFollowsTheInteraction(unittest.TestCase):
    """collision:held_prop_world was keyed by shot: restaging the same pick from shot 2 into shot 3 minted a new
    defect id with a fresh repair counter."""

    def setUp(self):
        self.tmp = _tmp_project("studiofix_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ids(self, bad_frames, handover_frame):
        plan = {"fps": 30, "end": 300, "characters": [{"name": "nora"}, {"name": "jo"}],
                "shots": [{"n": k + 1, "f0": 1 + 100 * k, "f1": 100 * (k + 1), "kamera": "medium"} for k in range(3)]}
        inter = {"props": {"kopi_nora_0": {"tabrakan_dunia_per_frame": {str(f): [-0.02] for f in bad_frames}}},
                 "serah_terima": [{"benda": "kopi_nora_0", "frame": handover_frame, "status_tabrakan": "tabrak"}]}
        (self.tmp / "build" / "plan.json").write_text(json.dumps(plan))
        (self.tmp / "build" / "interaksi.json").write_text(json.dumps(inter))
        r = QC._interaction_collision(str(self.tmp), "qc.collision").to_dict()["findings"]
        return {f["check"]: (policy.defect_id(f), f) for f in r if f["status"] in ("FAIL", "WARN")}

    def test_same_prop_keeps_its_id_across_shots(self):
        a, b = self._ids([150, 151], 160), self._ids([250, 251], 260)
        for check in ("collision:held_prop_world", "collision:handover"):
            self.assertEqual(a[check][0], b[check][0], check)
            self.assertNotEqual(a[check][1]["shot_ids"], b[check][1]["shot_ids"])   # shots still reported
        self.assertEqual(a["collision:held_prop_world"][0], "collision:held_prop_world@prop:kopi_nora_0")

    def test_holder_is_an_entity_so_action_edits_still_attribute(self):
        _did, f = self._ids([150], 160)["collision:held_prop_world"]
        self.assertIn("char:nora", f["data"]["entities"])
        self.assertNotIn("char:jo", f["data"]["entities"])


def _metrics_module():
    spec = importlib.util.spec_from_file_location("fsm", ROOT / "scripts/dev/fresh_session_metrics.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class FreshSessionMetrics(unittest.TestCase):
    """streamed transcripts repeat each assistant message per content block with the same usage; injected skill
    bodies / image notes are user-type records but not user interventions"""

    def test_streamed_records_are_counted_once(self):
        u = {"input_tokens": 3, "output_tokens": 100, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 10}
        tu = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}
        sk = {"type": "tool_use", "id": "t2", "name": "Skill", "input": {"skill": "studio-production"}}
        rows = [
            {"type": "user", "timestamp": "2026-11-28T06:00:00Z", "origin": {"kind": "human"},
             "message": {"content": "Make a short."}},
            {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": "ok"}], "usage": u}},
            {"type": "assistant", "message": {"id": "m1", "content": [tu], "usage": u}},
            {"type": "assistant", "message": {"id": "m1", "content": [tu, sk], "usage": u}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "x"}]}},
            {"type": "user", "isMeta": True, "sourceToolUseID": "t2",
             "message": {"content": [{"type": "text", "text": "Base directory for this skill"}]}},
            {"type": "user", "isMeta": True, "message": {"content": "[Image: original 648x6184]"}},
            {"type": "assistant", "message": {"id": "m2", "content": [], "usage": dict(u, output_tokens=5)}},
        ]
        m = _metrics_module().metrics_from_records(rows)
        self.assertEqual(m["claude_tools"], {"Bash": 1, "Skill": 1})
        self.assertEqual(m["skills_invoked"], {"studio-production": 1})
        self.assertEqual(m["tokens"]["output_tokens"], 105)
        self.assertEqual(m["tokens"]["cache_read_input_tokens"], 2000)
        self.assertEqual(m["user_interventions_after_brief"], 0)

    def test_real_follow_up_prompt_counts(self):
        rows = [{"type": "user", "origin": {"kind": "human"}, "message": {"content": "brief"}},
                {"type": "user", "origin": {"kind": "human"}, "message": {"content": [{"type": "text", "text": "fix x"}]}}]
        self.assertEqual(_metrics_module().metrics_from_records(rows)["user_interventions_after_brief"], 1)


if __name__ == "__main__":
    unittest.main()
