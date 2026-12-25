"""Generalized Blender .blend rigid-body & render provenance auditor.

Reopens saved .blend scenes independently of final figure assembly and verifies:
1. Active camera, CYCLES engine, 100% resolution, no external libraries or unpacked images.
2. Matching rendered PNG and landmark JSON dimensions in --render-dir.
3. Optional SHA-256 lock against --source structure file (when scene stores source_sha256).
4. Proper rigid-body transformation (Kabsch/SVD alignment):
   - det(R) > --min-det (no reflection, no non-uniform stretching)
   - max atomic residual < --tol-angstrom (default 4e-6 A)
   - max bond-length distortion < --tol-angstrom for every bond object carrying bond_pair

Usage:
    blender --background --python verify_blend.py -- \\
        --blend-dir ./blends --render-dir ./renders [--source ./sample.vasp]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import bpy  # type: ignore[import-not-found]
except ImportError:
    bpy = None

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _kabsch_rigid_audit(
    source_coords: np.ndarray,
    scene_coords: np.ndarray,
) -> Tuple[float, float]:
    """Compute proper orthogonal rotation det(R) and max atomic residual (Angstrom)."""
    ref = source_coords - source_coords.mean(axis=0)
    dr = scene_coords - scene_coords.mean(axis=0)
    u, _, vt = np.linalg.svd(ref.T @ dr)
    rot = u @ vt
    det = float(np.linalg.det(rot))
    max_err = float(np.linalg.norm(dr - ref @ rot, axis=1).max())
    return det, max_err


def verify_single_blend(
    blend_path: Path,
    render_dir: Path,
    expected_sha256: Optional[str],
    tol_angstrom: float,
    min_det: float,
    require_render: bool,
) -> Dict[str, Any]:
    if bpy is None or np is None:
        raise RuntimeError(
            "verify_blend.py requires Blender's embedded Python (bpy + numpy). "
            "Run via: blender --background --python verify_blend.py -- --blend-dir <dir> --render-dir <dir>"
        )
    bpy.ops.wm.open_mainfile(filepath=str(blend_path), load_ui=False, use_scripts=False)
    sc = bpy.context.scene
    errors: List[str] = []

    if not sc.camera:
        errors.append("missing active camera")
    if sc.render.engine != "CYCLES":
        errors.append(f"render engine is {sc.render.engine!r}, expected 'CYCLES'")
    if sc.render.resolution_percentage != 100:
        errors.append(f"resolution_percentage is {sc.render.resolution_percentage}, expected 100")
    if len(bpy.data.libraries) > 0:
        errors.append(f"found {len(bpy.data.libraries)} linked external Blender libraries")

    unpacked_images = [
        img.name
        for img in bpy.data.images
        if img.source == "FILE" and not img.packed_file and img.filepath
    ]
    if unpacked_images:
        errors.append(f"found unpacked external images: {unpacked_images}")

    png_path = render_dir / f"{blend_path.stem}.png"
    meta_path = render_dir / f"{blend_path.stem}.json"
    if require_render:
        if not png_path.is_file():
            errors.append(f"missing rendered PNG: {png_path}")
        if not meta_path.is_file():
            errors.append(f"missing landmark metadata JSON: {meta_path}")
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if (meta.get("width"), meta.get("height")) != (sc.render.resolution_x, sc.render.resolution_y):
            errors.append(
                f"metadata resolution {(meta.get('width'), meta.get('height'))} "
                f"!= scene {(sc.render.resolution_x, sc.render.resolution_y)}"
            )

    if expected_sha256 is not None:
        recorded_sha = sc.get("source_sha256")
        if recorded_sha != expected_sha256:
            errors.append(f"source_sha256 mismatch: scene={recorded_sha!r}, expected={expected_sha256!r}")

    unit_scale_a = float(sc.get("unit_scale_A", 1.0))
    source_map: Dict[str, np.ndarray] = {}
    scene_map: Dict[str, np.ndarray] = {}

    for obj in sc.objects:
        if "source_cartesian_A" not in obj:
            continue
        key = str(obj.get("atom_label") or obj.name)
        if key in source_map:
            errors.append(f"duplicate atom_label {key!r}")
            continue
        source_map[key] = np.asarray(obj["source_cartesian_A"], dtype=float)
        scene_map[key] = np.asarray(obj.location, dtype=float) * unit_scale_a

    det_val: Optional[float] = None
    max_atom_err: Optional[float] = None
    max_bond_err: Optional[float] = None
    checked_bonds = 0

    if len(source_map) >= 3:
        ordered = sorted(source_map.keys())
        src_arr = np.stack([source_map[k] for k in ordered])
        scn_arr = np.stack([scene_map[k] for k in ordered])
        det_val, max_atom_err = _kabsch_rigid_audit(src_arr, scn_arr)
        if det_val < min_det:
            errors.append(f"non-rigid / reflected rotation det(R)={det_val:.8f} < {min_det}")
        if max_atom_err >= tol_angstrom:
            errors.append(f"max atomic residual {max_atom_err:.3e} A >= {tol_angstrom:.3e} A")

        bond_errs: List[float] = []
        for obj in sc.objects:
            if "bond_pair" not in obj:
                continue
            pair = list(obj["bond_pair"])
            if len(pair) != 2:
                errors.append(f"malformed bond_pair on {obj.name}: {pair}")
                continue
            a, b = str(pair[0]), str(pair[1])
            if a not in source_map or b not in source_map:
                errors.append(f"bond_pair {(a, b)} references unknown atom label")
                continue
            d_src = float(np.linalg.norm(source_map[a] - source_map[b]))
            d_scn = float(np.linalg.norm(scene_map[a] - scene_map[b]))
            diff = abs(d_scn - d_src)
            bond_errs.append(diff)
            if diff >= tol_angstrom:
                errors.append(f"bond {a}-{b} length drift {diff:.3e} A >= {tol_angstrom:.3e} A")
        checked_bonds = len(bond_errs)
        max_bond_err = max(bond_errs) if bond_errs else 0.0

    return {
        "file": blend_path.name,
        "ok": len(errors) == 0,
        "objects": len(sc.objects),
        "resolution": [int(sc.render.resolution_x), int(sc.render.resolution_y)],
        "verified_atoms": len(source_map),
        "verified_bonds": checked_bonds,
        "det_R": det_val,
        "max_atom_error_A": max_atom_err,
        "max_bond_error_A": max_bond_err,
        "errors": errors,
    }


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    raw = list(argv) if argv is not None else sys.argv[1:]
    if "--" in raw:
        raw = raw[raw.index("--") + 1 :]
    ap = argparse.ArgumentParser(
        prog="verify_blend.py",
        description="Verify saved Blender crystal scenes for rigid-body fidelity and render provenance.",
    )
    ap.add_argument("--blend-dir", required=True, help="Directory containing saved .blend files")
    ap.add_argument("--render-dir", required=True, help="Directory containing rendered .png and .json files")
    ap.add_argument("--glob", default="*.blend", help="Glob pattern inside --blend-dir (default: *.blend)")
    ap.add_argument("--source", help="Optional source CIF/VASP file to verify scene source_sha256 against")
    ap.add_argument("--tol-angstrom", type=float, default=4e-6, help="Max allowed rigid-body error in Angstrom")
    ap.add_argument("--min-det", type=float, default=0.99999, help="Minimum allowed rotation determinant det(R)")
    ap.add_argument("--skip-render-check", action="store_true", help="Do not require PNG/JSON files to exist")
    ap.add_argument("--json-report", help="Optional path to write full verification report as JSON")
    return ap.parse_args(raw)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    if bpy is None:
        print(
            "[ERROR] Blender Python module 'bpy' is not available in this interpreter.\n"
            "        Run inside Blender instead:\n"
            "        blender --background --python verify_blend.py -- --blend-dir <dir> --render-dir <dir>",
            file=sys.stderr,
        )
        return 1
    if np is None:
        print("[ERROR] NumPy is required to run SVD rigid-body verification.", file=sys.stderr)
        return 1
    blend_dir = Path(args.blend_dir).resolve()
    render_dir = Path(args.render_dir).resolve()
    files = sorted(blend_dir.glob(args.glob))
    if not files:
        print(f"[ERROR] No files matching {args.glob!r} found in {blend_dir}", file=sys.stderr)
        return 1

    expected_sha = _file_sha256(Path(args.source).resolve()) if args.source else None
    results: List[Dict[str, Any]] = []
    failed = 0

    for blend_path in files:
        res = verify_single_blend(
            blend_path=blend_path,
            render_dir=render_dir,
            expected_sha256=expected_sha,
            tol_angstrom=args.tol_angstrom,
            min_det=args.min_det,
            require_render=not args.skip_render_check,
        )
        results.append(res)
        status = "PASS" if res["ok"] else "FAIL"
        print(
            f"[{status}] {res['file']} | {res['resolution'][0]}x{res['resolution'][1]} | "
            f"atoms={res['verified_atoms']} bonds={res['verified_bonds']} | "
            f"det(R)={res['det_R']} max_err={res['max_atom_error_A']}",
            flush=True,
        )
        if not res["ok"]:
            failed += 1
            for err in res["errors"]:
                print(f"       - {err}", file=sys.stderr)

    if args.json_report:
        Path(args.json_report).write_text(json.dumps(results, indent=2), encoding="utf-8")

    if failed:
        print(f"[FAIL] {failed}/{len(files)} Blender scene(s) failed verification.", file=sys.stderr)
        return 1
    print(f"[PASS] ALL {len(files)} BLEND FILE(S) VERIFIED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
