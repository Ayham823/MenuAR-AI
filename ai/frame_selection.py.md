# Repeat-photo selection (`frame-selection-v1`)

`select(images)` marks photos that show an unmoved view as `repeat`, keeps the sharper of two
repeats, and sets `gap` where too few tracks survive to the next kept photo. It uses optical flow
only. The limits (0.5 % of the width, 35 % of tracks) were set on one Nutrition5k video. Results:
[POSE-TRUST](../evaluation/real_food/POSE-TRUST-AND-SELECTION.md). Tests:
`tests/test_frame_selection.py`.
