# Roadmap status

`configs/roadmap.json` is the machine-readable status of the 35 stages, seven gates and eight
engines. Names, order and predecessors follow the Master backlog and are checked by
`tests/test_roadmap.py`; linked levels must exist in `evaluation/levels.json`. `load()` rejects
missing or reordered IDs, unknown states and unknown predecessors. Each engine may name a `try` link or local command; the Research home lists every engine with its real state and how to try it. The Control Center
"Stages, Gates & Engines" page and the overview summary render it read-only. Change a status
only in a reviewed PR backed by a recorded acceptance on #189.
