import numpy as np

from fa_monbv.evaluation.sessions import run


def evaluate(p, f, start, method, lam):
    r = run(
        p,
        method,
        start,
        f["m"],
        f["w"],
        None,
        beta=lam,
    )

    moves = [
        s["move"]
        for s in r["steps"]
    ]

    path = r["path"]

    r.update(
        total=sum(moves),
        peak=max(moves),
        mean=np.mean(moves),

        regret=np.mean(
            [
                s["regret"]
                for s in r["steps"]
            ]
        ),
    )

    r["parts"] = {}

    for name, mask in f.get("parts", {}).items():

        w = f["w"][mask]

        if w.size:
            seen = np.maximum.accumulate(
                f["m"][path][:, mask],
                axis=0,
            )

            r["parts"][name] = (
                seen @ w / w.sum()
            ).tolist()[1:]

    return r