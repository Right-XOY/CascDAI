"""MathorCup Q1, with precomputed rolling windows as the input boundary."""

from collections import defaultdict

import numpy as np
import pandas as pd


def bh(p):
    p = np.asarray(p, float)
    ok = ~np.isnan(p)
    out = np.full(len(p), np.nan)
    v = p[ok]
    if len(v) == 0:
        return out
    m = len(v)
    order = np.argsort(v)
    q = v[order] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out[ok] = np.minimum(q[np.argsort(order)], 1.0)
    return out


def pick_diverse(order, corr, topn=5, thr=0.9):
    picked, dropped = [], []
    for f in order:
        hit = [g for g in picked if abs(corr.loc[f, g]) > thr]
        if hit:
            dropped.append((f, hit[0], corr.loc[f, hit[0]]))
            continue
        picked.append(f)
        if len(picked) == topn:
            break
    return picked, dropped


def block_index(dates, block_d=3):
    dates = pd.DatetimeIndex(dates)
    cuts = np.r_[0, np.flatnonzero(np.diff(dates.values) > np.timedelta64(1, "D")) + 1, len(dates)]
    blocks = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        seg = np.arange(a, b)
        blocks += [seg[i : i + block_d] for i in range(0, len(seg), block_d)]
    return blocks


def resample_blocks(blocks, n, rng):
    parts, total = [], 0
    while total < n:
        j = rng.integers(0, len(blocks))
        parts.append(blocks[j])
        total += len(blocks[j])
    return np.concatenate(parts)[:n]


def q_matrix(X, xe):
    N = (~np.isnan(X)).sum(1)
    qp = (1 + (X >= xe[:, None]).sum(1)) / (1 + np.maximum(N, 1))
    qm = (1 + (X <= xe[:, None]).sum(1)) / (1 + np.maximum(N, 1))
    q = np.minimum(1.0, 2 * np.minimum(qp, qm))
    q[N == 0] = np.nan
    return qp, qm, q, N


def z_score(X, xe):
    return (xe - np.nanmean(X, 1)) / np.nanstd(X, 1, ddof=1)


def best_rows(qrow, groups):
    return {f: groups[f][int(np.nanargmin(qrow[groups[f]]))] for f in groups}


def analyze(df, boot=500):
    bg = df.index[:-14]
    te = df.index[-1]
    X = df.iloc[:-14].to_numpy(float).T
    xe = df.iloc[-1].to_numpy(float)
    meta = [(s.split("/")[0], int(s.split("/")[1])) for s in df.columns]
    feats = list(dict.fromkeys(f for f, k in meta))
    windows = sorted({k for f, k in meta})
    groups = {f: [i for i, (g, _) in enumerate(meta) if g == f] for f in feats}
    K = len(windows)

    qp, qm, q, N = q_matrix(X, xe)
    z = z_score(X, xe)
    detail = pd.DataFrame(
        {
            "feature": [m[0] for m in meta],
            "k_days": [m[1] for m in meta],
            "N": N,
            "event": np.round(xe, 3),
            "bg_median": np.round(np.nanmedian(X, 1), 3),
            "q_plus": np.round(qp, 4),
            "q_minus": np.round(qm, 4),
            "q": np.round(q, 4),
            "z": np.round(z, 3),
            "direction": np.where(qm > qp, "偏高", "偏低"),
        }
    )

    bi = best_rows(q, groups)
    rank = (
        pd.DataFrame(
            {
                "feature": feats,
                "k_best": [meta[bi[f]][1] for f in feats],
                "N": [int(N[bi[f]]) for f in feats],
                "event": [xe[bi[f]] for f in feats],
                "q_best": [q[bi[f]] for f in feats],
                "S": [-np.log10(min(1.0, K * q[bi[f]])) for f in feats],
                "z": [z[bi[f]] for f in feats],
                "direction": ["偏高" if qm[bi[f]] > qp[bi[f]] else "偏低" for f in feats],
            }
        )
        .sort_values("S", ascending=False)
        .reset_index(drop=True)
    )
    rank["bh_q"] = bh(rank["q_best"].to_numpy()).round(4)
    rank["rank_S"] = np.arange(1, len(feats) + 1)

    corr = pd.DataFrame({f: X[bi[f]] for f in feats}, index=bg).corr(method="spearman")

    blocks = block_index(bg)
    rng = np.random.default_rng(42)
    f_cnt = defaultdict(int)
    S_sum, z_sum = defaultdict(list), defaultdict(list)
    for _ in range(boot):
        idx = resample_blocks(blocks, len(bg), rng)
        Xb = X[:, idx]
        _, _, qb, _ = q_matrix(Xb, xe)
        zb = z_score(Xb, xe)
        bib = best_rows(qb, groups)
        score = {f: -np.log10(min(1.0, K * np.nanmin(qb[groups[f]]))) for f in feats}
        zsel = {f: abs(zb[bib[f]]) for f in feats}
        cb = pd.DataFrame({f: Xb[bib[f]] for f in feats}, index=bg).corr(method="spearman")
        pkb, _ = pick_diverse(sorted(feats, key=lambda f: (-score[f], -zsel[f])), cb)
        for f in pkb:
            f_cnt[f] += 1
        for f in feats:
            S_sum[f].append(score[f])
            z_sum[f].append(zsel[f])

    boot_df = pd.DataFrame(
        {
            "feature": feats,
            "f_j": [round(f_cnt[f] / boot, 3) for f in feats],
            "S_bar": [round(float(np.mean(S_sum[f])), 3) for f in feats],
            "z_bar": [round(float(np.mean(z_sum[f])), 3) for f in feats],
        }
    )
    boot_df["f_key"] = boot_df["f_j"].round(2)
    boot_df = boot_df.sort_values(["f_key", "S_bar", "z_bar"], ascending=False)
    boot_df = boot_df.drop(columns="f_key").reset_index(drop=True)

    top, _ = pick_diverse(boot_df["feature"].tolist(), corr)
    top5 = boot_df[boot_df["feature"].isin(top)].copy()
    top5["rank"] = top5["feature"].map({f: i + 1 for i, f in enumerate(top)})
    top5 = top5.merge(rank[["feature", "k_best", "S", "z", "direction", "bh_q"]], on="feature")
    top5["status"] = np.where(
        top5["f_j"] >= 0.8, "稳定", np.where(top5["f_j"] >= 0.5, "边界", "不稳定")
    )
    top5 = top5.sort_values("rank")[
        [
            "rank",
            "feature",
            "k_best",
            "S",
            "z",
            "direction",
            "bh_q",
            "f_j",
            "S_bar",
            "z_bar",
            "status",
        ]
    ]

    s_map = dict(zip(rank["feature"], rank["S"]))
    pairs = []
    for i, a in enumerate(feats):
        for b in feats[i + 1 :]:
            r = corr.loc[a, b]
            if not np.isnan(r) and abs(r) > 0.9:
                hi, lo = (a, b) if s_map[a] >= s_map[b] else (b, a)
                pairs.append(
                    {
                        "feature_a": a,
                        "feature_b": b,
                        "rho": r,
                        "keep": hi,
                        "defer": lo,
                        "keep_in_top5": hi in top,
                    }
                )

    return {
        "top5": top5,
        "rank": rank,
        "boot": boot_df,
        "corr": corr,
        "detail": detail,
        "pairs": pairs,
        "bg": len(bg),
        "te": te,
        "K": K,
    }
