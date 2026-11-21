# Photorealistic Food AR

The primary delivery path is a food upload, 3D generation, owner review,
publication, QR scan and placement on the customer's table. Keep a browser
3D fallback. The public showcase demonstrates that path using recorded
assets. Private project planning stays in the protected Control Center.

## Implementation order

1. Show both existing burger meshes upright. Compare the two inputs at the
   same view and lighting. Document geometry defects separately from display
   defects. The viewer and Quick Look exporter map TripoSR's observed Z-up
   output onto a Y-up display. The original GLB and its run digest are retained.
2. On physical devices, scan the menu QR from a second screen, open the
   published dish, place it on a table, then move the device around it. Record
   device, operating system, entry URL, job/build IDs and the observed result.
   Test Safari/Quick Look on iPhone and Scene Viewer or an available AR mode
   on Android. Exercise the browser 3D fallback separately.
3. Record plate diameter from the physical reference, elapsed time to
   placement, initial size, rescaling, rotation, and drift during a repeatable
   walk-around. The existing USDZ uses a display width of about 24 cm.
   An actual size claim requires measured plate dimensions. Compare material
   appearance under two documented lighting conditions.
4. Compare stronger single-image baselines on the same authorized images.
   Measure shape, texture, artifact sizes and generation/transfer times.
   Compare with matched references where available. Document failures and
   report the original image, prepared input, model, run and configuration.
5. Build the multi-view pipeline on owned or licensed captures. Keep each
   physical object in a single split. Compare single-view and multi-view on
   the same objects and held-out reference views.
6. Run matched food fine-tuning and FAAR only after the data and training
   feasibility checks. Compare uniform and adaptive sampling under identical
   initialization, trainable parts, splits and training budgets. Report null
   or negative results as observed.

## Input modes

| Mode | Inputs | Current status |
|---|---|---|
| Quick AI | One RGB photo | TripoSR CPU development path is available. Existing meshes use vertex colors. |
| High Quality | Overlapping views of the same dish | Planned. Requires a tested multi-view reconstruction path and paired references. |
| Studio Quality | Organized views under consistent light and a scale reference | Planned high-fidelity target. Validate surface appearance and size in phone AR. |

## Candidate baselines

| Candidate | Compute and scope |
|---|---|
| TripoSR | Current pinned CPU baseline. Preserve its original measured outputs and use it for regression comparisons. |
| TRELLIS.2 | Microsoft documents an NVIDIA GPU with at least 24 GB. Verify the exact checkpoint terms before use. [Official repository](https://github.com/microsoft/TRELLIS.2#prerequisites). |
| Hunyuan3D 2.1 | Tencent documents 10 GB for shape, 21 GB for texture and 29 GB for both. Review territorial and redistribution terms before commercial or hosted use. [Official setup](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) and [license](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE). |

MenuAR's current CPU setup supports the baseline. Neither new candidate has
been run on MenuAR food inputs. Source materials and references for the
planned calibrated comparison require authorized access, including
[MetaFood3D](https://lorenz.ecn.purdue.edu/~food3d/) if used.

Use geometric and matched-view scores when reference assets support them.
Record blind side-by-side human ratings for shape, texture and resemblance
to the actual dish. Record physical phone observations separately from
rendered screenshots and automated HTTP tests. Photorealism remains the
target until those comparisons and device tests support the claim.
