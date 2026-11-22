# Live preprocessing-level upload

The local `/ai/preprocessing` page queued the public burger fixture as job
`e0b6bb5b-c91d-423b-b0fd-277b2d86d096`. The worker used the same pinned
TripoSR runner and weights as the baseline, after alpha cropping, resizing,
and padding to 512 pixels. For an opaque image the routine retains the full
foreground rectangle. It does not infer a segmentation mask.

| Measurement | Observed |
|---|---|
| Upload to ready | 54.26 seconds on the development CPU |
| TripoSR runner | 44.09 seconds using four threads |
| Generated mesh | 1,875 vertices and 3,762 faces |
| GLB | 76,124 bytes |
| USDZ | 57,446 bytes |
| Physical phone placement | Pending |

The processed input checksum and generated GLB checksum match the archived
preprocessing experiment. The HTTP test checked publication and revocation.
The 27.5 cm width was a test setting.

This is one run in a different execution session. It does not measure a
speed or quality improvement over the baseline. For a controlled comparison,
queue both levels with the same image and use consistent device conditions.
