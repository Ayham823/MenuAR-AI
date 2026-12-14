# Research capture pair screening

The existing Research workspace authenticates the local context before screening and before returning results. The endpoint accepts two bounded 512-pixel grayscale grids, keeps one screening operation active per process, and publishes no records. The matcher reuses P03 gradient patches and checks tentative pairs against a rank-two fundamental matrix. It requires at least twelve robust correspondences spanning four cells in each frame before reporting supported matches. This is a provisional overlap signal with unknown intrinsics and scale.
