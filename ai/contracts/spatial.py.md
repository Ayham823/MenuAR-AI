# Spatial records

Interprets rectified camera intrinsics, pose and image-registered depth. Projection returns points in the declared camera frame, followed by the explicit camera-to-session transform.

**Dependencies.** Core and capture contracts plus standard-library math.

**Verification.** Geometry tests cover transforms, reflection, unit mismatch, projection, depth modes and invalid samples. The [contract reference](../../docs/02-architecture/stage-04/AI-CONTRACTS.md) gives conventions and the full test context.
