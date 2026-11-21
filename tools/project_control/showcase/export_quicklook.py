"""Package a vertex-colored GLB as a USDZ model for Quick Look."""

import argparse
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdUtils, Vt
import trimesh


def export_mesh(source, layer, target_width_m):
    mesh = trimesh.load_mesh(source, process=False)
    points = mesh.vertices[:, (0, 2, 1)].copy()
    points[:, 2] *= -1
    points -= (points.max(axis=0) + points.min(axis=0)) / 2
    points[:, 1] -= points[:, 1].min()
    span = points.max(axis=0) - points.min(axis=0)
    width = max(span[0], span[2])
    if not 0 < width < float('inf'):
        raise ValueError('the mesh must have a finite horizontal span')
    points *= target_width_m / width

    stage = Usd.Stage.CreateNew(str(layer))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    root = UsdGeom.Xform.Define(stage, '/Model')
    stage.SetDefaultPrim(root.GetPrim())
    shape = UsdGeom.Mesh.Define(stage, '/Model/Mesh')
    shape.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points.astype('float32')))
    shape.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(mesh.faces)))
    shape.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(mesh.faces.flatten().astype('int32')))
    shape.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    shape.CreateDoubleSidedAttr(True)
    shape.CreateExtentAttr([Gf.Vec3f(*map(float, points.min(axis=0))), Gf.Vec3f(*map(float, points.max(axis=0)))])
    vertex_rgb = (mesh.visual.vertex_colors[:, :3] / 255.0).astype('float32')
    shape.CreateDisplayColorPrimvar(UsdGeom.Tokens.vertex).Set(Vt.Vec3fArray.FromNumpy(vertex_rgb))

    material = UsdShade.Material.Define(stage, '/Model/Material')
    shader = UsdShade.Shader.Define(stage, '/Model/Material/Surface')
    shader.CreateIdAttr('UsdPreviewSurface')
    shader.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(0.72)
    shader.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(0.0)
    reader = UsdShade.Shader.Define(stage, '/Model/Material/VertexColor')
    reader.CreateIdAttr('UsdPrimvarReader_float3')
    reader.CreateInput('varname', Sdf.ValueTypeNames.String).Set('displayColor')
    rgb = reader.CreateOutput('result', Sdf.ValueTypeNames.Float3)
    shader.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(rgb)
    surface = shader.CreateOutput('surface', Sdf.ValueTypeNames.Token)
    material.CreateSurfaceOutput().ConnectToSource(surface)
    UsdShade.MaterialBindingAPI.Apply(shape.GetPrim()).Bind(material)
    stage.GetRootLayer().Save()
    return len(mesh.vertices), len(mesh.faces)


def export_quicklook(source, destination, source_sha256, *, width_cm=24.0):
    target_width_m = width_cm / 100
    if not isfinite(target_width_m) or target_width_m <= 0:
        raise ValueError('the display width must be finite and positive')
    if sha256(source.read_bytes()).hexdigest() != source_sha256:
        raise ValueError('The source GLB does not match the recorded model')
    with TemporaryDirectory() as staging:
        layer = Path(staging) / 'model.usdc'
        vertices, faces = export_mesh(source, layer, target_width_m)
        if not UsdUtils.CreateNewARKitUsdzPackage(Sdf.AssetPath(str(layer)), str(destination.resolve())):
            raise RuntimeError('ARKit package export failed')
    stage = Usd.Stage.Open(str(destination.resolve()))
    shape = UsdGeom.Mesh(stage.GetPrimAtPath('/Model/Mesh'))
    counts = shape.GetFaceVertexCountsAttr().Get()
    if len(shape.GetPointsAttr().Get()) != vertices or len(counts) != faces or any(count != 3 for count in counts):
        raise RuntimeError('the packaged USDZ does not match the source triangle mesh')
    bounds = shape.GetExtentAttr().Get()
    span = bounds[1] - bounds[0]
    if not isclose(max(span[0], span[2]) * UsdGeom.GetStageMetersPerUnit(stage), target_width_m, rel_tol=1e-5):
        raise RuntimeError('the packaged USDZ width does not match the target width')
    print(f'Validated USDZ with {vertices} vertices and {faces} triangles')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--width-cm', type=float, default=24.0,
                        help='Target horizontal width in centimeters (default: 24 cm for demos)')
    args = parser.parse_args()
    export_quicklook(args.source, args.destination, args.source_sha256, width_cm=args.width_cm)


if __name__ == '__main__':
    main()
