import numpy as np

import poc01_viewer as lab

from fa_monbv.algorithms.robust import Robust
from fa_monbv.evaluation.sessions import run


p = Robust(lab.GRID)

_, foods = lab.read_pack(False)

out = (
    lab.ROOT
    / "results"
    / "nbv051"
    / lab.now()
)

out.mkdir(parents=True)


for name, f in foods.items():

    for key in (
        "support",
        "mad",
        "minimum",
        "tail",
        "mix",
    ):

        rows = [
            run(
                p,
                key,
                [8+i, 8+(i+2)%8],
                f["m"],
                f["w"],
                None,
            )
            for i in range(8)
        ]

        views = f["m"] * f["w"]

        mass = views.sum(axis=1)

        if (mass <= 0).any():
            raise ValueError("Empty reference view")

        for r in rows:

            seen = f["m"][
                r["path"]
            ].any(axis=0)

            ratios = (
                (views * seen).sum(axis=1)
                / mass
            )

            r["weakest"] = float(
                ratios.min()
            )

        weak = np.mean(
            [r["weakest"] for r in rows]
        )

        lab.save(
            out / f"{name}_{key}.json",
            rows,
        )

        auc = np.mean(
            [r["auc"] for r in rows]
        )

        final = np.mean(
            [r["curve"][-1] for r in rows]
        )

        move = np.mean(
            [
                sum(
                    s["move"]
                    for s in r["steps"]
                )
                for r in rows
            ]
        )

        print(
            name,
            key,
            f"{auc:.3%} "
            f"{final:.3%} "
            f"{weak:.3%} "
            f"{move:.1f} deg",
        )

print(out)