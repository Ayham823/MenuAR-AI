# Mobile public menu and dish pages

The `/menu/{owner_id}` page reads the matching public menu JSON and displays public dish links. The share section loads its QR image when expanded. `/view/dishes/{dish_id}` reads the public dish endpoint and loads the model viewer only for a single dish. The template is localized in Arabic. Owner and dish strings are inserted with `textContent` so descriptions remain text.

The dish page requests available WebXR, Scene Viewer or Quick Look through the pinned viewer, keeps interactive 3D controls available and always offers a direct GLB download. Viewer and AR failures show the available action. The mock provider remains labeled. The viewer script requires network access to its CDN, while the menu, QR and GLB routes are local.

Use the local workflow described in `backend/README.md`. Verify a published dish in a separate browser session, then unpublish and verify its menu entry and dish page disappear on the next request.

The customer viewer identifies a TripoSR reconstruction or the fixed mock
output using the published dish metadata.

When the public response includes `quick_look_url`, the viewer sets its
`ios-src` to the server-generated USDZ. Inspect this attribute on a published
job and verify native placement on an iPhone. Existing GLB controls remain
available for every job.

The TripoSR viewer rotates the recorded Z-up mesh to Y-up before loading it,
starts from an elevated front view and adds a soft contact shadow. The
display transform does not change the GLB bytes or the separate USDZ.
