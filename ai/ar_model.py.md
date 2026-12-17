# AR model packages

Dependency-free GLB and USDZ writers for phone AR (`scripts.phone_ar`). `points_mesh` turns a
sparse cloud into coloured octahedra; `normalize` puts the model on the floor (Y up) and either
resizes it for display (`scale.status = display_only`) or applies a verified metric factor.
Checked with the Khronos glTF validator (0 errors, 0 warnings) and the OpenUSD 25 validation
registry including the USDZ package validators (0 errors) on the L05 authored package.
Windows COLMAP writes CRLF PLY headers. The reader locates the terminator with
the header's line endings and leaves the binary vertex payload byte-for-byte intact.
