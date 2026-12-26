# Food-mask tests

Drawn scenes check that each method finds the drawn food, that `box-cut-v3` needs no white plate and
leaves a plain photo empty, that the same photo gives the same mask, that linked photos overrule one
wrong choice, that masks follow COLMAP's PNG convention, and that each kind of reference is scored
on its own. The settings search must refuse a tune photo that is not CC BY 4.0, and count every dish
the same. Results on real photos are in `evaluation/real_food/FOOD-MASK-V3.md`.
