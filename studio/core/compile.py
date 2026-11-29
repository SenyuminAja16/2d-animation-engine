"""production.yaml (English, schema studio.production/1) -> legacy engine story.yaml.

The engine (engine/plan.py & co.) keeps its original Indonesian story.yaml vocabulary; this module is the adapter.
Translation is table-driven: KEYS per section, VALUES per field. Unknown keys pass through unchanged (so new engine
options keep working) but are reported, so typos do not silently disappear.
"""
from __future__ import annotations

import hashlib
import json
import time

import yaml

from engine.common import StoryError

SCHEMA = "studio.production/1"

KEYS = {
    "top": {"title": "judul", "narration": "narasi", "setting": "latar", "cast": "tokoh", "shots": "shot",
            "actions": "aksi", "music": "musik", "ambience": "suara_latar", "sfx": "efek_suara",
            "auto_sfx": "efek_otomatis", "subtitles": "subtitle", "grade": "warna", "camera_solver": "solver_kamera",
            "camera_composition": "komposisi_kamera"},
    "line": {"id": "id", "text": "teks", "voice": "suara", "rate": "kecepatan", "pitch": "nada", "pause": "jeda"},
    "setting": {"options": "options", "location": "lokasi", "time": "waktu", "weather": "cuaca", "lighting": "cahaya", "seed": "acak",
                "wetness": "basah", "fog": "kabut", "sky_light": "cahaya_langit", "rain_density": "hujan_lebat",
                "moon": "bulan", "stars": "bintang", "clouds": "awan", "sky_color": "warna_langit",
                "horizon_color": "warna_cakrawala", "effects": "efek", "props": "properti", "bloom": "bloom",
                "character_light": "tokoh_cahaya", "fill_light": "cahaya_isi", "character_alpha": "alpha_tokoh"},
    "prop": {"type": "jenis", "position": "posisi", "rotation": "arah", "color": "warna", "name": "nama",
             "size": "ukuran", "height": "tinggi", "text": "tulisan", "lit": "nyala", "count": "jumlah"},
    "cast": {"position": "posisi", "height": "tinggi", "idle": "diam", "visible": "tampil", "look": "rupa",
             "facing": "hadap", "species": "jenis", "color": "warna", "rig": "rig"},
    "look": {"skin": "kulit", "hair": "rambut", "hat": "topi", "shirt": "baju", "top_color": "baju", "pants": "celana",
             "vest": "rompi", "jacket": "jaket", "apron": "celemek", "dress": "dress", "shoes": "sepatu",
             "towel": "handuk", "bag": "tas", "mustache": "kumis", "beard": "janggut", "glasses": "kacamata",
             "hand_pose": "tangan", "tool": "alat", "age": "umur", "top": "atasan", "tie": "dasi", "hijab": "hijab",
             "proportions": "proporsi", "limbs": "tungkai"},
    "shot": {"start": "mulai", "camera": "kamera", "subject": "subjek", "toward": "ke_arah", "move": "gerak",
             "lens": "lensa", "fstop": "fstop", "distance": "jarak", "height": "tinggi", "angle": "sudut",
             "hold": "tahan", "shoulder": "bahu", "offset": "geser", "from_behind": "dari_belakang",
             "camera_position": "posisi_kamera", "target": "target", "direction": "arah", "grade": "warna",
             "composition": "komposisi", "bloom": "bloom", "foreground": "latar_depan"},
    "action": {"who": "tokoh", "do": "lakukan", "from": "dari", "until": "sampai", "then": "lalu", "mood": "ekspresi",
               "to": "ke", "direction": "arah", "object": "benda", "hand": "tangan", "at": "tempat", "seat": "kursi",
               "seat_color": "warna_kursi", "facing": "hadap", "receiver_hand": "tangan_ke", "sound": "suara"},
    "music": {"mood": "suasana", "volume": "volume"},
    "sfx": {"type": "jenis", "at": "saat", "duration": "durasi", "volume": "volume"},
    "subtitles": {"size": "ukuran", "outline": "garis", "position": "posisi", "highlight": "warna_sorot",
                  "max_words": "maks_kata", "enabled": "aktif"},
    "grade": {"saturation": "saturasi", "contrast": "kontras", "brightness": "terang", "sharpen": "tajam",
              "vignette": "vinyet", "orange_teal": "oranye_teal", "grain": "grain", "lift_blacks": "angkat_hitam"},
}

TIME = {"morning": "pagi", "day": "siang", "noon": "siang", "afternoon": "siang", "golden_hour": "senja",
        "sunset": "senja", "dusk": "senja", "evening": "senja", "night": "malam"}
WEATHER = {"clear": "cerah", "sunny": "cerah", "overcast": "mendung", "cloudy": "mendung", "rain": "hujan",
           "rainy": "hujan", "after_rain": "habis_hujan", "wet": "habis_hujan", "fog": "kabut", "foggy": "kabut"}
LIGHTING = {"morning_clear": "pagi_cerah", "day_clear": "siang_cerah", "day_overcast": "siang_mendung",
            "golden_hour": "senja_emas", "night_clear": "malam_cerah", "night_rain": "malam_hujan",
            "indoor_warm": "dalam_hangat", "indoor_cool": "dalam_sejuk"}
DO = {"idle": "diam", "neutral": "diam", "smile": "senyum", "sad": "sedih", "angry": "marah", "surprised": "kaget",
      "sleepy": "ngantuk", "look": "menoleh", "turn_head": "menoleh", "point": "menunjuk", "wave": "melambai",
      "whistle": "meniup", "talk": "bicara", "speak": "bicara", "walk": "jalan", "hide": "sembunyi", "show": "muncul",
      "appear": "muncul", "blink": "kedip", "sit": "duduk", "hold": "pegang", "eat": "makan", "drink": "minum",
      "cook": "masak", "stir": "mengaduk", "glance": "melirik", "pick": "ambil", "pick_up": "ambil", "put": "taruh",
      "put_down": "taruh", "place": "taruh", "give": "serahkan", "hand_over": "serahkan", "release": "lepas",
      "drop": "lepas", "face": "hadap", "turn": "hadap"}
TALK_MOOD = {"normal": "normal", "neutral": "normal", "smile": "senyum", "happy": "senyum", "sad": "sedih",
             "sleepy": "ngantuk", "angry": "marah", "surprised": "kaget", "point": "menunjuk", "wave": "melambai"}
CAMERA = {"establishing": "pembuka", "ending": "penutup", "closing": "penutup", "closeup": "dekat", "close_up": "dekat",
          "medium": "sedang", "full": "penuh", "wide": "lebar", "low": "bawah", "low_angle": "bawah", "high": "atas",
          "high_angle": "atas", "insert": "detail", "over_shoulder": "lewat_bahu", "ots": "lewat_bahu",
          "custom": "bebas", "medium_closeup": "sedang_dekat", "mcu": "sedang_dekat", "extreme_closeup": "sangat_dekat",
          "ecu": "sangat_dekat", "tracking": "ikuti", "dolly": "dolly"}
MOVE = {"push": "maju", "push_in": "maju", "pull": "mundur", "pull_out": "mundur", "pan_left": "geser_kiri",
        "pan_right": "geser_kanan", "rise": "naik", "static": "diam", "zoom": "zoom", "shake": "guncang",
        "crane_up": "crane_naik", "crane_down": "crane_turun"}
HAND = {"right": "kanan", "left": "kiri"}
DIRECTION = {"left": "kiri", "right": "kanan", "front": "depan", "forward": "depan", "toward_camera": "depan",
             "back": "belakang", "away": "belakang"}
MUSIC = {"warm": "haru", "tender": "haru", "emotional": "haru", "happy": "ceria", "cheerful": "ceria",
         "upbeat": "ceria", "tense": "tegang", "mystery": "misteri", "mysterious": "misteri", "none": "tidak",
         "off": "tidak"}
AMBIENCE = {"crickets": "jangkrik", "city": "kota", "traffic": "kota", "rain": "hujan", "birds": "burung",
            "frogs": "kodok", "crowd": "keramaian"}
SFX = {"whistle": "peluit", "beep": "bip", "meow": "meong", "horn": "klakson", "footsteps": "langkah",
       "knock": "ketuk", "motorbike": "motor", "whoosh_up": "whoosh_naik", "whoosh_down": "whoosh_turun"}
OBJECT = {"glass": "gelas", "tea": "teh", "coffee": "kopi", "cup": "kopi", "mug": "kopi", "plate": "piring",
          "fried_rice": "nasi_goreng", "spatula": "sutil", "phone": "hp", "bag": "kantong", "bowl": "mangkok",
          "helmet": "helm", "parcel": "bungkus", "takeout": "bungkus", "spoon": "sendok"}
PROP = {"table": "meja", "chair": "kursi", "sofa": "sofa", "tv": "tv", "wardrobe": "lemari", "cabinet": "lemari",
        "bed": "kasur", "rug": "karpet", "stove": "kompor", "fridge": "kulkas", "water_dispenser": "galon",
        "shelf": "rak", "bucket": "ember", "pendant_lamp": "lampu_gantung", "desk_lamp": "lampu_meja",
        "wall_clock": "jam_dinding", "plant": "pot_tanaman", "potted_plant": "pot_tanaman", "bench": "bangku",
        "car": "mobil", "motorbike": "motor", "scooter": "motor", "bicycle": "sepeda", "tree": "pohon",
        "palm_tree": "pohon_kelapa", "trash_bin": "tong_sampah", "folding_table": "meja_lipat", "stool": "dingklik",
        "display_cabinet": "bufet", "fence": "pagar", "rock": "batu", "street_cart": "gerobak",
        "food_cart": "gerobak_makan", "parking_sign": "rambu_parkir", "power_pole": "tiang_listrik",
        "external_asset": "aset"}
HAIR = {"short": "cepak", "crew": "cepak", "fringe": "poni", "bangs": "poni", "long": "panjang", "bun": "sanggul",
        "bald": "botak", "curly": "keriting", "afro": "keriting", "ponytail": "kuncir", "bob": "bob"}
HAT = {"cap": "topi", "helmet": "helm", "conical": "caping", "beanie": "kupluk", "peci": "peci", "none": "tidak"}
TOP = {"shirt": "kemeja", "button_shirt": "kemeja", "tshirt": "kaos", "t-shirt": "kaos", "hoodie": "hoodie",
       "blazer": "blazer", "suit": "blazer", "sweater": "sweater", "jumper": "sweater", "scrubs": "scrubs",
       "vneck": "scrubs"}
AGE = {"old": "tua", "elderly": "tua", "senior": "tua"}
HAND_POSE = {"hip": "pinggang", "hands_on_hip": "pinggang", "down": "turun"}
SPECIES = {"cat": "kucing", "human": "manusia"}


FACING = {"camera": "kamera", "viewer": "kamera"}
SHOULDER = {"right": 1, "left": -1}             # over_shoulder: whose shoulder side, as seen from the camera


def _tr(table, v):
    if isinstance(v, list):
        return [_tr(table, x) for x in v]
    return table.get(v, v) if isinstance(v, str) else v


class Compiler:
    def __init__(self, style=None):
        self.notes, self.unknown = [], []
        self.style = style

    def keys(self, section, d, where):
        out = {}
        legacy = set(KEYS[section].values())
        for k, v in (d or {}).items():
            if k in KEYS[section]:
                out[KEYS[section][k]] = v
            else:
                if k not in legacy and not k.startswith("x_"):
                    self.unknown.append(f"{where}.{k}")
                out[k] = v
        return out

    # ------------------------------------------------------------------ sections
    def line(self, l, voices, narrator, i):
        if isinstance(l, str):
            l = {"text": l}
        spk = l.get("speaker")
        base = {k: v for k, v in l.items() if k not in ("speaker", "kind", "claims", "note", "audio", "words")}
        if spk:
            if spk not in voices:
                raise StoryError(f"narration line {l.get('id', i + 1)}: speaker '{spk}' has no entry in 'voices'")
            for k, v in voices[spk].items():
                base.setdefault(k, v)
        out = self.keys("line", base, f"narration[{i}]")
        out.setdefault("id", f"n{i + 1}")
        return out

    def look(self, lk, where):
        o = self.keys("look", lk, where)
        if "rambut" in o:
            o["rambut"] = [_tr(HAIR, o["rambut"][0]), *o["rambut"][1:]] if isinstance(o["rambut"], list) else _tr(HAIR, o["rambut"])
        if "topi" in o:
            o["topi"] = [_tr(HAT, o["topi"][0]), *o["topi"][1:]] if isinstance(o["topi"], list) else _tr(HAT, o["topi"])
        for k, t in (("atasan", TOP), ("umur", AGE), ("tangan", HAND_POSE)):
            if k in o:
                o[k] = _tr(t, o[k])
        return o

    def cast(self, cast, presets):
        out = {}
        for name, c in (cast or {}).items():
            c = dict(c or {})
            pre = c.pop("preset", None)
            if pre:
                if pre not in presets:
                    raise StoryError(f"cast '{name}': preset '{pre}' unknown. Available: {', '.join(sorted(presets))}")
                p = presets[pre]
                c["look"] = {**p.get("look", {}), **(c.get("look") or {})}
                if "height" in p:
                    c.setdefault("height", p["height"])
                self.notes.append(f"cast {name}: preset {pre}")
            o = self.keys("cast", c, f"cast.{name}")
            if "rupa" in o:
                o["rupa"] = self.look(o["rupa"], f"cast.{name}.look")
            if "jenis" in o:
                o["jenis"] = _tr(SPECIES, o["jenis"])
            if "hadap" in o:
                o["hadap"] = _tr(FACING, o["hadap"])
            out[name] = o
        return out

    def setting(self, s):
        o = self.keys("setting", s, "setting")
        o["waktu"] = _tr(TIME, o.get("waktu", "siang"))
        o["cuaca"] = _tr(WEATHER, o.get("cuaca", "cerah"))
        if "cahaya" in o:
            o["cahaya"] = _tr(LIGHTING, o["cahaya"])
        opts = o.pop("options", None) or {}
        o.update(opts)
        props = []
        for i, p in enumerate(o.get("properti", []) or []):
            q = self.keys("prop", p, f"setting.props[{i}]")
            q["jenis"] = _tr(PROP, q.get("jenis"))
            props.append(q)
        if props or "properti" in o:
            o["properti"] = props
        return o

    STUDIO_ONLY = {"shot": ("objective", "note", "id"), "action": ("id", "critical", "note")}   # studio metadata, not engine input

    def shot(self, s, i):
        s = {k: v for k, v in (s or {}).items() if k not in self.STUDIO_ONLY["shot"]}
        o = self.keys("shot", s, f"shots[{i}]")
        if "kamera" in o:
            o["kamera"] = _tr(CAMERA, o["kamera"])
        if "gerak" in o:
            o["gerak"] = _tr(MOVE, o["gerak"])
        if "arah" in o:
            o["arah"] = _tr(DIRECTION, o["arah"])
        if "bahu" in o:
            o["bahu"] = _tr(SHOULDER, o["bahu"])
            if not isinstance(o["bahu"], (int, float)):
                raise StoryError(f"shots[{i}].shoulder must be left or right (got {o['bahu']!r})")
        return o

    def action(self, a, i):
        a = {k: v for k, v in (a or {}).items() if k not in self.STUDIO_ONLY["action"]}
        o = self.keys("action", a, f"actions[{i}]")
        do = o.get("lakukan")
        o["lakukan"] = _tr(DO, do)
        if "ekspresi" in o:
            o["ekspresi"] = _tr(TALK_MOOD, o["ekspresi"])
        if "lalu" in o:
            o["lalu"] = _tr(DO, o["lalu"])
        if "benda" in o:
            o["benda"] = _tr(OBJECT, o["benda"])
        for k in ("tangan", "tangan_ke"):
            if k in o:
                o[k] = _tr(HAND, o[k])
        if "arah" in o:
            o["arah"] = _tr(DIRECTION, o["arah"])
        if "hadap" in o:
            o["hadap"] = _tr(FACING, o["hadap"])
        return o

    # ------------------------------------------------------------------ whole document
    def compile(self, prod, presets=None):
        if prod.get("schema") != SCHEMA:
            raise StoryError(f"production.yaml: schema must be '{SCHEMA}' (got {prod.get('schema')!r})")
        presets = presets or {}
        nar = prod.get("narrator") or {}
        story = {"judul": prod.get("title", "Untitled"),
                 "suara": nar.get("voice", "en-US-AndrewNeural")}
        for k_en, k_id in (("rate", "kecepatan"), ("pitch", "nada"), ("pause", "jeda")):
            if k_en in nar:
                story[k_id] = nar[k_en]
        voices = prod.get("voices") or {}
        story["narasi"] = [self.line(l, voices, nar, i) for i, l in enumerate(prod.get("narration") or [])]
        if "setting" in prod:
            story["latar"] = self.setting(prod["setting"])
        cast = prod.get("cast") or {}
        # character proportions: cast look > production `character_proportions` > style default (Style 01: slim);
        # 'chibi' = the legacy v1.1 look
        prop = prod.get("character_proportions") or (self.style.manifest.get("character_proportions") if self.style else None)
        if prop:
            cast = {n: {**(c or {}), "look": {"proportions": prop, **((c or {}).get("look") or {})}}
                    for n, c in cast.items()}
        # limb construction: cast look > production `character_limbs` > style default (Style 01: stick); sleeve = legacy
        limbs = prod.get("character_limbs") or (self.style.manifest.get("character_limbs") if self.style else None)
        if limbs:
            cast = {n: {**(c or {}), "look": {"limbs": limbs, **((c or {}).get("look") or {})}}
                    for n, c in cast.items()}
        story["tokoh"] = self.cast(cast, presets)
        story["shot"] = [self.shot(s, i) for i, s in enumerate(prod.get("shots") or [])]
        story["aksi"] = [self.action(a, i) for i, a in enumerate(prod.get("actions") or [])]
        if "music" in prod:
            m = prod["music"]
            m = {"mood": m} if isinstance(m, str) else m
            story["musik"] = self.keys("music", m, "music")
            story["musik"]["suasana"] = _tr(MUSIC, story["musik"].get("suasana", "haru"))
        if "ambience" in prod:
            story["suara_latar"] = _tr(AMBIENCE, prod["ambience"] or [])
        if "sfx" in prod:
            story["efek_suara"] = []
            for i, e in enumerate(prod["sfx"] or []):
                q = self.keys("sfx", e, f"sfx[{i}]")
                q["jenis"] = _tr(SFX, q.get("jenis"))
                story["efek_suara"].append(q)
        if "auto_sfx" in prod:
            story["efek_otomatis"] = prod["auto_sfx"]
        if "subtitles" in prod:
            story["subtitle"] = prod["subtitles"] if prod["subtitles"] is False else self.keys("subtitles", prod["subtitles"], "subtitles")
        if "grade" in prod:
            story["warna"] = self.keys("grade", prod["grade"], "grade")
        for k_en, k_id in (("camera_solver", "solver_kamera"), ("camera_composition", "komposisi_kamera"),
                           ("platform", "platform")):                 # platform safe areas (platforms/<id>.yaml)
            if k_en in prod:
                story[k_id] = prod[k_en]
            elif self.style and k_en in self.style.manifest:     # style default (Style 01: composition 'balanced')
                story[k_id] = self.style.manifest[k_en]
        known_top = set(KEYS["top"]) | {"schema", "narrator", "voices", "style", "content_type", "language",
                                        "logline", "notes", "brief", "sources", "target_duration_s",
                                        "creative_profile", "audience", "hook", "beats", "character_proportions", "character_limbs",
                                        "platform"}
        self.unknown += [f"(top).{k}" for k in prod if k not in known_top]
        return story


def source_hash(pr):
    h = hashlib.sha256(pr.production_file.read_bytes())
    from ..registry import styles as S
    st = S.get(pr.style)
    pf = st.dir / "characters" / "presets.yaml"
    if pf.exists():
        h.update(pf.read_bytes())
    h.update(SCHEMA.encode())
    h.update(json.dumps([KEYS, DO, CAMERA, OBJECT, PROP, HAIR, TOP], sort_keys=True).encode())   # translation tables
    return h.hexdigest()[:16]


HEADER = ("# GENERATED by `python -m studio tools run story.compile` from production.yaml -- do not edit by hand.\n"
          "# source_hash: {h}\n")       # no timestamp: identical production -> identical bytes -> same build id


def compile_project(pr):
    from ..registry import styles as S
    prod = pr.production()
    if prod is None:
        raise StoryError(f"{pr.id}: no production.yaml")
    st = S.get(prod.get("style", pr.style))
    if not st.available:
        raise StoryError(f"style '{st.id}' is {st.status}: {st.reason}")
    c = Compiler(st)
    story = c.compile(prod, st.character_presets())
    h = source_hash(pr)
    text = HEADER.format(h=h) + yaml.safe_dump(story, sort_keys=False, allow_unicode=True, width=120)
    if not pr.story_file.exists() or pr.story_file.read_text() != text:   # unchanged -> untouched (story_hash stable)
        pr.story_file.write_text(text)
    return story, c


def compiled_hash(pr):
    if not pr.story_file.exists():
        return None
    first = pr.story_file.read_text().splitlines()[:2]
    for l in first:
        if "source_hash:" in l:
            return l.split("source_hash:")[1].split()[0]
    return "HANDWRITTEN"


def compile_if_stale(pr):
    have = compiled_hash(pr)
    if have == "HANDWRITTEN":
        raise StoryError(f"{pr.id}: story.yaml was edited by hand but production.yaml exists. Move edits into "
                         f"production.yaml (or delete production.yaml to use the hand-written story).")
    if have != source_hash(pr):
        compile_project(pr)
        return True
    return False
