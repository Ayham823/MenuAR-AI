# One tool to measure a model (25 December 2026)

**Question.** Can one command measure a model's accuracy, completeness, size, volume and time, and can
its numbers be trusted?

**Answer.** Yes for what was tested. It gives the saved **1.57 mm** for the steak again, from the original
photos on. It reports all five errors that were put into seven known models. Its volumes match the
published ones of 253 scanned objects (median difference 0.03 %, largest 1.8 %).

Values: [`geometry-score-2026-12-25.json`](geometry-score-2026-12-25.json). Use:
[`scripts.geometry_score`](../../scripts/geometry_score.py.md).

## 1. The steak result

Surface v2 was built again from the same 12 photos. The GLB and USDZ files are identical to the saved ones
byte for byte, and so is the score. Both photo sets of [DEPTH-REFERENCE](DEPTH-REFERENCE.md), measured
with the new tool:

| | Selected photos | Earlier fixed choice |
| --- | --- | --- |
| Accuracy: median height error | **1.57 mm** | 6.08 mm |
| Accuracy: within 2 mm, of the covered part | 64 % | 14 % |
| Completeness: food covered at all | 82 % | 87 % |
| Completeness: whole food within 2 mm | **52 %** | 12 % |
| Height (reference 45.8 and 45.7 mm) | 46.9 mm (+2 %) | 35.9 mm (−21 %) |
| Volume of the covered part | 138 ml (+1 %) | 119 ml (−16 %) |
| Volume of the whole food in the reference | 157 ml | 157 ml |
| Building time on 24 December | 618 s | 542 s |

- **Median error alone looks too good.** Only half of the food is present within 2 mm.
- **The +1 % volume is for the covered part.** The whole food has 157 ml above the sheet, so the model
  alone would give 12 % too little.
- Most of the time goes into the depth maps (435 of 618 s). The new build took 671 s with other work
  running on the PC.

## 2. Errors put in on purpose

`check` changes a known model and compares the report with the true change. Models: an authored dome, two
food packages, a peeler, a whisk and a colander from HILO, and the plastic burger replica (display size).

| Put in | Reported |
| --- | --- |
| Nothing | 0.00 mm |
| 5 % larger | Sides +4.99 to +5.00 %, volume +15.76 % (true: +15.76 %) |
| 10 % taller only | Height +9.99 to +10.00 %, length 0.00 % |
| 3 mm higher | 2.99 to 3.01 mm |
| 2 mm thicker on every side | 1.99 to 2.00 mm |
| 18 to 31 % of the surface removed | Completeness is 0.2 to 2.1 points above the share that is left, because the first millimetre beside the cut still counts |

On the real steak, a lift of 5 mm moved the reported height by 5.01 mm and the median height
difference by 4.93 mm.

The check also caught a fault in the first version of the tool. It gave 0.2 mm for a model compared with
itself, because it missed very thin triangles. That was fixed before the numbers above.

## 3. Published sizes

[HILO](https://zenodo.org/records/15263380) (CC BY 4.0) lists volume and size for its scans. The tool read
the 253 simplified meshes:

- **Volume:** 229 objects are within 0.1 %, 252 within 1 %. The 33 food packages are all within 0.05 %.
- **Size along the scan's axes:** 222 objects have all three sides within 1 %. The other 31 differ by up
  to 15 % although their volumes agree. The cause was not checked.

## Limits

- HILO's volumes come from the same scans, so this tests the calculation, not the scanner.
- There is still only one real dish with a measured shape, seen from above. Its volume includes the plate
  and has not been compared with a measured volume.
- `mesh` needs a model that is already in the reference's position. It does not align models.
- Accuracy from `mesh` (nearest surface) and from `depth` (height) are different measures.
