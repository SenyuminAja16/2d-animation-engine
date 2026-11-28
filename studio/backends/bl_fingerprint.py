"""Per-frame scene fingerprints (run inside Blender on a built scene.blend):
    blender -b scene.blend -P studio/backends/bl_fingerprint.py -- <out.json> <first> <last>

static_hash : everything that does NOT change over time -- object set/hierarchy/modifiers, mesh geometry, materials &
              node trees, images (file bytes / packed data), lights, cameras, world, render/eevee/view/compositor
              settings, particle settings, Blender version. Animated properties (fcurve/driver targets) are excluded
              here because they are captured per frame.
frame hash  : static_hash + evaluated state at frame f: every object's world matrix + visibility, every animated
              property's evaluated value (fcurves incl. modifiers, drivers), camera lens/DOF. Objects that do not
              render at f (hide_render / hidden collection) and are not referenced by others (parent, modifier,
              constraint, driver target) contribute only "not_rendered" (their extrapolated keys cannot reach f). With motion blur on,
              neighbouring frames are folded in.
Two frames with equal hashes render identically (same Blender + render settings), so a rendered PNG can be reused
for a new build when its frame hash is unchanged. Anything not captured makes reuse unsafe -> keep this conservative.
"""
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, F0, F1 = argv[0], int(argv[1]), int(argv[2])
sc = bpy.context.scene
SKIP = {"rna_type", "bl_rna", "original", "id_data", "users", "is_evaluated", "session_uid", "name_full", "tag",
        "is_runtime_data", "is_missing", "is_embedded_data", "use_fake_user", "use_extra_user", "is_library_indirect",
        "library_weak_reference", "preview", "asset_data", "override_library", "library", "is_dirty", "bindcode",
        "frame_current", "frame_current_final", "frame_float", "dimensions", "matrix_world", "matrix_local",
        "matrix_basis", "matrix_parent_inverse", "bound_box", "select", "location", "rotation_euler",
        "rotation_quaternion", "rotation_axis_angle", "scale", "delta_location", "delta_rotation_euler", "delta_scale",
        "hide_viewport", "hide_render", "hide_select", "is_property_readonly", "show_expanded", "location_absolute",
        "width", "height", "dimensions", "width_hidden", "is_active_output", "internal_links", "select_head", "select_tail",
        "outputs_links", "is_editmode", "is_grease_pencil", "mode", "active_material_index", "cycles", "statistics"}
MESH_SKIP = {"vertices", "edges", "polygons", "loops", "loop_triangles", "loop_triangle_polygons", "attributes",
             "uv_layers", "vertex_colors", "color_attributes", "corner_normals", "polygon_normals", "vertex_normals",
             "normals_domain", "skin_vertices", "vertex_creases", "edge_creases", "shape_keys", "vertex_paint_mask"}


def animated_paths():
    """{id_pointer: set(data_path)} for fcurves and drivers (incl. embedded node trees)"""
    out = {}
    def add(idb):
        ad = getattr(idb, "animation_data", None)
        if not ad:
            return
        paths = set()
        if ad.action:
            paths |= {fc.data_path for fc in ad.action.fcurves}
        paths |= {d.data_path for d in ad.drivers}
        if paths:
            out[idb.as_pointer()] = paths
    for coll in (bpy.data.objects, bpy.data.materials, bpy.data.worlds, bpy.data.lights, bpy.data.cameras,
                 bpy.data.node_groups, bpy.data.meshes, bpy.data.shape_keys, bpy.data.scenes, bpy.data.particles,
                 bpy.data.curves):
        for idb in coll:
            add(idb)
            nt = getattr(idb, "node_tree", None)
            if nt:
                add(nt)
    return out


ANIM = animated_paths()


def referenced_objects():
    """objects whose state can affect OTHER objects: parents, modifier/constraint object pointers, driver targets.
    Their animated values always count, even on frames where they are not rendered themselves."""
    ref = set()
    for o in bpy.data.objects:
        if o.parent:
            ref.add(o.parent.name)
        for coll in (o.modifiers, o.constraints):
            for m in coll:
                for pr in m.bl_rna.properties:
                    if pr.type == "POINTER":
                        v = getattr(m, pr.identifier, None)
                        if isinstance(v, bpy.types.Object):
                            ref.add(v.name)
    for idb in list(bpy.data.objects) + list(bpy.data.materials) + list(bpy.data.node_groups) + list(bpy.data.worlds) \
            + list(bpy.data.lights) + list(bpy.data.cameras) + list(bpy.data.scenes) + list(bpy.data.shape_keys):
        for t in (idb, getattr(idb, "node_tree", None)):
            ad = getattr(t, "animation_data", None) if t is not None else None
            if not ad:
                continue
            for d in ad.drivers:
                for var in d.driver.variables:
                    for tg in var.targets:
                        if isinstance(tg.id, bpy.types.Object):
                            ref.add(tg.id.name)
    if sc.camera:
        ref.add(sc.camera.name)
    return ref


REF = referenced_objects()


def renders(ob):
    """object contributes to the rendered image at the current frame (hide_render is animated -> evaluated value)"""
    return not ob.hide_render and any(not c.hide_render for c in ob.users_collection)


def _val(v):
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, (bool, int, str)) or v is None:
        return v
    if isinstance(v, (set, frozenset)):                  # ENUM_FLAG properties: unordered
        return sorted(map(str, v))
    try:
        return [_val(x) for x in v]
    except TypeError:
        return str(v)


def rna(struct, depth=0, seen=None, prefix="", animset=frozenset(), skip_extra=frozenset()):
    """generic RNA dump of simple properties, recursing into non-ID pointers/collections (bounded)"""
    seen = seen if seen is not None else set()
    try:
        key = struct.as_pointer()
    except (AttributeError, ReferenceError):
        return None
    if key in seen or depth > 5:
        nd = getattr(struct, "node", None)
        return f"<ref:{getattr(nd, 'name', '')}:{getattr(struct, 'identifier', None) or getattr(struct, 'name', '')}>"
    seen.add(key)
    out = []
    for p in struct.bl_rna.properties:
        pid = p.identifier
        if pid in SKIP or pid in skip_extra:
            continue
        path = f"{prefix}{pid}"
        if path in animset:
            continue                                     # captured per frame
        try:
            v = getattr(struct, pid)
        except (AttributeError, RuntimeError, TypeError):
            continue
        if p.type == "POINTER":
            if v is None:
                out.append((pid, None))
            elif isinstance(v, bpy.types.ID):
                out.append((pid, "ID:" + v.name))
            else:
                out.append((pid, rna(v, depth + 1, seen, f"{path}.", animset)))
        elif p.type == "COLLECTION":
            items = []
            for i, it in enumerate(v):
                if isinstance(it, bpy.types.ID):
                    items.append("ID:" + it.name)
                else:
                    items.append(rna(it, depth + 1, seen, f"{path}[{i}].", animset))
                if i > 2000:
                    break
            out.append((pid, items))
        else:
            out.append((pid, _val(v)))
    return out


def h(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def links(nt):
    return sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier, l.is_muted)
                  for l in nt.links)


def mesh_hash(me):
    m = hashlib.sha256()
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32); me.vertices.foreach_get("co", co)
    m.update(np.round(co, 5).tobytes())
    lv = np.empty(len(me.loops), np.int32); me.loops.foreach_get("vertex_index", lv); m.update(lv.tobytes())
    ps = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get("loop_start", ps); m.update(ps.tobytes())
    mi = np.empty(len(me.polygons), np.int32); me.polygons.foreach_get("material_index", mi); m.update(mi.tobytes())
    sm = np.empty(len(me.polygons), bool); me.polygons.foreach_get("use_smooth", sm); m.update(sm.tobytes())
    for uv in me.uv_layers:
        a = np.empty(len(me.loops) * 2, np.float32); uv.data.foreach_get("uv", a); m.update(np.round(a, 5).tobytes())
    m.update(json.dumps([mat.name if mat else None for mat in me.materials]).encode())
    m.update(json.dumps(rna(me, skip_extra=MESH_SKIP), default=str).encode())
    return m.hexdigest()


def image_hash(im):
    m = hashlib.sha256((im.name + im.source + str(tuple(im.size))).encode())
    if im.packed_file:
        m.update(bytes(im.packed_file.data))
    elif im.filepath:
        p = Path(bpy.path.abspath(im.filepath))
        m.update(p.read_bytes() if p.exists() else b"<missing>")
    elif im.source == "GENERATED":
        m.update(json.dumps([im.generated_type, list(im.generated_color), im.generated_width, im.generated_height]).encode())
    m.update(im.colorspace_settings.name.encode())
    m.update(im.alpha_mode.encode())
    return m.hexdigest()


def static_hash():
    sc.frame_set(F0)
    parts = {"blender": bpy.app.version_string}
    parts["objects"] = {}
    for o in sorted(bpy.data.objects, key=lambda o: o.name):
        anim = ANIM.get(o.as_pointer(), set())
        tr = {k: _val(getattr(o, k)) for k in ("location", "rotation_euler", "scale") if k not in anim}
        parts["objects"][o.name] = [o.type, o.data.name if o.data else None, o.parent.name if o.parent else None,
                                    o.parent_type, tr, [s.material.name if s.material else None for s in o.material_slots],
                                    [s.link for s in o.material_slots],
                                    [rna(m) for m in o.modifiers], [rna(c) for c in o.constraints],
                                    [rna(ps.settings) + [ps.seed] for ps in o.particle_systems] if o.type == "MESH" else [],
                                    o.visible_camera, o.visible_shadow, o.visible_diffuse, o.visible_glossy,
                                    o.visible_transmission, o.visible_volume_scatter]
    parts["meshes"] = {me.name: mesh_hash(me) for me in bpy.data.meshes}
    parts["images"] = {im.name: image_hash(im) for im in bpy.data.images if im.users}
    for coll, nm in ((bpy.data.materials, "materials"), (bpy.data.worlds, "worlds"), (bpy.data.node_groups, "node_groups"),
                     (bpy.data.lights, "lights"), (bpy.data.cameras, "cameras"), (bpy.data.curves, "curves"),
                     (bpy.data.particles, "particles"), (bpy.data.textures, "textures")):
        d = {}
        for idb in coll:
            if not idb.users:
                continue
            anim = ANIM.get(idb.as_pointer(), set())
            nt = getattr(idb, "node_tree", None)
            nt_anim = ANIM.get(nt.as_pointer(), set()) if nt else set()
            d[idb.name] = [rna(idb, animset=frozenset(anim), skip_extra=frozenset({"node_tree"})),
                           rna(nt, animset=frozenset(nt_anim)) if nt else None,
                           links(nt) if nt else links(idb) if nm == "node_groups" else None]
        parts[nm] = {k: h(v) for k, v in d.items()}
    sanim = ANIM.get(sc.as_pointer(), set())
    parts["scene"] = [rna(sc.render, prefix="render.", animset=frozenset(sanim)), rna(sc.eevee, prefix="eevee."),
                      rna(sc.view_settings), rna(sc.display_settings), sc.world.name if sc.world else None,
                      sc.camera.name if sc.camera else None,
                      rna(sc.node_tree) if sc.node_tree else None, links(sc.node_tree) if sc.node_tree else None,
                      sc.use_nodes]
    return h(parts), {k: (h(v) if not isinstance(v, str) else v) for k, v in parts.items()}


def frame_state(dg):
    rows, idle = [], set()
    for ob in sorted(sc.objects, key=lambda o: o.name):
        if not renders(ob) and ob.name not in REF:
            rows.append((ob.name, "not_rendered"))        # its animated values cannot reach this frame's image
            idle.add(ob.as_pointer())
            continue
        ev = ob.evaluated_get(dg)
        rows.append((ob.name, [round(x, 5) for r in ev.matrix_world for x in r], ob.visible_get()))
    vals = []
    for coll in (bpy.data.objects, bpy.data.materials, bpy.data.worlds, bpy.data.lights, bpy.data.cameras,
                 bpy.data.node_groups, bpy.data.scenes, bpy.data.shape_keys):
        for idb in coll:
            for target in (idb, getattr(idb, "node_tree", None)):
                if target is None or target.as_pointer() not in ANIM or target.as_pointer() in idle:
                    continue
                try:
                    evt = target.evaluated_get(dg) if hasattr(target, "evaluated_get") else target
                except (RuntimeError, TypeError):
                    evt = target
                for pth in sorted(ANIM[target.as_pointer()]):
                    try:
                        v = evt.path_resolve(pth)
                    except (ValueError, AttributeError):
                        try:
                            v = target.path_resolve(pth)
                        except (ValueError, AttributeError):
                            v = "<unresolved>"
                    vals.append((idb.name, target.name, pth, _val(v)))
    cam = sc.camera
    c = (cam.data.lens, cam.data.dof.focus_distance, cam.data.dof.aperture_fstop) if cam else None
    return h([rows, vals, _val(c)])


st_hash, parts = static_hash()
mb = bool(getattr(sc.render, "use_motion_blur", False))
frames, cache = {}, {}
for f in range(F0, F1 + 1):
    sc.frame_set(f)
    cache[f] = frame_state(bpy.context.evaluated_depsgraph_get())
for f in range(F0, F1 + 1):
    keys = [cache[f]] + ([cache.get(f - 1), cache.get(f + 1)] if mb else [])
    frames[str(f)] = h([st_hash, keys])[:24]
Path(OUT).write_text(json.dumps({"build_id": sc.get("build_id"), "static_hash": st_hash, "static_parts": parts,
                                 "motion_blur": mb, "frames": frames}, indent=0))
print("FINGERPRINT_OK", len(frames))
