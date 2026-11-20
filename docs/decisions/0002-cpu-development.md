# ADR 0002 Use CPU for foundation and record unavailable training compute

Date: 2026-11-20. Status: compute constraint confirmed by the user; training
architecture remains open. Tracking: G0-14, G0-15, G1.

Inspection found Intel Iris Xe and torch 2.15.0+cpu with CUDA unavailable.
The user explicitly confirmed there is no other GPU currently available.

Continue documentation, policy tests, dataset contract work, license inspection,
model-code inspection and application development on CPU. Do not represent the
scalar autograd smoke test as Image-to-3D inference/training feasibility.

Before selecting training compute, assess whether a candidate stage can execute
with available memory and a practical runtime. If not, prepare an explicit
resource decision: academic/laboratory access if obtainable, borrowed compatible
hardware, or a separately costed cloud option. No resource access or expenditure
is assumed or provisioned by this decision. Changes to the research question
require a documented team/supervisor decision.

G1 remains open until real model inference, gradients, parameter updates,
checkpoint/resume and resource measurements are demonstrated. Cost and schedule
must be revisited before committing to full E1/E1-F experiments.
