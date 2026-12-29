import heapq

import numpy as np
from affine import Affine
from numba import njit
from pyproj import Transformer
from rasterio.transform import rowcol
from scipy.spatial import cKDTree

FILL_EPS = 1e-4


@njit(cache=True)
def d8_accum(z, valid, w):
    rows, cols = z.shape
    acc = np.zeros(z.shape, dtype=np.float64)
    order = np.argsort(z.ravel())[::-1]
    dr = (-1, -1, -1, 0, 0, 1, 1, 1)
    dc = (-1, 0, 1, -1, 1, -1, 0, 1)
    for k in range(order.size):
        i = order[k] // cols
        j = order[k] % cols
        if not valid[i, j]:
            continue
        acc[i, j] += w[i, j]
        best = -1
        bestz = z[i, j]
        for m in range(8):
            r, c = i + dr[m], j + dc[m]
            if 0 <= r < rows and 0 <= c < cols and valid[r, c] and z[r, c] < bestz:
                bestz, best = z[r, c], m
        if best >= 0:
            acc[i + dr[best], j + dc[best]] += acc[i, j]
    return acc


@njit(cache=True)
def _d8(z, valid):
    return d8_accum(z, valid, np.ones(z.shape, dtype=np.float64))


@njit(cache=True)
def d8_flowdir(z, valid):
    rows, cols = z.shape
    fdir = np.full(z.shape, -1, dtype=np.int32)
    dr = (-1, -1, -1, 0, 0, 1, 1, 1)
    dc = (-1, 0, 1, -1, 1, -1, 0, 1)
    for i in range(rows):
        for j in range(cols):
            if not valid[i, j]:
                continue
            best, bestz = -1, z[i, j]
            for m in range(8):
                r, c = i + dr[m], j + dc[m]
                if 0 <= r < rows and 0 <= c < cols and valid[r, c] and z[r, c] < bestz:
                    bestz, best = z[r, c], m
            fdir[i, j] = best
    return fdir


def priority_flood_eps(z, valid, eps=FILL_EPS):
    H, W = z.shape
    work = np.where(valid, z, np.inf)
    filled = work.copy()
    processed = np.zeros((H, W), dtype=bool)
    heap = []
    for i in range(H):
        for j in (0, W - 1):
            if valid[i, j]:
                heapq.heappush(heap, (float(work[i, j]), i, j))
                processed[i, j] = True
    for j in range(W):
        for i in (0, H - 1):
            if valid[i, j] and not processed[i, j]:
                heapq.heappush(heap, (float(work[i, j]), i, j))
                processed[i, j] = True
    nb = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    while heap:
        z0, i, j = heapq.heappop(heap)
        for di, dj in nb:
            ni, nj = i + di, j + dj
            if 0 <= ni < H and 0 <= nj < W and valid[ni, nj] and not processed[ni, nj]:
                processed[ni, nj] = True
                filled[ni, nj] = max(work[ni, nj], filled[i, j] + eps)
                heapq.heappush(heap, (float(filled[ni, nj]), ni, nj))
    return filled


_D8_DR = np.array([-1, -1, -1, 0, 0, 1, 1, 1])
_D8_DC = np.array([-1, 0, 1, -1, 1, -1, 0, 1])


def _trace(fdir, start_r, start_c, max_steps=50000):
    H, W = fdir.shape
    rows = [int(start_r)]
    cols = [int(start_c)]
    seen = {(int(start_r), int(start_c))}
    r, c = int(start_r), int(start_c)
    for _ in range(max_steps):
        m = int(fdir[r, c])
        if m < 0:
            break
        nr, nc = r + _D8_DR[m], c + _D8_DC[m]
        if not (0 <= nr < H and 0 <= nc < W):
            break
        if (nr, nc) in seen:
            break
        seen.add((nr, nc))
        rows.append(nr)
        cols.append(nc)
        r, c = nr, nc
    return np.array(rows, dtype=int), np.array(cols, dtype=int)


def _event_rowcol(tr, lon, lat, valid):
    tf = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True)
    x, y = tf.transform(lon, lat)
    r, c = rowcol(tr, x, y)
    r, c = int(r), int(c)
    if not (0 <= r < valid.shape[0] and 0 <= c < valid.shape[1] and valid[r, c]):
        yy, xx = np.indices(valid.shape)
        d = (yy - r) ** 2 + (xx - c) ** 2
        d[~valid] = np.inf
        r, c = np.unravel_index(int(np.argmin(d)), valid.shape)
    return r, c


def _coarsen(z, valid, factor):
    H, W = z.shape
    H2, W2 = H // factor, W // factor
    zc = z[: H2 * factor, : W2 * factor].reshape(H2, factor, W2, factor)
    vc = valid[: H2 * factor, : W2 * factor].reshape(H2, factor, W2, factor)
    cnt = vc.sum(axis=(1, 3))
    zsum = np.where(vc, zc, 0.0).sum(axis=(1, 3))
    z_out = np.where(cnt > 0, zsum / np.maximum(cnt, 1), np.nan)
    valid_out = cnt > 0
    return z_out, valid_out


def _flowline_dist_field(rows, cols, cumdist, shape):
    tree = cKDTree(np.c_[rows, cols])
    yy, xx = np.indices(shape)
    d, idx = tree.query(np.c_[yy.ravel(), xx.ravel()])
    return cumdist[idx].reshape(shape)


def load_2d_grid(terrain, event, dx=60, buffer_m=2500, channel_thr_30=217):
    z, valid, filled, acc, fdir, tmeta = terrain
    tr = tmeta["transform"]
    H, W = z.shape

    # 源区与口岸像元（dx 网格）
    sr, sc = _event_rowcol(tr, event["lon"], event["lat"], valid)
    pr, pc = _event_rowcol(tr, event["gully_lon"], event["gully_lat"], valid)

    # 沿 D8 流路追踪
    rows, cols = _trace(fdir, sr, sc)
    dstep = np.sqrt(
        (np.diff(rows.astype(float)) * dx) ** 2 + (np.diff(cols.astype(float)) * dx) ** 2
    )
    cumdist = np.concatenate([[0.0], np.cumsum(dstep)])

    # 源区初始方向（流路首段）
    dr_u = float(rows[1] - rows[0]) if len(rows) > 1 else 1.0
    dc_u = float(cols[1] - cols[0]) if len(cols) > 1 else 0.0
    norm = np.hypot(dr_u, dc_u) or 1.0
    dr_u, dc_u = dr_u / norm, dc_u / norm

    # 沟道掩膜：30m 阈值换算到 dx 网格
    thr = channel_thr_30 * (30.0 / dx) ** 2
    channel = acc >= thr

    # 沿流路距离场
    s_field = _flowline_dist_field(rows, cols, cumdist, (H, W))
    tree = cKDTree(np.c_[rows, cols])
    _, pidx = tree.query([pr, pc])
    s_port = float(cumdist[pidx])

    # 走廊裁剪
    buf = int(round(buffer_m / dx))
    r0 = max(0, int(rows.min()) - buf)
    r1 = min(H, int(rows.max()) + buf + 1)
    c0 = max(0, int(cols.min()) - buf)
    c1 = min(W, int(cols.max()) + buf + 1)
    z_c = filled[r0:r1, c0:c1]
    channel_c = channel[r0:r1, c0:c1]
    valid_c = valid[r0:r1, c0:c1]
    s_field_c = s_field[r0:r1, c0:c1]
    sr_c, sc_c = sr - r0, sc - c0
    tr_c = Affine(dx, 0, tr.c + c0 * dx, 0, -dx, tr.f - r0 * dx)

    meta = {
        "flowline_len_m": float(cumdist[-1]),
        "z_src_m": float(filled[sr, sc]),
        "z_port_m": float(filled[pr, pc]),
        "s_port_m": s_port,
        "src_row": int(sr_c),
        "src_col": int(sc_c),
        "port_row": int(pr - r0),
        "port_col": int(pc - c0),
        "dir_row": dr_u,
        "dir_col": dc_u,
        "grid_shape": z_c.shape,
        "dx": dx,
    }
    return dict(
        z=np.where(valid_c, z_c, 1e4),
        channel=channel_c,
        distance=s_field_c,
        transform=list(tr_c)[:6],
        path=np.column_stack((rows - r0, cols - c0, cumdist)),
        **meta,
    )
