# Generated Quick Look delivery

The local integration run uploaded the
[official TripoSR burger example](https://github.com/VAST-AI-Research/TripoSR/tree/107cefdc244c39106fa830359024f6a2f1c78871/examples)
through the app. Its job ID was `20749f04-c201-4042-a53d-9b2bd42cad13`.
The API normalized the source PNG before TripoSR consumed it. The worker used
the pinned [CPU runner](https://github.com/Ayham823/MenuAR-AI/tree/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f)
with PyTorch 2.15.0+cpu, four threads and mesh resolution 48.

| Measurement | Value |
|---|---|
| Original upload SHA-256 | `2f16cb1f2bb932ae643cd4acc09bb6ecb51c84eca32dd5a7c71ea4980b40b51a` |
| Normalized input SHA-256 | `b52e35ccd112add58741fd44ae817d9ac5c152e9f9dc187e49fb41a0bc20e462` |
| TripoSR elapsed time | 53.50 s, excluding export and HTTP |
| Peak TripoSR memory | 1,898.6 MiB |
| Reconstructed mesh | 2,184 vertices and 4,364 triangles |
| GLB | 88,288 bytes, `9103ae87bc48fbfd24d65d69af48de62e16142f3053919056402617c1d68d473` |
| USDZ | 68,678 bytes, `f50297856f0f9b97ecdf0cf2f5467760e304312ba87f6d1d61543cc230ae5df5` |

The exporter reopened the package and matched the vertex and face counts.
The local API test confirmed HTTP 404 before publication, checked the menu
QR response, verified that the customer metadata supplies the published job's
USDZ URL and checked the package digest, HEAD and range response. The package
and GLB both returned HTTP 404 after unpublishing. The local backend suite
also covers replacing the input and preserving the GLB after export failure.

Repeat with the [worker and phone instructions](../../backend/README.md#generate-an-iphone-quick-look-package).
The automated run verified the package and HTTP flow. The physical iPhone
test should capture the new job opening in Safari and being placed on a
surface. Track that observation under [the iPhone issue](https://github.com/Ayham823/MenuAR-AI/issues/79).
