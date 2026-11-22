# Fresh upload through the local MenuAR site

The loopback site accepted the public TripoSR burger fixture through its
normal upload form APIs. The browser session was established by opening
the upload page. TripoSR generated a new GLB on CPU and the worker exported
its corresponding Quick Look USDZ. The test used the local app at commit
`387a7878e804bb8bdc303cf7298c0951d9c9dfeb`.

| Observation | Result |
|---|---|
| Job ID | `369c61a2-0a7c-4bfa-bf69-b476af01beca` |
| Upload to result | 115.79 seconds |
| TripoSR inference and export of GLB | 90.45 seconds, four CPU threads |
| Mesh | 2,184 vertices, 4,364 faces |
| GLB | 88,288 bytes |
| USDZ | 68,678 bytes |
| Target width | 27.5 cm test input |
| Device placement | Pending on physical iPhone and Android |

The test checked owner review and publication, the menu QR response, the
served GLB and USDZ, the USDZ archive and checksum, and withdrawal of the
USDZ URL after unpublishing. The 27.5 cm target was supplied as a test value.
The real plate in the source image was unavailable for measurement.

The Results exhibit is an archived copy of the same measured output. Its
QR is for that evidence page. The restaurant app's QR flow was exercised
over local HTTP; physical placement still needs a separate recording.
Use the [phone evidence template](../templates/AI_AR_EVIDENCE.md).
