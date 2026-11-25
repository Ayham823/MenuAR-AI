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
