# Worker GLB checks

The worker accepts generated models up to 16 MiB. This local delivery check
requires the GLB 2.0 header, exact chunk lengths, a mesh and one embedded
binary buffer. Image URI fields are rejected so the delivery contract is a
single file. This is a deliberately narrow check for generated assets. Use the
Khronos validator for full glTF conformance and a viewer for visual quality.

See the [glTF 2.0 binary format](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#glb-file-format-specification).
