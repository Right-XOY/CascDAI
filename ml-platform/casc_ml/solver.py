import numpy as np

G = 9.81
RHO_R = 2650.0
RHO_I = 917.0
RHO_W = 1000.0
L_F = 3.34e5
CV_LO, CV_HI = 0.15, 0.80


def _init_gaussian(z, dx, p, src_row, src_col, dr_u, dc_u):
    """源区各向异性高斯补丁释放 V0（沿流路方向 sigma=L_rel/3，横向 sigma=B/3）。"""
    H, W = z.shape
    yy, xx = np.indices((H, W))
    along = (yy - src_row) * dr_u + (xx - src_col) * dc_u  # 像元
    cross = -(yy - src_row) * dc_u + (xx - src_col) * dr_u  # 像元
    sa = float(p["L_rel"]) / 3.0 / dx
    sc = float(p["B"]) / 3.0 / dx
    h = np.exp(-0.5 * ((along / sa) ** 2 + (cross / sc) ** 2))
    denom = h.sum() * dx * dx
    if denom <= 0:
        denom = 1.0
    h = (float(p["V0"]) / denom) * h
    return h


def simulate_2d(
    z,
    channel,
    dx,
    p,
    s_field,
    s_port,
    src_row,
    src_col,
    dr_u,
    dc_u,
    out_dt=None,
    snap_times=None,
    init=None,
):
    z = np.asarray(z, dtype=float)
    channel = np.asarray(channel, dtype=bool)
    H, W = z.shape
    eps = float(p["h_min"])

    if init is None:
        h = _init_gaussian(z, dx, p, src_row, src_col, dr_u, dc_u)
        fr = np.full((H, W), float(p["frac_r"]))
        fi = np.full((H, W), float(p["frac_i"]))
        fw = np.full((H, W), float(p["frac_w"]))
        qx = np.zeros((H, W))
        qy = np.zeros((H, W))
    else:
        d_r = np.asarray(init["qr"], dtype=float)
        d_i = np.asarray(init["qi"], dtype=float)
        d_w = np.asarray(init["qw"], dtype=float)
        h = (d_r + d_i + d_w).copy()
        hsum = np.maximum(h, eps)
        fr = np.where(h > eps, d_r / hsum, 0.0)
        fi = np.where(h > eps, d_i / hsum, 0.0)
        fw = np.where(h > eps, d_w / hsum, 0.0)
        qx = np.asarray(init["u"], dtype=float) * h
        qy = np.asarray(init["v"], dtype=float) * h
    de = np.full((H, W), float(p["d_e0"]))

    rho_bed = RHO_R * float(p["C_bed"]) + RHO_W * (1.0 - float(p["C_bed"]))
    h_front = float(p["h_front"])
    cfl = float(p["cfl"])
    t_max = float(p["t_max"])
    if out_dt is None:
        out_dt = max(t_max / 120.0, dx / 10.0)

    wet0 = h > h_front
    runout_running = float(s_field[wet0].max()) if wet0.any() else 0.0
    mass_initial = float(((RHO_R * fr + RHO_I * fi + RHO_W * fw) * h).sum() * dx * dx)

    t_now = 0.0
    out = [
        dict(
            time_s=0.0,
            front_km=runout_running / 1000.0,
            max_depth_m=float(h.max()),
            cv_mean=float((fr * h).sum() / max(h.sum(), 1e-12)),
            rock_mass_kg=float((RHO_R * fr * h).sum() * dx * dx),
            ice_mass_kg=float((RHO_I * fi * h).sum() * dx * dx),
            water_mass_kg=float((RHO_W * fw * h).sum() * dx * dx),
            entrained_vol_m3=0.0,
            melt_vol_m3=0.0,
        )
    ]
    next_out = out_dt
    arrival_s = None
    entrained_vol = 0.0
    melt_vol = 0.0
    entrained_mass = 0.0
    max_depth = h.copy()
    step = 0
    max_steps = 2_000_000
    snap_times = None if snap_times is None else sorted(float(t) for t in snap_times)
    snap_idx = 0
    snaps = []

    while t_now < t_max and step < max_steps:
        u = np.where(h > eps, qx / np.maximum(h, eps), 0.0)
        v = np.where(h > eps, qy / np.maximum(h, eps), 0.0)
        wet = h > eps
        rho = fr * RHO_R + fi * RHO_I + fw * RHO_W
        cv = fr
        chi = np.clip((cv - CV_LO) / (CV_HI - CV_LO), 0.0, 1.0)
        mu = float(p["mu_lo"]) + (float(p["mu_hi"]) - float(p["mu_lo"])) * chi
        xi = float(p["xi_lo"]) + (float(p["xi_hi"]) - float(p["xi_lo"])) * chi

        c = np.sqrt(G * np.maximum(h, 0.0))
        speed = np.hypot(u, v)
        cmax = float(np.max(speed + c)) if wet.any() else 0.0
        cmax = max(cmax, 1e-6)
        dt = cfl * dx / cmax
        dt = min(dt, t_max - t_now, 10.0)
        if dt <= 0:
            break

        # ---- x 方向通量（列间界面，形状 H x (W-1)）----
        zstar_x = np.maximum(z[:, :-1], z[:, 1:])
        hL_x = np.maximum(0.0, h[:, :-1] + z[:, :-1] - zstar_x)
        hR_x = np.maximum(0.0, h[:, 1:] + z[:, 1:] - zstar_x)
        uL_x = np.where(h[:, :-1] > eps, u[:, :-1], 0.0)
        uR_x = np.where(h[:, 1:] > eps, u[:, 1:], 0.0)
        qL_x = hL_x * uL_x
        qR_x = hR_x * uR_x
        a_x = np.maximum(np.abs(uL_x) + np.sqrt(G * hL_x), np.abs(uR_x) + np.sqrt(G * hR_x))
        a_x = np.maximum(a_x, 1e-6)
        Fhx = 0.5 * (qL_x + qR_x) - 0.5 * a_x * (hR_x - hL_x)
        Fqxx = 0.5 * (
            qL_x * uL_x + 0.5 * G * hL_x**2 + qR_x * uR_x + 0.5 * G * hR_x**2
        ) - 0.5 * a_x * (qR_x - qL_x)
        # x-momentum 在 x 方向的通量已经包含；y-momentum 在 x 方向的横向输运（upwind donor）
        vL_x = np.where(h[:, :-1] > eps, v[:, :-1], 0.0)
        vR_x = np.where(h[:, 1:] > eps, v[:, 1:], 0.0)
        Fqyx = np.where(Fhx >= 0, Fhx * vL_x, Fhx * vR_x)

        # ---- y 方向通量（行间界面，形状 (H-1) x W）----
        zstar_y = np.maximum(z[:-1, :], z[1:, :])
        hL_y = np.maximum(0.0, h[:-1, :] + z[:-1, :] - zstar_y)
        hR_y = np.maximum(0.0, h[1:, :] + z[1:, :] - zstar_y)
        vL_y = np.where(h[:-1, :] > eps, v[:-1, :], 0.0)
        vR_y = np.where(h[1:, :] > eps, v[1:, :], 0.0)
        qL_y = hL_y * vL_y
        qR_y = hR_y * vR_y
        a_y = np.maximum(np.abs(vL_y) + np.sqrt(G * hL_y), np.abs(vR_y) + np.sqrt(G * hR_y))
        a_y = np.maximum(a_y, 1e-6)
        Fhy = 0.5 * (qL_y + qR_y) - 0.5 * a_y * (hR_y - hL_y)
        Fqyy = 0.5 * (
            qL_y * vL_y + 0.5 * G * hL_y**2 + qR_y * vR_y + 0.5 * G * hR_y**2
        ) - 0.5 * a_y * (qR_y - qL_y)
        uL_y = np.where(h[:-1, :] > eps, u[:-1, :], 0.0)
        uR_y = np.where(h[1:, :] > eps, u[1:, :], 0.0)
        Fqxy = np.where(Fhy >= 0, Fhy * uL_y, Fhy * uR_y)

        # ---- 边界：固壁（零质量通量，动量通量=静压）----
        Fhx_full = np.zeros((H, W + 1))
        Fhx_full[:, 1:W] = Fhx
        Fqxx_full = np.zeros((H, W + 1))
        Fqxx_full[:, 1:W] = Fqxx
        Fqxx_full[:, 0] = 0.5 * G * h[:, 0] ** 2
        Fqxx_full[:, W] = 0.5 * G * h[:, W - 1] ** 2
        Fqyx_full = np.zeros((H, W + 1))
        Fqyx_full[:, 1:W] = Fqyx

        Fhy_full = np.zeros((H + 1, W))
        Fhy_full[1:H, :] = Fhy
        Fqyy_full = np.zeros((H + 1, W))
        Fqyy_full[1:H, :] = Fqyy
        Fqyy_full[0, :] = 0.5 * G * h[0, :] ** 2
        Fqyy_full[H, :] = 0.5 * G * h[H - 1, :] ** 2
        Fqxy_full = np.zeros((H + 1, W))
        Fqxy_full[1:H, :] = Fqxy

        # ---- 床面源项（well-balanced 静水重构）----
        hbar_x = np.zeros((H, W))
        hbar_x[:, 1:-1] = 0.5 * (hL_x[:, 1:] + hR_x[:, :-1])
        hbar_x[:, 0] = 0.5 * hL_x[:, 0]
        hbar_x[:, -1] = 0.5 * hR_x[:, -1]
        dz_x = np.zeros((H, W))
        dz_x[:, 1:-1] = zstar_x[:, 1:] - zstar_x[:, :-1]
        dz_x[:, 0] = zstar_x[:, 0] - z[:, 0]
        dz_x[:, -1] = z[:, -1] - zstar_x[:, -1]
        S_bed_x = -G * hbar_x * dz_x / dx

        hbar_y = np.zeros((H, W))
        hbar_y[1:-1, :] = 0.5 * (hL_y[1:, :] + hR_y[:-1, :])
        hbar_y[0, :] = 0.5 * hL_y[0, :]
        hbar_y[-1, :] = 0.5 * hR_y[-1, :]
        dz_y = np.zeros((H, W))
        dz_y[1:-1, :] = zstar_y[1:, :] - zstar_y[:-1, :]
        dz_y[0, :] = zstar_y[0, :] - z[0, :]
        dz_y[-1, :] = z[-1, :] - zstar_y[-1, :]
        S_bed_y = -G * hbar_y * dz_y / dx

        # ---- 守恒更新 ----
        h_new = (
            h
            - (dt / dx) * (Fhx_full[:, 1:] - Fhx_full[:, :-1])
            - (dt / dx) * (Fhy_full[1:, :] - Fhy_full[:-1, :])
        )
        qx_new = (
            qx
            - (dt / dx) * (Fqxx_full[:, 1:] - Fqxx_full[:, :-1])
            - (dt / dx) * (Fqxy_full[1:, :] - Fqxy_full[:-1, :])
            + dt * S_bed_x
        )
        qy_new = (
            qy
            - (dt / dx) * (Fqyx_full[:, 1:] - Fqyx_full[:, :-1])
            - (dt / dx) * (Fqyy_full[1:, :] - Fqyy_full[:-1, :])
            + dt * S_bed_y
        )
        np.maximum(h_new, 0.0, out=h_new)

        # ---- 三相体积分数对流（upwind donor，二维）----
        def _advect_frac(f, Fhx_f, Fhy_f, h_new, Fhx_full, Fhy_full):
            f_donor_x = np.zeros((H, W + 1))
            f_donor_x[:, 1:W] = np.where(Fhx_f >= 0, f[:, :-1], f[:, 1:])
            f_donor_y = np.zeros((H + 1, W))
            f_donor_y[1:H, :] = np.where(Fhy_f >= 0, f[:-1, :], f[1:, :])
            fx = Fhx_full * f_donor_x
            fy = Fhy_full * f_donor_y
            return (
                h * f - (dt / dx) * (fx[:, 1:] - fx[:, :-1]) - (dt / dx) * (fy[1:, :] - fy[:-1, :])
            ) / np.maximum(h_new, eps)

        fr_new = _advect_frac(fr, Fhx, Fhy, h_new, Fhx_full, Fhy_full)
        fi_new = _advect_frac(fi, Fhx, Fhy, h_new, Fhx_full, Fhy_full)
        fw_new = _advect_frac(fw, Fhx, Fhy, h_new, Fhx_full, Fhy_full)
        fsum = fr_new + fi_new + fw_new
        np.maximum(fsum, 1e-12, out=fsum)
        fr_new /= fsum
        fi_new /= fsum
        fw_new /= fsum

        d_r = fr_new * h_new
        d_i = fi_new * h_new
        d_w = fw_new * h_new

        # ---- 源项：基底侵蚀 + 摩擦生热融冰 + 河道掺水（闭包与 1D 一致）----
        absu = np.hypot(u, v)
        e_s = np.where(de > 0.0, float(p["E_s"]) * h_new * absu, 0.0)
        e_s = np.minimum(e_s, de / dt)
        p_fric = mu * rho * G * h_new + rho * G * absu**2 / np.maximum(xi, 1e-6)
        m_dot = float(p["eta_m"]) * p_fric * absu / (RHO_I * L_F)
        m_dot = np.where(wet, m_dot, 0.0)
        actual_melt = np.minimum(m_dot * dt, d_i)
        e_w = np.minimum(
            float(p["E_w"]) * h_new * absu, float(p.get("e_w_max", 0.5))
        ) * channel.astype(float)

        M_old = d_r * RHO_R + d_i * RHO_I + d_w * RHO_W
        d_r += float(p["C_bed"]) * e_s * dt
        d_w += (1.0 - float(p["C_bed"])) * e_s * dt + (RHO_I / RHO_W) * actual_melt + e_w * dt
        d_i -= actual_melt
        de = np.maximum(de - e_s * dt, 0.0)

        entrained_vol += float((e_s.sum() + e_w.sum()) * dt * dx * dx)
        melt_vol += float(actual_melt.sum() * dx * dx)
        entrained_mass += float((rho_bed * e_s + RHO_W * e_w).sum() * dt * dx * dx)

        h_new2 = d_r + d_i + d_w
        fr_new = d_r / np.maximum(h_new2, eps)
        fi_new = d_i / np.maximum(h_new2, eps)
        fw_new = d_w / np.maximum(h_new2, eps)
        M_new = d_r * RHO_R + d_i * RHO_I + d_w * RHO_W

        # 质量守恒校正动量（与 1D 同口径）
        ratio = np.where(M_new > 1e-12, M_old / np.maximum(M_new, 1e-12), 1.0)
        qx_new = qx_new * np.where(wet, ratio, 0.0)
        qy_new = qy_new * np.where(wet, ratio, 0.0)

        # ---- Voellmy 摩擦（半隐式，矢量）----
        u_new = np.where(h_new2 > eps, qx_new / np.maximum(h_new2, eps), 0.0)
        v_new = np.where(h_new2 > eps, qy_new / np.maximum(h_new2, eps), 0.0)
        sp = np.hypot(u_new, v_new)
        xi_c = np.maximum(xi, 1e-6)
        sp = sp / (1.0 + dt * G * sp / (xi_c * np.maximum(h_new2, eps)))
        sp = np.maximum(0.0, sp - dt * mu * G)
        mag = np.maximum(np.hypot(u_new, v_new), 1e-12)
        u_new = u_new * sp / mag
        v_new = v_new * sp / mag
        qx_new = h_new2 * u_new
        qy_new = h_new2 * v_new

        h = h_new2
        qx = qx_new
        qy = qy_new
        fr, fi, fw = fr_new, fi_new, fw_new
        max_depth = np.maximum(max_depth, h)

        t_now += dt
        step += 1

        while (
            snap_times is not None and snap_idx < len(snap_times) and t_now >= snap_times[snap_idx]
        ):
            snaps.append(
                {
                    "time_s": snap_times[snap_idx],
                    "h_m": h.copy(),
                    "u_ms": np.hypot(u_new, v_new),
                    "cv": fr.copy(),
                }
            )
            snap_idx += 1

        front_mask = h > h_front
        runout_running = max(
            runout_running, float(s_field[front_mask].max()) if front_mask.any() else 0.0
        )
        if (
            s_port is not None
            and arrival_s is None
            and front_mask.any()
            and s_field[front_mask].max() >= s_port
        ):
            arrival_s = t_now
        if front_mask.any() and s_field[front_mask].max() >= s_field.max() - dx:
            break
        if t_now >= next_out:
            cv_mean = float((fr * h).sum() / max(h.sum(), 1e-12))
            out.append(
                dict(
                    time_s=t_now,
                    front_km=runout_running / 1000.0,
                    max_depth_m=float(h.max()),
                    cv_mean=cv_mean,
                    rock_mass_kg=float((RHO_R * fr * h).sum() * dx * dx),
                    ice_mass_kg=float((RHO_I * fi * h).sum() * dx * dx),
                    water_mass_kg=float((RHO_W * fw * h).sum() * dx * dx),
                    entrained_vol_m3=entrained_vol,
                    melt_vol_m3=melt_vol,
                )
            )
            next_out += out_dt

    ts = {k: np.asarray([r[k] for r in out]) for k in out[0]}
    cv_final = float((fr * h).sum() / max(h.sum(), 1e-12))
    mass_final = float(((RHO_R * fr + RHO_I * fi + RHO_W * fw) * h).sum() * dx * dx)
    mass_resid = mass_final - mass_initial - entrained_mass

    summary = {
        "runout_m": float(runout_running),
        "runout_km": float(runout_running) / 1000.0,
        "arrival_s": arrival_s,
        "arrival_min": (arrival_s / 60.0) if arrival_s is not None else np.nan,
        "final_cv": cv_final,
        "final_max_depth_m": float(h.max()),
        "entrained_vol_m3": entrained_vol,
        "melt_vol_m3": melt_vol,
        "entrained_mass_kg": entrained_mass,
        "mass_initial_kg": mass_initial,
        "mass_final_kg": mass_final,
        "mass_resid_kg": mass_resid,
        "mass_resid_rel": mass_resid / max(mass_initial + entrained_mass, 1e-12),
        "n_steps": step,
        "t_end_s": t_now,
    }
    final = {"h_m": h, "u_ms": np.hypot(u_new, v_new), "cv": fr, "max_depth_m": max_depth}
    return {"timeseries": ts, "summary": summary, "final": final, "snaps": snaps}


def run_checks_2d(dx=60.0):
    """三项硬核检验：静水平衡、等深斜面加速度、含源质量平衡（2D）。"""
    res = {}
    n = 60
    y, x = np.indices((n, n))
    s_field = x * dx  # 任意距离场（检验不依赖）
    p_off = dict(
        V0=0.0,
        B=1.0,
        L_rel=500.0,
        frac_r=0.65,
        frac_i=0.10,
        frac_w=0.25,
        mu_hi=0.0,
        mu_lo=0.0,
        xi_hi=1e12,
        xi_lo=1e12,
        E_s=0.0,
        C_bed=0.65,
        E_w=0.0,
        eta_m=0.0,
        d_e0=2.0,
        cfl=0.5,
        t_max=1.0,
        h_min=1e-3,
        h_front=0.1,
    )
    zz = np.zeros((n, n))
    uv = np.zeros((n, n))

    # 静水平衡：倾斜床 + 常数自由面
    z = 0.05 * (x * 0.5 + y * 0.3) * dx
    h0 = 200.0 - z
    qr = 0.65 * h0
    qi = 0.10 * h0
    qw = 0.25 * h0
    r1 = simulate_2d(
        z,
        zz.astype(bool),
        dx,
        p_off,
        s_field,
        None,
        0,
        0,
        1.0,
        0.0,
        out_dt=1.0,
        init=dict(qr=qr, qi=qi, qw=qw, u=uv, v=uv),
    )
    res["hydrostatic_max_u_ms"] = float(np.max(np.abs(r1["final"]["u_ms"][2:-2, 2:-2])))

    # 等深斜面加速度：x 方向倾斜平面
    S = np.tan(np.radians(5.0))
    z = -S * x * dx
    h0 = np.full((n, n), 50.0)
    qr = h0.copy()
    qi = np.zeros((n, n))
    qw = np.zeros((n, n))
    r2 = simulate_2d(
        z,
        zz.astype(bool),
        dx,
        p_off,
        s_field,
        None,
        0,
        0,
        1.0,
        0.0,
        out_dt=0.1,
        init=dict(qr=qr, qi=qi, qw=qw, u=uv, v=uv),
    )
    dt_used = float(r2["summary"]["t_end_s"])
    u1 = float(r2["final"]["u_ms"][2:-2, 2:-2].mean())
    a_num = u1 / dt_used if dt_used > 0 else np.nan
    a_ref = G * S
    res["inclined_a_num"] = a_num
    res["inclined_a_ref"] = a_ref
    res["inclined_ratio"] = a_num / a_ref

    # 含源质量平衡：带源项跑一小段（高斯释放）
    p_on = dict(
        V0=1e6,
        B=400.0,
        L_rel=500.0,
        frac_r=0.65,
        frac_i=0.10,
        frac_w=0.25,
        mu_hi=0.12,
        mu_lo=0.05,
        xi_hi=500.0,
        xi_lo=500.0,
        E_s=5e-4,
        C_bed=0.65,
        E_w=2e-4,
        eta_m=0.1,
        d_e0=2.0,
        cfl=0.5,
        t_max=30.0,
        h_min=1e-3,
        h_front=0.1,
    )
    z = -np.tan(np.radians(10.0)) * x * dx
    r3 = simulate_2d(
        z,
        np.ones((n, n), dtype=bool),
        dx,
        p_on,
        s_field,
        None,
        n // 2,
        n // 2,
        1.0,
        0.0,
        out_dt=10.0,
    )
    res["mass_resid_rel"] = float(r3["summary"]["mass_resid_rel"])
    res["mass_resid_kg"] = float(r3["summary"]["mass_resid_kg"])

    return res
