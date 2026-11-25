# Metric dimensions from a known rectangular reference

This research baseline runs on CPU using NumPy. An operator marks four reference corners and two endpoints for each desired length in a photograph. The estimator rectifies the reference plane, computes metric endpoint distance, and reports sensitivity to coordinate and ruler uncertainty. It can measure a coplanar footprint width/depth or plate diameter from a horizontal view. A side view with a vertical reference can measure height if the selected endpoints genuinely share that plane. It supports several separately calibrated views of the same capture, one observation per dimension. Food detection, monocular learned depth, triangulation, volume inference and automatic AR rescaling are outside this baseline.

## Commands

From the checkout in the existing NumPy research environment:

```bash
python -m research.reference_dimensions estimate data/examples/planar_reference_synthetic.json
python -m research.reference_dimensions evaluate data/examples/planar_reference_synthetic.json
python -m unittest discover -s tests/unit -p test_reference_dimensions.py -v
```

For real data supply a private JSON file with the same structure. Save the JSON output alongside the experiment, with the Git revision, NumPy version and capture protocol. The bundled fixture consists entirely of constructed coordinates. Its 15 cm width, 8 cm depth and 20 cm plate diameter demonstrate the arithmetic. Height abstains without a calibrated side view. No food prediction or physical AR accuracy has been established.

## Capture and ground-truth schema

The root object has `schema: "planar-reference-v1"` and an array `captures`. Field names and coordinate ordering appear in the runnable [example](../data/examples/planar_reference_synthetic.json).

| Field | Definition |
| --- | --- |
| `capture_id`, `object_id`, `data_kind` | Unique capture identifier, stable physical-dish identifier and either `synthetic` or `measured-food`. Keep every image of one dish in the same split. |
| `rights_record`, `measurement_method` | Private rights-record identifier and method used for independent ground truth. For measured-food evaluation these fields and `object_id` are required. Use a ruler/caliper and record date, operator, repeat readings, instrument resolution and food state in the capture record. |
| `views[].image_size_px`, `image_sha256` | Width and height of the precise EXIF-oriented image used for annotation, plus its SHA-256. Use an undistorted image for visibly distorted lenses. Preserve source and oriented image separately. A digest is required for each measured-food view. |
| `plane`, `coplanar_confirmed` | `horizontal` for footprint or plate, `vertical` for height. Set the flag only after checking the reference and both measurement endpoints lie in the same physical plane. One view can measure several dimensions in its plane. |
| `reference.size_cm`, `reference.corners_px` | Measure both sides of a flat rectangular marker in cm. Order the image corners as (0,0), (width,0), (width,depth), (0,depth) around the perimeter. Pixel origin is top left. A smaller marker increases sensitivity during extrapolation. |
| `pixel_tolerance`, `reference.tolerance_cm` | Positive maximum coordinate displacement in pixels and nonnegative side-length tolerance in cm. Estimate these from repeated landmark placement and instrument resolution. |
| `endpoints_px` | Map each of `width`, `depth`, `height`, `plate_diameter` to two oriented-image points. Match the ruler's direction, slice, landmarks and physical extent. The plate marker must be at rim elevation for rim-diameter measurement. |
| `ground_truth_cm` | For evaluation supply independently measured positive lengths by dimension. Omit unknown ground truth. The prediction function never reads this field. Preserve a reference for a missing camera view to count abstention. |

Use a flat calibration surface sharing the footprint plane. The top silhouette of tall food generally has a different depth from a tabletop marker. For height, align a vertical reference with the food's measured cross-section. Capture another view or obtain depth information if the physical plane cannot be confirmed. The app's fallback display width and uncalibrated food photographs cannot supply metric ground truth.

## Estimation, uncertainty and evaluation

Four non-collinear corner correspondences determine an image-to-rectangle homography. The implementation normalizes image coordinates, solves the eight linear equations, checks convexity and conditioning, and rejects measurements beyond the plane horizon. The two transformed points give one distance in cm. Scale varies with position in the perspective image. [OpenCV projective transformation documentation](https://docs.opencv.org/3.4.3/da/d6e/tutorial_py_geometric_transformations.html)

The reported `sensitivity_95_cm` contains the central 95% of 256 deterministic perturbation samples (seed 42), using independent uniform coordinate and marker-size variations within the supplied tolerances. It describes sensitivity to those assumptions. It does not estimate bias from lens distortion, incorrect coplanarity, mislabeled corners or incorrect marker size. Nominal measurements abstain for unconfirmed or missing references, wrong planes, small/degenerate references, invalid projection, fewer than 95% valid perturbations or relative sensitivity above 20%. The 8-pixel-tolerances minimum reference edge, condition and sensitivity limits are initial numerical safeguards awaiting empirical calibration.

Evaluation reports coverage, counts of measured, estimated and abstained cases, mean absolute error in cm and mean absolute percentage error per dimension and data kind. With zero estimated cases the error fields are null. Report the coverage alongside all errors. Results are capture-level; repeated views are associated with a capture. Repeated captures from one plate require dish-level aggregation before making confidence claims about independent dishes. Register the held-out set and compare each future method on the same captures including failures. Physical AR scale must be measured separately on each supported device.
