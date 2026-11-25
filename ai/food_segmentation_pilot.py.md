# Food segmentation pilot

Run with the TripoSR research Python and the repository on PYTHONPATH. Supply a new private output directory for each experiment.

```sh
project="$HOME/MenuAR-AI"
PYTHONPATH="$PWD" "$project/.venv/bin/python" -m ai.food_segmentation_pilot \
  /path/to/photo.jpg /path/to/new-run \
  --runtime "$project/.local/phase15-research" --assets "$project/.local/phase11"
```

The pilot copies the supplied input and estimates a binary mask using scikit-image random walker (0.26.0). It treats the frame as background and the central disk as foreground. A dish touching the frame, an off-center dish, or a cluttered background can break these assumptions. Inspect the saved mask before interpreting any mesh differences.

Both runs use the existing 512-pixel normalizer, TripoSR provider, mesh resolution and weights. The only experimental change is applying the estimated mask. Each result includes the processed image, GLB, runtime and checksums. The paired summary tracks the foreground fraction and device evidence status. A foreground fraction measures mask coverage. Accuracy requires an independent reference mask. Keep private captures outside Git.

Pass --attach-job with the matching private upload folder to export both meshes at a demo width of 24 cm using the existing Quick Look dependencies on PYTHONPATH. Attachment checks source and mesh hashes and installs the completed pair together. Look under My Generations, Level 3, to inspect it.

In the first private burger trial, the retained region covered 17.5% of the image. Visual inspection found missing bun, cheese and plate. This pilot needs mask improvement and physical AR review before promotion.
## U²-Net and reviewed plates

The automatic variant runs the small pretrained U²-Net checkpoint in CPU ONNX Runtime with a 320-pixel input and binary threshold of 128. Obtain the upstream [u2netp.onnx](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx) and place it under `.local/segmentation-weights/` in the model installation. The preview checks SHA-256 `309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8` before enabling the upload option.

For the paired CLI experiment add `--u2netp-weights PATH`. To include the visible part of the plate, add `--plate-outline outline.json` with an ordered array of normalized [x, y] vertices traced on the EXIF-oriented source. The assisted variant unions the polygon with the automatic mask and records the outline in the private report. The original, automatic and assisted runs have separate evidence folders.

On the saved phone image the automatic mask recovered more bun and cheese but omitted the plate. The manual outline retained the visible ceramic rim. In a separate check on the upstream RGBA hamburger composited over RGB (88, 111, 135), foreground IoU against alpha >= 128 was 0.361 for the center-seeded mask and 0.665 for U²-Net. This is a single synthetic-background mask comparison. Physical-device placement and generalization remain open.

The upload path also accepts the reviewed outline from the private web form and uses the same polygon union as the paired CLI experiment.

Explicit Food Only, Food + Plate and Complete Meal targets rasterize the user's selected regions in the EXIF-oriented image. The worker retains the unmodified automatic mask separately for comparison. Legacy unlabelled plate outlines still union with the automatic foreground. These modes record the human's target and do not constitute an automatic semantic classifier.
