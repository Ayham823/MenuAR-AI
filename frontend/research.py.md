# Research & AI pages

Builds the seven Research & AI pages: Home (latest saved results, sessions, quick start), AI Studio (capture, overlap, next-view request and progressive reconstruction on one screen), 3D & AR (what the viewers can show and what is unavailable), QR & Sharing (a QR per saved level only while the opt-in phone share runs), Compare, AI Evolution (timeline of every saved level with expandable details) and Research (priorities, engines, algorithms tried, experiments). Values come only from `evaluation/levels.json`, `configs/roadmap.json` and scoped records; every level carries its evidence class label. Earlier addresses (`/ai/inspect`, `/ai/ar`, `/ai/experiments`) open the page that now holds them.

See the [workspace runbook](README.md) for verification commands.
AI Evolution links to the runnable COLMAP recipe. The historical evidence
ledger remains readable independently of opt-in generation.

AI Evolution displays extra verified textured runs above the ledger and links additional point clouds by package ID. Each recorded level links directly to the full metrics, limitations and evidence.

AI Development compares three reconstructions of the same 14 bread photos when a verified local comparison is installed. Research Experiments retains the full historical ledger and links to its metrics. Physical AR evidence requires an independently recorded phone run.

Open AI Playground from the development and experiments navigation.
