"""python -m studio <command>   (see docs/studio/CLI.md)

  doctor                                   environment + registry consistency checks
  styles list | styles describe <id>
  project create <id> [--style S] [--title T] [--locale L] [--mode M] | project list | project status <id>
  plan <id>        validate + voice + characters + plan (cheap, no Blender)
  preview <id>     plan + scene build + contact sheet + audio + subtitles (local, no video frames)
  qc <id> [--levels 1,2,4,5]
  render <id> [--local]   final frames (Colab by project policy) + video + QC
  resume <id> [--until STAGE]
  tools list [--group G] [--status S] | tools describe <tool_id> | tools run <tool_id> --arg value ...
  skills list
Add --json to any command for the machine-readable ToolResult.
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


def emit(res: ToolResult, as_json=False):
    if as_json:
        print(res.to_json())
        return
    d = res.to_dict()
    print(f"[{d['status']}{'/' + d['qc_status'] if d.get('qc_status') else ''}] {d['tool_id']}"
          + (f"  ({d['project_id']}" + (f", build {d['build_id']}" if d.get("build_id") else "") + ")" if d.get("project_id") else ""))
    if d.get("summary"):
        print("  " + d["summary"].replace("\n", "\n  "))
    for f in d.get("findings", []):
        if f["status"] in ("FAIL", "WARN") or len(d["findings"]) <= 12:
            sh = f" {','.join(f['shot_ids'][:6])}" if f.get("shot_ids") else ""
            print(f"  - {ICON.get(f['status'], f['status']):4} {f['severity']:7} {f['check']}{sh}: {f['message'][:220]}")
    hidden = sum(1 for f in d.get("findings", []) if f["status"] not in ("FAIL", "WARN")) if len(d.get("findings", [])) > 12 else 0
    if hidden:
        print(f"  ({hidden} passing/not-tested finding(s) hidden; --json for all)")
    for k in ("errors", "warnings"):
        for x in d.get(k, []):
            print(f"  {k[:-1]}: {str(x)[:600]}")
    for r in d.get("suggested_repairs", [])[:12]:
        print("  repair: " + (json.dumps(r) if not isinstance(r, str) else r)[:300])
    if d.get("artifacts"):
        print("  artifacts: " + ", ".join(map(str, d["artifacts"][:12])))
    if d.get("metrics"):
        print("  metrics: " + json.dumps(d["metrics"])[:600])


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
    argv = [a for a in argv if a != "--json"]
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
    elif cmd == "resume":
        res = r("pipeline.resume", project=rest[0], **_kv(rest[1:]))
    elif cmd == "tools":
        sub = rest[0] if rest else "list"
        T.load_all()
        if sub == "list":
            kv = _kv(rest[1:])
            rows = sorted(T.REGISTRY.values(), key=lambda t: t.id)
            rows = [t for t in rows if (not kv.get("group") or t.id.split(".")[0] == kv["group"])
                    and (not kv.get("status") or t.status == kv["status"])]
            if as_json:
                print(json.dumps([t.describe() for t in rows], indent=1))
                return 0
            cnt = {}
            for t in rows:
                cnt[t.status] = cnt.get(t.status, 0) + 1
                print(f"{t.id:32} {t.status:12} {t.cost:10} {'M' if t.mutates else ' '}  {t.purpose[:90]}")
            print(f"\n{len(rows)} tools: {cnt}   (M = modifies project state)")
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
    emit(res, as_json)
    return 0 if res.status in ("OK", "SKIPPED") else 2


if __name__ == "__main__":
    sys.exit(main())
