import math


def charges(volume, peak, rate, fixed, demand):
    return (volume * rate + fixed + peak * demand).round(2)


def investment(cost, energy, maintenance, years, discount):
    if (
        not all(math.isfinite(v) for v in (cost, energy, maintenance, years, discount))
        or cost <= 0
        or not 1 <= years <= 100
        or int(years) != years
        or not 0 <= discount <= 100
    ):
        raise ValueError("Use positive cost, 1–100 whole years and 0–100% discount")
    annual = energy + maintenance
    net = annual * years - cost
    return dict(
        annual=annual,
        payback=cost / annual if annual > 0 else None,
        net=net,
        roi=100 * net / cost,
        npv=sum(annual / (1 + discount / 100) ** t for t in range(1, int(years) + 1))
        - cost,
    )
