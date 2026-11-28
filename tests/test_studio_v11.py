"""Studio v1.1 acceptance tests -- no GPU, no network, no paid calls.

Fixtures in tests/fixtures/v11 are copies of real engine records (see its README); nothing is rendered.
"""
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import yaml

from engine.common import ROOT

FX = ROOT / "tests" / "fixtures" / "v11"


def _load(*p):
    return json.loads((FX.joinpath(*p)).read_text())


# ====================================================================== §4 semantic interaction acceptance
class InteractionAcceptance(unittest.TestCase):
    def _eval(self, folder, production=None):
        from studio.tools.qc_interaction import evaluate
        return evaluate(_load(folder, "interaksi.json"), _load(folder, "plan.json"), production)

    def test_pilot_handover_f390_is_rejected_with_actionable_findings(self):
        prod = yaml.safe_load((FX / "pilot_spare_cup_f390" / "production.yaml").read_text())
        fs, wins = self._eval("pilot_spare_cup_f390", prod)
        give = [f for f in fs if f.data.get("prop") and f.data.get("window_id", "").startswith("win:") and
                f.check in ("interaction:handover_reach", "interaction:ik_critical", "interaction:giver_contact",
                            "interaction:receiver_contact", "interaction:ownership_transition")]
        self.assertTrue(give)
        reach = next(f for f in give if f.check == "interaction:handover_reach")
        self.assertIn(reach.status, ("FAIL",))
        self.assertEqual(reach.severity, "BLOCKER")                       # critical handover -> BLOCKER
        for f in give:                                                    # every finding is actionable
            self.assertTrue(f.data.get("action_id"))
            self.assertTrue(f.data.get("prop"))
            self.assertTrue(f.shot_ids)
            self.assertTrue(f.frames)
            self.assertTrue(f.data.get("recovery"))
        fr = reach.data["frames"]
        self.assertLessEqual(fr[0], 390)
        self.assertGreaterEqual(fr[1], 402)
        recv = next(f for f in give if f.check == "interaction:receiver_contact")
        self.assertNotEqual(recv.status, "PASS")                          # 0/13 measured frames is NOT success
        rec = " ".join(map(str, reach.data["recovery"])).lower()
        self.assertIn("walk", rec)                                        # root cause: Priya never stops walking
        self.assertTrue(any(w["critical"] for w in wins))

    def test_non_critical_handover_is_fail_major_not_blocker(self):
        prod = yaml.safe_load((FX / "pilot_spare_cup_f390" / "production.yaml").read_text())
        for a in prod["actions"]:
            if a.get("do") == "give":
                a["critical"] = False
        fs, _ = self._eval("pilot_spare_cup_f390", prod)
        reach = next(f for f in fs if f.check == "interaction:handover_reach")
        self.assertEqual((reach.status, reach.severity), ("FAIL", "MAJOR"))

    def test_valid_handovers_are_accepted(self):
        for folder in ("uji3_kopi_sore_f398", "uji_phase4_rumah_f325"):
            fs, wins = self._eval(folder)
            give_ids = {w["id"] for w in wins if w["kind"] == "give"}
            self.assertTrue(give_ids, folder)
            bad = [f for f in fs if f.data.get("window_id") in give_ids and f.status in ("FAIL", "WARN")]
            self.assertEqual(bad, [], f"{folder}: {[(f.check, f.message) for f in bad]}")

    def test_missing_measurement_is_never_success(self):
        from studio.tools.qc_interaction import _contact
        st, *_ = _contact({}, set(), [10, 11, 12])
        self.assertEqual(st, "NOT_TESTED")
        st, *_ = _contact({}, set(), [])
        self.assertNotEqual(st, "PASS")


# ====================================================================== helpers: a throwaway studio project
class _Proj(unittest.TestCase):
    BID = "P4-test000001"

    def setUp(self):
        from studio.core import policy
        self.tmp = Path(tempfile.mkdtemp(prefix="_t11_", dir=ROOT / "projects"))
        self.sstate = Path(tempfile.mkdtemp(prefix="studio_state_"))
        self._p = mock.patch.object(policy, "STUDIO_STATE", self.sstate)
        self._p.start()
        src = FX / "pilot_spare_cup_f390"
        shutil.copy(src / "production.yaml", self.tmp / "production.yaml")
        meta = yaml.safe_load((ROOT / "projects/pilot_spare_cup/project.yaml").read_text())
        meta["id"] = self.tmp.name
        (self.tmp / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False))
        b = self.tmp / "build"
        b.mkdir()
        shutil.copy(src / "plan.json", b / "plan.json")
        inter = _load("pilot_spare_cup_f390", "interaksi.json")
        inter["build_id"] = self.BID
        (b / "interaksi.json").write_text(json.dumps(inter))
        (b / "manifest.json").write_text(json.dumps({"build_id": self.BID, "inputs": {}}))
        from studio.core.project import Project
        self.pr = Project(str(self.tmp))
        self.id = str(self.tmp)

    def tearDown(self):
        self._p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)
        shutil.rmtree(self.sstate, ignore_errors=True)

    def report(self, findings, bid=None):
        from studio.core import qcstore
        bid = bid or self.BID
        f = qcstore.report_path(self.pr, bid)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"build_id": bid, "findings": findings, "coverage": []}))
        return f

    @staticmethod
    def finding(check, shots, sev="MAJOR", status="WARN", **data):
        return {"check": check, "status": status, "severity": sev, "message": check, "shot_ids": shots,
                "frames": [], "data": data}


# ====================================================================== §6 repair budget
class RepairBudget(_Proj):
    def test_shot5_pattern_cannot_reach_three_attempts_while_recording_one(self):
        """v1.0: repair.camera (counted) + 2x camera.compose (not counted) = 3 edits, 1 recorded. v1.1: the third
        edit on the defect's scope is refused before writing, whichever tool makes it."""
        from studio.core import policy
        from studio.registry.tools import load_all, run
        load_all()
        self.report([self.finding("framing", ["shot_005"])])
        did = "framing@shot_005"
        r1 = run("repair.camera", project=self.id, shot=5, angle=5.0)
        self.assertEqual(r1.status, "OK", r1.summary)
        r2 = run("camera.compose", project=self.id, shot=5, distance=1.4)
        self.assertEqual(r2.status, "OK", r2.summary)
        self.assertEqual(policy.attempts(self.pr, did), 2)               # the setter counted too
        before = self.pr.production_file.read_text()
        r3 = run("camera.compose", project=self.id, shot=5, angle=-10.0)
        self.assertEqual(r3.status, "BLOCKED_BUDGET")
        self.assertIn("repair limit", r3.summary)
        self.assertEqual(self.pr.production_file.read_text(), before)    # refused BEFORE writing
        self.assertEqual(policy.attempts(self.pr, did), 2)
        # an unrelated shot is still editable
        self.assertEqual(run("camera.compose", project=self.id, shot=2, angle=3.0).status, "OK")

    def test_direct_production_edit_counts(self):
        from studio.core import policy
        from studio.core.edit import ProductionEdit, shot_entry
        self.report([self.finding("framing", ["shot_005"])])
        for i in range(2):
            with ProductionEdit(self.pr, f"direct{i}") as doc:
                shot_entry(doc, 5)["angle"] = 7.0 + i
        self.assertEqual(policy.attempts(self.pr, "framing@shot_005"), 2)
        with self.assertRaises(policy.RepairLimit):
            with ProductionEdit(self.pr, "direct3") as doc:
                shot_entry(doc, 5)["angle"] = 20.0

    def test_hand_edit_is_detected_counted_and_blocks_after_limit(self):
        from studio.core import gate, policy
        self.report([self.finding("framing", ["shot_005"])])
        policy.sync_out_of_band(self.pr)                                 # baseline
        for ang in (11.0, 12.0, 13.0):
            d = yaml.safe_load(self.pr.production_file.read_text())
            d["shots"][4]["angle"] = ang
            self.pr.production_file.write_text(yaml.safe_dump(d, sort_keys=False))
            policy.sync_out_of_band(self.pr)
        self.assertEqual(policy.attempts(self.pr, "framing@shot_005"), 3)
        v = policy.violations(self.pr)
        self.assertEqual([x["defect"] for x in v], ["framing@shot_005"])
        ev = gate.evaluate(self.pr, "preflight", run_validate=False)
        item = next(i for i in ev["items"] if i["id"] == "policy:repair_limit")
        self.assertFalse(item["ok"])
        self.assertEqual(ev["verdict"], "BLOCKED")

    def test_explicit_approval_is_per_defect(self):
        from studio.core import policy
        from studio.registry.tools import load_all, run
        load_all()
        self.report([self.finding("framing", ["shot_005"]), self.finding("occlusion", ["shot_007"])])
        for a in (1.0, 2.0):
            run("camera.compose", project=self.id, shot=5, angle=a)
        # approving ANOTHER defect (or saying "continue") does not unlock this one
        run("policy.approve_repair", project=self.id, defect="occlusion@shot_007", by="user", note="continue")
        self.assertEqual(run("camera.compose", project=self.id, shot=5, angle=3.0).status, "BLOCKED_BUDGET")
        r = run("policy.approve_repair", project=self.id, defect="framing@shot_005", by="user",
                note="yes, one more try on shot 5 framing")
        self.assertEqual(r.status, "OK")
        self.assertEqual(run("camera.compose", project=self.id, shot=5, angle=3.0).status, "OK")
        self.assertEqual(policy.attempts(self.pr, "framing@shot_005"), 3)

    def test_rollback_keeps_attempt_history(self):
        from studio.core import policy
        from studio.registry.tools import load_all, run
        load_all()
        self.report([self.finding("framing", ["shot_005"])])
        run("camera.compose", project=self.id, shot=5, angle=4.0)
        run("camera.compose", project=self.id, shot=5, angle=5.0)
        r = run("repair.rollback", project=self.id)
        self.assertEqual(r.status, "OK", r.summary)
        self.assertEqual(policy.attempts(self.pr, "framing@shot_005"), 2)   # rollback does not refund attempts
        self.assertTrue(any(m["intent"] == "rollback" for m in policy.mutations(self.pr)))
        self.assertEqual(run("camera.compose", project=self.id, shot=5, angle=6.0).status, "BLOCKED_BUDGET")

    def test_mutation_record_fields(self):
        from studio.core import policy
        from studio.registry.tools import load_all, run
        load_all()
        self.report([self.finding("framing", ["shot_005"])])
        run("repair.camera", project=self.id, shot=5, angle=2.0)
        m = [x for x in policy.mutations(self.pr) if x["intent"] == "repair"][-1]
        for k in ("at", "mutation_id", "project", "tool", "intent", "reason", "defects", "scope", "before_sha",
                  "after_sha", "snapshot", "approval"):
            self.assertIn(k, m)
        self.assertEqual(m["scope"]["shots"], ["shot_005"])
        self.assertEqual(m["tool"], "repair.camera")
        self.assertEqual(m["defects"][0]["attempt"], 1)
        self.assertNotEqual(m["before_sha"], m["after_sha"])


# ====================================================================== §5 production gates (no GPU)
class Gates(_Proj):
    def _final_entry_points(self):
        from studio.core.result import ToolResult
        from studio.registry import tools as T
        T.load_all()
        (self.tmp / "build" / "scene.blend").write_bytes(b"")
        out = {}
        real = T.run

        def fake(tid, **kw):                       # rerender_affected's rebuild stages -> pretend OK (no network)
            if tid in ("pipeline.run", "cache.reuse_frames"):
                return ToolResult(tool_id=tid, status="OK", summary="mock")
            return real(tid, **kw)
        with mock.patch("studio.backends.legacy.render_frames") as rf, mock.patch.object(T, "run", fake):
            for tid in ("render.final", "render.resume", "repair.rerender_affected"):
                kw = {} if tid == "repair.rerender_affected" else {"colab": True}
                out[tid] = real(tid, project=self.id, **kw)
            self.assertFalse(rf.called, "a GPU render was started despite the gate")
        return out

    def test_final_render_blocked_without_preflight(self):
        res = self._final_entry_points()
        for tid, r in res.items():
            self.assertEqual(r.status, "BLOCKED_BUDGET", f"{tid}: {r.status} {r.summary}")
            self.assertIn("final_render gate", r.summary + " ".join(r.errors))

    def test_preflight_lists_every_condition(self):
        from studio.core import gate
        ev = gate.evaluate(self.pr, "final_render", run_validate=False)
        ids = {i["id"] for i in ev["items"]}
        for need in ("build_current", "preflight_checks", "critical_windows_reviewed", "no_blockers",
                     "majors_resolved", "evidence", "remote_budget", "render_authorized", "approved_build_unchanged",
                     "policy:repair_limit", "policy:engine_integrity"):
            self.assertIn(need, ids)
        self.assertNotEqual(ev["verdict"], "ACCEPTED")

    def test_authorization_is_bound_to_build_and_production(self):
        from studio.core import gate, policy
        policy.approve(self.pr, "render_authorization", "user", "go", build_id=self.BID, minutes=10,
                       production_sha=gate._prod_sha(self.pr))
        ok = {i["id"]: i["ok"] for i in gate.evaluate(self.pr, "final_render", run_validate=False)["items"]}
        self.assertTrue(ok["render_authorized"] and ok["approved_build_unchanged"])
        d = yaml.safe_load(self.pr.production_file.read_text())
        d["shots"][0]["angle"] = 9.0
        self.pr.production_file.write_text(yaml.safe_dump(d, sort_keys=False))
        ok = {i["id"]: i["ok"] for i in gate.evaluate(self.pr, "final_render", run_validate=False)["items"]}
        self.assertFalse(ok["approved_build_unchanged"])

    def test_render_authorize_refuses_unaccepted_build(self):
        from studio.registry.tools import load_all, run
        load_all()
        r = run("render.authorize", project=self.id, minutes=10, by="user", note="go")
        self.assertEqual(r.status, "BLOCKED_BUDGET")

    def test_diagnostic_render_is_bounded(self):
        from studio.core import gate
        plan = _load("pilot_spare_cup_f390", "plan.json")
        cap = int(0.35 * plan["end"])
        self.assertTrue(gate.diagnostic_allowance(self.pr, list(range(1, 30)))["ok"])
        self.assertFalse(gate.diagnostic_allowance(self.pr, list(range(1, cap + 2)))["ok"])

    def test_delivery_export_cannot_bypass_gate(self):
        from studio.registry.tools import load_all, run
        load_all()
        out = self.tmp / "output"
        out.mkdir()
        (out / f"{self.tmp.name}.mp4").write_bytes(b"not really a video")
        r = run("video.export", project=self.id)
        self.assertEqual(r.status, "BLOCKED_BUDGET", r.summary)
        self.assertFalse((self.tmp / "deliveries").exists() and any((self.tmp / "deliveries").glob("*.mp4")))

    def test_blocker_blocks_and_cannot_be_accepted(self):
        from studio.core import gate
        from studio.registry.tools import load_all, run
        load_all()
        self.report([self.finding("interaction:handover_reach", ["shot_005"], sev="BLOCKER", status="FAIL",
                                  defect_scope="actions[4]:cup")])
        ev = gate.evaluate(self.pr, "preflight", run_validate=False)
        self.assertEqual(ev["verdict"], "BLOCKED")
        r = run("policy.accept_finding", project=self.id, defect="interaction:handover_reach@actions[4]:cup",
                by="user", note="ok")
        self.assertEqual(r.status, "ERROR")

    def test_major_needs_explicit_acceptance(self):
        from studio.core import gate
        from studio.registry.tools import load_all, run
        load_all()
        self.report([self.finding("framing", ["shot_003"])])
        ok = {i["id"]: i["ok"] for i in gate.evaluate(self.pr, "preflight", run_validate=False)["items"]}
        self.assertFalse(ok["majors_resolved"])
        run("policy.accept_finding", project=self.id, defect="framing@shot_003", by="user", note="accept the framing")
        ok = {i["id"]: i["ok"] for i in gate.evaluate(self.pr, "preflight", run_validate=False)["items"]}
        self.assertTrue(ok["majors_resolved"])


# ====================================================================== §7 QC coverage + evidence
class QCCoverage(_Proj):
    def test_every_required_check_is_listed_and_errors_are_not_acceptance(self):
        from studio.core import qcstore
        from studio.core.result import Finding, ToolResult
        from studio.registry import tools as T
        from studio.tools import qc as Q
        T.load_all()
        prof = Q.load_profile("hybrid_cartoon")
        self.assertIn("qc.z_fighting", prof["levels_by_number"][2])
        self.assertIn("qc.camera_clipping", prof["levels_by_number"][2])

        def fake_run(tid, **kw):
            if tid == "qc.grip":
                return ToolResult(tool_id=tid, status="ERROR", qc_status="NOT_TESTED", summary="blender crashed",
                                  errors=["Traceback ... token=abc123"])
            r = ToolResult(tool_id=tid, status="OK", qc_status="PASS", summary="ok")
            r.findings.append(Finding(f"{tid}:x", "PASS", "INFO", "fine"))
            return r
        (self.tmp / "build" / "scene.blend").write_bytes(b"")
        with mock.patch.object(T, "run", side_effect=fake_run):
            tools, skipped, _ = Q.run_levels(self.pr, self.id, [1, 2], 2, prof)
        names = [t["tool"] for t in tools]
        self.assertEqual(names, prof["levels_by_number"][1] + prof["levels_by_number"][2])
        grip = next(t for t in tools if t["tool"] == "qc.grip")
        self.assertEqual(grip["qc"], "NOT_TESTED")
        self.assertTrue(any(f["check"] == "qc_error:qc.grip" for f in grip["findings"]))
        self.assertNotIn("abc123", json.dumps(grip))                    # sanitized
        # partial run keeps earlier evidence of the same build
        qcstore.write_run(self.pr, self.BID, {"at": "t1", "tools": tools})
        time.sleep(0.01)
        qcstore.write_run(self.pr, self.BID, {"at": "t2", "tools": [{"tool": "qc.frames", "level": 4, "exec": "SKIPPED",
                                                                       "qc": "NOT_TESTED", "findings": []}]})
        agg = qcstore.aggregate(self.pr, self.BID)
        self.assertIn("qc.interaction", agg)
        self.assertIn("qc.frames", agg)
        _f, cov, _r = Q.build_report(self.pr, self.BID, prof)
        self.assertEqual(len(cov), sum(len(v) for k, v in prof["levels_by_number"].items() if k != 3))
        self.assertTrue(all(c["qc"] == "NOT_TESTED" for c in cov if c["level"] == 5))  # never run -> NOT_TESTED

    def test_missing_inputs_are_not_tested_with_reason(self):
        from studio.tools import qc as Q
        prof = Q.load_profile("hybrid_cartoon")
        tools, _s, _v = Q.run_levels(self.pr, self.id, [4], 2, prof)
        self.assertTrue(tools)
        for t in tools:
            self.assertEqual(t["qc"], "NOT_TESTED")
            self.assertTrue(t.get("reason"))

    def test_evidence_is_immutable_and_review_needs_it(self):
        from studio.core import evidence as EV
        from studio.registry.tools import load_all, run
        load_all()
        img = self.tmp / "output" / "sheet.png"
        img.parent.mkdir(exist_ok=True)
        img.write_bytes(b"\x89PNG fake 1")
        rec = EV.archive(self.pr, img, self.BID, "contact_sheet")
        self.assertTrue(EV.verify(rec)[0])
        img.write_bytes(b"\x89PNG fake 2 (next preview overwrote the working file)")
        self.assertTrue(EV.verify(rec)[0])                              # the archived copy did not change
        (ROOT / rec["path"]).write_bytes(b"tampered")
        self.assertEqual(EV.verify(rec), (False, "checksum changed"))
        r = run("qc.review", project=self.id, scope="contact_sheet", status="PASS", note="looks fine", evidence=[])
        self.assertEqual(r.status, "ERROR")
        r = run("qc.review", project=self.id, scope="win:actions[4]:cup", status="FAIL", severity="BLOCKER",
                note="cup floats", evidence=[str(img)], frames=["390", "396"], reviewer="agent:qc-reviewer",
                independent=True, window="win:actions[4]:cup", limitations="stills only")
        self.assertEqual(r.status, "OK", r.summary)
        rv = r.data["review"]
        for k in ("reviewer", "independent", "frames", "evidence", "build_id", "limitations", "review_id"):
            self.assertIn(k, rv)
        self.assertEqual(len(rv["evidence"][0]["sha256"]), 64)


# ====================================================================== §8 commercial audio readiness
class VoicePolicy(_Proj):
    def _meta(self, **kw):
        m = yaml.safe_load((self.tmp / "project.yaml").read_text())
        m.update(kw)
        (self.tmp / "project.yaml").write_text(yaml.safe_dump(m, sort_keys=False))
        from studio.core.project import Project
        return Project(str(self.tmp))

    def test_internal_edge_tts_allowed_but_not_cleared(self):
        from studio.core import voice
        c = voice.check(self.pr)
        self.assertTrue(c["ok"])
        self.assertFalse(c["commercial_cleared"])

    def test_commercial_edge_tts_blocked(self):
        from studio.core import voice
        pr = self._meta(delivery={"use": "commercial"})
        c = voice.check(pr)
        self.assertFalse(c["ok"])
        self.assertIn("BLOCKED", c["message"])

    def test_commercial_needs_verified_licence_with_evidence(self):
        from studio.core import voice
        pr = self._meta(delivery={"use": "commercial"}, voice={"provider": "user_narration"})
        self.assertFalse(voice.check(pr)["ok"])
        ev = self.tmp / "narrator_release.txt"
        ev.write_text("signed release (test)")
        pr = self._meta(delivery={"use": "commercial"}, voice={"provider": "user_narration", "license": {
            "status": "verified", "terms": "work for hire", "evidence": str(ev), "verified_by": "user",
            "verified_at": "2026-11-28"}})
        self.assertTrue(voice.check(pr)["ok"])

    def test_deferred_provider_is_not_silently_substituted(self):
        from studio.core import voice
        pr = self._meta(voice={"provider": "piper_local"})
        c = voice.check(pr)
        self.assertFalse(c["ok"])
        self.assertIn("not implemented", c["message"])

    def test_delivery_gate_includes_usage_rights(self):
        from studio.core import gate
        pr = self._meta(delivery={"use": "commercial"})
        ev = gate.evaluate(pr, "delivery", run_validate=False)
        it = next(i for i in ev["items"] if i["id"] == "usage_rights")
        self.assertFalse(it["ok"])
        self.assertEqual(ev["verdict"], "BLOCKED")


# ====================================================================== §15 mode, §13 logging, §14 identity, compile
class ModeLoggingIdentity(_Proj):
    def test_production_mode_detects_engine_change(self):
        from studio.core import policy
        policy.set_mode("production", "test", "baseline")
        self.assertTrue(policy.engine_integrity()["ok"])
        with mock.patch("engine.manifest.source_hash", return_value=("f" * 64, 1)):
            ei = policy.engine_integrity()
        self.assertEqual(ei["status"], "changed")
        self.assertFalse(ei["ok"])
        with self.assertRaises(policy.PolicyError):
            policy.require_development("asset.register")
        with self.assertRaises(policy.PolicyError):
            policy.set_mode("development", None, None)                    # needs who + why
        policy.set_mode("development", "user", "approved engine fix")
        policy.require_development("asset.register")

    def test_invocation_log_is_complete_and_sanitized(self):
        from studio.registry.tools import load_all, run
        load_all()
        run("policy.approve_repair", project=self.id, defect="adhoc:x@y", by="user",
            note="password=hunter2 please continue")
        log = self.tmp / "studio" / "invocations.jsonl"
        recs = [json.loads(l) for l in log.read_text().splitlines()]
        r = recs[-1]
        for k in ("at", "tool", "parent", "project", "build_id", "wall_s", "status", "qc_status", "resource_class",
                  "args", "artifacts", "errors", "mutations"):
            self.assertIn(k, r)
        self.assertNotIn("hunter2", log.read_text())

    def test_nested_invocation_records_parent(self):
        from studio.registry.tools import load_all, run
        load_all()
        run("preflight.run", project=self.id)
        recs = [json.loads(l) for l in (self.tmp / "studio" / "invocations.jsonl").read_text().splitlines()]
        sub = [r for r in recs if r["tool"] == "story.validate"]
        self.assertTrue(sub and sub[-1]["parent"] == "preflight.run")

    def test_transport_only_change_keeps_build_current_when_proven(self):
        from studio.core import identity
        self.assertEqual(identity.TRANSPORT_GLOBS, ["engine/colab/*.py"])
        self.assertNotEqual(identity.render_source_hash(), identity.execution_hash())

    def test_compile_strips_studio_only_keys(self):
        from studio.core.compile import Compiler
        c = Compiler()
        o = c.action({"do": "give", "who": "sam", "object": "cup", "to": "priya", "at": "n4", "critical": True,
                      "id": "handover", "note": "x"}, 0)
        for k in ("critical", "id", "note"):
            self.assertNotIn(k, o)
        s = c.shot({"start": "n1", "camera": "medium", "objective": "show the cup"}, 0)
        self.assertNotIn("objective", s)
        self.assertFalse([u for u in c.unknown if "critical" in u or "objective" in u])


# ====================================================================== §9 event sheet + §12 discovery
class EventsAndDiscovery(unittest.TestCase):
    def test_event_sheet_covers_the_failed_handover(self):
        from studio.tools.event_sheet import plan_events
        prod = yaml.safe_load((FX / "pilot_spare_cup_f390" / "production.yaml").read_text())
        rows = plan_events(_load("pilot_spare_cup_f390", "plan.json"), _load("pilot_spare_cup_f390", "interaksi.json"),
                           prod, max_frames=28)
        give = [r for r in rows if r["kind"] == "give"]
        self.assertTrue(give and give[0]["critical"])
        self.assertTrue(any(388 <= f <= 402 for f in give[0]["frames"]))
        self.assertEqual(rows[0]["kind"], "give")                       # critical windows first
        self.assertTrue(any(r["kind"] == "cut" for r in rows))
        self.assertLessEqual(sum(len(r["frames"]) for r in rows), 28)

    def test_progressive_discovery(self):
        from studio.registry import tools as T
        T.load_all()
        tiers = {t.effective_tier for t in T.REGISTRY.values()}
        self.assertTrue({"core", "specialist", "deferred"} <= tiers)
        core = [t for t in T.REGISTRY.values() if t.effective_tier == "core"]
        self.assertLess(len(core), len(T.REGISTRY) / 2)
        for t in T.REGISTRY.values():
            if t.status in ("deferred", "unsupported") or t.fn is None:
                self.assertNotEqual(t.effective_tier, "core", t.id)
            if t.alias_of:
                self.assertNotEqual(t.effective_tier, "core", t.id)
        for need in ("preflight.run", "qc.report", "repair.suggest", "render.event_sheet", "policy.status"):
            self.assertEqual(T.REGISTRY[need].effective_tier, "core", need)


if __name__ == "__main__":
    unittest.main()


class UserNarration(_Proj):
    def test_user_narration_feeds_engine_without_network(self):
        import subprocess
        from engine import tts
        from studio.core import voice
        from studio.registry.tools import load_all, run
        load_all()
        prod = yaml.safe_load(self.pr.production_file.read_text())
        aud = self.tmp / "narration"
        aud.mkdir()
        for i, l in enumerate(prod["narration"]):
            f = aud / f"{l['id']}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=1.2",
                            str(f)], check=True)
            l["audio"] = f"narration/{f.name}"
            if i == 0:                                   # one line with real word timing, the rest estimated
                (aud / f"{l['id']}.words.json").write_text(json.dumps(
                    [{"w": w, "t0": 0.1 * k, "t1": 0.1 * k + 0.08} for k, w in enumerate(l["text"].split())]))
        self.pr.production_file.write_text(yaml.safe_dump(prod, sort_keys=False))
        m = yaml.safe_load((self.tmp / "project.yaml").read_text())
        m["voice"] = {"provider": "user_narration"}
        (self.tmp / "project.yaml").write_text(yaml.safe_dump(m, sort_keys=False))
        r = run("story.compile", project=self.id)
        self.assertEqual(r.status, "OK", r.summary)
        from studio.core.project import Project
        pr = Project(str(self.tmp))
        story = pr.story()
        rep = voice.prepare_user_narration(pr, story, log=lambda *_: None)
        self.assertEqual(len(rep), len(prod["narration"]))
        self.assertFalse(rep[0]["timing_estimated"])
        self.assertTrue(rep[1]["timing_estimated"])

        async def no_network(*a, **k):
            raise AssertionError("edge-tts was called")
        with mock.patch.object(tts, "_synth", no_network):
            tts.run(story, log=lambda *_: None)
        tl = json.loads((self.tmp / "build" / "audio" / "timeline.json").read_text())
        self.assertEqual(len(tl["lines"]), len(prod["narration"]))
        self.assertGreater(tl["total"], 1.2 * len(prod["narration"]))


class ColabTransportLocal(unittest.TestCase):
    """the Colab exec timeout/idempotency fix, verified locally (no VM, no network, no GPU)"""

    def test_request_timeout_default_and_hung_exec_does_not_crash(self):
        import subprocess
        from engine.colab import remote as R
        self.assertEqual(R._CLI_ENV["REQUEST_TIMEOUT"], __import__("os").environ.get("REQUEST_TIMEOUT", "60"))
        with mock.patch.object(R, "_colab", return_value="colab"), \
                mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired(["colab"], 5)):
            r = R._cli("exec", timeout=5)
        self.assertEqual(r.returncode, 124)

    def test_retry_only_on_hang(self):
        import subprocess
        from engine.colab import remote as R
        hang = subprocess.CompletedProcess([], 124, "", "timeout")
        hang.out = "timeout"
        ok = subprocess.CompletedProcess([], 0, "@@OK@@", "")
        ok.out = "@@OK@@"
        with mock.patch.object(R, "_cli", side_effect=[hang, ok]) as c:
            self.assertIn("@@OK@@", R._py("print(1)", 5, retries=2))
        self.assertEqual(c.call_count, 2)
        fail = subprocess.CompletedProcess([], 1, "Traceback", "")
        fail.out = "Traceback"
        with mock.patch.object(R, "_cli", side_effect=[fail, ok]) as c:
            with self.assertRaises(R.ColabError):
                R._py("print(1)", 5, retries=2)               # a real error is not retried
        self.assertEqual(c.call_count, 1)

    def test_background_start_is_idempotent(self):
        import subprocess
        import sys
        from engine.colab import remote as R
        vm = Path(tempfile.mkdtemp(prefix="fakevm_"))
        starts = []

        def local_py(code, timeout=600, what="", retries=0):    # execute the VM-side snippet locally
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout
            if "@@OK@@" not in out:
                raise R.ColabError(out)
            if "job sudah berjalan" not in out and "bg.done" not in code.split("\n")[0]:
                starts.append(1) if "Popen" in code else None
            return out
        job = "import time\ntime.sleep(1.5)\nprint('@@OK@@ rendered')"
        try:
            with mock.patch.object(R, "REMOTE", str(vm)), mock.patch.object(R, "_py", local_py):
                # first start lost its reply (exec hung) -> the caller re-sends the same start: must not start twice
                local_py(self._start_code(R, job, vm))
                again = local_py(self._start_code(R, job, vm))
                self.assertIn("job sudah berjalan", again)
                out = R._py_bg(job, timeout=20, poll=0.3)
            self.assertIn("rendered", out)
            self.assertEqual(len(starts), 1)
        finally:
            shutil.rmtree(vm, ignore_errors=True)

    @staticmethod
    def _start_code(R, code, vm):
        """the start snippet _py_bg sends (captured by intercepting its first _py call)"""
        cap = {}

        def grab(c, *a, **k):
            cap["c"] = c
            raise StopIteration
        with mock.patch.object(R, "REMOTE", str(vm)), mock.patch.object(R, "_py", grab):
            try:
                R._py_bg(code, timeout=1)
            except StopIteration:
                pass
        return cap["c"]
