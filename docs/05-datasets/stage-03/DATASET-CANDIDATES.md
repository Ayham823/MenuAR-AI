# Stage 03 dataset and fixture candidates

Treat each resource as a possible input to dataset planning. Candidate data cannot substitute for the independently measured food reference dataset in [R-14](../../00-project/stage-01/01.02-REQUIREMENTS.md). Keep views and derivatives of one dish together and track rights and measurement lineage. Verify exact subsets, storage requirements and redistribution terms before acquisition. No payload was acquired.

## D01 Nutrition5k

- **Trace.** E01, E04, E05. R-03, R-07, R-14, R-17. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#d01).
- **Purpose, inputs, outputs and dependencies.** Foods captured as videos with per-ingredient mass/nutrition and overhead RGB-D for available dishes. Includes CSV metadata and splits.
- **Rights and development activity.** Publisher assigns CC BY 4.0 to dataset data. Attribution and exact file provenance matter. Linked models/code and derived annotations have separate terms. Upstream main. Last reported push 2021-06-23 UTC, archived.
- **Hardware and resource evidence.** Full public archive listed at 181.4 GB. Metadata/small approved subsets are the feasible study path. Mass targets do not establish 3D metric volume.
- **MenuAR integration, reuse and alternatives.** Study component taxonomy and RGB-D coverage. Compare controlled D04 and direct volumetric reference D03.
- **Evidence and open questions.** CVPR paper and archive repository. Verify dish grouping, calibration availability, subject/background rights where applicable and sample size/storage later.

## D02 MetaFood3D

- **Trace.** E03, E04, E07. R-06, R-07, R-10, R-14. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#d02).
- **Purpose, inputs, outputs and dependencies.** Published food-object assets with 3D scans, capture material and nutrition-related metadata. Compare scans and RGB observations only where registration and rights allow.
- **Rights and development activity.** Publisher dataset page states CC BY-NC 4.0. Research-only data candidate. Do not infer a separate code or weights grant. Institutional distribution available. Public release or push history unverified.
- **Hardware and resource evidence.** Full data footprint and local peak memory were not verified. Later evidence should identify a rights-cleared subset with byte counts.
- **MenuAR integration, reuse and alternatives.** Study reference mesh and synthetic rendering coverage for food items. Compare D03 physical volume and D04 known synthetic geometry.
- **Evidence and open questions.** Author preprint and institutional distributor. Public separate implementation repo and current data support not verified. Check units, metadata, scan completeness and sample-license boundaries.

## D03 VolE and FoodKit

- **Trace.** E02, E04, E05. R-05, R-07, R-14, R-17. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#d03).
- **Purpose, inputs, outputs and dependencies.** AR-origin poses and RGB images/masks drive reconstruction and mesh volume; FoodKit supplies food views, masks, AR coordinates and volume/mass references.
- **Rights and development activity.** FoodKit publisher deposit declares CC BY 4.0. GitHub identifies Apache-2.0 for the VolE repository. Inspect the exact code grant, upstream segmentation weights and capture dependencies separately before reuse. Upstream main. Last reported push 2026-01-23 UTC, not archived.
- **Hardware and resource evidence.** Acquisition needs compatible AR devices. Metadata inspection and small point-cloud evaluation are CPU study candidates. Reference implementation runtime and RAM unknown here.
- **MenuAR integration, reuse and alternatives.** Study physical measurement, AR pose errors and mask/volume contract. Compare C01 known-size reference, predicted M08 scale and controlled D04.
- **Evidence and open questions.** Peer-reviewed paper, authors' repo and dataset deposit. Validate measurement independence and error, device shift, split by object and exact package sizes.

## D04 Controlled Blender reference fixtures

- **Trace.** E01–E08. R-05, R-06, R-07, R-14, R-16. [Primary sources](../../01-research/stage-03/BIBLIOGRAPHY.md#d04).
- **Purpose, inputs, outputs and dependencies.** Proposed generated fixture with authored mesh, cameras, masks, depth and physical dimensions → independent synthetic references and observation subsets.
- **Rights and development activity.** Use original or documented rights-cleared assets and record Blender/add-on terms separately. No fixture files or trained weights produced. Upstream main. Last reported push 2026-12-01 UTC, not archived.
- **Hardware and resource evidence.** Potential CPU path for deliberately small fixtures. Measure renderer, resolution, scene complexity and RSS later.
- **MenuAR integration, reuse and alternatives.** Study exact scale, visibility, coverage, calibration and geometry checks. Complement real food in D01–D03 with separately measured references.
- **Evidence and open questions.** Authoritative Blender-related tooling only. Proposed fixture method. Design splits so views of one mesh stay together, and verify domain transfer on separately measured food.
