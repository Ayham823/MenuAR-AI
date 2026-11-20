# Model, dataset and compute resources

- [Pixal3D](https://github.com/TencentARC/Pixal3D) and [InstantMesh](https://github.com/TencentARC/InstantMesh) are candidates. Record branch, commit, weight hashes and each code, checkpoint and dependency license. Test a compatible dataset/compute path before training.
- [TripoSR](https://github.com/VAST-AI-Research/TripoSR) is the selected initial CPU baseline. The measured run and limited decoder evidence are in the research branch.
- [MetaFood3D paper](https://arxiv.org/abs/2409.01966v2) and [official download page](https://lorenz.ecn.purdue.edu/~food3d/). Verify release, approved access, CC BY-NC conditions and actual files/cameras before adoption.
- [model-viewer](https://modelviewer.dev/) is the platform viewer candidate. Test GLB, mobile mode availability and the 3D fallback on devices.

WSL reports about 7.6 GiB of RAM. The Windows host had approximately 78 GiB free at the documented baseline. Its actual free space limits downloads even when WSL shows a larger virtual disk. Record GPU model, VRAM, cost per hour, pilot length, storage and a spending cap before using paid resources.
