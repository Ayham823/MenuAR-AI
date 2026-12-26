# Score food masks

`run` scores one method on one split of a photo list and refuses to overwrite a result. `show`
prints the mean, the median, and how many photos reach 0.8 or stay under 0.5.

Each kind of reference is reported on its own and never mixed: `box` (drawn by a person), `mask`
(published, made with tools) and `outline` (traced; the report says by whom). Overlap is
intersection over union. The photos and the list stay outside Git. Tests: `tests/test_food_mask.py`.
