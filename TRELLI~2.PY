"""
Trellis 2 - Inner Shell Remover V2 (visibility-based)
=====================================================
V1 failed because it kept everything CONNECTED to the outer shell - but Trellis
bridges the inner shell to the outer shell through its default holes, so the
whole thing is one connected piece and nothing got deleted.

V2 ignores connectivity entirely. It tests each face's actual VISIBILITY:
rays are cast in many directions from each face center. If at least one ray
escapes to open space, the face is on the outside -> KEEP. If every ray hits
other geometry, the face is buried inside the mesh -> DELETE.

This kills the inner shell even when it is welded to the outer skin, and it
doesn't care which way normals point.

USAGE
-----
1. Back up your mesh (destructive!).
2. Select the mesh object in Object Mode.
3. Scripting tab -> Text -> Open -> this file -> Run Script.
   (Open the file - do NOT copy/paste from chat, that adds a bad title line.)
4. Watch progress in the console (Window -> Toggle System Console).

NOTE: On large meshes (500k+ faces) this takes a few minutes. Let it finish.

TUNING
------
RAY_DIRECTIONS : more rays = fewer false deletions in deep crevices, slower.
KEEP_THRESHOLD : how many rays must escape for a face to be kept (default 1).
"""

import bpy
import bmesh
import math
import time
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# ------------------------- settings -------------------------
NUM_RAYS = 26          # directions sampled on a sphere per face
KEEP_THRESHOLD = 1     # faces with >= this many escaping rays are kept
EPS = 1e-4             # offset so rays don't hit their own face
DO_CLEANUP = True      # stray-edge snip, delete loose, fix normals afterwards
FILL_HOLES = False     # fill holes after deletion (off by default: Trellis
                       # holes bridge inner+outer walls; filling can look odd)
# ------------------------------------------------------------


def _sphere_directions(n):
    """Evenly distributed directions on a sphere (Fibonacci spiral)."""
    dirs = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        y = 1.0 - (i / float(n - 1)) * 2.0
        radius = math.sqrt(max(0.0, 1.0 - y * y))
        theta = golden * i
        dirs.append(Vector((math.cos(theta) * radius, y, math.sin(theta) * radius)))
    return dirs


def remove_enclosed_faces(obj):
    t0 = time.time()

    if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='DESELECT')
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.ensure_lookup_table()

    n_faces = len(bm.faces)
    print(f"[V2] {obj.name}: {n_faces} faces. Building BVH...")

    verts_co = [v.co.copy() for v in bm.verts]
    faces_idx = [[v.index for v in f.verts] for f in bm.faces]
    tree = BVHTree.FromPolygons(verts_co, faces_idx)

    directions = _sphere_directions(NUM_RAYS)

    print(f"[V2] Casting {NUM_RAYS} rays per face...")
    kill = []
    report_step = max(1, n_faces // 20)

    for fi, f in enumerate(bm.faces):
        center = f.calc_center_median()
        escapes = 0
        for d in directions:
            origin = center + d * EPS
            loc, _, _, _ = tree.ray_cast(origin, d)
            if loc is None:
                escapes += 1
                if escapes >= KEEP_THRESHOLD:
                    break
        if escapes < KEEP_THRESHOLD:
            kill.append(f)

        if fi % report_step == 0:
            pct = 100.0 * fi / n_faces
            print(f"[V2]   {pct:5.1f}%  ({fi}/{n_faces})  buried so far: {len(kill)}")

    print(f"[V2] Deleting {len(kill)} buried faces ({100.0*len(kill)/max(1,n_faces):.1f}% of mesh)...")
    bmesh.ops.delete(bm, geom=kill, context='FACES')

    if DO_CLEANUP:
        # Snip stray edges/verts left behind
        for _ in range(2):
            bm.edges.ensure_lookup_table()
            bm.verts.ensure_lookup_table()
            stray_e = [e for e in bm.edges if len(e.link_faces) == 0]
            if stray_e:
                bmesh.ops.delete(bm, geom=stray_e, context='EDGES')
            stray_v = [v for v in bm.verts if len(v.link_faces) == 0]
            if stray_v:
                bmesh.ops.delete(bm, geom=stray_v, context='VERTS')

    bmesh.update_edit_mesh(obj.data)

    if DO_CLEANUP:
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.delete_loose()
        if FILL_HOLES:
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.fill_holes(sides=100)
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.normals_make_consistent(inside=False)

    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"[V2] Done in {time.time() - t0:.1f}s. "
          f"Faces: {n_faces} -> {len(obj.data.polygons)}")


if __name__ == "__main__":
    target = bpy.context.active_object
    if target is None or target.type != 'MESH':
        raise RuntimeError("Select a MESH object before running this script.")
    remove_enclosed_faces(target)
