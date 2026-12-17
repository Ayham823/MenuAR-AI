# Food-mask tests

A synthetic plated scene checks that food and plate masks match their drawn shapes, are
deterministic and follow COLMAP's PNG convention. The v2 recipe test mocks the engine and checks
that both masks are written, the post variant passes no feature masks, the engine is pinned to one
thread and the receipt records the mask method. Version and recipe ids must match. Real COLMAP
runs are recorded in `evaluation/real_food/FOOD-MASK-V2-BREAD.md`.
