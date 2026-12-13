# Paired P03 view trial

From the project root in the locked CPU environment run `uv run --locked --no-sync python -m ai.view_trial trial-output`. Use a new private directory with an existing parent. Keep the output outside Git. There are no input files or network operations. The CLI refuses to replace prior evidence. Treat a run without a complete result.json as incomplete.

The fixture supplies two grayscale images from ai.layered_shape and the intrinsics to ai.incremental. The first baseline fixes the scene gauge. ai.next_view ranks six camera poses before any of those frames are rendered. Each pose is used exactly in the simulator. Three additional, unranked controls probe two translations and the midpoint between the original cameras. The midpoint is an exploratory control added after initial failures. Each trial reruns the same two images plus exactly one extra frame. Each initial cloud must equal the original. Frame poses and reference depths are withheld from estimation.

The private result.json links calibrated PNGs and PLYs by SHA-256. It records model-free feature and ranking profiles, estimates, references, observation residuals, per-trial reconstruction wall time, track changes and failures. A rejection retains the original point count with null increments and no added PLY. Diagnostics count first-image matches on known baseline tracks whose reference reprojection is within two pixels of a matched target. They skip missing depths and projections behind the camera and do not test occlusion or replace the engine's consensus check.

Depth error is the median of |estimated Z / reference Z − 1| using the first camera's visible surface at each original track's first pixel. The same original subset is evaluated after each accepted view. Camera-centre distances are in scene units. The estimated count can rise while the paired depth error hardly changes. No physical size, mesh quality, capture policy superiority or generalization to food follows from this one fixture.

Run `uv run --locked --no-sync python -m unittest discover -s tests -p test_view_trial.py -v`. The check uses the existing locked dependencies and isolates Torch in a child process.
