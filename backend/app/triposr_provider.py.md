# TripoSR worker provider

The provider launches the existing pinned research runner using an explicit
Python executable and working directory. The API and mock worker keep their
small dependency set. The research runner validates the upstream source and
weight hashes and runs offline on CPU.

Each invocation stages output in a temporary job subdirectory. The model and
its provenance are moved into the job directory only after a successful exit
and a matching result envelope. The worker checks the model before it commits
the successful job state. A timeout, nonzero exit or invalid result leaves the
job failed. The subprocess does not inherit a Python import path override.

Use the [worker setup](../README.md#run-with-triposr-on-cpu) to select this provider.
The preprocessing level calls the pinned runner's existing image normalization
routine before using the same weights and reconstruction settings.

Level 3 prepares the CPU U²-Net mask in the research environment and reuses Level 2 normalization.

When a job contains a reviewed outline, its path is passed to the research subprocess alongside the original image.
