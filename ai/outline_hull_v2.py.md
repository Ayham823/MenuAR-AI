# Closed model from outlines, version 2 (`outline-hull-v2`)

For smooth food such as a bun. Version 1 needs linked points on the food and stops with
`no_food_points` when there are none. Version 2 finds the food from the outlines alone. Version 1 and
its results stay as they are. Results: [BENCHMARK](../evaluation/product/BENCHMARK.md).

`python -m ai.outline_hull_v2 <photos> <new folder> --id <name> [--hold-out 4]`

| Step | What it does |
| --- | --- |
| Cameras | COLMAP links the photos. If fewer than 80% are linked, the same matches are tried again with lower limits. A model whose photos share under 50 points each is marked `photos_weakly_linked`. From 48 photos on they count as frames of one walk around the food: each is matched with the next six, and 40 that stand far apart shape the model |
| Outlines | Box Cut v3, chosen so that the photos agree. An outline that contradicts the others is dropped and named in `photos_dropped` |
| Second look | The shape that 75% of the photos allow shows where an outline misses a part, such as a bun with glare on it. Each photo is cut again with the food colours of all photos |
| Place of the food | Where the rays through the middles of the outlines meet |
| Up and table | Up comes from the level of the phone. The table height comes from linked points around the food, if they show a plane that agrees with it |
| Shape | The outer hull of the outlines. The cone below the food is cut off, thin splinters are removed, and so is a slab at the bottom that has the colours of the table |
| Colour | From up to 40 photos, without their background |

**Photos.** At least 6 linked photos and no gap wider than 120° around the food. Best is one slow walk
around the food, saved as about 90 frames in order: four of five real burgers were built this way,
each twice, and none passed the check from 12 or 24 frames. 60 frames were enough for two of four. Part of the walk should be at a low angle, under 35° above the
table. Without it the top becomes too pointed. A printed or patterned mat helps the linking most.

**Estimated, never measured.** `estimated` in the summary lists it: the height of the base, the up
direction when no table was found, the top without low photos, and weakly linked cameras. Hollows are filled, and the underside is
invented. There is no real size.

**Failure reasons.** `no_registered_model`, `insufficient_linked_views`, `insufficient_view_coverage`,
`views_too_similar`, `too_few_usable_outlines`, `outlines_do_not_agree`, `insufficient_table_points`.
Tests: `tests/test_outline_hull_v2.py`.
