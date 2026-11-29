"""Zero-render geometric + motion preflight (2026-11-29). Runs INSIDE Blender, renders nothing:
  blender -b <scene.blend> -P scripts/dev/preflight_geom.py -- <out.json> [f_a f_b]

Every frame (plus a swept test between consecutive frames) per rigged character it extracts:
  - joints in the rig's own drawing frame ('cermin' local: no presentation, no billboard, no turn squash) for both arms
    (shoulder, elbow, wrist + the curve-limb stroke ends) and legs (hip, knee, ankle + stroke ends), joint rotations,
    the visible limb layers, and -- for drawn/skinned limbs -- the evaluated stroke centreline;
  - PHYSICAL positions (presentation undone: the sprite plane is moved toward the camera while seated, which is
    screen-identical but not where the body is): root, pelvis, soles;
  - environment contact: body proxy points (pelvis, chest, head, knees, soles) against a BVH of the static
    environment meshes (furniture, walls, counters; the floor plane excluded), plus a swept ray between consecutive
    frames so a fast move cannot tunnel through a thin rail; the seat of a sitting character is an INTENDED contact
    while seated and during its sit-down / stand-up;
  - character-character distance and the screen box of every visible character (for local temporal QC exclusion).
The rules (thresholds, grouping into frame ranges, root causes) live in engine/qa_rules.geometry_findings so the same
code runs in regression tests on stored samples without Blender. Writes {samples, ctx, findings, screen_boxes}."""
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "engine"))
import qa_rules as QA  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
out_path = argv[0]
sc = bpy.context.scene
f_a = int(argv[1]) if len(argv) > 1 else 1
f_b = int(argv[2]) if len(argv) > 2 else sc.frame_end
cam = sc.camera
RX, RY = sc.render.resolution_x, sc.render.resolution_y
plan = json.loads(open(bpy.path.abspath("//plan.json")).read())
O = bpy.data.objects
chars = [c for c in plan["characters"] if c.get("rig") and not c.get("cat")]
names = [c["name"] for c in chars]


def px(p):
    v = world_to_camera_view(sc, cam, p)
    return (round(v.x * RX, 1), round((1 - v.y) * RY, 1))


def tree(root):
    out, st = set(), [root]
    while st:
        o = st.pop()
        out.add(o.name)
        st.extend(o.children)
    return out


owned = {}
for n in names:
    if O.get(n):
        owned[n] = tree(O[n])
char_objs = set().union(*owned.values()) if owned else set()
# ------------------------------------------------------------------ static environment BVH (world space)
dg = bpy.context.evaluated_depsgraph_get()
env_parts = []
env_xy = {}                                                       # object -> world xy of its vertices (seat footprints)


def hull2d(pts):
    """convex hull (monotone chain) of 2-D points -> counter-clockwise list"""
    pts = sorted(set((round(x, 4), round(y, 4)) for x, y in pts))
    if len(pts) < 3:
        return pts
    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]
for o in O:
    if o.type != "MESH" or o.name in char_objs or o.hide_render:
        continue
    if o.animation_data and o.animation_data.action:             # moving props (cups, carried objects): validator's job
        continue
    nm = o.name.lower()
    if nm.startswith(("bayangan", "kabut", "shadow", "floor", "lantai", "ground", "tanah", "ceiling", "plafon")):
        continue
    ev = o.evaluated_get(dg)
    try:
        me = ev.to_mesh()
    except RuntimeError:
        continue
    if me is None or not me.polygons:
        ev.to_mesh_clear()
        continue
    mw = o.matrix_world
    vs = [mw @ v.co for v in me.vertices]
    zs = [v.z for v in vs]
    dims = (max(v.x for v in vs) - min(v.x for v in vs), max(v.y for v in vs) - min(v.y for v in vs), max(zs) - min(zs))
    if dims[2] < 0.02 and max(zs) < 0.03:                         # rugs / floor decals: the soles legitimately rest on them
        ev.to_mesh_clear()
        continue
    if max(dims) > 30:                                            # sky dome / backdrop
        ev.to_mesh_clear()
        continue
    polys = [tuple(p.vertices) for p in me.polygons]
    env_xy[o.name] = [(v.x, v.y) for v in vs[:: max(1, len(vs) // 400)]]
    env_parts.append((o.name, BVHTree.FromPolygons(vs, polys), (min(v.x for v in vs), min(v.y for v in vs), min(zs),
                                                                 max(v.x for v in vs), max(v.y for v in vs), max(zs))))
    ev.to_mesh_clear()


def env_near(p, r):
    """nearest static environment surface within r of p -> (object, distance) or None"""
    best = None
    for n, bvh, bb in env_parts:
        if not (bb[0] - r <= p.x <= bb[3] + r and bb[1] - r <= p.y <= bb[4] + r and bb[2] - r <= p.z <= bb[5] + r):
            continue
        hit = bvh.find_nearest(p, r)
        if hit[0] is not None and (best is None or hit[3] < best[1]):
            best = (n, hit[3])
    return best


def env_ray(a, b):
    d = b - a
    L = d.length
    if L < 1e-5:
        return None
    for n, bvh, bb in env_parts:
        lo = [min(a[i], b[i]) for i in range(3)]
        hi = [max(a[i], b[i]) for i in range(3)]
        if hi[0] < bb[0] or lo[0] > bb[3] or hi[1] < bb[1] or lo[1] > bb[4] or hi[2] < bb[2] or lo[2] > bb[5]:
            continue
        hit = bvh.ray_cast(a, d.normalized(), L)
        if hit[0] is not None:
            return n
    return None


# ------------------------------------------------------------------ per-character setup
SIDE = {-1: "kiri", 1: "kanan"}
ctx = {"fps": plan.get("fps", 30), "frames": [f_a, f_b], "cuts": [s["f0"] for s in plan["shots"]], "characters": {},
       "env_parts": len(env_parts)}
rigdat = {}
for c in chars:
    n = c["name"]
    if not O.get(n):
        continue
    meta_p = os.path.join(bpy.path.abspath(plan.get("chars_dir") or "//chars"), n, "rig.json")
    if not os.path.exists(meta_p):
        meta_p = bpy.path.abspath(f"//chars/{n}/rig.json")
    meta = json.loads(open(meta_p).read()) if os.path.exists(meta_p) else {}
    H = (meta.get("canvas") or [1000, 1400])[1]
    u = c["height"] / H
    j = {}
    for sd, nm in SIDE.items():
        j[("arm", sd)] = [O.get(f"bahu_lengan_{nm}_{n}"), O.get(f"siku_lengan_{nm}_{n}"), O.get(f"pergelangan_lengan_{nm}_{n}"),
                          O.get(f"{n}_lengan_utuh_{nm}_awal"), O.get(f"{n}_lengan_utuh_{nm}_ujung")]
        j[("leg", sd)] = [O.get(f"pinggul_kaki_{nm}_{n}"), O.get(f"lutut_kaki_{nm}_{n}"), O.get(f"tumit_kaki_{nm}_{n}"),
                          O.get(f"{n}_kaki_utuh_{nm}_awal"), O.get(f"{n}_kaki_utuh_{nm}_ujung")]
    lg = meta.get("legs", {}).get("1", {})
    sole = (meta.get("foot_y", 1336) - lg["ankle"][1]) * u if lg.get("ankle") else 0.06
    acts = c.get("rig_acts") or []
    if isinstance(acts, str):
        acts = json.loads(acts)
    sits = [{"f0": a["f0"], "f1": a.get("f1", plan["end"] + 1), "seat": (a.get("kursi_jangkar") or {}).get("pos"),
             "seat_name": (a.get("kursi_jangkar") or {}).get("name") or a.get("kursi")} for a in acts if a.get("type") == "sit"]
    walking = c.get("walking") or []
    if isinstance(walking, str):
        walking = json.loads(walking)
    layers = {k: O.get(f"{n}_{k}") for k in ("badan", "badan_q", "badan_s", "badan_y25", "badan_y50", "badan_y75", "lengan_utuh_kiri", "lengan_utuh_kanan",
                                              "kaki_utuh_kiri", "kaki_utuh_kanan", "kaki_sit", "lutut_sit", "lutut_sit_q")}
    backs = [o for o in O if o.name.startswith(f"{n}_belakang")]
    legs_vis = [o for o in O if o.name.startswith((f"{n}_kaki_", f"{n}_lutut_sit", f"{n}_sepatu_")) and o.type in ("MESH", "CURVE")
                and "_tutup" not in o.name]
    planes = [O[x] for x in owned[n] if O[x].type == "MESH" and O[x].name.startswith(f"{n}_") and "_tutup" not in O[x].name]
    try:
        _wf = json.loads(O[n].get("walk_feet") or "{}")
    except (TypeError, ValueError):
        _wf = {}
    try:
        _or = json.loads(O[n].get("orient") or "{}")
        _osup = json.loads(O[n].get("orient_support") or "{}")
    except (TypeError, ValueError):
        _or, _osup = {}, {}
    eyes_planes = [O[x] for x in owned[n] if O[x].name.startswith(f"{n}_mata_")]
    rigdat[n] = dict(orient=_or, eyes_planes=eyes_planes,
                     walk_feet=_wf, root=O[n], pres=O.get(f"presentasi_{n}"), mir=O.get(f"cermin_{n}"), pel=O.get(f"panggul_{n}"),
                     waist=O.get(f"pinggang_{n}"), head=O.get(f"kepala_{n}"), j=j, layers=layers, backs=backs,
                     legs_vis=legs_vis, planes=planes, sole=sole, u=u)
    for s_ in sits:                                               # the seat's own parts = intended contact while sitting
        if s_["seat"]:
            s_["seat_objects"] = [nm for nm, _b, bb in env_parts
                                  if math.hypot((bb[0] + bb[3]) / 2 - s_["seat"][0], (bb[1] + bb[4]) / 2 - s_["seat"][1]) < 0.45
                                  and bb[5] < s_["seat"][2] + 0.7]
            # ground footprint of the whole seat (all its parts: legs, frame, cushion) -> step_clear / clearance
            s_["footprint"] = hull2d([q for nm in s_["seat_objects"] for q in env_xy.get(nm, [])])
    ctx["characters"][n] = {"height": c["height"], "u": u, "limbs": meta.get("limbs", "sleeve"),
                            "proportions": meta.get("proportions"), "sits": sits, "walking": walking, "sole_m": sole,
                            "seat_y_px": meta.get("seat_y"), "hip_y_px": lg.get("hip", [0, 0])[1],
                            "rig_meta": {k: meta.get(k) for k in ("canvas", "neck", "foot_y", "crops_head", "head")},
                            "crop_head": (meta.get("crops") or {}).get("kepala"), "crop_body": (meta.get("crops") or {}).get("badan"),
                            "neck_y": (meta.get("neck") or [0, 0])[1], "hip_y": lg.get("hip", [0, 0])[1],
                            "foot_y": meta.get("foot_y"), "turn_metrics": meta.get("turn_metrics"),
                            "orient_support": _osup, "directional": bool(meta.get("yaw_steps"))}


def local(mir_inv, o):
    p = mir_inv @ o.matrix_world.translation
    return [round(p.x, 5), round(p.z, 5)]


def phys(R, p):
    """undo the presentation transform (pres is a direct child of root)"""
    if R["pres"] is None:
        return p
    rm = R["root"].matrix_world
    return rm @ R["pres"].matrix_local.inverted() @ rm.inverted() @ p


def centreline(o, mir_inv):
    """drawn / skinned limb strip (non-curve modes): middle column of the evaluated grid, rig drawing frame"""
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    if me is None:
        return None
    vs = [o.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    row = 4                                                       # bl_rig._limb_mesh: NX = 3 -> 4 vertices per row
    if len(vs) % row:
        return None
    pts = []
    for k in range(0, len(vs), row):
        m = (vs[k + 1] + vs[k + 2]) * 0.5
        q = mir_inv @ m
        pts.append([round(q.x, 5), round(q.z, 5)])
    return pts[::3]


# moving props (baked by the interaction Director): their distance to the nearest visible hand per frame
props = [(o.name, o) for o in O if o.name not in char_objs and o.type in ("MESH", "EMPTY") and o.parent is None
         and o.animation_data and o.animation_data.action and not o.name.lower().startswith(("cam", "bayangan", "kabut"))][:24]
samples = {n: [] for n in rigdat}
props_world = {pn: {} for pn, _ in props}                         # world prop path (qc.multiangle: camera invariance)
props_screen = {pn: {} for pn, _ in props}                        # video-fraction prop centres (qc.safe_area)
screen = {n: {} for n in rigdat}                                  # semantic screen points per frame (qc.safe_area)


def uv(p):
    """world point -> video fraction (u right, v down) + depth (behind the camera: z < 0)"""
    v = world_to_camera_view(sc, cam, p)
    return [round(v.x, 4), round(1 - v.y, 4), round(v.z, 3)]
boxes = {n: {} for n in rigdat}
prev_phys = {n: None for n in rigdat}
for f in range(f_a, f_b + 1):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    roots = {}
    for n, R in rigdat.items():
        root = R["root"]
        mir = R["mir"]
        mir_inv = mir.matrix_world.inverted()
        lay = R["layers"]
        vis = {k: bool(o is not None and not o.hide_render) for k, o in lay.items()}
        back = any(not o.hide_render for o in R["backs"])
        dkeys = [k for k in ("badan", "badan_y25", "badan_y50", "badan_y75", "badan_q", "badan_s") if vis.get(k)]
        hidden = not (back or dkeys)
        view = "back" if back else ("q" if (vis["badan_q"] or vis["badan_s"] or vis.get("badan_y50") or vis.get("badan_y75")) else "front")
        rec = {"f": f, "hidden": hidden, "view": view, "mirror": round(mir.scale.x, 3),
               "pres_k": round(R["pres"].scale.x, 4) if R["pres"] else 1.0, "limb_vis": {}, "j": {}, "ang": {},
               # camera-aware directional QC (2026-11-29): visible drawing, eye layer, physical heading / relative
               # angle / direction class / drawing name (engine 'orient'), camera elevation over the head
               "drawing": "back" if back else ((dkeys[0].split("_", 1)[1] if "_" in dkeys[0] else "front") if dkeys else None),
               "eyes": next((o.name[len(n) + 1:] for o in R["eyes_planes"] if not o.hide_render), None),
               "orient": R["orient"].get(str(f))}
        if R["head"] is not None and not hidden:
            hp = R["head"].matrix_world.translation
            cpos = cam.matrix_world.translation
            rec["cam_elev"] = round(math.degrees(math.atan2(cpos.z - hp.z, math.hypot(cpos.x - hp.x, cpos.y - hp.y))), 2)
        for (kind, sd), objs in R["j"].items():
            key = f"{kind}{sd:+d}"
            rec["j"][key] = [local(mir_inv, o) if o is not None else None for o in objs]
            if objs[0] is not None and objs[1] is not None:
                rec["ang"][key] = [round(math.degrees(objs[0].rotation_euler[1]), 2), round(math.degrees(objs[1].rotation_euler[1]), 2)]
        for k in ("lengan_utuh_kiri", "lengan_utuh_kanan", "kaki_utuh_kiri", "kaki_utuh_kanan", "kaki_sit", "lutut_sit", "lutut_sit_q"):
            rec["limb_vis"][k] = vis.get(k, False)
        if ctx["characters"][n]["limbs"] != "curve" and not hidden and view != "back":
            rec["strip"] = {}
            for k in ("lengan_utuh_kiri", "lengan_utuh_kanan", "kaki_utuh_kiri", "kaki_utuh_kanan"):
                o = lay.get(k)
                if o is not None and vis[k] and o.type == "MESH":
                    cl = centreline(o, mir_inv)
                    if cl:
                        rec["strip"][k] = cl
        # physical body
        pr = root.matrix_world.translation.copy()                 # the root itself is physical (pres is its child)
        hips = [phys(R, o.matrix_world.translation) for o in (R["j"][("leg", -1)][0], R["j"][("leg", 1)][0]) if o is not None]
        pel = (sum(hips, Vector()) / len(hips)) if hips else (phys(R, R["pel"].matrix_world.translation) if R["pel"]
                                                             else pr + Vector((0, 0, 0.5 * ctx["characters"][n]["height"])))
        rec["root"] = [round(v, 4) for v in pr]
        rec["pelvis_z"] = round(pel.z - pr.z, 4)                  # hip-joint height above the ground
        rec["waist_deg"] = round(math.degrees(R["waist"].rotation_euler[1]), 2) if R["waist"] else 0.0
        soles = {}
        for sd in (-1, 1):
            a = R["j"][("leg", sd)][2]
            if a is not None:
                p = phys(R, a.matrix_world.translation)
                q = p + Vector((0, 0, -R["sole"]))
                slide = None
                pq = R.get("prev_sole", {}).get(sd)
                if pq is not None:                                # camera-compensated: both points seen by THIS frame's camera
                    a_, b_ = px(q), px(pq)
                    slide = round(math.hypot(a_[0] - b_[0], a_[1] - b_[1]), 2)
                R.setdefault("prev_sole", {})[sd] = q.copy()
                # world foot-lock point: where the DRAWN sole meets the floor along the camera ray (camera-independent
                # for a planted foot: a camera move changes the ray but not the hit point)
                qd = a.matrix_world.translation + Vector((0, 0, -R["sole"]))
                cw = cam.matrix_world.translation
                gnd = None
                if abs(qd.z - cw.z) > 1e-6:
                    t_ = (pr.z - cw.z) / (qd.z - cw.z)
                    if t_ > 0:
                        g_ = cw + (qd - cw) * t_
                        gnd = [round(g_.x, 4), round(g_.y, 4)]
                ds = R["walk_feet"].get(str(f), {}).get(str(sd))       # engine-declared [stance, world x, world y]
                soles[sd] = [round(p.x, 4), round(p.y, 4), round(q.z - pr.z, 4), slide, gnd,
                             ds[0] if ds else None, ds[1:] if ds else None]
        rec["soles"] = {str(k): v for k, v in soles.items()}
        # environment proxy: pelvis, chest, head (body capsule) + knees and soles, physical
        hits = []
        if not hidden:
            pts = {"pelvis": pel}
            if R["head"] is not None:
                hd = phys(R, R["head"].matrix_world.translation)
                pts["chest"] = pel.lerp(hd, 0.5)
                pts["head"] = hd + Vector((0, 0, 0.12))
            for sd in (-1, 1):
                kn, an = R["j"][("leg", sd)][1], R["j"][("leg", sd)][2]
                if kn is not None:
                    pts[f"knee{sd:+d}"] = phys(R, kn.matrix_world.translation)
                if an is not None:
                    pts[f"foot{sd:+d}"] = phys(R, an.matrix_world.translation) + Vector((0, 0, -0.5 * R["sole"]))
            jw = {}
            for sd in (-1, 1):
                el, wr = R["j"][("arm", sd)][1], R["j"][("arm", sd)][2]
                if wr is not None and rec["limb_vis"].get(f"lengan_utuh_{SIDE[sd]}"):
                    pts[f"hand{sd:+d}"] = phys(R, wr.matrix_world.translation)
                    jw[f"arm{sd:+d}"] = [[round(v, 4) for v in phys(R, o.matrix_world.translation)] for o in (el, wr) if o is not None]
            rec["jw"] = jw
            pd = {}
            for pn, po in props:
                q = po.matrix_world.translation
                if (q.xy - root.matrix_world.translation.xy).length > 0.9:
                    continue
                ds = [round((q - wr.matrix_world.translation).length, 4) for sd in (-1, 1)
                      if (wr := R["j"][("arm", sd)][2]) is not None and rec["limb_vis"].get(f"lengan_utuh_{SIDE[sd]}")]
                if ds:
                    pd[pn] = min(ds)
            rec["prop_d"] = pd
            for part, p in pts.items():
                r = 0.14 if part in ("pelvis", "chest") else (0.1 if part == "head" else (0.04 if part.startswith("hand") else 0.05))
                h = env_near(p, r)
                if h:
                    hits.append([part, h[0], round(h[1], 3)])
            pp = prev_phys[n]
            if pp:                                                # swept: did a body point pass THROUGH a surface?
                for part in ("pelvis", "knee-1", "knee+1", "foot-1", "foot+1"):
                    if part in pp and part in pts:
                        hn = env_ray(pp[part], pts[part])
                        if hn:
                            hits.append([part, hn, -1.0])
            prev_phys[n] = {k: v.copy() for k, v in pts.items()}
        rec["env"] = hits
        # screen box of the visible character (planes' corners) and of the visible legs
        if not hidden:
            xs, ys = [], []
            for o in R["planes"]:
                if o.hide_render or o.type != "MESH":
                    continue
                for v in (list(o.data.vertices) if len(o.data.vertices) <= 4 else ()):
                    q = px(o.matrix_world @ v.co)
                    xs.append(q[0]); ys.append(q[1])
            for kind in ("arm", "leg"):
                for sd in (-1, 1):
                    for o in R["j"][(kind, sd)][:3]:
                        if o is not None:
                            q = px(o.matrix_world.translation)
                            xs.append(q[0]); ys.append(q[1])
            if xs:
                boxes[n][f] = [round(max(0, min(xs))), round(max(0, min(ys))), round(min(RX, max(xs))), round(min(RY, max(ys)))]
            # semantic screen points (mobile safe areas, 2026-11-29): head drawing box, eye centre, hands -- video
            # fractions, so device crops and platform overlays are evaluated without rendering
            scr = {}
            hu = [uv(o.matrix_world @ v.co) for o in R["planes"] if not o.hide_render and o.type == "MESH"
                  and o.name.startswith((f"{n}_kepala", f"{n}_rambut")) and len(o.data.vertices) <= 4 for v in o.data.vertices]
            if hu:
                scr["head"] = [min(q[0] for q in hu), min(q[1] for q in hu), max(q[0] for q in hu), max(q[1] for q in hu)]
            eo = [o for o in R["eyes_planes"] if not o.hide_render]
            if eo and len(eo[0].data.vertices) <= 4:              # centre of the eye layer's quad (not its pivot)
                ev = [uv(eo[0].matrix_world @ v.co) for v in eo[0].data.vertices]
                scr["eyes"] = [round(sum(q[0] for q in ev) / len(ev), 4), round(sum(q[1] for q in ev) / len(ev), 4)]
            for sd in (-1, 1):
                ch_ = [o for o in R["j"][("arm", sd)] if o is not None]
                if ch_ and rec["limb_vis"] is not None:
                    scr[f"hand{sd:+d}"] = uv(ch_[-1].matrix_world.translation)[:2]
            rec["scr"] = scr
            screen[n][f] = scr
            # leg silhouette in the rig's DRAWING frame (metres; camera, presentation and turn squash cancel), so a
            # seated-drawing <-> rig swap or a pose pop shows as a jump while camera moves do not
            lx, ly = [], []
            pinv = R["pel"].matrix_world.inverted() if R["pel"] is not None else mir_inv   # relative to the pelvis
            for o in R["legs_vis"]:
                if o.hide_render or o.type != "MESH":
                    continue
                ev = o.evaluated_get(dg)
                me = ev.to_mesh()
                for v in list(me.vertices)[::5]:
                    q = pinv @ (o.matrix_world @ v.co)
                    lx.append(q.x); ly.append(q.z)
                ev.to_mesh_clear()
            for sd in (-1, 1):                                    # curve legs: the stroke passes the joints
                if rec["limb_vis"].get(f"kaki_utuh_{SIDE[sd]}") and lay.get(f"kaki_utuh_{SIDE[sd]}") is not None \
                        and lay[f"kaki_utuh_{SIDE[sd]}"].type == "CURVE":
                    for o in R["j"][("leg", sd)][:3]:
                        if o is not None:
                            q = pinv @ o.matrix_world.translation
                            lx.append(q.x); ly.append(q.z)
            if lx:
                rec["legs_box"] = [round(min(lx), 4), round(min(ly), 4), round(max(lx), 4), round(max(ly), 4)]
        roots[n] = pr
        samples[n].append(rec)
    for pn, po in props:
        props_world[pn][f] = [round(v, 4) for v in po.matrix_world.translation]
        if not po.hide_render:
            props_screen[pn][f] = uv(po.matrix_world.translation)
    nn = list(roots)
    for i in range(len(nn)):
        for k in range(i + 1, len(nn)):
            a, b = nn[i], nn[k]
            if samples[a][-1]["hidden"] or samples[b][-1]["hidden"]:
                continue
            d = (roots[a].xy - roots[b].xy).length
            samples[a][-1].setdefault("near", {})[b] = round(d, 3)

res = QA.geometry_findings(samples, ctx)
out = {"tool": "preflight_geom", "frames": [f_a, f_b], "ctx": ctx, "summary": res["summary"], "findings": res["findings"],
       "not_tested": res["not_tested"], "metrics": res["metrics"], "screen_boxes": boxes, "props_world": props_world,
       "props_screen": props_screen, "screen": screen}
if os.environ.get("PREFLIGHT_KEEP_SAMPLES"):
    out["samples"] = samples
open(out_path, "w").write(json.dumps(out, indent=1))
print("PREFLIGHT_GEOM_OK", json.dumps(res["summary"]))
