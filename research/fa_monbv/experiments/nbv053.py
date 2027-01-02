import json
import numpy as np

import poc01_viewer as lab

from fa_monbv.algorithms.adaptive import (
    Adaptive,
    stable_until,
)

from fa_monbv.evaluation.sessions import run


out = (
    lab.ROOT
    / "results"
    / "nbv053"
    / lab.now()
)

out.mkdir(parents=True)

_, foods = lab.read_pack(False)


for name, f in foods.items():

    cache = {}

    def observe(j):

        if j not in cache:

            cache[j] = lab.outline(
                f["scene"],
                j,
            )

        return cache[j]


    for method in (
        "mad",
        "mix",
        "side05",
        "adaptive",
    ):

        rows = []

        for i in range(8):

            p = Adaptive(
                lab.GRID,
                observe,
            )

            r = run(
                p,
                method,
                [
                    8 + i,
                    8 + (i + 2) % 8,
                ],
                f["m"],
                f["w"],
                None,
            )

            r["strength"] = p.trace

            rows.append(r)

        lab.save(
            out / f"{name}_{method}.json",
            rows,
        )

        if method == "side05":

            fixed = rows

        if method == "adaptive":

            different = sum(
                a["path"] != b["path"]
                for a, b in zip(rows, fixed)
            )

            print(
                "Different from fixed:",
                different,
            )

        print(
            name,
            method,
            f'{np.mean([r["auc"] for r in rows]):.3%}',
        )


file = (
    lab.ROOT
    / "results"
    / "nbv052"
    / "pizza"
    / "B12-9062026adda17ab7"
    / "plan.json"
)


if file.exists():

    d = json.loads(
        file.read_text(
            encoding="utf8"
        )
    )

    path = [
        d["pool"].index(i)
        for i in d["paths"]["support"]
    ]

    limit = stable_until(
        d["angles"],
        path,
    )

    print(
        "Pizza threshold:",
        limit,
    )

    p = Adaptive(
        d["angles"],
        None,
    )

    audit = {}

    for h in (
        0,
        .2,
        .4,
        .6,
        .8,
        1,
    ):

        seq = [path[0]]

        while len(seq) < len(path):

            seq.append(
                p.decide(
                    "shape",
                    seq,
                    h=h,
                )[0]
            )

        audit[str(h)] = [
            d["pool"][j]
            for j in seq
        ]

        print(
            h,
            "same order",
            seq == path,
            "same set",
            set(seq) == set(path),
        )

    lab.save(
        out / "pizza_sensitivity.json",
        audit,
    )

else:

    print("Pizza plan not found:", file)


print(out)