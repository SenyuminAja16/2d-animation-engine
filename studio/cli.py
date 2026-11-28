"""python -m studio <command>   (see docs/studio/CLI.md)

  doctor                                   environment + registry consistency checks
  styles list | styles describe <id>
  project create <id> [--style S] [--title T] [--locale L] [--mode M] | project list | project status <id>
  plan <id>        validate + voice + characters + plan (cheap, no Blender)
  preview <id>     plan + scene build + contact sheet + audio + subtitles (local, no video frames)
  qc <id> [--levels 1,2,4,5]
  render <id> [--local]   preflight gate + final frames (Colab, authorized builds only) + video + delivery QC
  resume <id> [--until STAGE]
  preflight <id>                           pre-render acceptance gate (no rendering)
  state <id>                               production state + policy status (defects, attempts, violations)
  mode [production|development --by WHO --reason WHY]   studio operating mode
  tools list [--all] [--tier T] [--group G] [--stage S] [--status S] [--mutating true|false] [--tested true|false]
  tools describe <tool_id> | tools run <tool_id> --arg value ...
  skills list
Output is compact by default (status, key metrics, new findings, artifacts, next step); --full prints every finding,
--json the machine-readable ToolResult.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

from engine.common import ROOT

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from .core.result import ToolResult  # noqa: E402
from .registry import tools as T  # noqa: E402

ICON = {"PASS": "PASS", "WARN": "WARN", "FAIL": "FAIL", "NOT_TESTED": "n/t", "NOT_APPLICABLE": "n/a"}


def emit(res: ToolResult, as_json=False, full=False):
    if as_json:
        print(res.to_json())
        return
    d = res.to_dict()
    print(f"[{d['status']}{'/' + d['qc_status'] if d.get('qc_status') else ''}] {d['tool_id']}"
          + (f"  ({d['project_id']}" + (f", build {d['build_id']}" if d.get("build_id") else "") + ")" if d.get("project_id") else ""))
    if d.get("summary"):
        print("  " + d["summary"].replace("\n", "\n  "))
    fs = d.get("findings", [])
    shown = [f for f in fs if full or f["status"] in ("FAIL", "WARN") or
             (f["status"] == "NOT_TESTED" and f["severity"] in ("BLOCKER", "MAJOR"))]
    if not full:
        shown.sort(key=lambda f: ({"BLOCKER": 0, "MAJOR": 1, "MINOR": 2, "INFO": 3}.get(f["severity"], 4)))
        limit = 12
    else:
        limit = len(shown)
    for f in shown[:limit]:
        sh = f" {','.join(f['shot_ids'][:4])}" if f.get("shot_ids") else ""
        print(f"  - {ICON.get(f['status'], f['status']):4} {f['severity']:7} {f['check']}{sh}: {f['message'][:200 if not full else 400]}")
    hidden = len(fs) - min(len(shown), limit)
    if hidden:
        print(f"  ({hidden} more finding(s), mostly PASS/INFO; --full or --json for all)")
    for k in ("errors", "warnings"):
        for x in d.get(k, [])[: (8 if not full else 99)]:
            print(f"  {k[:-1]}: {str(x)[:600]}")
    for r in d.get("suggested_repairs", [])[: (6 if not full else 50)]:
        print("  repair: " + (json.dumps(r) if not isinstance(r, str) else r)[:400])
    if d.get("artifacts"):
        print("  artifacts: " + ", ".join(map(str, d["artifacts"][: (6 if not full else 30)])))
    if d.get("metrics"):
        m = d["metrics"] if full else {k: v for k, v in d["metrics"].items() if not isinstance(v, (list, dict)) or k in ("counts",)}
        if m:
            print("  metrics: " + json.dumps(m)[:400])
    nxt = (d.get("data") or {}).get("next") if isinstance(d.get("data"), dict) else None
    if nxt:
        print(f"  next: {str(nxt)[:240]}")


def _kv(rest):
    """--key value / --flag  ->  dict (dashes -> underscores)"""
    out, i = {}, 0
    while i < len(rest):
        a = rest[i]
        if not a.startswith("--"):
            raise SystemExit(f"unexpected argument {a!r} (use --name value)")
        k = a[2:].replace("-", "_")
        if "=" in k:
            k, v = k.split("=", 1)
            i += 1
        elif i + 1 < len(rest) and not rest[i + 1].startswith("--"):
            v = rest[i + 1]
            i += 2
        else:
            v = "true"
            i += 1
        out[k] = v
    return out


def doctor():
    from .core.result import Finding
    from .registry import skills, styles
    res = ToolResult(tool_id="studio.doctor")

    def chk(name, ok, msg, sev="MAJOR", warn=False):
        res.add(Finding(name, "PASS" if ok else ("WARN" if warn else "FAIL"), "INFO" if ok else sev, msg))
    v = sys.version_info
    chk("python", v >= (3, 10), f"Python {v.major}.{v.minor}")
    for mod in ("yaml", "PIL", "numpy", "edge_tts"):
        try:
            __import__(mod)
            chk(f"module:{mod}", True, "importable")
        except ImportError:
            chk(f"module:{mod}", False, "missing (pip install -r requirements.txt)", warn=mod == "edge_tts")
    import make as M
    try:
        b = M.blender()
        out = subprocess.run([b, "--version"], capture_output=True, text=True, timeout=60).stdout.splitlines()
        chk("blender", bool(out), (out[0] if out else "no output") + f" ({b})")
    except Exception as e:                                 # noqa: BLE001
        chk("blender", False, f"not found: {e}", "BLOCKER")
    for exe in ("ffmpeg", "ffprobe"):
        chk(exe, bool(shutil.which(exe)), shutil.which(exe) or "not on PATH", "BLOCKER")
    chk("font", (ROOT / "assets/fonts/Poppins-Bold.ttf").exists(), "subtitle font")
    T.load_all()
    bad = [t.id for t in T.REGISTRY.values() if t.status in ("implemented", "partial") and t.fn is None]
    chk("registry", not bad, f"{len(T.REGISTRY)} tools registered" + (f"; implemented without fn: {bad}" if bad else ""))
    for st in styles.all_styles():
        chk(f"style:{st.id}", True, f"{st.status}" + ("" if st.available else f" -- {st.reason}"))
    sk = skills.all_skills()
    unknown = sorted({t for s in sk for t in s["tools_referenced"] if t not in T.REGISTRY})
    chk("skills", bool(sk) and not unknown, f"{len(sk)} skills" + (f"; reference unknown tools {unknown}" if unknown else ""),
        warn=True)
    from engine.colab import remote
    try:
        exe = remote._colab()
        chk("colab", True, f"Colab CLI found ({exe}); session prefix {remote.SESSION}; VM not started by doctor")
    except Exception as e:                                 # noqa: BLE001
        chk("colab", False, f"{str(e)[:120]} -- video renders blocked; stills work", warn=True)
    res.finish_qc()
    res.summary = f"doctor: {res.qc_status}"
    return res


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    full = "--full" in argv
    argv = [a for a in argv if a not in ("--json", "--full")]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    r = T.run
    if cmd == "doctor":
        res = doctor()
    elif cmd == "styles":
        sub = rest[0] if rest else "list"
        res = r("style.list") if sub == "list" else r("style.inspect", style=rest[1])
    elif cmd == "project":
        sub = rest[0] if rest else "list"
        if sub == "create":
            res = r("project.create", project=rest[1], **_kv(rest[2:]))
        elif sub == "list":
            res = r("project.list")
        else:
            res = r(f"project.{sub}", project=rest[1], **_kv(rest[2:]))
    elif cmd in ("plan", "preview"):
        res = r("pipeline.run", project=rest[0], stages=[cmd], **_kv(rest[1:]))
    elif cmd == "render":
        kv = _kv(rest[1:])
        local = kv.pop("local", "false").lower() == "true"
        res = r("pipeline.run", project=rest[0], stages=["render"], colab=not local, **kv)
    elif cmd == "qc":
        res = r("qc.report", project=rest[0], **_kv(rest[1:]))
    elif cmd == "preflight":
        res = r("preflight.run", project=rest[0])
    elif cmd == "state":
        res = r("policy.status", project=rest[0])
    elif cmd == "mode":
        if rest and not rest[0].startswith("--"):
            res = r("studio.mode", set=rest[0], **_kv(rest[1:]))
        else:
            res = r("studio.mode")
    elif cmd == "resume":
        res = r("pipeline.resume", project=rest[0], **_kv(rest[1:]))
    elif cmd == "tools":
        sub = rest[0] if rest else "list"
        T.load_all()
        if sub == "list":
            kv = _kv(rest[1:])
            show_all = kv.pop("all", "false") == "true"
            tested = _tested_tools()
            rows = sorted(T.REGISTRY.values(), key=lambda t: t.id)

            def keep(t):
                if kv.get("group") and t.id.split(".")[0] != kv["group"]:
                    return False
                if kv.get("status") and t.status != kv["status"]:
                    return False
                if kv.get("tier") and t.effective_tier != kv["tier"]:
                    return False
                if kv.get("stage") and kv["stage"] not in t.stages:
                    return False
                if kv.get("style") and "*" not in t.styles and kv["style"] not in t.styles:
                    return False
                if kv.get("mutating") and (kv["mutating"] == "true") != t.mutates:
                    return False
                if kv.get("tested") and (kv["tested"] == "true") != (t.id in tested):
                    return False
                if not show_all and not any(kv.get(k) for k in ("tier", "status", "group")):
                    return t.effective_tier == "core"          # compact default catalog
                return True
            rows = [t for t in rows if keep(t)]
            if as_json:
                print(json.dumps([{**t.describe(), "tested": t.id in tested} for t in rows], indent=1))
                return 0
            cnt = {}
            for t in rows:
                cnt[t.effective_tier] = cnt.get(t.effective_tier, 0) + 1
                print(f"{t.id:28} {t.effective_tier:11} {t.cost:10} {'M' if t.mutates else ' '}{'T' if t.id in tested else ' '} "
                      f"{t.purpose[:80]}")
            tiers = {}
            for t in T.REGISTRY.values():
                tiers[t.effective_tier] = tiers.get(t.effective_tier, 0) + 1
            print(f"\n{len(rows)} shown {cnt}  (M = modifies project state, T = exercised by unit tests or a logged run)")
            print(f"registry: {len(T.REGISTRY)} tools {tiers}; default view = core. --all, --tier specialist|advanced|"
                  f"experimental|deferred, --stage plan|preview|preflight|render|repair|delivery")
            return 0
        if sub == "describe":
            print(json.dumps(T.get(rest[1]).describe(), indent=1))
            return 0
        if sub == "run":
            res = r(rest[1], **_kv(rest[2:]))
        else:
            raise SystemExit(f"tools {sub}? (list | describe | run)")
    elif cmd == "skills":
        from .registry import skills
        for s in skills.all_skills():
            print(f"{s['name']:28} {s['description'][:100]}")
            if s.get("covers"):
                print(f"{'':28} covers: {', '.join(s['covers'])[:110]}")
        return 0
    else:
        print(__doc__)
        raise SystemExit(f"unknown command {cmd}")
    emit(res, as_json, full)
    return 0 if res.status in ("OK", "SKIPPED") else 2


def _tested_tools():
    """tool ids with evidence of execution: referenced by a unit test via run("<id>") or present in an invocation log"""
    import re
    out = set()
    for f in (ROOT / "tests").glob("*.py"):
        out |= set(re.findall(r'run\(\s*"([a-z_]+\.[a-z_]+)"', f.read_text()))
    for log in list((ROOT / "projects").glob("*/studio/invocations.jsonl")) + [ROOT / "cache/studio/invocations.jsonl"]:
        if log.exists():
            for line in log.read_text().splitlines():
                try:
                    rec = json.loads(line)
                    if rec.get("status") == "OK":
                        out.add(rec["tool"])
                except (json.JSONDecodeError, KeyError):
                    pass
    return out


if __name__ == "__main__":
    sys.exit(main())
