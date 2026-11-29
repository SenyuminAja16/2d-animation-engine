"""Mobile adaptive composition and platform safe areas (2026-11-29). Pure Python (Blender and the studio both use it).

The master is 1080x1920 (9:16). A phone with a taller screen either FITS the video (all of it visible, bars above /
below) or FILLS the screen (centre crop: left and right edges are cut). Platform overlays (YouTube Shorts: right
action rail, bottom info, top navigation) are defined in SCREEN fractions in platforms/<id>.yaml with several app
VARIANTS; this module maps them into VIDEO coordinates per device and mode, so QC and the camera director work in the
video frame. Coordinates: video fractions u (0 left .. 1 right), v (0 top .. 1 bottom)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = ROOT / "platforms"
VIDEO_HW = 16.0 / 9.0


def _yaml(p):
    import yaml
    return yaml.safe_load(Path(p).read_text()) or {}


def load(platform="youtube_shorts"):
    """-> {'devices': {...}, 'protect_up_to': str, 'modes': [...], 'platform': {...}} (platform None -> no overlays)"""
    dv = _yaml(PLATFORMS / "devices.yaml")
    pf = _yaml(PLATFORMS / f"{platform}.yaml") if platform else {"id": "none", "variants": {"none": {}}}
    return {"devices": dv["devices"], "protect_up_to": dv.get("protect_up_to"), "modes": dv.get("modes", ["fit", "fill"]),
            "master": dv.get("master"), "platform": pf}


def screen_to_video(device_hw, mode, sx, sy):
    """screen fraction -> video fraction for a device (screen height / width) and mode"""
    if mode == "fill" and device_hw > VIDEO_HW + 1e-3:   # video scaled to the screen height, sides cropped
        k = device_hw / VIDEO_HW                          # displayed video width in screen widths
        return (sx - (1 - k) / 2) / k, sy
    if device_hw > VIDEO_HW + 1e-3:                       # fit: full video, bars above and below
        k = VIDEO_HW / device_hw                          # displayed video height in screen heights
        return sx, (sy - (1 - k) / 2) / k
    return sx, sy


def visible_rect(device_hw, mode):
    """part of the video frame the viewer sees -> (u0, v0, u1, v1)"""
    u0, v0 = screen_to_video(device_hw, mode, 0.0, 0.0)
    u1, v1 = screen_to_video(device_hw, mode, 1.0, 1.0)
    return (max(0.0, u0), max(0.0, v0), min(1.0, u1), min(1.0, v1))


def overlay_rects(cfg, device_hw, mode, variant=None):
    """platform overlay zones in video fractions for one device / mode: {f'{variant}:{zone}': (u0, v0, u1, v1)}
    (zones clipped to the video; zones that fall entirely in the bars are dropped)"""
    out = {}
    for vn, zones in (cfg["platform"].get("variants") or {}).items():
        if variant and vn != variant:
            continue
        for zn, (a, b, c, d) in (zones or {}).items():
            u0, v0 = screen_to_video(device_hw, mode, a, b)
            u1, v1 = screen_to_video(device_hw, mode, c, d)
            u0, v0, u1, v1 = max(0.0, u0), max(0.0, v0), min(1.0, u1), min(1.0, v1)
            if u1 > u0 and v1 > v0:
                out[f"{vn}:{zn}"] = (u0, v0, u1, v1)
    return out


def ratio_key(r):
    return float(str(r).split(":")[1]) / float(str(r).split(":")[0])


def protected(cfg, device):
    """True when the device is within protect_up_to (critical subjects must survive it); taller = report only"""
    lim = cfg.get("protect_up_to")
    return lim is None or ratio_key(device) <= ratio_key(lim) + 1e-9


def views(cfg):
    """every (device, mode, h_over_w, visible rect, overlays, protected) to evaluate (fit == fill on 9:16)"""
    out = []
    for dn, d in cfg["devices"].items():
        hw = float(d["h_over_w"])
        for mode in cfg["modes"]:
            if hw <= VIDEO_HW + 1e-3 and mode == "fill":
                continue                                     # 9:16: fit and fill are the same view
            out.append({"device": dn, "mode": mode, "hw": hw, "visible": visible_rect(hw, mode),
                        "overlays": overlay_rects(cfg, hw, mode), "protected": protected(cfg, dn)})
    return out


def safe_bounds(cfg, kinds=("right_rail", "top_nav")):
    """conservative rectangle for faces (video fractions) over every PROTECTED view: inside the visible crop, left of
    the right rail and below the top navigation (bottom zones handled per subject by QC: faces rarely sit there).
    Used by the camera director (bl_camsolve) as the horizontal / top safe band for the group's heads."""
    u0, v0, u1, v1 = 0.0, 0.0, 1.0, 1.0
    for vw in views(cfg):
        if not vw["protected"]:
            continue
        a, b, c, d = vw["visible"]
        u0, v0, u1, v1 = max(u0, a), max(v0, b), min(u1, c), min(v1, d)
        for k, (a, b, c, d) in vw["overlays"].items():
            zn = k.split(":")[1]
            if zn == "right_rail" and "right_rail" in kinds:
                u1 = min(u1, a)
            elif zn == "top_nav" and "top_nav" in kinds:
                v0 = max(v0, d)
    return (round(u0, 4), round(v0, 4), round(u1, 4), round(v1, 4))


def subtitle_box(cfg, margin=None, band=(0.45, 1.0)):
    """region free for subtitles over EVERY view (protected or not): (u0, u1, v_bottom). Horizontal: inside the
    narrowest centre crop and left / right of any side overlay that reaches the subtitle band (YouTube Shorts: the
    action rail); v_bottom: above the highest bottom zone (channel info / description / progress bar)"""
    m = (cfg["platform"].get("subtitles") or {}).get("margin", 0.03) if margin is None else margin
    u0, u1, vb = 0.0, 1.0, 1.0
    for vw in views(cfg):
        a, _, c, _ = vw["visible"]
        u0, u1 = max(u0, a), min(u1, c)
        for k, (a, b, c, d) in vw["overlays"].items():
            zn = k.split(":")[1]
            if zn in ("bottom_info", "bottom_bar"):
                vb = min(vb, b)
            elif zn != "top_nav" and d > band[0] and b < band[1]:
                if a > 0.5:
                    u1 = min(u1, a)
                elif c < 0.5:
                    u0 = max(u0, c)
    return round(u0 + m, 4), round(u1 - m, 4), round(vb - m, 4)


# ------------------------------------------------------------------ evaluation (qc.safe_area; pure, testable)
CRIT_ACTS = ("point", "hold", "give", "pick", "put", "drink", "eat", "cook", "wave", "gesture")


def _merge(frames):
    out = []
    for f in sorted(frames):
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


def evaluate(screen, cfg, acts=None, props=None, subs=None, cuts=None, limits=None):
    """screen: {char: {frame: {'head': [u0,v0,u1,v1], 'eyes': [u,v], 'hand-1': [u,v], 'hand+1': [u,v]}}};
    acts: {char: [(f0, f1, type)]} (hands are critical during CRIT_ACTS); props: {name: {frame: [u, v, depth]}}
    (hero objects); subs: [(t0_frame, t1_frame, [u0, v0, u1, v1], text)] estimated subtitle boxes.
    -> list of findings {check, status, subject, part, view, frames: [[a, b], ...], value, limit, root_cause}"""
    L = dict(head_cut_warn=0.05, head_cut_fail=0.25, head_ovl_warn=0.10, head_ovl_fail=0.35, **(limits or {}))
    acts, props, subs = acts or {}, props or {}, subs or []
    hits = {}                                                # (check, status, subject, part, view) -> frames, worst

    def hit(check, st, subj, part, view, f, val):
        k = (check, st, subj, part, view)
        h = hits.setdefault(k, {"frames": set(), "worst": 0.0})
        h["frames"].add(int(f))
        h["worst"] = max(h["worst"], val)

    for vw in views(cfg):
        vname = f"{vw['device']} {vw['mode']}"
        prot = vw["protected"]
        V, Z = vw["visible"], vw["overlays"]
        for ch, frames in screen.items():
            for f, sc in frames.items():
                f = int(f)
                hd = sc.get("head")
                face_pt = (sc.get("eyes") or [(hd[0] + hd[2]) / 2, (hd[1] + hd[3]) / 2]) if hd else None
                if not hd or not inside(face_pt, (0, 0, 1, 1)):
                    continue                                 # face off the MASTER frame (foreground pass, exit):
                inside_master = rect_overlap(hd, (0, 0, 1, 1))   # framing's business, not the device's
                cut = max(0.0, inside_master - rect_overlap(hd, V))
                if cut > L["head_cut_warn"] or not inside(face_pt, V):
                    bad = cut > L["head_cut_fail"] or not inside(face_pt, V)
                    hit("device_crop", "FAIL" if bad and prot else "WARN", ch, "face", vname, f, round(cut, 3))
                for zk, zr in Z.items():
                    ov = rect_overlap(hd, zr)
                    if ov > L["head_ovl_warn"] or inside(face_pt, zr):
                        bad = ov > L["head_ovl_fail"] or inside(face_pt, zr)
                        hit("overlay_occlusion", "FAIL" if bad and prot else "WARN", ch, "face", f"{vname} {zk}", f, round(ov, 3))
                active = [t for a, b, t in acts.get(ch, []) if a <= f < b and t in CRIT_ACTS]
                if active:
                    for hk in ("hand-1", "hand+1"):
                        p = sc.get(hk)
                        if not p or not (0 <= p[0] <= 1 and 0 <= p[1] <= 1):
                            continue
                        if not inside(p, V):
                            hit("device_crop", "FAIL" if prot else "WARN", ch, f"hand ({active[0]})", vname, f, 1.0)
                        for zk, zr in Z.items():
                            if inside(p, zr):
                                hit("overlay_occlusion", "FAIL" if prot else "WARN", ch, f"hand ({active[0]})",
                                    f"{vname} {zk}", f, 1.0)
        for pn, path in props.items():
            for f, p in path.items():
                if p[2] <= 0 or not (0 <= p[0] <= 1 and 0 <= p[1] <= 1):
                    continue
                if not inside(p, V):
                    hit("device_crop", "FAIL" if prot else "WARN", pn, "hero object", vname, int(f), 1.0)
                for zk, zr in Z.items():
                    if inside(p, zr):
                        hit("overlay_occlusion", "WARN", pn, "hero object", f"{vname} {zk}", int(f), 1.0)
        for f0, f1, box, text in subs:                        # subtitles: every view (protected or not) -> FAIL
            cut = 1.0 - rect_overlap(box, V)
            if cut > 0.01:
                for f in range(f0, f1 + 1):
                    hit("subtitle_clip", "FAIL", "subtitles", text[:24], vname, f, round(cut, 3))
            for zk, zr in Z.items():
                ov = rect_overlap(box, zr)
                if ov > 0.01:
                    for f in range(f0, f1 + 1):
                        hit("subtitle_overlay", "FAIL", "subtitles", text[:24], f"{vname} {zk}", f, round(ov, 3))
    # subjects LEAVING the safe area inside a shot (camera / subject movement): a protected FAIL run that starts
    # after the shot's first frame (the subject was safe and moved out)
    cuts = sorted(set(cuts or [1]))
    out = []
    for (check, st, subj, part, view), h in sorted(hits.items()):
        runs = _merge(h["frames"])
        rc = {"device_crop": "outside the visible part of the video on this device / mode (centre-crop fill cuts the "
                             "sides; fit letterboxes)",
              "overlay_occlusion": "under a platform overlay (UI) on this device / mode",
              "subtitle_clip": "subtitle box leaves the visible area", "subtitle_overlay": "subtitle box under platform UI"}[check]
        out.append({"check": check, "status": st, "subject": subj, "part": part, "view": view, "frames": runs,
                    "value": h["worst"], "root_cause": rc})
        if st == "FAIL" and check in ("device_crop", "overlay_occlusion") and part == "face":
            starts = [a for a, b in runs if a not in cuts]
            if starts:
                out.append({"check": "safe_exit", "status": "WARN", "subject": subj, "part": part, "view": view,
                            "frames": [[a, a] for a in starts], "value": len(starts),
                            "root_cause": "subject moves out of the safe area during the shot (camera or subject motion)"})
    return out


def subtitle_boxes(ass_text, fps=24, W=1080, H=1920, char_w=0.56, line_h=1.18):
    """estimated subtitle boxes from a captions.ass (Alignment 2, bottom-centred between MarginL / MarginR, bottom
    MarginV above the frame bottom): [(f0, f1, [u0, v0, u1, v1], text)] in video fractions. Heuristic text width:
    char_w x font size per character (Poppins Bold ~0.56 em average); wraps at the margin box."""
    import math
    import re
    style = {}
    out = []
    for ln in ass_text.splitlines():
        if ln.startswith("Style:"):
            p = [x.strip() for x in ln[6:].split(",")]
            style[p[0]] = {"size": float(p[2]), "ml": int(p[19]), "mr": int(p[20]), "mv": int(p[21]), "al": int(p[18])}
        elif ln.startswith("Dialogue:"):
            p = ln[9:].split(",", 9)
            st = style.get(p[3].strip())
            if not st:
                continue
            ts = lambda t: (lambda h, m, s: int(round((int(h) * 3600 + int(m) * 60 + float(s)) * fps)))(*t.strip().split(":"))  # noqa: E731
            text = re.sub(r"\{[^}]*\}", "", p[9]).replace("\\N", " ")
            ml, mr, mv = (int(p[5]) or st["ml"]), (int(p[6]) or st["mr"]), (int(p[7]) or st["mv"])
            avail = W - ml - mr
            w = len(text) * char_w * st["size"]
            lines = max(1, math.ceil(w / avail))
            ww = min(w, avail)
            cxp = ml + avail / 2
            y1 = H - mv
            y0 = y1 - lines * st["size"] * line_h
            out.append((max(1, ts(p[1]) + 1), ts(p[2]), [round((cxp - ww / 2) / W, 4), round(y0 / H, 4),
                                                         round((cxp + ww / 2) / W, 4), round(y1 / H, 4)], text))
    return out


def subtitle_margins(cfg, posisi=640, W=1080, H=1920):
    """ASS margins (MarginL, MarginR, MarginV px) that keep bottom-centred subtitles in subtitle_box"""
    u0, u1, vb = subtitle_box(cfg)
    return int(round(u0 * W)), int(round((1 - u1) * W)), max(int(posisi), int(round((1 - vb) * H)))


def rect_overlap(r, s):
    """area of r & s / area of r"""
    w = max(0.0, min(r[2], s[2]) - max(r[0], s[0]))
    h = max(0.0, min(r[3], s[3]) - max(r[1], s[1]))
    a = max(1e-12, (r[2] - r[0]) * (r[3] - r[1]))
    return w * h / a


def inside(p, r):
    return r[0] <= p[0] <= r[2] and r[1] <= p[1] <= r[3]


def plan_safe(platform="youtube_shorts"):
    """compact dict stored in plan.json ('safe_area') for the Blender camera director"""
    cfg = load(platform)
    b = safe_bounds(cfg)
    u0, u1, zones = 0.0, 1.0, []
    for vw in views(cfg):                                    # protected views: crop band + non-bottom overlay zones
        if not vw["protected"]:
            continue
        u0, u1 = max(u0, vw["visible"][0]), min(u1, vw["visible"][2])
        for k, r in vw["overlays"].items():
            z = [k.split(":")[1], [round(x, 4) for x in r]]
            if z[0] in ("right_rail", "top_nav") and z not in zones:
                zones.append(z)
    return {"platform": platform, "face_rect": b, "protect_up_to": cfg.get("protect_up_to"),
            "crop": [round(u0, 4), round(u1, 4)], "zones": zones, "subtitle": subtitle_box(cfg)}


if __name__ == "__main__":
    print(json.dumps(plan_safe(), indent=1))
