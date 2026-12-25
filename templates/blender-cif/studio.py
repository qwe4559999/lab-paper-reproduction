"""Generalized Blender Cycles PBR orthographic rendering library for CIF/crystal figures.

Designed for reproducible, rigid-body 3D crystal structure visualization in Blender 4.2+ / 5.x:
- Automatic Cycles GPU detection (OPTIX / CUDA / HIP / METAL) with safe CPU fallback
- Khronos PBR Neutral color management and transparent RGBA PNG output
- Five-light studio softbox rig scaled proportionally to scene orthographic width
- Reusable primitives (atoms, bonds, glazing plates, beveled envelopes)
- 2D screen-space landmark projection JSON for pixel-accurate SVG annotation overlays
- Rigid-body provenance metadata contract compatible with verify_blend.py

Standalone demo usage:
    blender --background --python studio.py -- --demo --mode preview --out-dir ./out
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import bmesh  # type: ignore[import-not-found]
    import bpy  # type: ignore[import-not-found]
    from bpy_extras.object_utils import world_to_camera_view  # type: ignore[import-not-found]
    from mathutils import Matrix, Vector  # type: ignore[import-not-found]
except ImportError:
    bmesh = None
    bpy = None
    world_to_camera_view = None
    Matrix = None
    Vector = None


DEFAULT_ELEMENT_STYLES: Dict[str, Tuple[str, float, float, float, float]] = {
    # name: (hex_color, metallic, roughness, coat, radius_scale_hint)
    "Silicon": ("5e7195", 0.29, 0.26, 0.32, 1.0),
    "Oxygen": ("df7167", 0.12, 0.29, 0.25, 1.0),
    "Platinum": ("ffb123", 0.56, 0.225, 0.36, 1.0),
    "Siloxane": ("8baabf", 0.37, 0.29, 0.25, 1.0),
    "MetalContact": ("dfac54", 0.50, 0.28, 0.26, 1.0),
    "Nitrogen": ("6951ae", 0.23, 0.24, 0.35, 1.0),
    "Carbon": ("374259", 0.18, 0.28, 0.35, 1.0),
    "Hydrogen": ("fafaff", 0.04, 0.34, 0.23, 1.0),
    "Chlorine": ("56b085", 0.18, 0.26, 0.33, 1.0),
    "Silver": ("91aabb", 0.38, 0.29, 0.22, 1.0),
    "Aluminum": ("8fa5bf", 0.35, 0.27, 0.30, 1.0),
    "Copper": ("d9824b", 0.52, 0.24, 0.34, 1.0),
    "PrismEdges": ("6894a4", 0.36, 0.24, 0.32, 1.0),
}

DEFAULT_GLAZE_STYLES: Dict[str, Tuple[str, float, float, float, float]] = {
    # name: (hex_color, metallic, roughness, coat, alpha)
    "UpperGlaze": ("a4d4e1", 0.14, 0.18, 0.38, 0.085),
    "FrontGlaze": ("99c8d5", 0.10, 0.27, 0.31, 0.045),
    "SideGlaze": ("5397ab", 0.27, 0.24, 0.31, 0.35),
    "BackGlaze": ("dbeff7", 0.10, 0.29, 0.21, 0.53),
    "LowerGlaze": ("97c2d2", 0.10, 0.25, 0.23, 0.36),
    "InnerWall": ("8db8ca", 0.11, 0.32, 0.12, 0.96),
    "CutSurface": ("e5f2f5", 0.08, 0.34, 0.14, 1.0),
}


def hex_to_rgba(hex_str: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    """Convert 6-char sRGB hex string to scene-linear RGBA tuple."""
    clean = hex_str.lstrip("#")

    def _to_linear(channel: str) -> float:
        x = int(channel, 16) / 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return (
        _to_linear(clean[0:2]),
        _to_linear(clean[2:4]),
        _to_linear(clean[4:6]),
        float(alpha),
    )


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class CrystalStudio:
    """Stateful Blender Cycles orthographic scene builder with rigid-body provenance."""

    def __init__(
        self,
        mode: str = "preview",
        out_dir: Path | str = "./renders",
        blend_dir: Path | str = "./blends",
        force_cpu: bool = False,
    ) -> None:
        self.mode = mode
        self.full = mode == "final"
        self.out_dir = Path(out_dir).resolve()
        self.blend_dir = Path(blend_dir).resolve()
        self.force_cpu = force_cpu
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.blend_dir.mkdir(parents=True, exist_ok=True)

        self.scene: Any = None
        self.camera: Any = None
        self.collection: Any = None
        self.eye: Any = Vector((0.0, -1.0, 0.0)) if Vector is not None else (0.0, -1.0, 0.0)
        self.current_name: str = "scene"
        self.materials: Dict[str, Any] = {}
        self.meshes: Dict[Tuple[str, str], Any] = {}

    def _configure_device(self) -> None:
        self.scene.render.engine = "CYCLES"
        if self.force_cpu:
            self.scene.cycles.device = "CPU"
            return
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
                try:
                    prefs.compute_device_type = backend
                    prefs.refresh_devices()
                    matching = [d for d in prefs.devices if d.type == backend]
                    if matching:
                        for d in prefs.devices:
                            d.use = d.type == backend
                        self.scene.cycles.device = "GPU"
                        return
                except Exception:
                    continue
        except Exception as exc:
            print(f"[INFO] GPU configuration skipped, using CPU: {exc}", flush=True)
        self.scene.cycles.device = "CPU"

    def section(self, name: str) -> Any:
        coll = bpy.data.collections.new(name)
        self.scene.collection.children.link(coll)
        self.collection = coll
        return coll

    def link(self, obj: Any, coll: Any = None) -> Any:
        (coll if coll is not None else self.collection).objects.link(obj)
        return obj

    def material(
        self,
        name: str,
        hex_color: str,
        metallic: float = 0.0,
        roughness: float = 0.32,
        coat: float = 0.2,
        alpha: float = 1.0,
        specular: float = 0.45,
    ) -> Any:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        rgba = hex_to_rgba(hex_color, alpha=alpha)
        mat.diffuse_color = rgba
        tree = mat.node_tree
        bsdf = tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = hex_to_rgba(hex_color, alpha=1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.19
        bsdf.inputs["Specular IOR Level"].default_value = specular

        if alpha < 1.0:
            transparent = tree.nodes.new("ShaderNodeBsdfTransparent")
            transparent.location = (-10, -360)
            mix = tree.nodes.new("ShaderNodeMixShader")
            mix.location = (390, 90)
            output = tree.nodes.get("Material Output")
            output.location = (660, 85)
            mix.inputs[0].default_value = alpha
            tree.links.new(transparent.outputs[0], mix.inputs[1])
            tree.links.new(bsdf.outputs[0], mix.inputs[2])
            tree.links.new(mix.outputs[0], output.inputs[0])

        self.materials[name] = mat
        return mat

    def new_scene(
        self,
        name: str,
        ortho_width: float,
        aspect_ratio: float = 1.0,
        azimuth_deg: float = 25.0,
        elevation_deg: float = 18.0,
        focus: Sequence[float] = (0.0, 0.0, 0.0),
        resolution_x: int = 1600,
        ambient: float = 0.54,
        free_up: bool = False,
        samples: int = 64,
        unit_scale_angstrom: float = 1.0,
        source_file: Optional[Path | str] = None,
    ) -> Any:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.current_name = name
        self.scene = bpy.context.scene
        self.scene.name = name
        bpy.context.preferences.filepaths.save_version = 0
        self.materials = {}
        self.meshes = {}

        # Provenance custom properties read by verify_blend.py
        self.scene["unit_scale_A"] = float(unit_scale_angstrom)
        if source_file:
            src_path = Path(source_file).resolve()
            self.scene["source_filename"] = src_path.name
            if src_path.is_file():
                self.scene["source_sha256"] = file_sha256(src_path)

        self._configure_device()
        self.scene.render.film_transparent = True
        self.scene.render.resolution_x = int(resolution_x if self.full else min(1120, resolution_x))
        self.scene.render.resolution_y = max(1, round(self.scene.render.resolution_x / aspect_ratio))
        self.scene.render.resolution_percentage = 100
        self.scene.render.image_settings.file_format = "PNG"
        self.scene.render.image_settings.color_mode = "RGBA"
        self.scene.render.image_settings.color_depth = "8"
        self.scene.render.image_settings.compression = 30

        self.scene.cycles.samples = int(samples if self.full else min(14, samples))
        self.scene.cycles.use_denoising = True
        self.scene.cycles.use_adaptive_sampling = True
        self.scene.cycles.adaptive_threshold = 0.008 if self.full else 0.04
        self.scene.cycles.max_bounces = 5
        self.scene.cycles.diffuse_bounces = 2
        self.scene.cycles.glossy_bounces = 3
        self.scene.cycles.transparent_max_bounces = 12
        self.scene.cycles.sample_clamp_indirect = 3.0
        self.scene.render.filter_size = 1.25

        try:
            self.scene.view_settings.view_transform = "Khronos PBR Neutral"
        except Exception:
            self.scene.view_settings.view_transform = "Standard"
        self.scene.view_settings.look = "None"
        self.scene.view_settings.exposure = -0.38

        world = bpy.data.worlds.new("SoftboxEnvironment")
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        bg.inputs[0].default_value = hex_to_rgba("f3f7ff")
        bg.inputs[1].default_value = ambient
        self.scene.world = world

        self.section("Studio")
        cam_data = bpy.data.cameras.new("OrthoProjection")
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = float(ortho_width)
        cam_data.clip_start = 0.01
        cam_data.clip_end = max(500.0, ortho_width * 20.0)
        self.camera = self.link(bpy.data.objects.new("Camera", cam_data))
        self.scene.camera = self.camera

        az = math.radians(azimuth_deg)
        el = math.radians(elevation_deg)
        self.eye = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
        self.camera.location = Vector(focus) + self.eye * (ortho_width * 3.0)
        if free_up:
            self.camera.rotation_euler = (-self.eye).to_track_quat("-Z", "Y").to_euler()
        else:
            up = self.eye.cross(Vector((1.0, 0.0, 0.0))).normalized()
            right = up.cross(self.eye).normalized()
            self.camera.rotation_euler = Matrix([right, up, self.eye]).transposed().to_euler()

        # Five-light softbox rig
        self._add_area_light("SilkKey", (-0.72, -0.68, 1.18), 0.85, 0.46, 21.0, "fff6ed", ortho_width)
        self._add_area_light("LongRim", (0.52, 0.63, 0.72), 1.12, 0.18, 16.0, "e1f1ff", ortho_width)
        self._add_area_light("CoolFill", (0.98, -0.95, 0.21), 0.40, 0.88, 8.5, "deebff", ortho_width)
        self._add_area_light("SoftBeneath", (-0.21, -0.74, -0.61), 0.95, 0.33, 1.8, "cde4ff", ortho_width)
        self._add_area_light("TopStrip", (-0.45, 0.04, 1.28), 1.14, 0.08, 5.0, "ffffff", ortho_width)

        for mat_name, (hex_col, metal, rough, coat, _) in DEFAULT_ELEMENT_STYLES.items():
            self.material(mat_name, hex_col, metallic=metal, roughness=rough, coat=coat)
        for mat_name, (hex_col, metal, rough, coat, alpha) in DEFAULT_GLAZE_STYLES.items():
            self.material(mat_name, hex_col, metallic=metal, roughness=rough, coat=coat, alpha=alpha)

        return self.scene

    def _add_area_light(
        self,
        label: str,
        pos_unit: Sequence[float],
        size_x: float,
        size_y: float,
        power: float,
        hex_color: str,
        scale: float,
    ) -> Any:
        data = bpy.data.lights.new(label, "AREA")
        data.energy = power * scale * scale
        data.shape = "RECTANGLE"
        data.size = size_x * scale
        data.size_y = size_y * scale
        data.color = hex_to_rgba(hex_color)[:3]
        obj = self.link(bpy.data.objects.new(label, data))
        obj.location = Vector(pos_unit) * scale
        obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    def _primitive_mesh(self, kind: str, mat_name: str) -> Any:
        key = (kind, mat_name)
        if key in self.meshes:
            return self.meshes[key]
        mesh = bpy.data.meshes.new(f"{mat_name}_{kind}")
        bm = bmesh.new()
        if kind == "atom":
            bmesh.ops.create_uvsphere(
                bm,
                u_segments=48 if self.full else 28,
                v_segments=30 if self.full else 18,
                radius=1.0,
            )
        elif kind == "rod":
            bmesh.ops.create_cone(
                bm,
                cap_ends=True,
                cap_tris=False,
                segments=32 if self.full else 20,
                radius1=1.0,
                radius2=1.0,
                depth=2.0,
            )
        elif kind == "tile":
            bmesh.ops.create_cube(bm, size=2.0)
        bm.to_mesh(mesh)
        bm.free()
        for face in mesh.polygons:
            face.use_smooth = kind == "atom" or (kind == "rod" and len(face.vertices) == 4)
        mesh.materials.append(self.materials[mat_name])
        self.meshes[key] = mesh
        return mesh

    def ball(
        self,
        pos: Sequence[float],
        radius: float,
        mat_name: str,
        label: Optional[str] = None,
        source_cartesian_angstrom: Optional[Sequence[float]] = None,
    ) -> Any:
        obj = self.link(bpy.data.objects.new(label or mat_name, self._primitive_mesh("atom", mat_name)))
        obj.location = Vector(pos)
        obj.scale = (float(radius), float(radius), float(radius))
        if label:
            obj["atom_label"] = str(label)
        if source_cartesian_angstrom is not None:
            obj["source_cartesian_A"] = [float(x) for x in source_cartesian_angstrom]
        return obj

    def rod(
        self,
        p: Sequence[float],
        q: Sequence[float],
        radius: float,
        mat_name: str = "Siloxane",
        bond_pair: Optional[Tuple[str, str]] = None,
    ) -> Optional[Any]:
        vp = Vector(p)
        vq = Vector(q)
        delta = vq - vp
        if delta.length <= 1e-5:
            return None
        obj = self.link(bpy.data.objects.new(f"{mat_name}_bond", self._primitive_mesh("rod", mat_name)))
        obj.location = (vp + vq) / 2.0
        obj.scale = (float(radius), float(radius), delta.length / 2.0)
        obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
        if bond_pair is not None:
            obj["bond_pair"] = [str(bond_pair[0]), str(bond_pair[1])]
        return obj

    def plate(self, pts: Iterable[Sequence[float]], mat_name: str) -> Any:
        verts = [tuple(float(c) for c in pt) for pt in pts]
        mesh = bpy.data.meshes.new(mat_name)
        mesh.from_pydata(verts, [], [tuple(range(len(verts)))])
        mesh.update()
        mesh.materials.append(self.materials[mat_name])
        obj = self.link(bpy.data.objects.new(mat_name, mesh))
        obj.visible_shadow = False
        return obj

    def prism(
        self,
        dims: Sequence[float],
        notch: Optional[Sequence[float]] = None,
        edge_radius: float = 0.012,
    ) -> None:
        w, d, h = [float(x) for x in dims]
        a = Vector((-w / 2.0, -d / 2.0, h / 2.0))
        b = a + Vector((w, 0.0, 0.0))
        u = Vector((0.0, d, 0.0))
        c = b + u
        f = a + u
        k = Vector((0.0, 0.0, -h))
        A, B, C, F = [pt + k for pt in (a, b, c, f)]

        self.section("TransparentEnvelope")
        self.plate([A, B, C, F], "LowerGlaze")
        self.plate([f, c, C, F], "BackGlaze")
        self.plate([b, B, C, c], "SideGlaze")
        edges: List[Tuple[Vector, Vector]] = [
            (f, c), (c, b), (C, B), (F, A), (F, C), (A, B), (b, B), (c, C), (f, F)
        ]

        if notch:
            l = a + Vector((notch[0], 0.0, 0.0))
            m = a + Vector((0.0, notch[1], 0.0))
            n = a - Vector((0.0, 0.0, notch[2]))
            lm = l + m - a
            ln = l + n - a
            mn = m + n - a
            lmn = lm + n - a
            self.plate([l, b, c, f, m, lm], "UpperGlaze")
            self.plate([n, ln, l, b, B, A], "FrontGlaze")
            self.plate([n, mn, m, f, F, A], "SideGlaze")
            self.section("Recess")
            self.plate([m, mn, lmn, lm], "InnerWall")
            self.plate([lm, lmn, ln, l], "InnerWall")
            self.plate([n, ln, lmn, mn], "CutSurface")
            edges.extend([
                (l, b), (l, lm), (lm, m), (m, f), (n, A), (mn, n),
                (m, mn), (ln, n), (ln, l), (lmn, lm), (lmn, mn), (lmn, ln),
            ])
        else:
            self.plate([a, b, c, f], "UpperGlaze")
            self.plate([a, b, B, A], "FrontGlaze")
            self.plate([a, A, F, f], "SideGlaze")
            edges.extend([(a, A), (a, f), (a, b)])

        self.section("EnvelopeEdges")
        corners = set()
        for p, q in edges:
            self.rod(p, q, edge_radius, "PrismEdges")
            for pt in (p, q):
                tag = tuple(round(val, 4) for val in pt)
                if tag not in corners:
                    self.ball(pt, edge_radius, "PrismEdges")
                    corners.add(tag)

    def projected(self, coords: Sequence[float]) -> List[float]:
        bpy.context.view_layer.update()
        v = world_to_camera_view(self.scene, self.camera, Vector(coords))
        return [round(float(v[0]), 6), round(float(1.0 - v[1]), 6)]

    def finish(
        self,
        landmarks: Optional[Dict[str, Sequence[float]]] = None,
        save_blend: Optional[bool] = None,
        render_still: bool = True,
    ) -> Dict[str, Any]:
        bpy.context.view_layer.update()
        lm = landmarks or {}
        meta: Dict[str, Any] = {name: self.projected(pt) for name, pt in lm.items()}
        meta["width"] = int(self.scene.render.resolution_x)
        meta["height"] = int(self.scene.render.resolution_y)
        meta["scene"] = self.current_name
        (self.out_dir / f"{self.current_name}.json").write_text(
            json.dumps(meta, indent=2), encoding="utf-8"
        )

        do_save = self.full if save_blend is None else save_blend
        self.scene.render.filepath = f"//{self.current_name}-rerender.png"
        if do_save:
            for screen in bpy.data.screens:
                for area in screen.areas:
                    if area.type == "VIEW_3D":
                        area.spaces.active.region_3d.view_perspective = "CAMERA"
                        area.spaces.active.overlay.show_overlays = False
                        area.spaces.active.shading.color_type = "MATERIAL"
            blend_path = self.blend_dir / f"{self.current_name}.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)

        if render_still:
            png_path = self.out_dir / f"{self.current_name}.png"
            self.scene.render.filepath = str(png_path)
            print(f"[RENDER] {self.current_name} ({self.scene.cycles.device}) -> {png_path}", flush=True)
            bpy.ops.render.render(write_still=True)
            print(f"[DONE] Rendered {self.current_name}", flush=True)
        return meta


def render_synthetic_tetrahedron_demo(studio: CrystalStudio, samples: int, width: int) -> None:
    """Render a synthetic SiO4 tetrahedron (no private CIF needed) with full provenance metadata."""
    bond_len_a = 1.61
    c = bond_len_a / math.sqrt(3.0)
    coords_a = {
        "Si1": (0.0, 0.0, 0.0),
        "O1": (c, c, c),
        "O2": (c, -c, -c),
        "O3": (-c, c, -c),
        "O4": (-c, -c, c),
    }
    unit_scale_a = 1.0
    studio.new_scene(
        name="demo_sio4",
        ortho_width=5.2,
        aspect_ratio=1.0,
        azimuth_deg=28.0,
        elevation_deg=20.0,
        resolution_x=width,
        samples=samples,
        unit_scale_angstrom=unit_scale_a,
    )
    studio.section("Atoms")
    for label, xyz in coords_a.items():
        is_si = label.startswith("Si")
        studio.ball(
            pos=tuple(v / unit_scale_a for v in xyz),
            radius=0.38 if is_si else 0.28,
            mat_name="Silicon" if is_si else "Oxygen",
            label=label,
            source_cartesian_angstrom=xyz,
        )
    studio.section("Bonds")
    for o_label in ("O1", "O2", "O3", "O4"):
        studio.rod(coords_a["Si1"], coords_a[o_label], 0.11, "Siloxane", bond_pair=("Si1", o_label))
    studio.finish(landmarks=coords_a, save_blend=True, render_still=True)


def _parse_blender_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    raw = list(argv) if argv is not None else sys.argv[1:]
    if "--" in raw:
        raw = raw[raw.index("--") + 1 :]
    ap = argparse.ArgumentParser(
        prog="studio.py",
        description="Generalized Blender Cycles PBR renderer for crystal structure figures.",
    )
    ap.add_argument("--mode", choices=("preview", "final"), default="preview")
    ap.add_argument("--out-dir", default="./renders", help="Directory for PNG and landmark JSON outputs")
    ap.add_argument("--blend-dir", default="./blends", help="Directory for saved .blend scene files")
    ap.add_argument("--width", type=int, default=1200, help="Output image width in pixels")
    ap.add_argument("--samples", type=int, default=48, help="Cycles sample count in final mode")
    ap.add_argument("--cpu", action="store_true", help="Force Cycles CPU rendering")
    ap.add_argument("--demo", action="store_true", help="Render a synthetic SiO4 tetrahedron demo scene")
    return ap.parse_args(raw)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_blender_args(argv)
    if bpy is None:
        print(
            "[ERROR] Blender Python module 'bpy' is not available in this interpreter.\n"
            "        Run inside Blender instead:\n"
            "        blender --background --python studio.py -- --demo --mode preview --out-dir ./renders --blend-dir ./blends",
            file=sys.stderr,
        )
        return 1
    studio = CrystalStudio(
        mode=args.mode,
        out_dir=args.out_dir,
        blend_dir=args.blend_dir,
        force_cpu=args.cpu,
    )
    if args.demo:
        render_synthetic_tetrahedron_demo(studio, samples=args.samples, width=args.width)
        return 0
    print("[INFO] studio.py loaded as library. Pass --demo to render the synthetic SiO4 test scene.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
