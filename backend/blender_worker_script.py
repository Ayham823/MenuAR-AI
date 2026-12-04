"""Command-line worker for Blender's bundled Python. The pipeline launches one view at a time."""

import json
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector


def world(point):
    x, y, z = point
    return Vector((x, -z, y))


def session(point):
    x, y, z = point
    return (x, z, -y)


def author_mesh(scene, spec, palette, appearance):
    mesh = bpy.data.meshes.new(f"authored-{spec['instance']}")
    mesh.from_pydata([world(p) for p in spec["vertices"]], [], spec["quads"])
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    obj["instance"] = spec["instance"]
    scene.collection.objects.link(obj)
    material = bpy.data.materials.new(obj.name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = appearance["roughness"]
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = appearance["texture_scale"]
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*[v * 0.65 for v in palette], 1.0)
    ramp.color_ramp.elements[1].color = (*palette, 1.0)
    material.node_tree.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    material.node_tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    mesh.materials.append(material)
    return obj


def light(scene, name, location, power):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.shape, data.size = power, "DISK", 0.48
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = world(location)
    obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()


def prepare(spec):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.world = bpy.data.worlds.new("authored-neutral")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.13, 0.13, 0.13, 1)
    scene.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.35
    appearance = spec["scene"]
    objects = [
        author_mesh(scene, mesh, appearance["palette"][mesh["instance"] - 1], appearance)
        for mesh in spec["mesh"]
    ]
    light(scene, "authored-key", (0.35, 0.80, 0.40), appearance["key_watts"])
    light(scene, "authored-fill", (-0.42, 0.37, -0.30), appearance["fill_watts"])

    data = bpy.data.cameras.new("pilot-pinhole")
    camera = bpy.data.objects.new("pilot-camera", data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_spec = spec["camera"]
    pose = camera_spec["pose"]
    right, down, forward = (world(p) for p in zip(*pose["rotation"]))
    rotation = Matrix((right, -down, -forward)).transposed().to_4x4()
    rotation.translation = world(pose["translation"])
    camera.matrix_world = rotation
    i = camera_spec["intrinsics"]
    width, height = i["grid"]["width_px"], i["grid"]["height_px"]
    data.type = "PERSP"
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36.0
    data.lens = i["fx_px"] * data.sensor_width / width
    data.clip_start, data.clip_end = 0.01, 10.0
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    scene.render.threads_mode, scene.render.threads = "FIXED", 1
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.seed = spec["sampling_seed"]
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    bpy.context.view_layer.update()
    return scene, camera, objects


def raster(path, pixels, width, height, *, rgb=False, maximum=255):
    magic = "P6" if rgb else "P5"
    header = f"{magic}\n{width} {height}\n{maximum}\n".encode("ascii")
    with path.open("xb") as output:
        output.write(header)
        output.write(pixels)


def render(scene, camera, objects, spec, output):
    width, height = scene.render.resolution_x, scene.render.resolution_y
    scene.render.filepath = str(output / "preview.png")
    if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
        raise RuntimeError("Blender RGB render did not finish")
    image = bpy.data.images.load(str(output / "preview.png"), check_existing=False)
    image.colorspace_settings.name = "Non-Color"
    if tuple(image.size) != (width, height) or image.channels not in (3, 4):
        raise RuntimeError("Unexpected Blender RGB dimensions or channels")
    channels = image.channels
    pixels = image.pixels[:]
    rgb = bytearray()
    for y in range(height):
        for x in range(width):
            i = ((height - y - 1) * width + x) * channels
            rgb.extend(round(255 * max(0, min(1, c))) for c in pixels[i : i + 3])
    raster(output / "rgb.ppm", rgb, width, height, rgb=True)
    bpy.data.images.remove(image)

    evaluated = bpy.context.evaluated_depsgraph_get()
    rotation = camera.matrix_world.to_3x3()
    center = camera.matrix_world.translation
    forward = rotation @ Vector((0, 0, -1))
    i = spec["camera"]["intrinsics"]
    depth, instances, foreground = bytearray(), bytearray(), bytearray()
    for y in range(height):
        for x in range(width):
            direction = rotation @ Vector(
                ((x - i["cx_px"]) / i["fx_px"], -(y - i["cy_px"]) / i["fy_px"], -1)
            )
            hit, location, _, _, obj, _ = scene.ray_cast(
                evaluated, center, direction.normalized(), distance=10
            )
            instance = int(obj.get("instance", 0)) if hit else 0
            if hit and not instance:
                raise RuntimeError("Unexpected raycast object")
            mm = round(1000 * (location - center).dot(forward)) if instance else 0
            if instance and not 0 < mm <= 65535:
                raise RuntimeError("Blender metric depth outside the supported range")
            depth.extend(mm.to_bytes(2, "big"))
            instances.append(instance)
            foreground.append(255 if instance else 0)
    raster(output / "depth.pgm", depth, width, height, maximum=65535)
    raster(output / "instances.pgm", instances, width, height)
    raster(output / "semantic.pgm", foreground, width, height)
    raster(output / "validity.pgm", foreground, width, height)

    projections = []
    for p in spec["anchors"]:
        q = world_to_camera_view(scene, camera, world(p))
        projections.append((q.x * width - 0.5, (1 - q.y) * height - 0.5, q.z))
    meshes = []
    for obj in objects:
        evaluated_obj = obj.evaluated_get(evaluated)
        mesh = evaluated_obj.to_mesh()
        meshes.append(
            {
                "instance": int(obj["instance"]),
                "vertices": [
                    session(evaluated_obj.matrix_world @ vertex.co) for vertex in mesh.vertices
                ],
                "quads": [tuple(face.vertices) for face in mesh.polygons],
            }
        )
        evaluated_obj.to_mesh_clear()
    return {
        "version": bpy.app.version_string,
        "engine": scene.render.engine,
        "device": scene.cycles.device,
        "threads": scene.render.threads,
        "origin": session(center),
        "axes": [session(rotation @ Vector(axis)) for axis in ((1, 0, 0), (0, -1, 0), (0, 0, -1))],
        "projections": projections,
        "meshes": meshes,
    }


def main():
    spec_path, output = map(Path, sys.argv[sys.argv.index("--") + 1 :])
    spec = json.loads(spec_path.read_bytes())
    scene, camera, objects = prepare(spec)
    result = render(scene, camera, objects, spec, output)
    with (output / "observed.json").open("x", encoding="ascii") as handle:
        json.dump(result, handle, sort_keys=True, separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    main()
