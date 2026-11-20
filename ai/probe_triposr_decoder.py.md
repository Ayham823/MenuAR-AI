# Probe real decoder optimization and resume

The CLI loads the pinned TripoSR decoder and a previously generated real scene latent. It fits decoder parameters against 256 fixed synthetic occupancy targets, checks finite nonzero gradients and weights that actually change, saves decoder and Adam state, and compares the continued step to a fresh decoder restored from that checkpoint. The comparison requires exact matching parameter tensors in the measured environment. Outputs stay outside Git and the JSON report records hashes, timings and test evidence.

Requires the TripoSR CPU environment and a `scene.pt` generated with `--save-latent`. Run instructions are in `docs/research/PHASES_0_11.md`. A locally produced tensor is loaded using PyTorch's weights-only interface. Real food supervision, adaptation of the full architecture, representative hardware performance and model quality are outside this probe.
