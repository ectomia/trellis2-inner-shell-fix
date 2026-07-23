# Trellis 2 Inner Shell Fix

Blender scripts that remove the duplicate **inner mesh shell** ("internal hulling" / "double-wall") that Trellis 2 and pixal3d bake into generated meshes via their UDF + dual-contouring remesh step.

## The problem

Problem
<img width="468" height="542" alt="image" src="https://github.com/user-attachments/assets/3a37fd96-911e-4a95-84b5-667fb76856bc" />

Solution
<img width="687" height="787" alt="image" src="https://github.com/user-attachments/assets/2bc88ad7-3e3d-4478-969b-8ef8ed4dc463" />


Meshes coming out of Trellis 2 / pixal3d frequently have a second, interior copy of the surface hidden just underneath the outer skin - visible in wireframe as a dense tangle of extra geometry (see the reports below). There is **no flag in Trellis's own remeshing code that turns this off** - the double wall is inherent to how the narrow-band UDF is dual-contoured. It has to be removed afterward.

Reported and discussed here:
- [microsoft/TRELLIS.2#140 - "Trellis generating duplicate inner mesh walls"](https://github.com/microsoft/TRELLIS.2/issues/140)
- [visualbruno/ComfyUI-Trellis2#176 - "pixal3d holes and reconstruct and remesh with inner shell removal holes"](https://github.com/visualbruno/ComfyUI-Trellis2/issues/176)

The second thread also notes an important detail: Trellis's raw output reliably has a handful of small holes in the same spots (per seed), and it's through these holes that the inner shell is often **welded** to the outer shell. That's why naive "remove inner faces" options in some pipelines create tens of thousands of tiny new holes instead of cleanly removing the shell.

## Two fixes, two situations

### `scripts/v1_connectivity_based.py`
Community fix originally posted in [issue #140](https://github.com/microsoft/TRELLIS.2/issues/140). Ray-casts to seed the outer shell, then uses `select_linked` to grab everything topologically connected to it, inverts the selection, and deletes the rest.

Fast, and works well **when the inner shell is a fully separate, disconnected island**.

Fails when the inner shell is welded to the outer shell through Trellis's default holes - since they're one connected island, `select_linked` pulls the inner wall in right along with the outer one, and nothing gets removed.

### `scripts/v2_visibility_based.py`
Visibility-based fix for the case above. Instead of testing connectivity, it tests each face by **ray-casting outward in ~26 directions in a roughly even spherical distribution**. If none of the rays escape to open space, the face is fully enclosed by other geometry and gets deleted - regardless of whether it's topologically connected to the outer shell, and regardless of normal direction.

This is a general "remove enclosed geometry" technique (similar in spirit to ambient-occlusion-based hidden-geometry removal used in photogrammetry cleanup), not something Trellis-specific, but it reliably strips shells that the connectivity method leaves behind. It's slower - O(faces x rays), so a few minutes on a dense mesh.

**Rule of thumb:** try v1 first (it's fast). If a visible double wall remains, switch to v2.

## Usage

1. **Back up your file** - both scripts are destructive.
2. Open your mesh in Blender, select the mesh object in Object Mode.
3. Scripting tab -> `Text` -> `Open` -> pick the script -> `Run Script`.
   (Open the file directly rather than copy/pasting - pasting from elsewhere can carry along invisible characters that break the very first line.)
4. For v2, open `Window -> Toggle System Console` first so you can watch progress on large meshes.

### Tuning `v2_visibility_based.py`

| Setting | Effect |
|---|---|
| `NUM_RAYS` | More rays = fewer false deletions in deep crevices (armpits, folds, tight gaps), slower runtime. |
| `KEEP_THRESHOLD` | How many rays must escape for a face to be kept. Raise it to be more conservative. |
| `FILL_HOLES` | Off by default, since the original Trellis holes bridge inner/outer walls and filling them can distort the result. Turn on if you want them patched afterward instead of left open. |

## Contributing

If you've hit this on your own Trellis/pixal3d output, before/after screenshots and edge cases (fingers, clothing overlaps, hair, etc.) are welcome via issue or PR.

## License

MIT - see [LICENSE](LICENSE).
