# Rights of the data we use

One row per source. A file that is not covered here may not be used for training, evaluation, publication or a release. The same goes for a file marked **Unknown** or **Held**.

## Public data

The records list every file with its checksum. [`scripts.public_data`](../../scripts/public_data.py.md) downloads them again on any computer.

| Set | Licence | What we may do | Contents |
| --- | --- | --- | --- |
| [uCO3D, hamburger class](../../configs/public-data/uco3d-hamburger.json) | CC BY 4.0 ([source](https://github.com/facebookresearch/uco3d)) | Use with attribution | 19 clips, viewed on 25 December 2026: 5 real burgers, 1 burger in paper, 11 toys, 2 wrong labels. No real size |
| [HILO, one scene](../../configs/public-data/hilo-scene00c1.json) | CC BY 4.0 ([source](https://zenodo.org/records/15263380)) | Use with attribution | 253 scanned models and 224 photos of packaged goods. For checking the measurement tool |
| [Food Portion, burgers](../../configs/public-data/food-portion-burger.json) | CC BY-NC 4.0 ([source](https://huggingface.co/datasets/issai/Food_Portion_Benchmark)) | **Research only.** Never in anything a commercial version could use | 90 photos with weights in grams |
| Nutrition5k, selected dishes | CC BY 4.0 ([source](https://github.com/google-research-datasets/Nutrition5k)) | Use with attribution | Levels L13 to L18, L20 and L21 |
| NU FOOD 360x10, burger replica | CC BY-SA 4.0 | Use with attribution; share changes under the same licence | Plastic replicas, not food. Levels L10, L11 and L19 |
| FoodKit v1, 8 of its 21 dishes | **Held.** The publisher's page ([receipt](stage-13/SOURCE-RECEIPTS.md)) and DataCite say CC BY 4.0, but the Figshare record returned no licence on 25 December 2026 ([DOI](https://doi.org/10.6084/m9.figshare.31158847.v1)) | Not used until the publisher's record shows the licence again or the authors confirm it | A partial copy in the private Drive folder |

## Our own photos

Photos taken by the owner and the team are private. They stay on the owner's computer and in the private Drive folder. A photo is published only with a recorded yes from the person who took it.

## Files without a recorded licence

The catalog of 23 December 2026 marks 1,130 of 1,185 files as `unknown`. Most are our own work, and the catalog had no field for that:

| Files | Where | Decision |
| --- | --- | --- |
| 505 | Playground trials and their saved copies | Our own photos (private), NU FOOD views and results made from them. Covered above |
| 146 | Delivered packages and their restored copies | Results of this project. Their manifests name the inputs |
| 143 | Saved results, bread comparison, reference inputs, evaluation and database snapshots | Rights are recorded in [`configs/data-versions.json`](../../configs/data-versions.json) |
| **336** | Recovered WSL copy | **Unknown.** Holds photos from Wikimedia Commons, TripoSR example images and earlier trials. Not used and not shared until each source is cleared |
