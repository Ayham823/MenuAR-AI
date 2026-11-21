# Quick Look exporter

The exporter checks the recorded GLB digest before conversion. It maps the
recorded example's vertical axis to USD's vertical axis, sets the mesh's base
at ground level, assigns an approximate 24 cm horizontal extent, and carries
vertex colors into a USD Preview Surface. OpenUSD creates the ARKit package.
The exporter reopens the package and checks the recorded number of vertices
and triangles. This structural check complements physical iPhone testing.
