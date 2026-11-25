# AI level registry

The ordered catalog gives all thirteen levels their display number and stable pipeline key. Existing job rows, upload routes, and artifacts keep their original keys. The showcase builder and the local API use this catalog.

The segmentation availability check hashes the installed U²-Net checkpoint and caches by path, size and modification time. It establishes checkpoint compatibility. The live Latest selector also requires evidence of successful inference for that level.
