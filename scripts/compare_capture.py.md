# CPU capture comparison

The optional matcher script measures SIFT, ORB and P03 features on identical gray rasters.
Its geometric check fits on one subset of matches and checks a deterministic reserved subset
before testing spatial spread and homography dominance. These are engineering diagnostics.
An optional manually marked rectangle is a sensitivity check rather than an independently
annotated food mask. The output does not estimate calibration, depth or physical scale.
