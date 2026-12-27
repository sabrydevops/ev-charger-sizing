"""How many EV chargers should a public site install?

Minimise  C(c) = F*c + w*W(c)   [$/day]  over whole numbers of chargers c, where
F = daily cost of one charger, w = value of an hour of waiting, and
W(c) = driver-hours spent queueing per day in an M(t)/M/c queue.

Run: python ev_chargers.py   (checks, results.json and figures/)
"""
import heapq
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap

# --- Base case (sources and status of each number are in README.md) ---
DEMAND = 80.0        # cars/day
SERVICE = 32 / 60    # mean hours per session, including plug-in/out
WAIT_VALUE = 27.15   # $/driver-hour
CAPEX = 100_000.0    # $ per charger, installed
OPEX = 3_000.0       # $ per charger per year
LIFE, RATE = 10, 0.05
# Assumed share of daily arrivals by hour (midnight first): quiet nights, early-evening peak.
SHAPE = np.array([.5, .3, .2, .2, .3, .6, 1.5, 2.5, 3.5, 4, 4.5, 5.5,
                  6.5, 6.5, 6, 6.5, 7.5, 8.5, 8.5, 7.5, 6, 4.5, 2.5, 1.5])
SHAPE = SHAPE / SHAPE.sum()
FLAT = np.full(24, 1 / 24)

C_MAX = 16
RHO_MAX = 0.92       # busier than this on average: treated as overloaded (cost = inf)
N_STATES = 300       # largest number of cars tracked; solve() checks this is enough
STEPS = 60           # Runge-Kutta steps per hour


def daily_charger_cost(capex=CAPEX, opex=OPEX, life=LIFE, rate=RATE):
    annuity = rate / (1 - (1 + rate) ** -life)
    return (capex * annuity + opex) / 365


def erlang_c(lam, mu, c):
    """(P(wait), mean wait in hours) for a steady M/M/c queue."""
    a = lam / mu
    if a >= c:
        return 1.0, math.inf
    b = 1.0
    for k in range(1, c + 1):          # stable Erlang B recursion
        b = a * b / (k + a * b)
    p = b / (1 - (a / c) * (1 - b))
    return p, p / (c * mu - lam)


def solve(demand, service, c, shape=SHAPE, max_days=90, tol=1e-7):
    """Repeating-day solution of M(t)/M/c, for arrays of scenarios at once.

    Integrates the Kolmogorov equations day after day until the daily wait stops changing.
    Returns wait-hours/day, P(wait) for an arriving car, and mean queue length by hour.
    """
    demand, service, c = np.broadcast_arrays(*map(np.atleast_1d, (demand, service, c)))
    demand, service = demand.astype(float), service.astype(float)
    S, n = len(demand), np.arange(N_STATES + 1)
    W, PW, LQ = np.full(S, np.inf), np.ones(S), np.full((S, 24), np.inf)
    active = np.flatnonzero(demand * service / 24 / c < RHO_MAX)
    P = np.zeros((len(active), N_STATES + 1))
    P[:, 0] = 1
    prev = np.full(len(active), np.inf)
    h = 1 / STEPS
    for _ in range(max_days):
        cc = c[active][:, None]
        death = np.minimum(n, cc) / service[active][:, None]
        queue, busy = np.maximum(n - cc, 0), n >= cc
        lq, pw = np.zeros((len(active), 24)), np.zeros(len(active))

        def deriv(p, lam):
            up, down = lam * p[:, :-1], death[:, 1:] * p[:, 1:]
            flow = down - up            # net flow from state n+1 to n
            d = np.zeros_like(p)
            d[:, :-1] += flow
            d[:, 1:] -= flow
            return d

        for hour in range(24):
            lam = (demand[active] * shape[hour])[:, None]
            for _ in range(STEPS):
                k1 = deriv(P, lam)
                k2 = deriv(P + h / 2 * k1, lam)
                k3 = deriv(P + h / 2 * k2, lam)
                k4 = deriv(P + h * k3, lam)
                new = P + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
                mid = (P + new) / 2     # trapezoid rule for the time averages
                lq[:, hour] += h * (mid * queue).sum(1)
                pw += h * shape[hour] * (mid * busy).sum(1)
                P = new
        total = lq.sum(1)
        done = np.abs(total - prev) <= tol * np.maximum(total, 1e-3)
        if done.any():
            assert P[done, -1].max() < 1e-6, "N_STATES too small"
            i = active[done]
            W[i], PW[i], LQ[i] = total[done], pw[done], lq[done]
        active, P, prev = active[~done], P[~done], total[~done]
        if not len(active):
            return W, PW, LQ
    raise RuntimeError("no convergence")


def solve_many(pool, demand, service, c):
    """Wait-hours/day for a large set of scenarios, shared out over processes."""
    d, t, cc = (a.ravel() for a in np.broadcast_arrays(demand, service, c))
    blocks = [np.arange(k, len(d), 24) for k in range(24)]
    W = np.empty(len(d))
    for b, job in [(b, pool.submit(solve, d[b], t[b], cc[b])) for b in blocks]:
        W[b] = job.result()[0]
    return W


def one_case(change):
    """Best number of chargers with some base-case inputs changed."""
    change = dict(change)
    w = change.pop("w", WAIT_VALUE)
    args = [change.pop(k, v) for k, v in
            (("demand", DEMAND), ("service", SERVICE), ("shape", SHAPE))]
    cs = np.arange(1, C_MAX + 1)
    W = solve(args[0], args[1], cs, args[2])[0]
    return int(cs[np.argmin(daily_charger_cost(**change) * cs + w * W)])


def simulate(demand, service, c, days, rng, shape=SHAPE, cv=None):
    """Independent event simulation, first come first served. Waits per car and arrival day.

    cv=None gives exponential sessions; a number gives lognormal sessions with that
    coefficient of variation.
    """
    counts = rng.poisson(demand * np.tile(shape, days))
    arrivals = np.sort(np.repeat(np.arange(24 * days), counts) + rng.random(counts.sum()))
    if cv is None:
        sessions = rng.exponential(service, len(arrivals))
    else:
        s2 = math.log(1 + cv ** 2)
        sessions = rng.lognormal(math.log(service) - s2 / 2, math.sqrt(s2), len(arrivals))
    free = [0.0] * c                    # time at which each charger is next free
    waits = np.empty(len(arrivals))
    for i, (t, s) in enumerate(zip(arrivals, sessions)):
        start = max(t, free[0])
        heapq.heapreplace(free, start + s)
        waits[i] = start - t
    return waits, (arrivals // 24).astype(int)


def daily_wait_ci(waits, day, days, batch=50):
    """Mean wait-hours/day and 95% half-width, from batch means after a 50-day warm-up."""
    daily = np.bincount(day, waits, minlength=days)[batch:]
    means = daily[:len(daily) // batch * batch].reshape(-1, batch).mean(1)
    return means.mean(), 1.96 * means.std(ddof=1) / math.sqrt(len(means))


def self_check():
    # Textbook M/M/2 with load 1: P(wait) = 1/3, mean wait = 1/3 of a service time.
    p, w = erlang_c(1, 1, 2)
    assert abs(p - 1 / 3) < 1e-12 and abs(w - 1 / 3) < 1e-12
    # M/M/1: mean wait = rho / (mu - lambda).
    assert abs(erlang_c(.5, 1, 1)[1] - 1) < 1e-12
    # With flat demand, the time-varying solver must reproduce Erlang C.
    worst = 0
    c = np.array([2, 3, 4, 5])
    W, PW, _ = solve(DEMAND, SERVICE, c, FLAT)
    for ci, wi, pi in zip(c, W, PW):
        p, w = erlang_c(DEMAND / 24, 1 / SERVICE, int(ci))
        worst = max(worst, abs(wi / (DEMAND * w) - 1), abs(pi / p - 1))
    assert worst < 1e-4, worst
    return worst


INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
plt.rcParams.update({
    "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.edgecolor": AXIS, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": GRID, "axes.axisbelow": True, "axes.titlelocation": "left",
    "axes.titleweight": "bold", "figure.dpi": 160, "savefig.bbox": "tight"})


def save(fig, name):
    fig.savefig(f"figures/{name}.png")
    plt.close(fig)


def main(pool):
    out = {"solver_vs_erlang_c_max_rel_error": self_check()}
    rng = np.random.default_rng(2026)
    F = daily_charger_cost()
    cs = np.arange(1, C_MAX + 1)

    # 1. Base case
    W, PW, LQ = solve(DEMAND, SERVICE, cs)
    cost = F * cs + WAIT_VALUE * W
    best = int(cs[cost.argmin()])
    out["charger_cost_per_day"] = F
    out["average_load"] = DEMAND * SERVICE / 24
    out["peak_load"] = DEMAND * SERVICE * SHAPE.max()
    out["base"] = [dict(c=int(c), wait_hours_per_day=W[i], mean_wait_min=60 * W[i] / DEMAND,
                        p_wait=PW[i], cost_per_day=cost[i])
                   for i, c in enumerate(cs) if np.isfinite(W[i]) and c <= 9]
    out["best"] = best
    # c is optimal exactly when F/saving(c-1 -> c) <= w <= F/saving(c -> c+1)
    saving = W[:-1] - W[1:]
    assert (np.diff(saving[np.isfinite(saving)]) < 0).all()   # diminishing returns
    out["wait_value_range_for_best"] = [F / saving[best - 2], F / saving[best - 1]]

    # 2. Simpler sizing rules
    def flat_rule(rate):
        return min(range(1, C_MAX), key=lambda c: F * c + WAIT_VALUE * DEMAND
                   * erlang_c(rate, 1 / SERVICE, c)[1])
    rules = {"average load, rounded up": math.ceil(out["average_load"]),
             "Erlang C at the average rate": flat_rule(DEMAND / 24),
             "Erlang C at the peak rate all day": flat_rule(DEMAND * SHAPE.max())}
    out["rules"] = {k: dict(c=v, cost_per_day=cost[v - 1],
                            extra_per_year=365 * (cost[v - 1] - cost.min()))
                    for k, v in rules.items()}

    # 3. Independent simulation, and a non-exponential session length
    days, sims = 4050, []
    for c in range(best - 2, best + 3):
        row = dict(c=c, exact=W[c - 1])
        for name, cv in (("exponential", None), ("lognormal", 0.5)):
            waits, day = simulate(DEMAND, SERVICE, c, days, rng, cv=cv)
            m, ci = daily_wait_ci(waits, day, days)
            row[name] = dict(wait_hours_per_day=m, ci95=ci, cost_per_day=F * c + WAIT_VALUE * m,
                             p95_wait_min=60 * np.quantile(waits[day >= 50], .95))
        sims.append(row)
    out["simulation"] = sims

    # 4. Precompute W on a demand x session-length grid
    dem, ser = np.linspace(40, 140, 11), np.linspace(20, 45, 6) / 60
    D, T, CC = np.meshgrid(dem, ser, cs, indexing="ij")
    grid = solve_many(pool, D, T, CC).reshape(D.shape)

    def best_c(W_, F_, w_):
        return int(cs[np.argmin(F_ * cs + w_ * W_)])

    # 5. One input at a time
    peaky = SHAPE ** 1.5 / (SHAPE ** 1.5).sum()
    cases = {
        "demand 40 / 120 per day": [dict(demand=40), dict(demand=120)],
        "session 20 / 45 min": [dict(service=20 / 60), dict(service=45 / 60)],
        "wait value $10 / $55": [dict(w=10), dict(w=55)],
        "installed cost $50k / $200k": [dict(capex=50e3), dict(capex=200e3)],
        "arrivals flat / sharper peak": [dict(shape=FLAT), dict(shape=peaky)]}
    found = iter(pool.map(one_case, [x for pair in cases.values() for x in pair]))
    out["one_at_a_time"] = {name: [next(found), next(found)] for name in cases}

    # 6. All inputs uncertain together (independent uniform ranges)
    M = 5000
    d, t = rng.uniform(50, 120, M), rng.uniform(24, 42, M) / 60
    w = rng.uniform(15, 55, M)
    f = np.array([daily_charger_cost(capex=x) for x in rng.uniform(60e3, 180e3, M)])
    i = np.clip(np.searchsorted(dem, d) - 1, 0, len(dem) - 2)
    j = np.clip(np.searchsorted(ser, t) - 1, 0, len(ser) - 2)
    u, v = (d - dem[i]) / (dem[i + 1] - dem[i]), (t - ser[j]) / (ser[j + 1] - ser[j])
    u, v = u[:, None], v[:, None]
    lg = np.log(grid)                   # bilinear in log W; inf if any corner is overloaded
    parts = [(1-u)*(1-v), u*(1-v), (1-u)*v, u*v]
    corners = [lg[i, j], lg[i+1, j], lg[i, j+1], lg[i+1, j+1]]
    Wmc = np.exp(sum(a * b for a, b in zip(parts, corners)))
    # Check the interpolation itself against direct solves.
    k = np.arange(40)
    direct = solve_many(pool, np.repeat(d[k], 3), np.repeat(t[k], 3), np.tile([6, 7, 8], 40))
    out["interpolation_max_rel_error"] = float(
        np.abs(Wmc[k][:, 5:8].ravel() / direct - 1).max())
    costs = f[:, None] * cs + w[:, None] * Wmc
    opt = cs[costs.argmin(1)]
    regret = costs - costs.min(1, keepdims=True)
    out["monte_carlo"] = {int(c): dict(
        share_optimal=float((opt == c).mean()),
        share_overloaded=float(np.isinf(regret[:, c - 1]).mean()),
        mean_regret_per_day=float(regret[:, c - 1].mean()),
        p95_regret_per_day=float(np.quantile(regret[:, c - 1], .95, method="higher")))
        for c in range(2, 11)}

    gap = regret[:, 7] - regret[:, 6]   # 8 chargers minus 7, same random inputs
    out["regret_8_minus_7"] = dict(mean=gap.mean(), ci95=1.96 * gap.std() / math.sqrt(M))

    # --- Figures ---
    show = np.arange(best - 2, best + 4)
    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    a, b = F * show, WAIT_VALUE * W[show - 1]
    ax.bar(show, a, .6, color=BLUE, label="Chargers", edgecolor="white", linewidth=1.5)
    ax.bar(show, b, .6, bottom=a, color=ORANGE, label="Drivers' waiting time",
           edgecolor="white", linewidth=1.5)
    for x, y in zip(show, a + b):
        ax.text(x, y + 6, f"${y:,.0f}", ha="center", weight="bold" if x == best else "normal")
    ax.set(title=f"{best} chargers give the lowest total cost", xlabel="Chargers installed",
           ylabel="Cost per day ($)")
    ax.legend(frameon=False)
    save(fig, "1_cost")

    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    for c, col in zip((best - 1, best, best + 1), (ORANGE, BLUE, AQUA)):
        ax.plot(np.arange(24) + .5, LQ[c - 1], color=col, lw=2, label=f"{c} chargers")
    ax.set(title="Queues form in the evening peak, not on average", xlabel="Hour of day",
           ylabel="Average cars waiting", xticks=range(0, 25, 3), xlim=(0, 24), ylim=(0, None))
    ax.legend(frameon=False, loc="upper left")
    save(fig, "2_queue_by_hour")

    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    x = [r["c"] for r in sims]
    ax.plot(x, [r["exact"] for r in sims], color=BLUE, lw=2, label="Numerical solution")
    ax.errorbar(x, [r["exponential"]["wait_hours_per_day"] for r in sims],
                [r["exponential"]["ci95"] for r in sims], fmt="o", color=ORANGE, ms=8,
                capsize=4, label="Simulation, same assumptions (95% CI)")
    ax.plot(x, [r["lognormal"]["wait_hours_per_day"] for r in sims], "D", color=AQUA, ms=8,
            label="Simulation, less variable sessions")
    ax.set(title="An independent simulation agrees with the solver", yscale="log", xticks=x,
           xlabel="Chargers installed", ylabel="Driver-hours waiting per day (log scale)")
    ax.legend(frameon=False)
    save(fig, "3_validation")

    vals = np.arange(10, 61, 5)
    # nearest grid session length is 30 min; solve the 32-min base case directly instead
    DD, C2 = np.meshgrid(dem, cs, indexing="ij")
    Wd = solve_many(pool, DD, SERVICE, C2).reshape(DD.shape)
    Z = np.array([[best_c(Wd[n], F, val) for n in range(len(dem))] for val in vals])
    ramp = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e",
            "#0a2c5c"]
    lo, hi = Z.min(), Z.max()
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    ax.grid(False)
    ax.pcolormesh(dem, vals, Z, cmap=ListedColormap(ramp[:hi - lo + 1]),
                  norm=BoundaryNorm(np.arange(lo, hi + 2) - .5, hi - lo + 1),
                  edgecolors="white", linewidth=1.5, shading="nearest")
    for r, val in enumerate(vals):
        for q, dm in enumerate(dem):
            ax.text(dm, val, Z[r, q], ha="center", va="center",
                    color="white" if Z[r, q] - lo >= 3 else INK)
    ax.set(title="Best number of chargers, by demand and value of time", xlabel="Cars per day",
           ylabel="Value of waiting time ($/hour)", xticks=dem, yticks=vals)
    save(fig, "4_decision_map")
    out["decision_map"] = dict(demand=dem.tolist(), wait_value=vals.tolist(), best=Z.tolist())

    for row in out["monte_carlo"].values():   # JSON has no infinity: null = overloaded
        row.update({k: None for k, v in row.items() if not np.isfinite(v)})
    with open("results.json", "w") as fh:
        json.dump(out, fh, indent=1, default=float, allow_nan=False)
    print(f"Lowest cost: {best} chargers. Details in results.json, charts in figures/.")


if __name__ == "__main__":
    os.environ["OMP_NUM_THREADS"] = "1"
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as workers:
        main(workers)
