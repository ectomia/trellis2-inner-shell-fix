"""
Trellis 2 - Inner Shell Remover / Mesh Healer
==============================================
Removes the duplicate INNER SHELL ("internal hulling") that Trellis 2 / pixal3d
bakes into meshes via its UDF + dual-contouring remesh step.

The core Trellis python files (cumesh_Check.py, remeshing_check.py) do NOT have a
flag that stops the inner shell - the double wall is inherent to the narrow-band
dual contouring. So this filters it out AFTER generation, on the Blender side.

HOW IT WORKS
------------
PASS 1  Ray-cast each face outward. Faces whose ray escapes to open sky are 100%
        outer shell -> seed them. Also seed the extreme X/Y/Z bounds. Then
        select-linked to grab everything connected to the outer shell, invert,
        and delete the rest (the phantom inner wall). This protects backpacks,
        armpits, deep crevices, etc. because they stay connected to the outer shell.
PASS 2  Snip stray edges/verts left behind.
PASS 3  Merge doubles, delete interior faces, fill holes (full heal).
PASS 4  Delete loose, dissolve degenerate micro-faces, force normals outward.

USAGE
-----
1. Open your Trellis mesh in Blender (5.x).
2. Select the mesh object.
3. Blender -> Scripting tab -> Open this file -> Run Script.
   (Or paste into the text editor and press Run.)

Adapted from the community fix in microsoft/TRELLIS.2 issue #140.
Back up your mesh first - PASS 3/4 are destructive.
"""

import bpy
import bmesh
from mathutils.bvhtree import BVHTree


class GeometryAlgorithm:
    """Mathematical targeted healing of AI mesh anomalies."""

    @staticmethod
    def heal_geometry(obj):
        if bpy.context.active_object and bpy.context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        bpy.ops.object.select_all(action='DESELECT')
        obj.hide_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj

        # 1. Apply Transforms (Crucial for Mixamo auto-rigger)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bpy.ops.mesh.customdata_custom_splitnormals_clear()

        bpy.ops.object.mode_set(mode='EDIT')

        # ==========================================
        # --- PASS 1: LINE-OF-SIGHT SEED & SPREAD ---
        # ==========================================
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()

        # Deselect everything to prepare for seeding
        for f in bm.faces:
            f.select = False

        verts_co = [v.co for v in bm.verts]
        faces_indices = [[v.index for v in f.verts] for f in bm.faces]
        tree = BVHTree.FromPolygons(verts_co, faces_indices)

        seed_count = 0

        # 1. Raycast Seed: If a face's normal points at open sky, it's 100% outer shell.
        for f in bm.faces:
            # Nudge the origin slightly to prevent hitting the face itself
            origin = f.calc_center_median() + (f.normal * 0.0001)
            loc, _, _, _ = tree.ray_cast(origin, f.normal)

            if loc is None:
                f.select = True
                seed_count += 1

        # 2. Extreme Bounds Seed: guarantees we find the outer limits of the mesh
        if bm.verts:
            extremes = [
                min(bm.verts, key=lambda v: v.co.z), max(bm.verts, key=lambda v: v.co.z),
                min(bm.verts, key=lambda v: v.co.x), max(bm.verts, key=lambda v: v.co.x),
                min(bm.verts, key=lambda v: v.co.y), max(bm.verts, key=lambda v: v.co.y)
            ]
            for v in extremes:
                for f in v.link_faces:
                    if not f.select:
                        f.select = True
                        seed_count += 1

        bmesh.update_edit_mesh(obj.data)

        if seed_count > 0:
            # 3. The Spread: select everything connected to the outer-shell seeds.
            # Protects backpacks, deep armpits, and tight crevices.
            bpy.ops.mesh.select_linked()

            # 4. The Purge: delete everything detached/inside (the phantom inner wall)
            bpy.ops.mesh.select_all(action='INVERT')
            bpy.ops.mesh.delete(type='FACE')

        # ==========================================
        # --- PASS 2: SURGICAL STRAY EDGE SNIP ---
        # ==========================================
        bm = bmesh.from_edit_mesh(obj.data)
        for _ in range(2):
            bm.edges.ensure_lookup_table()
            bm.verts.ensure_lookup_table()

            stray_edges = [e for e in bm.edges if len(e.link_faces) == 0]
            if stray_edges:
                bmesh.ops.delete(bm, geom=stray_edges, context='EDGES')

            stray_verts = [v for v in bm.verts if len(v.link_faces) == 0]
            if stray_verts:
                bmesh.ops.delete(bm, geom=stray_verts, context='VERTS')

        bmesh.update_edit_mesh(obj.data)

        # ==========================================
        # --- PASS 3: SAFE MACRO GEOMETRY HEALING ---
        # ==========================================
        for _ in range(3):
            bpy.ops.mesh.select_all(action='SELECT')

            # Inner shell is gone, so it's now safe to merge without walls pinching.
            bpy.ops.mesh.remove_doubles(threshold=0.0005)

            # Blender's native interior-face selector handles remaining micro-webbing
            bpy.ops.mesh.select_all(action='DESELECT')
            bpy.ops.mesh.select_interior_faces()
            bpy.ops.mesh.delete(type='FACE')

            # Bridge any holes shut left by the purge
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.fill_holes(sides=100)

        # ==========================================
        # --- PASS 4: DEGENERATE FACE CLEANUP ---
        # ==========================================
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.delete_loose()

        # Eliminate the micro-faces AI tools generate
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.dissolve_degenerate(threshold=0.002)

        # Force all normals outward
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.normals_make_consistent(inside=False)

        # ==========================================
        # --- CLEANUP ---
        # ==========================================
        try:
            bpy.ops.object.mode_set(mode='SCULPT')
            bpy.ops.paint.mask_clear()
        except Exception:
            pass

        bpy.ops.object.mode_set(mode='OBJECT')


# ---- Entry point: heal the currently selected mesh object ----
if __name__ == "__main__":
    target = bpy.context.active_object
    if target is None or target.type != 'MESH':
        raise RuntimeError("Select a MESH object before running this script.")
    GeometryAlgorithm.heal_geometry(target)
    print(f"[Trellis heal] Done. Inner shell removed from '{target.name}'.")
