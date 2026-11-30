# CPU environment smoke tests

The standard-library test runner imports the locked PyTorch CPU build, checks that CUDA and HIP are absent from that build, and verifies tensor arithmetic and automatic differentiation on a small synthetic vector.

From the repository root run `uv run --locked --no-sync python -m unittest discover -s tests -v` after syncing the environment. The tests use no external data, model weights or training and report Python/PyTorch environment behavior only.
