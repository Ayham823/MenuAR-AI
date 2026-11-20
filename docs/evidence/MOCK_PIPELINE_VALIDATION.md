# Mock pipeline verification

Observed local checks for the upload/worker prototype:
- Nine backend integration tests passed in the isolated pinned environment.
- Existing pytest suite: 30 passed, 17 subtests passed.
- Source documentation policy passed.
- Real localhost Uvicorn HTTP smoke: multipart upload returned 202, separate
  worker CLI processed the persisted job, status became succeeded/provider=mock,
  download returned a 940-byte GLB and home HTML served the visible mock label.
- The optional config argument at the provider seam was accepted.
- Tests check GLB header, total length, JSON/BIN chunks, accessor and index bounds.

Negative checks: invalid/corrupt/MIME-mismatched/oversized uploads, excessive
decoded pixels, unknown IDs, failure privacy and bounded manual retry. Reopening
the store preserves queue state; concurrent claims assign one job once.

This does not establish browser rendering, AR, external deployment security,
real model inference, model quality or Dataset rights. The fixture cube is a
development output. Hosted CI results are attached to the publication PR.
