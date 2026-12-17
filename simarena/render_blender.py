"""Render a simulated episode with Blender (Cycles).

Standalone on purpose: it imports nothing from this package, so it runs both as
    python simarena/render_blender.py -- bundle.json frames_dir [options]
(with the `bpy` wheel) and as
    blender -b -P simarena/render_blender.py -- bundle.json frames_dir [options]

2D sim (x, y) maps to Blender (x, 0, z); the camera sits on -Y looking at +Y.
Three styles share the scene set-up: "race" (obstacle course), "ring" (elimination
ring) and "territory" (flag tiles that change owner).
"""
import argparse
import json
import math
import os
import sys
import time

import bpy  # must come first: the bpy wheel provides bmesh and mathutils
import bmesh
from mathutils import Vector

DEPTH = 0.62          # obstacle thickness along the view axis
BOARD_Y = 0.36        # back board plane

COLORS = {  # colour, metallic, roughness, emission strength
    "peg": ((1.0, 0.70, 0.08), 0.0, 0.3, 0.55),
    "bumper": ((1.0, 0.10, 0.38), 0.0, 0.25, 0.6),
    "plank": ((0.05, 0.62, 1.0), 0.0, 0.35, 0.6),
    "ramp": ((0.10, 1.0, 0.45), 0.0, 0.35, 0.5),
    "funnel": ((0.55, 0.22, 1.0), 0.0, 0.35, 0.7),
    "spinner": ((1.0, 0.33, 0.04), 0.0, 0.3, 0.6),
    "wall": ((0.010, 0.013, 0.034), 0.0, 0.45, 0.0),
    "gate": ((1.0, 0.05, 0.05), 0.0, 0.3, 0.9),
    "ring": ((0.10, 0.85, 1.0), 0.0, 0.3, 1.1),
    "ball": ((1.0, 1.0, 1.0), 0.0, 0.25, 1.6),
}
BOARD = {"a": (0.0024, 0.0032, 0.0135), "b": (0.0036, 0.0050, 0.0200), "emit": 1.6}


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("bundle")
    p.add_argument("out_dir")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--end", type=int, default=-1)
    p.add_argument("--frames", default="", help="comma-separated explicit frame list")
    p.add_argument("--fast", action="store_true", help="cheaper light paths and denoiser, for previews")
    return p.parse_args(argv)


def principled(name, color, metallic=0.0, roughness=0.4, emission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    if emission:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emission
    return mat


def flag_material(name, image_path, inv_size, emission=0.18, coat=1.0, roughness=0.3):
    """An image projected flat along the view axis: u = x * inv_size + 0.5, v = z * inv_size + 0.5
    in object space. Used for marbles (inv_size = 1 / diameter) and tiles (unit cubes, 1)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    mx = nt.nodes.new("ShaderNodeMath")
    mz = nt.nodes.new("ShaderNodeMath")
    for m, src in ((mx, "X"), (mz, "Z")):
        m.operation = "MULTIPLY_ADD"
        m.inputs[1].default_value = inv_size
        m.inputs[2].default_value = 0.5
        nt.links.new(sep.outputs[src], m.inputs[0])
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(image_path, check_existing=True)
    img.extension = "EXTEND"
    nt.links.new(coord.outputs["Object"], sep.inputs[0])
    nt.links.new(mx.outputs[0], comb.inputs["X"])
    nt.links.new(mz.outputs[0], comb.inputs["Y"])
    nt.links.new(comb.outputs[0], img.inputs["Vector"])
    nt.links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(img.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = emission
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.06
    return mat


def mesh_from_bm(name, build, smooth=False):
    bm = bmesh.new()
    build(bm)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    return me


def add_obj(name, mesh, mat, loc, rot=(0, 0, 0), scale=(1, 1, 1), parent=None):
    ob = bpy.data.objects.new(name, mesh)
    ob.location, ob.rotation_euler, ob.scale = loc, rot, scale
    if mat is not None:
        if not ob.data.materials:
            ob.data.materials.append(mat)
        ob.material_slots[0].link = "OBJECT"
        ob.material_slots[0].material = mat
    if parent is not None:
        ob.parent = parent
    bpy.context.scene.collection.objects.link(ob)
    return ob


class Kit:
    """Shared meshes, materials and small builders for one scene."""

    def __init__(self, scene, cam, marble_r, theme):
        self.scene, self.cam = scene, cam
        self.cyl = mesh_from_bm("cyl", lambda bm: bmesh.ops.create_cone(
            bm, cap_ends=True, segments=40, radius1=1, radius2=1, depth=1))
        for p in self.cyl.polygons:  # smooth sides, flat caps
            p.use_smooth = len(p.vertices) == 4
        self.cube = mesh_from_bm("cube", lambda bm: bmesh.ops.create_cube(bm, size=1))
        self.sphere = mesh_from_bm("sphere", lambda bm: bmesh.ops.create_uvsphere(
            bm, u_segments=48, v_segments=24, radius=marble_r), smooth=True)
        colors = dict(COLORS)
        for k, v in (theme.get("colors") or {}).items():
            colors[k] = (tuple(v[0]), v[1], v[2], v[3])
        self.mats = {k: principled(k, c, m, ro, e) for k, (c, m, ro, e) in colors.items()}

    def disc(self, x, z, rad, mat, parent=None, depth=DEPTH):
        return add_obj("disc", self.cyl, mat, (x, 0, z), (math.pi / 2, 0, 0), (rad, rad, depth), parent)

    def bar(self, ax, az, bx, bz, rad, mat, parent=None):
        length = math.hypot(bx - ax, bz - az)
        ang = math.atan2(bz - az, bx - ax)
        add_obj("bar", self.cube, mat, ((ax + bx) / 2, 0, (az + bz) / 2), (0, -ang, 0),
                (length, DEPTH, 2 * rad), parent)
        self.disc(ax, az, rad, mat, parent)
        self.disc(bx, bz, rad, mat, parent)

    def empty(self, name, loc):
        hub = bpy.data.objects.new(name, None)
        hub.location = loc
        self.scene.collection.objects.link(hub)
        return hub


def setup(bundle, args, marble_r):
    """Render settings, lights, camera, back board and flag marbles. Returns (kit, marbles)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    view, theme = bundle["view"], bundle.get("theme") or {}
    try:
        import addon_utils
        addon_utils.enable("cycles")
    except Exception:
        pass
    scene.render.engine = "CYCLES"
    cy = scene.cycles
    cy.device = "GPU" if os.environ.get("SIMARENA_GPU") else "CPU"
    cy.samples = args.samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.03
    cy.use_denoising = True
    cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 4, 2, 3
    if getattr(args, "fast", False):
        cy.use_adaptive_sampling = False
        cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces = 2, 1, 2
        try:
            cy.denoising_quality = "FAST"
        except (AttributeError, TypeError):
            pass
    cy.caustics_reflective = cy.caustics_refractive = False
    scene.render.use_persistent_data = True
    scene.render.resolution_x = int(round(1080 * args.scale))
    scene.render.resolution_y = int(round(1920 * args.scale))
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
    scene.view_settings.view_transform = "Standard"

    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.75, 0.8, 1.0, 1)
    bg.inputs["Strength"].default_value = 0.22
    scene.world = world

    def sun(name, direction, strength, angle_deg, shadow=True):
        light = bpy.data.lights.new(name, "SUN")
        light.energy, light.angle, light.use_shadow = strength, math.radians(angle_deg), shadow
        ob = bpy.data.objects.new(name, light)
        ob.rotation_euler = Vector(direction).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(ob)

    sun("Key", (0.22, 0.90, -0.34), 3.2, 3.0)
    sun("Fill", (-0.5, 0.8, 0.2), 0.6, 20.0, shadow=False)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = view["lens"]
    cam_data.clip_end = 200
    cam = bpy.data.objects.new("Cam", cam_data)
    cam.location = (0, -view["dist"], 0)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam

    kit = Kit(scene, cam, marble_r, theme)

    # back board: a subtle checker in world space, lit from within so shadows stay coloured
    bcol = {**BOARD, **(theme.get("board") or {})}
    board = principled("board", tuple(bcol["a"]), 0.0, 0.6)
    nt = board.node_tree
    tex = nt.nodes.new("ShaderNodeTexChecker")
    coord = nt.nodes.new("ShaderNodeNewGeometry")
    tex.inputs["Scale"].default_value = 1.0
    tex.inputs["Color1"].default_value = (*bcol["a"], 1)
    tex.inputs["Color2"].default_value = (*bcol["b"], 1)
    nt.links.new(coord.outputs["Position"], tex.inputs["Vector"])
    bb = nt.nodes["Principled BSDF"]
    nt.links.new(tex.outputs["Color"], bb.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bb.inputs["Emission Color"])
    bb.inputs["Emission Strength"].default_value = bcol["emit"]
    bb.inputs["Specular IOR Level"].default_value = 0.08
    lo, hi = bundle.get("board_span", (-260.0, 60.0))
    add_obj("board", kit.cube, board, (0, BOARD_Y + 0.5, (lo + hi) / 2), scale=(200, 1, hi - lo))

    marbles = []
    for ent in bundle["entrants"]:
        mat = flag_material("marble_" + ent["code"], ent["flag_1x1"], 1 / (2 * marble_r))
        marbles.append(add_obj("marble_" + ent["code"], kit.sphere, mat, (0, 0, 0)))
    return kit, marbles


# --------------------------------------------------------------------------- race

def build_race(bundle, kit, marbles):
    course, sim, mats = bundle["course"], bundle["sim"], kit.mats
    hw, fps = course["half_w"], sim["fps"]
    top, floor = course["top_y"] + 14, course["floor_y"]
    for sx in (-1, 1):
        add_obj("wall", kit.cube, mats["wall"], (sx * (hw + 0.2), 0, (top + floor) / 2),
                scale=(0.4, DEPTH, top - floor))
    add_obj("floor", kit.cube, mats["wall"], (0, 0, floor - 0.2), scale=(hw * 2 + 0.8, DEPTH, 0.4))

    fin = principled("finish", (1, 1, 1), 0.0, 0.5)
    nt = fin.node_tree
    tex = nt.nodes.new("ShaderNodeTexChecker")
    coord = nt.nodes.new("ShaderNodeNewGeometry")
    shift = nt.nodes.new("ShaderNodeVectorMath")      # align squares to the strip
    shift.operation = "SUBTRACT"
    shift.inputs[1].default_value = (-hw, 0.0, course["finish_y"] - 0.52)
    nt.links.new(coord.outputs["Position"], shift.inputs[0])
    tex.inputs["Scale"].default_value = 1 / 0.26
    tex.inputs["Color1"].default_value = (0.95, 0.95, 0.95, 1)
    tex.inputs["Color2"].default_value = (0.01, 0.01, 0.01, 1)
    nt.links.new(shift.outputs[0], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Emission Color"])
    nt.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.25
    fin_ob = add_obj("finish", kit.cube, fin, (0, BOARD_Y - 0.01, course["finish_y"] - 0.26),
                     scale=(hw * 2, 0.02, 0.52))
    fin_ob.visible_shadow = False

    for s in course["statics"]:
        mat = mats[s["mat"]]
        if s["type"] == "circle":
            kit.disc(s["x"], s["y"], s["r"], mat)
        else:
            kit.bar(s["ax"], s["ay"], s["bx"], s["by"], s["r"], mat)

    spinners = []
    for sp in course["spinners"]:
        hub = kit.empty("spinner", (sp["x"], 0, sp["y"]))
        for k in range(2):
            a = k * math.pi / 2
            dx, dz = sp["arm"] * math.cos(a), sp["arm"] * math.sin(a)
            kit.bar(-dx, -dz, dx, dz, sp["r"], mats["spinner"], hub)
        kit.disc(0, 0, 0.16, mats["peg"], hub, DEPTH * 1.08)
        spinners.append(hub)

    gates = []     # two half bars that retract into the walls when opened
    for g in course.get("gates", []):
        halves = []
        for sx in (-1, 1):
            hub = kit.empty("gate", (0, 0, g["y"]))
            kit.bar(sx * hw, 0, sx * 0.02, 0, 0.07, mats["gate"], hub)
            halves.append((hub, sx))
        gates.append(halves)

    def update(f):
        for i, ob in enumerate(marbles):
            ob.location = (sim["x"][i][f], 0, sim["y"][i][f])
            ob.rotation_euler = (0, -sim["angle"][i][f], 0)
        for i, hub in enumerate(spinners):
            hub.rotation_euler = (0, -sim["spinner_angle"][i][f], 0)
        for halves, t_open in zip(gates, sim.get("gate_open_t", [])):
            k = 0.0 if t_open is None else max(0.0, min(1.0, (f / fps - t_open) / 0.2))
            for hub, sx in halves:
                hub.location.x = sx * hw * k
        kit.cam.location.z = bundle["cam"][f]

    return update, spinners, gates


# --------------------------------------------------------------------------- ring

def build_ring(bundle, kit, marbles):
    sim, mats = bundle["sim"], kit.mats
    R, n_seg = sim["ring_r"], sim["n_seg"]
    hub = kit.empty("ring", (0, 0, 0))
    step = 2 * math.pi / n_seg
    chord = 2 * R * math.sin(step / 2) * 1.04
    segs = []
    for i in range(n_seg):
        a = (i + 0.5) * step
        ob = add_obj("seg", kit.cube, mats["ring"], (R * math.cos(a), 0, R * math.sin(a)),
                     (0, -(a + math.pi / 2), 0), (chord, DEPTH, 0.13), hub)
        segs.append(ob)
    removed = sim["seg_removed_frame"]

    def update(f):
        hub.rotation_euler = (0, -sim["ring_angle"][f], 0)
        for ob, rf in zip(segs, removed):
            ob.hide_render = rf is not None and f >= rf
        for i, ob in enumerate(marbles):
            ob.location = (sim["x"][i][f], 0, sim["y"][i][f])
            ob.rotation_euler = (0, -sim["angle"][i][f], 0)
        kit.cam.location.z = bundle["cam"][f]

    return update


# --------------------------------------------------------------------------- territory

def build_territory(bundle, kit, marbles):
    sim, mats = bundle["sim"], kit.mats
    cols, rows, tile = sim["cols"], sim["rows"], sim["tile"]
    x0, y0 = sim["x0"], sim["y0"]          # centre of tile (0, 0); rows go down
    team_mats = [flag_material("tile_" + e["code"], e["flag_1x1"], 1.0, emission=0.10, coat=0.0,
                               roughness=0.55) for e in bundle["entrants"]]
    tiles = []
    for j in range(rows):
        for i in range(cols):
            ob = add_obj("tile", kit.cube, team_mats[sim["owner0"][j * cols + i]],
                         (x0 + i * tile, BOARD_Y - 0.07, y0 - j * tile),
                         scale=(tile * 0.93, 0.14, tile * 0.93))
            tiles.append(ob)
    w, h = cols * tile, rows * tile
    cx, cz = x0 + (cols - 1) * tile / 2, y0 - (rows - 1) * tile / 2
    for sx in (-1, 1):
        add_obj("wall", kit.cube, mats["wall"], (cx + sx * (w / 2 + 0.12), 0, cz), scale=(0.24, DEPTH, h + 0.48))
        add_obj("wall", kit.cube, mats["wall"], (cx, 0, cz + sx * (h / 2 + 0.12)), scale=(w + 0.48, DEPTH, 0.24))
    r = sim["marble_r"]
    for ob in marbles:                       # a white rim keeps each ball readable over its own flag
        add_obj("rim", kit.cyl, mats["ball"], (0, 0.05, 0), (math.pi / 2, 0, 0), (r * 1.32, r * 1.32, 0.04), ob)

    flips = sim["flips"]                     # [frame, tile index, new owner], sorted by frame
    state = {"i": 0, "owner": list(sim["owner0"]), "last": [-99] * len(tiles)}

    def update(f):
        if state["i"] and flips[state["i"] - 1][0] > f:      # rewinding: start over
            state.update(i=0, owner=list(sim["owner0"]), last=[-99] * len(tiles))
        while state["i"] < len(flips) and flips[state["i"]][0] <= f:
            fr, idx, team = flips[state["i"]]
            state["owner"][idx], state["last"][idx] = team, fr
            state["i"] += 1
        for idx, ob in enumerate(tiles):
            ob.material_slots[0].material = team_mats[state["owner"][idx]]
            pop = max(0.0, 1 - (f - state["last"][idx]) / 6.0)      # a flipped tile pops forward
            ob.location.y = BOARD_Y - 0.07 - 0.16 * pop
        for i, ob in enumerate(marbles):
            ob.location = (sim["x"][i][f], -0.05, sim["y"][i][f])
        kit.cam.location.z = bundle["cam"][f]

    return update


# --------------------------------------------------------------------------- entry points

def build(bundle, args):
    """Build the scene for any style. Returns (scene, update) where update(frame) poses it."""
    style = bundle.get("style", "race")
    r = bundle["course"]["marble_r"] if style == "race" else bundle["sim"]["marble_r"]
    kit, marbles = setup(bundle, args, r)
    if style == "ring":
        update = build_ring(bundle, kit, marbles)
    elif style == "territory":
        update = build_territory(bundle, kit, marbles)
    else:
        update, _, _ = build_race(bundle, kit, marbles)
    return kit.scene, update


def build_scene(bundle, args):
    """Race-style scene for the still-image tools: returns (scene, cam, marbles, spinners, gates)."""
    kit, marbles = setup(bundle, args, bundle["course"]["marble_r"])
    bundle.setdefault("sim", {"fps": 30})
    _, spinners, gates = build_race(bundle, kit, marbles)
    return kit.scene, kit.cam, marbles, spinners, gates


def main():
    args = parse_args()
    with open(args.bundle) as f:
        bundle = json.load(f)
    os.makedirs(args.out_dir, exist_ok=True)
    scene, update = build(bundle, args)

    if args.frames:
        frames = sorted(int(x) for x in args.frames.split(","))
    else:
        end = bundle["n_video_frames"] if args.end < 0 else min(args.end, bundle["n_video_frames"])
        frames = list(range(args.start, end))
    t0, done = time.time(), 0
    for f in frames:
        path = os.path.join(args.out_dir, f"f{f:05d}.png")
        if os.path.exists(path):
            continue
        update(f)
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        done += 1
        if done % 10 == 0 or done == 1:
            per = (time.time() - t0) / done
            print(f"PROGRESS frame {f} ({done} rendered, {per:.1f}s/frame)", flush=True)
    print(f"RENDER_DONE {done} frames in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
