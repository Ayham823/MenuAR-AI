
# Training Smoke Test Verification

## Purpose
Verify that PyTorch calculates the correct
gradient and updates the weight.

## Test
Checks the expected gradient and weight
after one gradient descent step.

## Execution
python -m pytest -q tests/unit/test_smoke_test.py

## Expected Result
1 passed
