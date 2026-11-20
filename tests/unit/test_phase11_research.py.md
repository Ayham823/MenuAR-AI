# Research tool regression tests

Development-only tests cover order-independent object-level assignment, holdout preservation, rerun protection, image derivation and cleanup after a late failed record. An aligned synthetic box pair gives IoU/SSIM 1.0, a translated box lowers mask IoU, and the evaluator rejects a locked view. Inputs are small local fixtures and temporary files. The outputs are unittest or pytest results. No model weights, external requests or GPU are needed. Install `ai/requirements-tools.txt` and run `python -m unittest discover -s tests/unit -p test_phase11_research.py -v`.
