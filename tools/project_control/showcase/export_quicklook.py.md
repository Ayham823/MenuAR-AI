# Quick Look exporter

The exporter checks the GLB digest before conversion. The showcase and
opt-in app worker use the same exporter. It maps the
reconstruction's vertical axis to USD's vertical axis, sets the mesh's base
at ground level, uses the measured target width when provided, and carries
vertex colors into a USD Preview Surface. OpenUSD creates the ARKit package.
The exporter reopens the package and checks the recorded number of vertices
and triangles and verifies the horizontal width in metric units. The default
24 cm width is for examples without a measurement. A target width scales the
whole mesh uniformly. Physical accuracy also depends on plate geometry and
the behavior observed on the iPhone.
