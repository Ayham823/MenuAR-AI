# PoC-01 student preparation guide

## Run the demonstration

Download the ZIP of the research/poc01-student-guide branch and extract it. Open [scene.html](results/poc01/20261230T122939_695390Z/scene.html) in a local browser with WebGL. GitHub displays the HTML source. The saved replay works offline and locks the initial camera settings.

For live calculations, open a terminal in research/fa_monbv with Python 3.12. On Windows use PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy pytest plotly trimesh pillow rtree
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe experiments/poc01_viewer.py
```

The live viewer writes a new simulation run under results/poc01. Stop it with Ctrl+C. Keep the supplied workspace/assets folder in place. The simulation uses Kenney Food Kit assets (CC0).

## Follow a decision through the code

1. In **Viewpoint decision**, select Cheeseburger and shot 3. Compare Farthest direction with Geometric support. Both start from the same two poses. Use Next to follow the paths to shot 12.
2. Read [Planner.decide and pick](src/fa_monbv/algorithms/nbv04.py). Support estimates extra directional coverage. Previously used poses are excluded. Movement breaks score ties.
3. In **Elevation and component**, select Cheese. Read [explain and guided](src/fa_monbv/algorithms/poc01.py). The manual choice restricts elevation to at most 20 degrees for cheese or at least 50 degrees for the top bun. If no eligible pose remains, the planner falls back to general support.
4. Trace [state](experiments/poc01_viewer.py) through [measure](src/fa_monbv/evaluation/visibility.py) and [coverage](src/fa_monbv/mathematics/coverage.py). The reference labels measure the result after selection. In the saved burger example, cheese coverage starts at 46.75% and reaches 57.14% with general support or 79.22% with manual guidance. Farthest direction also chose the guided pose. Try Top bun and explain why the two choices agree.
5. In **Experiment results**, compare [session AUC](src/fa_monbv/evaluation/sessions.py) and [regret](src/fa_monbv/evaluation/metrics.py). The 648 sessions cover three simulated dishes. They do not establish real-world accuracy. The greedy oracle has privileged information.
6. In **Cheese budget**, switch from 2 to 3 attempts. Explain why taking the top shot first becomes feasible. This is a separate toy example in cheese_demo. Check the expected outputs in [test_poc01.py](tests/test_poc01.py).

## Practice questions

- How does [expected_gain](src/fa_monbv/algorithms/selection.py) handle uncertain capture success? Why does the current simulation assume all captures succeed?
- Which information can the planner use before taking a shot? Which reference data must be withheld?
- Why can a simple baseline outperform a more elaborate method? What would you test on unseen dishes?

## Research roadmap

PoC-01 uses manual rules and geometry. PoC-02 studies multi-objective planning, budgets and reconstruction. PoC-03 covers real food and dataset creation. PoC-04 will test an MLP for gain prediction. PoC-05 evaluates hybrid methods and ablations. PoC-06 covers live guidance and presentation, followed by NBV-15 integration. These are planned stages.

The tracked results are a teaching snapshot. Keep new private runs and local environments out of Git.
