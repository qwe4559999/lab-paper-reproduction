# Generalized Blender CIF → 3D Rigid-Body Rendering Templates

This folder provides system-agnostic, CLI-parameterized Blender scripts for reproducible publication-grade crystal structure figures:

- `studio.py`: Blender Cycles orthographic softbox PBR rendering library (auto GPU `OPTIX/CUDA/HIP/METAL` with CPU fallback, transparent RGBA PNG, 2D screen-space landmark JSON export, and rigid-body provenance metadata).
- `verify_blend.py`: Independent `.blend` scene auditor that verifies camera/render integrity, PNG/JSON resolution match, optional source-file `SHA-256`, and Kabsch/SVD rigid-body fidelity (`det(R) > 0.99999`, atomic & bond-length residuals `< 4e-6 Å`).

## Prerequisites

- **Blender 4.2+ / 5.x** (headless `--background` mode). If `blender` is not on your `PATH`, set `BLENDER_BIN`:
  ```powershell
  $env:BLENDER_BIN = "C:\Path\To\blender.exe"
  ```
- *(Recommended for CIF parsing)* Install `ase` and `gemmi` in your unified Python 3.12 environment to cross-verify input coordinates before generating scenes.

## Quick Verification with Built-in Synthetic Demo

You can test the full render → audit loop with zero external CIF files using the built-in synthetic `SiO4` tetrahedron demo:

```powershell
# 1. Render synthetic SiO4 demo (.png, .json, .blend)
& $env:BLENDER_BIN --background --python studio.py -- `
    --demo --mode preview --out-dir ./demo_out/renders --blend-dir ./demo_out/blends

# 2. Independently audit rigid-body geometry and render provenance
& $env:BLENDER_BIN --background --python verify_blend.py -- `
    --blend-dir ./demo_out/blends --render-dir ./demo_out/renders --json-report ./demo_out/audit.json
```

## Metadata Contract for Custom Crystal Scripts

When building a custom scene script on top of `CrystalStudio`, record these custom properties so `verify_blend.py` can audit every view automatically:

| Target | Property | Meaning |
|---|---|---|
| `scene` | `unit_scale_A` | Angstroms per Blender scene unit (default `1.0`) |
| `scene` | `source_sha256` | Optional SHA-256 digest of the input `.cif` / `.vasp` file |
| Atom object | `atom_label` | Unique atom identifier within the view (e.g. `"Si1"`, `"O2_0_1"`) |
| Atom object | `source_cartesian_A` | Original Cartesian coordinates `[x, y, z]` in Angstroms before rigid transform |
| Bond object | `bond_pair` | Two-element list `["Si1", "O1"]` matching `atom_label` keys |

## Scientific Red Lines

1. **Rigid-body transforms only**: Never apply non-uniform scaling or manually nudge individual atom coordinates in Blender.
2. **Explicit provenance for display cleanup**: If guest molecules or terminal oxygens are hidden/removed for clarity, save an unrelaxed display copy (`*-clean.cif`) and state explicitly in figure captions that it is for visualization only.
3. **Keep unpublished CIFs outside Git**: Store your project's private `.cif`, `.vasp`, `.blend`, and renders in an external workspace folder—never inside public GitHub repositories.
