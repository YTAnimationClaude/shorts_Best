"""Render a simulated race with Blender (Cycles).

Standalone on purpose: it imports nothing from this package, so it runs both as
    python simarena/render_blender.py -- bundle.json frames_dir [options]
(with the `bpy` wheel) and as
    blender -b -P simarena/render_blender.py -- bundle.json frames_dir [options]

2D sim (x, y) maps to Blender (x, 0, z); the camera sits on -Y looking at +Y.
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
}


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


def build_scene(bundle, args):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    course, view = bundle["course"], bundle["view"]
    hw, r = course["half_w"], course["marble_r"]

    # ---- render settings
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

    # ---- world and lights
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

    # ---- camera
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = view["lens"]
    cam_data.clip_end = 200
    cam = bpy.data.objects.new("Cam", cam_data)
    cam.location = (0, -view["dist"], 0)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # ---- shared meshes
    cyl = mesh_from_bm("cyl", lambda bm: bmesh.ops.create_cone(
        bm, cap_ends=True, segments=40, radius1=1, radius2=1, depth=1), smooth=False)
    for p in cyl.polygons:  # smooth sides, flat caps
        p.use_smooth = len(p.vertices) == 4
    cube = mesh_from_bm("cube", lambda bm: bmesh.ops.create_cube(bm, size=1))
    sphere = mesh_from_bm("sphere", lambda bm: bmesh.ops.create_uvsphere(
        bm, u_segments=48, v_segments=24, radius=r), smooth=True)
    mats = {k: principled(k, c, m, ro, e) for k, (c, m, ro, e) in COLORS.items()}
    lay_y = math.pi / 2  # rotate a Z-axis cylinder to lie along the view axis

    def disc(x, z, rad, mat, parent=None, depth=DEPTH):
        return add_obj("disc", cyl, mat, (x, 0, z), (lay_y, 0, 0), (rad, rad, depth), parent)

    def bar(ax, az, bx, bz, rad, mat, parent=None):
        length = math.hypot(bx - ax, bz - az)
        ang = math.atan2(bz - az, bx - ax)
        add_obj("bar", cube, mat, ((ax + bx) / 2, 0, (az + bz) / 2), (0, -ang, 0),
                (length, DEPTH, 2 * rad), parent)
        disc(ax, az, rad, mat, parent)
        disc(bx, bz, rad, mat, parent)

    # ---- board, walls, floor, finish line
    top, floor = course["top_y"] + 14, course["floor_y"]
    board = principled("board", (0.004, 0.005, 0.016), 0.0, 0.6)
    nt = board.node_tree
    tex = nt.nodes.new("ShaderNodeTexChecker")
    coord = nt.nodes.new("ShaderNodeNewGeometry")     # world position: 1-unit squares
    tex.inputs["Scale"].default_value = 1.0
    tex.inputs["Color1"].default_value = (0.0024, 0.0032, 0.0135, 1)
    tex.inputs["Color2"].default_value = (0.0036, 0.0050, 0.0200, 1)
    nt.links.new(coord.outputs["Position"], tex.inputs["Vector"])
    bb = nt.nodes["Principled BSDF"]
    nt.links.new(tex.outputs["Color"], bb.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bb.inputs["Emission Color"])
    bb.inputs["Emission Strength"].default_value = 1.6   # keeps shadows navy instead of black
    bb.inputs["Specular IOR Level"].default_value = 0.08  # no grey sheen from the sky
    add_obj("board", cube, board, (0, BOARD_Y + 0.5, (top + floor) / 2 - 4),
            scale=(hw * 2 + 30, 1, top - floor + 30))
    for sx in (-1, 1):
        add_obj("wall", cube, mats["wall"], (sx * (hw + 0.2), 0, (top + floor) / 2),
                scale=(0.4, DEPTH, top - floor))
    add_obj("floor", cube, mats["wall"], (0, 0, floor - 0.2), scale=(hw * 2 + 0.8, DEPTH, 0.4))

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
    fin_ob = add_obj("finish", cube, fin, (0, BOARD_Y - 0.01, course["finish_y"] - 0.26),
                     scale=(hw * 2, 0.02, 0.52))
    fin_ob.visible_shadow = False

    # ---- static obstacles
    for s in course["statics"]:
        mat = mats[s["mat"]]
        if s["type"] == "circle":
            disc(s["x"], s["y"], s["r"], mat)
        else:
            bar(s["ax"], s["ay"], s["bx"], s["by"], s["r"], mat)

    # ---- spinners (parented to an empty that rotates)
    spinners = []
    for sp in course["spinners"]:
        hub = bpy.data.objects.new("spinner", None)
        hub.location = (sp["x"], 0, sp["y"])
        scene.collection.objects.link(hub)
        for k in range(2):
            a = k * math.pi / 2
            dx, dz = sp["arm"] * math.cos(a), sp["arm"] * math.sin(a)
            bar(-dx, -dz, dx, dz, sp["r"], mats["spinner"], hub)
        disc(0, 0, 0.16, mats["peg"], hub, DEPTH * 1.08)
        spinners.append(hub)

    # ---- checkpoint gates: two half bars that retract into the walls when opened
    gates = []
    for g in course.get("gates", []):
        halves = []
        for sx in (-1, 1):
            hub = bpy.data.objects.new("gate", None)
            hub.location = (0, 0, g["y"])
            scene.collection.objects.link(hub)
            bar(sx * hw, 0, sx * 0.02, 0, 0.07, mats["gate"], hub)
            halves.append((hub, sx))
        gates.append(halves)

    # ---- marbles: the flag is projected flat onto the camera-facing side
    marbles = []
    for ent in bundle["entrants"]:
        mat = bpy.data.materials.new("marble_" + ent["code"])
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
            m.inputs[1].default_value = 1 / (2 * r)
            m.inputs[2].default_value = 0.5
            nt.links.new(sep.outputs[src], m.inputs[0])
        img = nt.nodes.new("ShaderNodeTexImage")
        img.image = bpy.data.images.load(ent["flag_1x1"])
        img.extension = "EXTEND"
        nt.links.new(coord.outputs["Object"], sep.inputs[0])
        nt.links.new(mx.outputs[0], comb.inputs["X"])
        nt.links.new(mz.outputs[0], comb.inputs["Y"])
        nt.links.new(comb.outputs[0], img.inputs["Vector"])
        nt.links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(img.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.18
        bsdf.inputs["Roughness"].default_value = 0.3
        bsdf.inputs["Coat Weight"].default_value = 1.0
        bsdf.inputs["Coat Roughness"].default_value = 0.06
        marbles.append(add_obj("marble_" + ent["code"], sphere, mat, (0, 0, 0)))

    return scene, cam, marbles, spinners, gates


def main():
    args = parse_args()
    with open(args.bundle) as f:
        bundle = json.load(f)
    sim = bundle["sim"]
    os.makedirs(args.out_dir, exist_ok=True)
    scene, cam, marbles, spinners, gates = build_scene(bundle, args)
    hw, fps = bundle["course"]["half_w"], sim["fps"]

    if args.frames:
        frames = [int(x) for x in args.frames.split(",")]
    else:
        end = bundle["n_video_frames"] if args.end < 0 else min(args.end, bundle["n_video_frames"])
        frames = list(range(args.start, end))
    t0, done = time.time(), 0
    for f in frames:
        path = os.path.join(args.out_dir, f"f{f:05d}.png")
        if os.path.exists(path):
            continue
        for i, ob in enumerate(marbles):
            ob.location = (sim["x"][i][f], 0, sim["y"][i][f])
            ob.rotation_euler = (0, -sim["angle"][i][f], 0)
        for i, hub in enumerate(spinners):
            hub.rotation_euler = (0, -sim["spinner_angle"][i][f], 0)
        for halves, t_open in zip(gates, sim.get("gate_open_t", [])):
            k = 0.0 if t_open is None else max(0.0, min(1.0, (f / fps - t_open) / 0.2))
            for hub, sx in halves:
                hub.location.x = sx * hw * k
        cam.location.z = bundle["cam"][f]
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        done += 1
        if done % 10 == 0 or done == 1:
            per = (time.time() - t0) / done
            print(f"PROGRESS frame {f} ({done} rendered, {per:.1f}s/frame)", flush=True)
    print(f"RENDER_DONE {done} frames in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
