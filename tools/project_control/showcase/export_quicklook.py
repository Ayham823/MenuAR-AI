"""Package the recorded burger model as a standalone Quick Look test asset."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdUtils, Vt
import trimesh


def export_mesh(source, layer):
    mesh = trimesh.load_mesh(source, process=False)
    points = mesh.vertices[:, (0, 2, 1)].copy()
    points[:, 2] *= -1
    points -= (points.max(axis=0) + points.min(axis=0)) / 2
    points[:, 1] -= points[:, 1].min()
    span = points.max(axis=0) - points.min(axis=0)
    points *= 0.24 / max(span[0], span[2])

    stage = Usd.Stage.CreateNew(str(layer))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    root = UsdGeom.Xform.Define(stage, '/Burger')
    stage.SetDefaultPrim(root.GetPrim())
    shape = UsdGeom.Mesh.Define(stage, '/Burger/Mesh')
    shape.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points.astype('float32')))
    shape.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(mesh.faces)))
    shape.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(mesh.faces.flatten().astype('int32')))
    shape.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    shape.CreateDoubleSidedAttr(True)
    shape.CreateExtentAttr([Gf.Vec3f(*map(float, points.min(axis=0))), Gf.Vec3f(*map(float, points.max(axis=0)))])
    vertex_rgb = (mesh.visual.vertex_colors[:, :3] / 255.0).astype('float32')
    shape.CreateDisplayColorPrimvar(UsdGeom.Tokens.vertex).Set(Vt.Vec3fArray.FromNumpy(vertex_rgb))

    material = UsdShade.Material.Define(stage, '/Burger/Material')
    shader = UsdShade.Shader.Define(stage, '/Burger/Material/Surface')
    shader.CreateIdAttr('UsdPreviewSurface')
    shader.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(0.72)
    shader.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(0.0)
    reader = UsdShade.Shader.Define(stage, '/Burger/Material/VertexColor')
    reader.CreateIdAttr('UsdPrimvarReader_float3')
    reader.CreateInput('varname', Sdf.ValueTypeNames.String).Set('displayColor')
    rgb = reader.CreateOutput('result', Sdf.ValueTypeNames.Float3)
    shader.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(rgb)
    surface = shader.CreateOutput('surface', Sdf.ValueTypeNames.Token)
    material.CreateSurfaceOutput().ConnectToSource(surface)
    UsdShade.MaterialBindingAPI.Apply(shape.GetPrim()).Bind(material)
    stage.GetRootLayer().Save()
    return len(mesh.vertices), len(mesh.faces)


def export_quicklook(source, destination, source_sha256):
    if sha256(source.read_bytes()).hexdigest() != source_sha256:
        raise ValueError('The source GLB does not match the recorded model')
    with TemporaryDirectory() as staging:
        layer = Path(staging) / 'burger.usdc'
        vertices, faces = export_mesh(source, layer)
        if not UsdUtils.CreateNewARKitUsdzPackage(Sdf.AssetPath(str(layer)), str(destination.resolve())):
            raise RuntimeError('ARKit package export failed')
    stage = Usd.Stage.Open(str(destination.resolve()))
    shape = UsdGeom.Mesh(stage.GetPrimAtPath('/Burger/Mesh'))
    assert len(shape.GetPointsAttr().Get()) == vertices
    assert len(shape.GetFaceVertexCountsAttr().Get()) == faces
    assert all(count == 3 for count in shape.GetFaceVertexCountsAttr().Get())
    print(f'Validated USDZ with {vertices} vertices and {faces} triangles')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--source-sha256', required=True)
    args = parser.parse_args()
    export_quicklook(args.source, args.destination, args.source_sha256)


if __name__ == '__main__':
    main()
