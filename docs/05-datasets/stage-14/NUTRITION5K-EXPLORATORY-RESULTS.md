# Stage 14 Nutrition5k exploratory intake and visual inspection

## Scope and result

On 5 December 2026, MenuAR AI acquired exactly six approved publisher objects into owner-controlled, access-restricted Windows quarantine. Object data bodies totaled **1,639,098 bytes**, the full authorized cap. The execution checkout was merge `56da1ace0b45d464f44d48999b2a236092bfff4c` (tree `c09519091b4c2bffba5c01529a20453eaec13e8c`). The three scans remain **one ancestry-unresolved exploratory cohort**. The independent-plate gate remains in force; the run made zero Dataset Registry writes and issued zero dataset pins.

The private authorization record identifies the actual operator and Windows custodian, the six pinned object versions, the authorized visual-inspection purpose, and private retention through Stage 14 review. The retention decision is due for reassessment by 4 January 2027. Any further use or transfer depends on separate authority. The public receipt below omits the operator and custodian identities and contains no media.

## Acquisition and integrity

Both pinned upstream training-index copies and the three source metadata rows were verified against [the corrected shortlist](NUTRITION5K-TRAIN-SHORTLIST.json). Each scan was present in both training indexes. The rows came from `dish_metadata_cafe1.csv`, generation `1623822481670671`, SHA-256 `881df31f27c2343d0ce219964527e0796f6ddadd60701ce6840fa801e8c2a960`. Each row digest and scan ID were checked before normalization, with zero trailing unmatched columns. Ingredient metadata is publisher-reported and separate from any independent geometry reference.

The existing bounded acquisition path retrieved each exact generation with the pinned ETag as a precondition. Length, generation, response ETag, publisher CRC32C and MD5, and local SHA-256 all matched. PNG inspection checked every chunk CRC and used bounded full pixel decoding. Every RGB file is non-interlaced RGB8 and every depth file is non-interlaced 16-bit grayscale. Original files remain byte-for-byte intact.

| Scan | Object | Bytes | Publisher generation | Local SHA-256 |
| --- | --- | ---: | --- | --- |
| `dish_1558544427` | `rgb.png` | 435,193 | `1623824464993174` | `63e78864cbe58be1859cd7320b4a85444bc8f669f91dd855413a0b79c27e27d7` |
| `dish_1558544427` | `depth_raw.png` | 190,725 | `1623824464919861` | `ba3400de52091f3f60cd35a17f545431e99ea9802170b1db376278d6a453c5d7` |
| `dish_1562686492` | `rgb.png` | 236,551 | `1623824490557489` | `048e9e925e41a0bd252d51cf5f15fc79772b81be236cad7ad9c9d97cf66a9c69` |
| `dish_1562686492` | `depth_raw.png` | 187,127 | `1623824490571048` | `7e61c602fdfca9ea14f009f953ebe2af014dfaeb6ef88c461739aa50bc0fd99a` |
| `dish_1567525637` | `rgb.png` | 384,656 | `1623824448703288` | `e00a502f6f9f618cd95b280ecdad73d731c0c046081d0d9d133ff70d593fa8d9` |
| `dish_1567525637` | `depth_raw.png` | 204,846 | `1623824448647463` | `4a08399e65fb305c163f1d1cf6d3a1b33425ceee4e68d28bab30e548b8655ca0` |

## Actual measurements

All pairs decode to a **640 × 480** grid of 307,200 pixels. The [pinned publisher README](https://github.com/google-research-datasets/Nutrition5k/blob/c1f80d7227568cd2e3e8dd6ea214f6b08d5cccf1/README.md#overhead-rgb-d-images) describes 0.1 mm per stored unit and a 400 mm cap. Every file had nonzero values above 4,000 units and no values exactly at 4,000. Counts below distinguish zero/missing from the above-cap values. Nominal percentiles use only values from 1 through 4,000 and cover the full frame, including the plate and background. Raw maxima below are equivalent values under the stated unit conversion, pending publisher clarification. The visual inspection showed that above-cap values often cover the area beyond the dish, and that some zero samples also occur within the dish raster. This is a qualitative observation without segmentation or calibrated registration.

| Scan | Zero/missing | Above 400 mm | Raw max under stated scale | Nominal p05 / median / p95 (mm) | Publisher metadata |
| --- | ---: | ---: | ---: | --- | --- |
| `dish_1558544427` | 47,207 (15.37%) | 131,871 (42.93%) | 430.8 mm | 341.5 / 355.9 / 395.0 | Eggs, 103 g, 160.16 kcal |
| `dish_1562686492` | 41,248 (13.43%) | 61,454 (20.00%) | 1,805.5 mm | 339.5 / 355.7 / 370.7 | Chicken apple sausage, 100 g, 160.00 kcal |
| `dish_1567525637` | 48,672 (15.84%) | 86,119 (28.03%) | 599.7 mm | 304.0 / 339.6 / 379.5 | Eight publisher ingredient records, 81 g, 153.26 kcal |

Capture-specific intrinsics, distortion, depth-to-RGB transform and registration were unavailable for the selected media. The report includes side-by-side images and a same-grid overlay for qualitative inspection. Metric projection, food dimensions, volumes, and point clouds remain unverified. Release-specific camera calibration and clarification of above-cap samples are required before depth is used as a metric reference.

## Local evidence and review

The private package contains `index.html`, original RGB and 16-bit depth PNGs, original and normalized metadata, colorized depth, status masks, contact sheet, full percentiles and histograms, and authorization, transfer and package receipts. A reviewer with local custody can open `index.html` directly, compare the same-grid overlay, and check every entry in `evidence-manifest.json` with SHA-256 and file size. The six display links resolve to the original quarantine files by same-file aliases. All 29 manifest entries and six aliases were checked. Private evidence totaled 2,607,020 unique payload bytes before adding the 5,162-byte manifest. No raw data or private credential information is in Git.

| Evidence | SHA-256 |
| --- | --- |
| Acquisition receipt | `313f6bfeba237475999721c3419650bbe64d8570f00e4a12348b4780f10f6772` |
| Visual analysis | `1fadbb5cd6dab8701ea941983bf2cd83b1b8127d72a7dca0d0b3fe73a5132d02` |
| HTML | `aa2a45afe8b0c8c3b0e3fc6374920aa27013e9ea7210fc5a7df7f0a8adca7d67` |
| Evidence manifest | `6cf7ee764a3cdf3f1903981aa9a5863c0e6c615ba0aa0877142c661bea79c3e7` |

Acquisition took **5.344 s wall / 0.828 s process CPU**. Analysis and derivative generation took **3.500 s wall / 3.438 s process CPU** with a **60.60 MiB** peak process working set. Full decode and validation per RGB/depth pair took 1.094, 0.922 and 0.968 s. Times cover the Windows acquisition and PNG analysis, excluding HTML generation and independent review.

Credit to Thames et al., [Nutrition5k, CVPR 2021](https://openaccess.thecvf.com/content/CVPR2021/html/Thames_Nutrition5k_Towards_Automatic_Nutritional_Understanding_of_Generic_Food_CVPR_2021_paper.html). RGB and depth are publisher files under the [existing source terms receipt](../stage-13/SOURCE-RECEIPTS.md), CC BY 4.0. Colorizations, status masks, and overlays were generated locally for this review.
