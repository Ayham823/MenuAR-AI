# Sampling regression tests

These tests check the mathematical behavior shared by the matched pilot arms. They cover category mass, exploration, training difficulty, removal of balancing, duplicate index handling, fixed uniform sampling, invalid batch rejection and reproducible checkpoint restore.

Run `python -m unittest discover -s tests/unit -p test_faar_sampling.py -v`. The tests require only Python, use no model weights and run in hosted CI. The measured CPU pilot separately tests the combined TripoSR decoder, Adam and sampler checkpoint on a local fixture.
