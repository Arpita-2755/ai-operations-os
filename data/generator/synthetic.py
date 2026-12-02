"""Seeded, reproducible SYNTHETIC SME-distributor data generator (WP-060, Data Science).

Everything produced here is synthetic and must be labelled as such wherever it is shown.

Generative story (so that patterns are *emergent*, not painted on):
1. Suppliers have reliability tiers (A/B/C) -> lead-time distributions; some deteriorate over time (lead-time trend).
2. Products belong to categories with category-level annual seasonality (Indian fiscal-year-end in March, festive
   season Sep-Nov, monsoon slowdown Jul-Aug for construction-linked categories) and a weekly pattern (Sunday closed).
3. Customers (segments with different sizes and purchase cycles) are acquired over time (growth trend) and buy from
   a personal basket of SKUs following a renewal process. A labelled subset CHURNS: a decline phase (longer
   intervals, smaller baskets) followed by no purchases after `churn_date`.
4. Promotions lift demand for a SKU for ~1-2 weeks.
5. Daily inventory simulation with an (s, Q) reorder policy and stochastic supplier lead times. When stock runs out
   requested quantities are only partially fulfilled -> recorded sales are censored, like real ERP data, and every
   stockout day is labelled.
6. Labelled anomalies are injected into recorded sales lines (bulk-order spikes, unit-price typos, duplicated lines).

Outputs (CSV, one folder per tenant): suppliers, products, customers, sales, inventory_snapshots, purchase_orders,
plus ground-truth label files: labels_churn, labels_stockouts, labels_anomalies, plus manifest.json (hashes, counts).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------------------------------- config


@dataclass(frozen=True)
class GenConfig:
    tenant: str = "demo"
    seed: int = 42
    start: date = date(2024, 12, 1)
    end: date = date(2026, 11, 30)  # inclusive; 24 months
    n_products: int = 200
    n_customers: int = 800
    n_suppliers: int = 30
    churn_rate: float = 0.18
    n_promotions: int = 120
    n_spike_anomalies: int = 40
    n_price_anomalies: int = 25
    n_duplicate_anomalies: int = 20
    industry: str = "industrial"  # industrial | packaging
    categories: tuple[str, ...] = field(default_factory=tuple)


INDUSTRIAL_CATEGORIES = {
    # category: (base price INR, seasonal profile, construction-linked)
    "Fasteners": (180.0, "fiscal", True),
    "Electrical Cables": (2400.0, "festive", True),
    "Switchgear": (1500.0, "festive", True),
    "Bearings": (650.0, "flat", False),
    "Pipes & Fittings": (900.0, "monsoon", True),
    "Safety Gear": (450.0, "fiscal", False),
    "Adhesives & Sealants": (320.0, "monsoon", True),
    "Hand Tools": (780.0, "festive", False),
    "Lighting": (560.0, "festive", False),
    "Lubricants": (1100.0, "flat", False),
}
PACKAGING_CATEGORIES = {
    "Corrugated Boxes": (45.0, "festive", False),
    "Stretch Film": (950.0, "fiscal", False),
    "Labels & Tapes": (120.0, "festive", False),
    "Pallets": (1400.0, "flat", False),
    "Protective Foam": (380.0, "festive", False),
}
ITEM_WORDS = {
    "Fasteners": [
        "Hex Bolt M8",
        "Hex Bolt M10",
        "Anchor Fastener",
        "Self-Drilling Screw",
        "Washer Set",
        "Nut M12",
    ],
    "Electrical Cables": [
        "FR Cable 1.5 sq mm",
        "FR Cable 2.5 sq mm",
        "Armoured Cable 4C",
        "Flexible Wire",
        "Coaxial",
    ],
    "Switchgear": ["MCB 16A", "MCB 32A", "RCCB 40A", "Distribution Board", "Isolator Switch"],
    "Bearings": ["Ball Bearing 6204", "Ball Bearing 6305", "Taper Roller", "Pillow Block", "Needle Bearing"],
    "Pipes & Fittings": ["CPVC Pipe 1in", "GI Elbow", "PVC Tee", "Ball Valve", "Pipe Coupler"],
    "Safety Gear": ["Safety Helmet", "Nitrile Gloves", "Safety Shoes", "Ear Muffs", "Hi-Vis Vest"],
    "Adhesives & Sealants": [
        "Epoxy Adhesive",
        "Silicone Sealant",
        "Thread Locker",
        "PU Foam",
        "Pipe Sealant",
    ],
    "Hand Tools": ["Spanner Set", "Torque Wrench", "Pliers", "Screwdriver Kit", "Hacksaw"],
    "Lighting": ["LED Batten 20W", "LED Flood 50W", "High-Bay 100W", "LED Bulb 9W", "Street Light 60W"],
    "Lubricants": ["Gear Oil 5L", "Grease 1kg", "Hydraulic Oil 20L", "Cutting Fluid", "Spray Lubricant"],
    "Corrugated Boxes": ["3-Ply Box S", "3-Ply Box M", "5-Ply Box L", "Die-Cut Mailer", "Partition Box"],
    "Stretch Film": ["Stretch Film 23mic", "Stretch Film 18mic", "Hand Wrap Roll", "Pre-Stretch Roll"],
    "Labels & Tapes": ["BOPP Tape 48mm", "Fragile Label", "Barcode Label Roll", "Masking Tape"],
    "Pallets": ["Wooden Pallet", "Plastic Pallet", "Export Pallet", "Pallet Collar"],
    "Protective Foam": ["EPE Foam Sheet", "Bubble Wrap Roll", "Foam Corner", "Air Pillow"],
}
SEGMENTS = {  # segment: (share, size multiplier mean, mean purchase interval days)
    "OEM": (0.12, 3.5, 9.0),
    "Contractor": (0.33, 1.6, 14.0),
    "Retailer": (0.40, 1.0, 12.0),
    "Institution": (0.15, 1.3, 25.0),
}
REGIONS = ["North", "South", "East", "West", "Central"]
CITY_WORDS = [
    "Ganga",
    "Narmada",
    "Sahyadri",
    "Vindhya",
    "Aravali",
    "Kaveri",
    "Godavari",
    "Nilgiri",
    "Satpura",
    "Malwa",
]
BIZ_WORDS = [
    "Engineering",
    "Traders",
    "Fabricators",
    "Infra",
    "Electricals",
    "Industries",
    "Enterprises",
    "Projects",
    "Agencies",
    "Constructions",
    "Automation",
    "Hardware",
]
SUP_WORDS = [
    "Precision",
    "Allied",
    "United",
    "Prime",
    "Apex",
    "Vertex",
    "Sterling",
    "Summit",
    "Delta",
    "Orion",
    "Zenith",
    "Atlas",
]


# ------------------------------------------------------------------------------------------------- helpers


def _seasonal_factor(profile: str, doy: np.ndarray, month: np.ndarray) -> np.ndarray:
    if profile == "fiscal":  # March year-end push
        return 1.0 + 0.35 * np.exp(-((month - 3) ** 2) / 0.8) + 0.1 * np.sin(2 * np.pi * doy / 365.25)
    if profile == "festive":  # Sep-Nov festive season
        return (
            1.0 + 0.45 * np.exp(-((doy - 300) ** 2) / (2 * 28**2)) + 0.05 * np.cos(2 * np.pi * doy / 365.25)
        )
    if profile == "monsoon":  # Jul-Aug slowdown for construction-linked goods
        return 1.0 - 0.35 * np.exp(-((doy - 210) ** 2) / (2 * 25**2))
    return np.ones_like(doy, dtype=float)


WEEKDAY_FACTOR = np.array([1.10, 1.05, 1.0, 1.0, 1.05, 0.80, 0.0])  # Mon..Sun (Sunday closed)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ generator


class Generator:
    def __init__(self, cfg: GenConfig) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(cfg.seed)
        self.days = pd.date_range(cfg.start, cfg.end, freq="D")
        self.n_days = len(self.days)
        cats = PACKAGING_CATEGORIES if cfg.industry == "packaging" else INDUSTRIAL_CATEGORIES
        self.cat_info = cats

    # ---------------------------------------------------------------------------------------- master data
    def suppliers(self) -> pd.DataFrame:
        rng, n = self.rng, self.cfg.n_suppliers
        tiers = rng.choice(["A", "B", "C"], size=n, p=[0.45, 0.35, 0.20])
        names = [
            f"{rng.choice(SUP_WORDS)} {rng.choice(['Components', 'Supplies', 'Manufacturing', 'Industries'])}"
            f" {chr(65 + i % 26)}{i // 26 or ''} (synthetic)"
            for i in range(n)
        ]
        nominal = rng.choice([5, 7, 10, 14, 21], size=n, p=[0.15, 0.3, 0.3, 0.15, 0.1]).astype(float)
        # deterioration: some suppliers get slower over time (lead-time trend to detect)
        deteriorating = rng.random(n) < 0.2
        return pd.DataFrame(
            {
                "code": [f"SUP{i + 1:03d}" for i in range(n)],
                "name": names,
                "country": rng.choice(["India", "India", "India", "China", "Germany"], size=n),
                "reliability_tier": tiers,
                "nominal_lead_time_days": nominal,
                "x_deteriorating": deteriorating,
            }
        )

    def products(self, suppliers: pd.DataFrame) -> pd.DataFrame:
        rng, n = self.rng, self.cfg.n_products
        cats = list(self.cat_info)
        cat = rng.choice(cats, size=n)
        rows = []
        for i in range(n):
            c = cat[i]
            base_price, profile, construction = self.cat_info[c]
            item = rng.choice(ITEM_WORDS[c])
            price = round(float(base_price * rng.lognormal(0, 0.35)), 2)
            sup_idx = int(rng.integers(0, len(suppliers)))
            rows.append(
                {
                    "sku": f"P{i + 1:04d}",
                    "name": f"{item} - variant {rng.integers(1, 9)}",
                    "category": c,
                    "unit": "box" if c in ("Fasteners", "Corrugated Boxes") else "unit",
                    "unit_price": price,
                    "unit_cost": round(price * float(rng.uniform(0.62, 0.8)), 2),
                    "supplier_code": suppliers.code.iloc[sup_idx],
                    "lead_time_days": float(suppliers.nominal_lead_time_days.iloc[sup_idx]),
                    "min_order_qty": float(rng.choice([10, 20, 50, 100])),
                    "x_profile": profile,
                    "x_construction": construction,
                    "x_popularity": float(rng.pareto(1.6) + 0.3),  # long tail -> intermittent SKUs
                }
            )
        return pd.DataFrame(rows)

    def customers(self) -> pd.DataFrame:
        rng, n, cfg = self.rng, self.cfg.n_customers, self.cfg
        segs = list(SEGMENTS)
        seg = rng.choice(segs, size=n, p=[SEGMENTS[s][0] for s in segs])
        # acquisition: 55% exist at start, the rest join over time (business growth)
        join_offset = np.where(rng.random(n) < 0.55, 0, rng.integers(0, int(self.n_days * 0.85), size=n))
        churn = rng.random(n) < cfg.churn_rate
        churn_date = []
        for i in range(n):
            if churn[i]:
                earliest = join_offset[i] + 150
                if earliest >= self.n_days - 30:
                    churn[i] = False
                    churn_date.append(None)
                    continue
                churn_date.append(cfg.start + timedelta(days=int(rng.integers(earliest, self.n_days - 30))))
            else:
                churn_date.append(None)
        names = [
            f"{rng.choice(CITY_WORDS)} {rng.choice(BIZ_WORDS)} {i + 1:04d} (synthetic)" for i in range(n)
        ]
        return pd.DataFrame(
            {
                "code": [f"C{i + 1:05d}" for i in range(n)],
                "name": names,
                "segment": seg,
                "region": rng.choice(REGIONS, size=n),
                "since": [cfg.start + timedelta(days=int(o)) for o in join_offset],
                "x_size": [float(rng.lognormal(np.log(SEGMENTS[s][1]), 0.4)) for s in seg],
                "x_interval": [float(SEGMENTS[s][2] * rng.lognormal(0, 0.3)) for s in seg],
                "x_churn_date": churn_date,
            }
        )

    # ------------------------------------------------------------------------------------------ demand
    def requested_lines(self, products: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
        """Customer orders = requested demand (before stock constraints)."""
        rng, cfg = self.rng, self.cfg
        doy = self.days.dayofyear.to_numpy()
        month = self.days.month.to_numpy()
        weekday = self.days.weekday.to_numpy()
        cat_season = {c: _seasonal_factor(self.cat_info[c][1], doy, month) for c in self.cat_info}
        overall_season = np.mean(np.stack(list(cat_season.values())), axis=0)

        # promotions: (sku index, start day, length, uplift)
        promos = np.zeros((len(products), self.n_days))
        promo_rows = []
        for _ in range(cfg.n_promotions):
            p = int(rng.integers(0, len(products)))
            s = int(rng.integers(30, self.n_days - 20))
            length = int(rng.integers(7, 15))
            uplift = float(rng.uniform(0.3, 0.8))
            promos[p, s : s + length] = uplift
            promo_rows.append((p, s, length, uplift))

        pop = products["x_popularity"].to_numpy()
        base_qty = np.clip(
            rng.lognormal(np.log(6), 0.6, size=len(products)) * (1500 / products.unit_price.clip(30)) ** 0.35,
            1,
            400,
        )
        lines: list[tuple[int, int, int, float, bool]] = []
        order_no = 0
        for ci, cust in enumerate(customers.itertuples(index=False)):
            basket_size = int(np.clip(rng.poisson(8 * cust.x_size**0.5) + 2, 3, 40))
            basket = rng.choice(len(products), size=basket_size, replace=False, p=pop / pop.sum())
            weights = rng.dirichlet(np.ones(basket_size) * 0.8)
            t = (cust.since - cfg.start).days + float(rng.exponential(cust.x_interval))
            churn_day = (cust.x_churn_date - cfg.start).days if cust.x_churn_date else None
            decline_start = churn_day - int(rng.integers(60, 120)) if churn_day is not None else None
            while t < self.n_days:
                d = int(t)
                if churn_day is not None and d >= churn_day:
                    break
                declining = decline_start is not None and d >= decline_start
                accept = WEEKDAY_FACTOR[weekday[d]] * overall_season[d] / 1.25
                if rng.random() < min(accept, 1.0):
                    order_no += 1
                    k = int(np.clip(rng.poisson(2.2 * (0.6 if declining else 1.0)) + 1, 1, basket_size))
                    picked = rng.choice(basket_size, size=k, replace=False, p=weights)
                    for b in picked:
                        p = int(basket[b])
                        season = cat_season[products.category.iloc[p]][d]
                        mean = (
                            base_qty[p]
                            * cust.x_size
                            * season
                            * (1 + promos[p, d])
                            * (0.7 if declining else 1.0)
                        )
                        q = float(rng.negative_binomial(3, 3 / (3 + mean)))
                        if q > 0:
                            lines.append((order_no, d, ci, p, q, bool(promos[p, d] > 0)))
                gap = rng.gamma(4.0, cust.x_interval / 4.0) * (1.7 if declining else 1.0)
                t += max(gap, 1.0)
        df = pd.DataFrame(lines, columns=["order_no", "day", "cust_idx", "prod_idx", "requested", "promo"])
        self.promo_rows = promo_rows
        return df

    # --------------------------------------------------------------------------------- inventory + POs
    def simulate_inventory(
        self, products: pd.DataFrame, suppliers: pd.DataFrame, req: pd.DataFrame
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        rng = self.rng
        n_p = len(products)
        daily_req = np.zeros((n_p, self.n_days))
        np.add.at(daily_req, (req.prod_idx.to_numpy(), req.day.to_numpy()), req.requested.to_numpy())
        avg_daily = daily_req[:, :90].mean(axis=1) + 0.05
        sup_index = {c: i for i, c in enumerate(suppliers.code)}
        sp = products.supplier_code.map(sup_index).to_numpy()
        lead_nominal = products.lead_time_days.to_numpy()
        # policy: reorder point s = demand during lead time * safety factor (deliberately imperfect for some SKUs)
        safety = rng.choice([1.0, 1.3, 1.6], size=n_p, p=[0.25, 0.45, 0.30])
        order_qty = np.maximum(avg_daily * rng.uniform(20, 40, size=n_p), products.min_order_qty.to_numpy())
        on_hand = avg_daily * lead_nominal * 2.5
        pipeline: list[tuple[int, int, float, int]] = []  # (arrival_day, prod, qty, po_index)
        pos = []
        fulfilled_ratio = np.ones((n_p, self.n_days))
        stockouts = []
        snaps = []
        tier_late_p = {"A": 0.08, "B": 0.25, "C": 0.5}
        for d in range(self.n_days):
            # receive arrivals
            arrived = [x for x in pipeline if x[0] == d]
            pipeline = [x for x in pipeline if x[0] != d]
            for _, p, q, po_i in arrived:
                on_hand[p] += q
                pos[po_i]["received_day"] = d
            demand = daily_req[:, d]
            fulfil = np.minimum(on_hand, demand)
            with np.errstate(divide="ignore", invalid="ignore"):
                fulfilled_ratio[:, d] = np.where(demand > 0, fulfil / demand, 1.0)
            for p in np.where(demand > on_hand + 1e-9)[0]:
                stockouts.append((p, d, float(demand[p] - on_hand[p])))
            on_hand -= fulfil
            on_order = np.zeros(n_p)
            for _, p, q, _ in pipeline:
                on_order[p] += q
            # (s, Q) reorder decision
            recent = daily_req[:, max(0, d - 28) : d + 1].mean(axis=1) + 0.05
            s = recent * lead_nominal * safety
            for p in np.where(on_hand + on_order <= s)[0]:
                sup = sp[p]
                tier = suppliers.reliability_tier.iloc[sup]
                nominal = lead_nominal[p]
                drift = 1.0 + (0.6 * d / self.n_days if suppliers.x_deteriorating.iloc[sup] else 0.0)
                monsoon = 1.15 if self.days[d].month in (7, 8) else 1.0
                late = rng.random() < tier_late_p[tier] * drift * monsoon
                actual = (
                    nominal
                    * (rng.uniform(0.85, 1.05) if not late else rng.gamma(2.0, 0.35) + 1.15)
                    * (drift if late else 1.0)
                )
                arrival = d + max(1, int(round(actual)))  # noqa: RUF046 - numpy float round() type varies by version
                q = float(np.ceil(order_qty[p]))
                pos.append(
                    {
                        "prod_idx": p,
                        "sup_idx": sup,
                        "order_day": d,
                        "expected_day": d + int(nominal),
                        "arrival_day": arrival,
                        "received_day": None,
                        "quantity": q,
                    }
                )
                pipeline.append((arrival, p, q, len(pos) - 1))
            weekday = self.days[d].weekday()
            if weekday == 0 or d >= self.n_days - 60:
                for p in range(n_p):
                    snaps.append((p, d, float(on_hand[p]), float(on_order[p])))
        po_df = pd.DataFrame(pos)
        so_df = pd.DataFrame(stockouts, columns=["prod_idx", "day", "unmet_qty"])
        snap_df = pd.DataFrame(snaps, columns=["prod_idx", "day", "on_hand", "on_order"])
        self.fulfilled_ratio = fulfilled_ratio
        return po_df, so_df, snap_df, pd.DataFrame({"prod_idx": range(n_p), "safety_factor": safety})

    # --------------------------------------------------------------------------------------------- run
    def run(self, out_dir: Path) -> dict[str, object]:
        cfg = self.cfg
        out_dir.mkdir(parents=True, exist_ok=True)
        sup = self.suppliers()
        prod = self.products(sup)
        cust = self.customers()
        req = self.requested_lines(prod, cust)
        po, so, snaps, _ = self.simulate_inventory(prod, sup, req)

        # sales = requested lines scaled by that SKU-day fulfilment ratio (FIFO approximation: proportional rationing)
        ratio = self.fulfilled_ratio[req.prod_idx.to_numpy(), req.day.to_numpy()]
        qty = np.floor(req.requested.to_numpy() * ratio)
        sales = req.assign(quantity=qty)
        sales = sales[sales.quantity > 0].copy()
        seg_disc = cust.segment.map(
            {"OEM": 0.12, "Contractor": 0.06, "Retailer": 0.0, "Institution": 0.04}
        ).to_numpy()
        yrs = sales.day.to_numpy() / 365.25
        price = prod.unit_price.to_numpy()[sales.prod_idx] * (1.05**yrs) * (1 - seg_disc[sales.cust_idx])
        sales["unit_price"] = np.round(price * self.rng.uniform(0.98, 1.02, size=len(sales)), 2)

        # ---- labelled anomalies injected into recorded sales lines
        rng = self.rng
        anomalies = []
        idx_pool = sales.index.to_numpy()
        chosen = rng.choice(
            idx_pool,
            size=cfg.n_spike_anomalies + cfg.n_price_anomalies + cfg.n_duplicate_anomalies,
            replace=False,
        )
        kinds = (
            ["spike"] * cfg.n_spike_anomalies
            + ["price_typo"] * cfg.n_price_anomalies
            + ["duplicate_entry"] * cfg.n_duplicate_anomalies
        )
        dup_rows = []
        for kind, i in zip(kinds, chosen, strict=True):
            row = sales.loc[i]
            anomalies.append((kind, int(row.order_no), int(row.prod_idx), int(row.day)))
            if kind == "spike":  # bulk-order spike
                sales.loc[i, "quantity"] = float(row.quantity * rng.uniform(6, 12) + 20)
            elif kind == "price_typo":  # unit price keyed x10 or /10
                sales.loc[i, "unit_price"] = round(float(row.unit_price * rng.choice([10.0, 0.1])), 2)
            else:  # duplicated order line (double entry)
                dup_rows.append(row.copy())
        if dup_rows:
            sales = pd.concat([sales, pd.DataFrame(dup_rows)], ignore_index=False)
        sales["revenue"] = np.round(sales.quantity * sales.unit_price, 2)

        day0 = pd.Timestamp(cfg.start)
        to_date = lambda d: (day0 + pd.to_timedelta(d, unit="D")).date()  # noqa: E731

        # ---- write tables
        out = {}
        prefix = cfg.tenant[:2].upper()
        sup_out = sup.drop(columns=["x_deteriorating"])
        prod_out = prod.drop(columns=["x_profile", "x_construction", "x_popularity"])
        cust_out = cust.drop(columns=["x_size", "x_interval", "x_churn_date"])
        sales_out = pd.DataFrame(
            {
                "order_no": [f"SO-{prefix}-{n:06d}" for n in sales.order_no],
                "order_date": [to_date(d) for d in sales.day],
                "customer_code": cust.code.to_numpy()[sales.cust_idx],
                "sku": prod.sku.to_numpy()[sales.prod_idx],
                "quantity": sales.quantity.to_numpy(),
                "unit_price": sales.unit_price.to_numpy(),
                "revenue": sales.revenue.to_numpy(),
                "promo": sales.promo.to_numpy(),
            }
        ).sort_values(["order_date", "order_no", "sku"], kind="stable")
        inv_out = pd.DataFrame(
            {
                "sku": prod.sku.to_numpy()[snaps.prod_idx],
                "snapshot_date": [to_date(d) for d in snaps.day],
                "on_hand": snaps.on_hand.round(1),
                "on_order": snaps.on_order.round(1),
            }
        )
        end_day = self.n_days - 1
        po_out = pd.DataFrame(
            {
                "po_no": [f"PO-{prefix}-{i + 1:05d}" for i in range(len(po))],
                "supplier_code": sup.code.to_numpy()[po.sup_idx],
                "sku": prod.sku.to_numpy()[po.prod_idx],
                "order_date": [to_date(d) for d in po.order_day],
                "expected_date": [to_date(d) for d in po.expected_day],
                "received_date": [
                    to_date(d) if pd.notna(d) and d <= end_day else None for d in po.received_day
                ],
                "quantity": po.quantity,
                "unit_cost": prod.unit_cost.to_numpy()[po.prod_idx],
            }
        )
        po_out["status"] = np.where(po_out.received_date.isna(), "open", "received")

        # ---- ground-truth labels (never loaded into the app as features)
        churn_lab = pd.DataFrame(
            {
                "customer_code": cust.code,
                "churned": cust.x_churn_date.notna(),
                "churn_date": cust.x_churn_date,
            }
        )
        so_lab = pd.DataFrame(
            {
                "sku": prod.sku.to_numpy()[so.prod_idx],
                "date": [to_date(d) for d in so.day],
                "unmet_qty": so.unmet_qty.round(1),
            }
        )
        an_lab = pd.DataFrame(
            [
                {"type": t, "order_no": f"SO-{prefix}-{o:06d}", "sku": prod.sku.iloc[p], "date": to_date(d)}
                for t, o, p, d in anomalies
            ]
        )
        sup_lab = sup[["code", "reliability_tier", "x_deteriorating"]].rename(
            columns={"x_deteriorating": "deteriorating"}
        )

        tables = {
            "suppliers": sup_out,
            "products": prod_out,
            "customers": cust_out,
            "sales": sales_out,
            "inventory_snapshots": inv_out,
            "purchase_orders": po_out,
            "labels_churn": churn_lab,
            "labels_stockouts": so_lab,
            "labels_anomalies": an_lab,
            "labels_suppliers": sup_lab,
        }
        for name, df in tables.items():
            path = out_dir / f"{name}.csv"
            df.to_csv(path, index=False)
            out[name] = {"rows": len(df), "sha256": _sha256(path)}
        manifest = {
            "synthetic": True,
            "generator": "data/generator/synthetic.py",
            "config": asdict(cfg) | {"start": str(cfg.start), "end": str(cfg.end)},
            "tables": out,
            "promotions": len(self.promo_rows),
        }
        (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
        return manifest


DEMO = GenConfig()
SECOND = GenConfig(
    tenant="second",
    seed=7,
    n_products=60,
    n_customers=200,
    n_suppliers=12,
    n_promotions=30,
    n_spike_anomalies=10,
    n_price_anomalies=8,
    n_duplicate_anomalies=6,
    industry="packaging",
)
