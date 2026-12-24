"""Generate the synthetic wholesaler: master data, CRM pipeline and weekly sales files.

The data is built from behaviour, not from the answers:

* customers order at their own frequency from their own range, with segment seasonality;
* costs and list prices move on separate dates and by different amounts;
* won CRM opportunities become customers, so the pipeline reconciles to sales;
* targets are set from the PRIOR year, before the year they apply to, never from actuals.

The weekly files are then deliberately damaged. Every injected fault is written to
data/reference/injected_faults.csv so the cleaning pipeline can be scored against the truth.
"""
from __future__ import annotations

import shutil

import numpy as np
import pandas as pd

from .config import FIRST_WEEK, LAST_DAY, MASTER, RAW_WEEKLY, REFERENCE

SEED = 20261220
N_WEEKS = ((LAST_DAY - FIRST_WEEK).days + 1) // 7

REGIONS = {
    "London & South East": (0.27, ["Croydon", "Reading", "Brighton", "Guildford", "Maidstone", "Watford"]),
    "Midlands": (0.19, ["Birmingham", "Nottingham", "Leicester", "Coventry", "Derby"]),
    "North West": (0.17, ["Manchester", "Liverpool", "Preston", "Chester", "Bolton"]),
    "North East & Yorkshire": (0.14, ["Leeds", "Sheffield", "Newcastle", "York", "Hull"]),
    "South West": (0.12, ["Bristol", "Exeter", "Plymouth", "Bath", "Taunton"]),
    "Scotland & Wales": (0.11, ["Glasgow", "Edinburgh", "Cardiff", "Swansea", "Dundee"]),
}
REPS = [
    # id, name, region, role, win-rate skill, habitual extra discount
    ("REP-01", "Oliver Bennett", "London & South East", "Senior Account Manager", 1.15, 0.004),
    ("REP-02", "Priya Shah", "London & South East", "Key Account Manager", 1.30, 0.006),
    ("REP-03", "James Gallagher", "Midlands", "Senior Account Manager", 1.00, 0.005),
    ("REP-04", "Hannah Brooks", "Midlands", "Territory Manager", 0.95, 0.008),
    ("REP-05", "Callum Davies", "North West", "Senior Account Manager", 1.05, 0.024),
    ("REP-06", "Sophie Turner", "North West", "Territory Manager", 0.90, 0.010),
    ("REP-07", "Liam Hughes", "North East & Yorkshire", "Territory Manager", 0.55, 0.012),
    ("REP-08", "Ewan MacLeod", "Scotland & Wales", "Senior Account Manager", 1.00, 0.005),
    ("REP-09", "Charlotte Green", "South West", "Territory Manager", 1.10, 0.004),
    ("REP-10", "Noah Richardson", "South West", "New Business Executive", 1.20, 0.012),
]
CATEGORIES = [
    "Ambient & Dry Goods", "Chilled & Dairy", "Fresh Meat & Poultry", "Beers, Wines & Spirits",
    "Soft Drinks & Mixers", "Frozen Foods", "Catering Supplies",
]
# Share of customers in the segment who buy the category at all, then relative spend weight
SEGMENTS = {
    "Restaurants": dict(share=0.33, buys=[.97, .93, .88, .80, .82, .78, .62], weight=[1.1, 1.2, 1.5, 1.0, .5, .8, .35],
                        season=[.84, .90, .97, 1.0, 1.02, 1.03, 1.03, 1.0, .99, 1.0, 1.05, 1.22]),
    "Hotels": dict(share=0.15, buys=[.96, .96, .85, .93, .90, .80, .66], weight=[1.0, 1.2, 1.2, 1.4, .6, .7, .40],
                   season=[.74, .82, .92, 1.0, 1.08, 1.13, 1.15, 1.16, 1.05, .98, .93, 1.14]),
    "Pubs & Bars": dict(share=0.29, buys=[.82, .74, .66, .98, .95, .80, .46], weight=[.6, .5, .7, 2.6, .9, .8, .22],
                        season=[.80, .87, .94, 1.0, 1.05, 1.10, 1.10, 1.06, .97, .96, .98, 1.24]),
    "Retail Stores": dict(share=0.23, buys=[.98, .90, .42, .88, .97, .74, .27], weight=[1.4, 1.1, .4, 1.3, 1.5, .8, .12],
                          season=[.92, .94, .97, 1.0, 1.01, 1.03, 1.06, 1.05, .99, .98, .99, 1.10]),
}
SUB_SEGMENTS = {
    "Restaurants": ["Casual dining", "Fine dining", "Quick service"],
    "Hotels": ["Independent hotel", "Hotel group", "Country house"],
    "Pubs & Bars": ["Free house", "Managed pub group", "Gastropub"],
    "Retail Stores": ["Convenience store", "Forecourt", "Specialist grocer"],
}
# (effective date, reason, {category: (supplier cost change, list price change)})
PRICE_EVENTS = [
    ("2024-04-01", "Spring 2024 supplier review", dict(zip(CATEGORIES, [
        (.014, .015), (.016, .016), (.018, .018), (.015, .016), (.018, .020), (.014, .015), (.012, .016)]))),
    ("2024-10-01", "Autumn 2024 supplier review", dict(zip(CATEGORIES, [
        (.012, .012), (.024, .014), (.018, .015), (.012, .012), (.012, .014), (.014, .013), (.010, .012)]))),
    ("2025-04-01", "Spring 2025 wage and energy costs", dict(zip(CATEGORIES, [
        (.020, .020), (.034, .017), (.030, .022), (.026, .022), (.022, .024), (.022, .021), (.015, .022)]))),
    ("2025-10-01", "Autumn 2025 commodity costs", dict(zip(CATEGORIES, [
        (.018, .017), (.038, .019), (.034, .022), (.014, .013), (.014, .016), (.018, .017), (.010, .016)]))),
    ("2026-04-06", "Spring 2026 duty and dairy costs", dict(zip(CATEGORIES, [
        (.016, .018), (.042, .021), (.030, .024), (.034, .023), (.016, .021), (.018, .019), (.010, .022)]))),
    ("2026-09-07", "Autumn 2026 partial recovery", dict(zip(CATEGORIES, [
        (.010, .012), (.018, .024), (.016, .020), (.010, .014), (.008, .012), (.010, .013), (.006, .012)]))),
]
COST_SHOCK = {"AMB-006": .030, "AMB-007": .022, "AMB-015": .035, "CHD-003": .015, "CHD-004": .015, "FMP-001": .015}
# code, name, start, end, category, discount, mechanic, true volume uplift on promoted lines
PROMOS = [
    ("P24-01", "Spring Menu Refresh", "2024-03-18", "2024-04-14", "Ambient & Dry Goods", .07, "Price off", 1.30),
    ("P24-02", "Summer Beer Festival", "2024-06-10", "2024-07-14", "Beers, Wines & Spirits", .08, "Volume rebate", 1.26),
    ("P24-03", "Back to Business Hygiene", "2024-09-09", "2024-10-06", "Catering Supplies", .10, "Cross-sell", 1.85),
    ("P24-04", "Festive Drinks", "2024-11-18", "2024-12-22", "Beers, Wines & Spirits", .08, "Volume rebate", 1.22),
    ("P25-01", "New Year Staples", "2025-01-13", "2025-02-09", "Ambient & Dry Goods", .07, "Price off", 1.32),
    ("P25-02", "BBQ Season", "2025-06-30", "2025-08-10", "Fresh Meat & Poultry", .06, "Bundle", 1.32),
    ("P25-03", "Back to Business Hygiene", "2025-09-08", "2025-10-05", "Catering Supplies", .10, "Cross-sell", 1.90),
    ("P25-04", "Festive Drinks", "2025-11-17", "2025-12-21", "Beers, Wines & Spirits", .09, "Volume rebate", 1.22),
    ("P26-01", "New Year Staples", "2026-01-12", "2026-02-08", "Ambient & Dry Goods", .07, "Price off", 1.30),
    ("P26-02", "Easter Desserts", "2026-03-16", "2026-04-05", "Frozen Foods", .07, "Bundle", 1.42),
    ("P26-03", "Summer Football Drinks", "2026-06-08", "2026-07-19", "Beers, Wines & Spirits", .12, "Volume rebate", 1.24),
    ("P26-04", "Mixers for Summer", "2026-07-20", "2026-08-16", "Soft Drinks & Mixers", .08, "Multi-buy", 1.45),
    ("P26-05", "Back to Business Hygiene", "2026-09-07", "2026-10-04", "Catering Supplies", .10, "Cross-sell", 1.88),
    ("P26-06", "Festive Drinks", "2026-11-16", "2026-12-20", "Beers, Wines & Spirits", .10, "Volume rebate", 1.22),
]
# How much of the contract discount applies by category (fresh lines carry thinner terms)
CONTRACT_SHARE = dict(zip(CATEGORIES, [1.0, .45, .50, .90, 1.0, 1.0, 1.0]))
ELASTICITY = dict(zip(CATEGORIES, [-.9, -.6, -.9, -1.1, -1.0, -.9, -.6]))
STAGES = ["Lead", "Qualified", "Proposal", "Negotiation"]
CRM_PROBABILITY = {"Lead": .10, "Qualified": .30, "Proposal": .55, "Negotiation": .80}
LOSS_REASONS = ["Price", "Incumbent contract", "Range gap", "Delivery slots", "No decision", "Credit terms"]


def build_reps() -> pd.DataFrame:
    return pd.DataFrame([r[:4] for r in REPS], columns=["sales_rep_id", "sales_rep_name", "region", "role"])


def build_products() -> pd.DataFrame:
    return pd.read_csv(REFERENCE / "product_catalogue.csv")


def build_price_history(products: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    cost = products.set_index("sku")["base_unit_cost"].to_dict()
    price = products.set_index("sku")["base_list_price"].to_dict()
    events = [(FIRST_WEEK.strftime("%Y-%m-%d"), "Opening price list", {})] + PRICE_EVENTS
    for date, reason, changes in events:
        for p in products.itertuples():
            prev_c, prev_p = cost[p.sku], price[p.sku]
            if changes:
                dc, dp = changes[p.category]
                cost[p.sku] = round(prev_c * (1 + dc + COST_SHOCK.get(p.sku, 0) + rng.normal(0, .006)), 2)
                price[p.sku] = round(prev_p * (1 + max(0, dp + rng.normal(0, .004))), 2)
            rows.append((date, reason, p.sku, prev_c, cost[p.sku], prev_p, price[p.sku]))
    return pd.DataFrame(rows, columns=["effective_date", "reason", "sku", "prev_unit_cost", "unit_cost",
                                       "prev_list_price", "list_price"])


def build_promotions() -> pd.DataFrame:
    cols = ["promo_code", "promo_name", "start_date", "end_date", "category", "promo_discount_pct", "mechanic"]
    return pd.DataFrame([p[:7] for p in PROMOS], columns=cols)


class NameMaker:
    """Unique fictional trading names. Any match with a real business is accidental."""

    FIRST = ["Amber", "Ashdown", "Barley", "Birch", "Bramble", "Brook", "Cedar", "Clover", "Copper", "Dovecote", "Elder",
             "Ember", "Fallow", "Fennel", "Foxglove", "Gorse", "Hazel", "Heron", "Ivy", "Juniper", "Kestrel", "Larch",
             "Linden", "Marlow", "Meadow", "Millrace", "Nettle", "Oakfield", "Orchard", "Pebble", "Quill", "Rowan",
             "Saffron", "Sorrel", "Tansy", "Thistle", "Umber", "Vetch", "Willow", "Wren"]
    LAST = {
        "Restaurants": ["Kitchen", "Table", "Brasserie", "Grill", "Bistro", "Dining Room"],
        "Hotels": ["House Hotel", "Lodge", "Park Hotel", "Court Hotel"],
        "Pubs & Bars": ["Arms", "Tavern", "Inn", "Taproom", "Alehouse"],
        "Retail Stores": ["Stores", "Mini Market", "Pantry", "Convenience", "Food Hall"],
    }

    def __init__(self, rng: np.random.Generator):
        self.rng, self.used = rng, set()

    def make(self, segment: str, town: str) -> str:
        while True:
            name = f"{self.rng.choice(self.FIRST)} {self.rng.choice(self.LAST[segment])}, {town}"
            if name not in self.used:
                self.used.add(name)
                return name


def _pick_account(rng, names):
    region = rng.choice(list(REGIONS), p=[v[0] for v in REGIONS.values()])
    segment = rng.choice(list(SEGMENTS), p=[v["share"] for v in SEGMENTS.values()])
    town = str(rng.choice(REGIONS[region][1]))
    rep = rng.choice([r[0] for r in REPS if r[2] == region])
    sub = rng.choice(SUB_SEGMENTS[segment], p=[.5, .25, .25])
    return dict(customer_name=names.make(segment, town), segment=str(segment), sub_segment=str(sub),
                region=str(region), town=town, sales_rep_id=str(rep))


def _tier_and_terms(spend, sub_segment, rng):
    tier = "Platinum" if spend > 60000 else "Gold" if spend > 28000 else "Silver" if spend > 10000 else "Bronze"
    lo, hi = {"Platinum": (.07, .12), "Gold": (.045, .085), "Silver": (.02, .055), "Bronze": (0, .025)}[tier]
    disc = rng.uniform(lo, hi)
    if sub_segment in ("Managed pub group", "Hotel group"):
        disc += rng.uniform(.02, .05)
    return tier, round(float(disc), 3)


def build_pipeline(rng, names) -> tuple[pd.DataFrame, pd.DataFrame]:
    """New-business opportunities with a dated stage history."""
    skill = {r[0]: r[4] for r in REPS}
    opps, history = [], []
    start, n = pd.Timestamp("2023-11-01"), 520
    created = np.sort(rng.integers(0, (LAST_DAY - start).days, n))
    source_p = {"Referral": 1.35, "Inbound web": 1.0, "Field sales": 1.0, "Trade show": .85, "Cold call": .6}
    for i, off in enumerate(created, 1):
        a = _pick_account(rng, names)
        source = str(rng.choice(list(source_p), p=[.18, .27, .28, .12, .15]))
        value = float(np.clip(rng.lognormal(np.log(15000), .75), 3000, 120000))
        date = start + pd.Timedelta(days=int(off))
        advance = np.array([.68, .72, .76, .78]) * (skill[a["sales_rep_id"]] * source_p[source]) ** .35
        advance *= .94 if value > 40000 else 1.0
        stage, status, closed, reason = "Lead", "Open", None, None
        for k, s in enumerate(STAGES):
            if date > LAST_DAY:
                break
            stage = s
            history.append((f"OPP-{i:04d}", s, date.date()))
            leaves = date + pd.Timedelta(days=int(rng.gamma(4, [4, 5, 6, 5][k])) + 3)
            if leaves > LAST_DAY:
                break
            if rng.random() > min(advance[k], .95):
                status, closed = "Lost", leaves
                w = np.array([.34, .22, .12, .12, .14, .06])
                if a["region"] == "North East & Yorkshire":
                    w[3] += .25
                reason = str(rng.choice(LOSS_REASONS, p=w / w.sum()))
                break
            date = leaves
            if s == "Negotiation":
                status, closed = "Won", leaves
        created_on = start + pd.Timedelta(days=int(off))
        opps.append(dict(opportunity_id=f"OPP-{i:04d}", prospect_name=a["customer_name"], segment=a["segment"],
                         sub_segment=a["sub_segment"], region=a["region"], town=a["town"], sales_rep_id=a["sales_rep_id"],
                         lead_source=source, created_date=created_on.date(), stage=stage, status=status,
                         annual_value_gbp=round(value, -2), crm_probability=CRM_PROBABILITY[stage] if status == "Open" else
                         float(status == "Won"), expected_close_date=(created_on + pd.Timedelta(days=int(rng.normal(90, 20)))).date(),
                         closed_date=closed.date() if closed is not None else None, lost_reason=reason, customer_id=None))
    return pd.DataFrame(opps), pd.DataFrame(history, columns=["opportunity_id", "stage", "entered_date"])


def build_customers(rng, names, opps) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the customer master and the hidden behaviour that drives ordering."""
    master, hidden = [], []

    def add(a, joined, spend, origin):
        cid = f"C{len(master) + 1:04d}"
        tier, disc = _tier_and_terms(spend, a["sub_segment"], rng)
        master.append(dict(customer_id=cid, **a, account_tier=tier, onboarded_date=joined.date(),
                           contract_discount_pct=disc, origin=origin))
        yearly_churn = .07 + (.05 if a["region"] == "North East & Yorkshire" else 0) + (.03 if spend < 8000 else 0)
        life = rng.exponential(1 / yearly_churn) * 365
        left = max(joined, FIRST_WEEK) + pd.Timedelta(days=life + 60)
        spec = SEGMENTS[a["segment"]]
        buys = rng.random(7) < np.array(spec["buys"])
        if buys.sum() < 2:
            buys[[0, 4]] = True
        w = np.array(spec["weight"]) * rng.lognormal(0, .35, 7) * buys
        hidden.append(dict(spend=spend, left=left, cat_weight=w, growth=rng.normal(.015, .06)))
        return cid

    for _ in range(300):
        a = _pick_account(rng, names)
        joined = pd.Timestamp("2016-01-01") + pd.Timedelta(days=int(rng.integers(0, 2900)))
        add(a, joined, float(np.clip(rng.lognormal(np.log(15500), .95), 2500, 210000)), "Existing")
    for i, o in opps[opps.status == "Won"].sort_values("closed_date").iterrows():
        joined = pd.Timestamp(o.closed_date) + pd.Timedelta(days=int(rng.integers(5, 21)))
        if joined > LAST_DAY - pd.Timedelta(days=7):
            continue
        a = dict(customer_name=o.prospect_name, segment=o.segment, sub_segment=o.sub_segment, region=o.region,
                 town=o.town, sales_rep_id=o.sales_rep_id)
        opps.loc[i, "customer_id"] = add(a, joined, o.annual_value_gbp * float(np.clip(rng.normal(.82, .25), .2, 1.5)),
                                         "Won opportunity")
    return pd.DataFrame(master), pd.DataFrame(hidden)


def build_sales(rng, customers, hidden, products, prices) -> pd.DataFrame:
    """One row per invoice line, before any faults are added."""
    n_sku = len(products)
    cat_idx = products["category"].map({c: i for i, c in enumerate(CATEGORIES)}).to_numpy()
    popularity = rng.lognormal(0, .5, n_sku)
    dates = sorted(prices["effective_date"].unique())
    cost_t = np.stack([prices[prices.effective_date == d].set_index("sku").loc[products.sku, "unit_cost"] for d in dates])
    price_t = np.stack([prices[prices.effective_date == d].set_index("sku").loc[products.sku, "list_price"] for d in dates])
    event_days = np.array([(pd.Timestamp(d) - FIRST_WEEK).days for d in dates])
    elastic = np.array([ELASTICITY[c] for c in products.category])
    contract_share = np.array([CONTRACT_SHARE[c] for c in products.category])
    promos = [((pd.Timestamp(p[2]) - FIRST_WEEK).days, (pd.Timestamp(p[3]) - FIRST_WEEK).days, CATEGORIES.index(p[4]),
               p[5], p[7], p[0]) for p in PROMOS]
    rep_extra = {r[0]: r[5] for r in REPS}
    day_p = np.array([.22, .19, .18, .19, .17, .05])
    week_noise = np.exp(rng.normal(0, .022, N_WEEKS))  # weather, events: common to everyone
    out, order_no = [], 0

    for c, h in zip(customers.itertuples(), hidden.itertuples()):
        in_range = rng.random(n_sku) < .42
        sku_w = popularity * in_range * h.cat_weight[cat_idx]
        # share spend by category, not by how many SKUs the category holds
        for k in range(7):
            m = cat_idx == k
            if sku_w[m].sum() > 0:
                sku_w[m] *= h.cat_weight[k] / sku_w[m].sum()
        if sku_w.sum() == 0:
            continue
        orders_per_week = float(np.clip(.28 * (h.spend / 5000) ** .52, .18, 2.4))
        lines_mean = float(np.clip(2.2 + (h.spend / orders_per_week / 52) / 130, 2.2, 9))
        line_value = h.spend / 52 / orders_per_week / lines_mean
        season = np.array(SEGMENTS[c.segment]["season"])
        w0 = max(0, (pd.Timestamp(c.onboarded_date) - FIRST_WEEK).days // 7)
        fade_start = (h.left - FIRST_WEEK).days
        for w in range(w0, N_WEEKS):
            d0 = w * 7
            if d0 > fade_start:
                break
            monday = FIRST_WEEK + pd.Timedelta(days=d0)
            years = w / 52
            level = (1 + h.growth) ** years * week_noise[w] * season[(monday + pd.Timedelta(days=3)).month - 1]
            if monday.month == 12 and monday.day >= 22 or monday.month == 1 and monday.day == 1:
                level *= .62  # Christmas shutdown week
            if c.region == "North East & Yorkshire" and monday >= pd.Timestamp("2026-03-01"):
                level *= .88  # delivery-slot problems
            if fade_start - d0 < 56:
                level *= .55  # customers fade before they leave
            for _ in range(rng.poisson(orders_per_week * level ** .6)):
                day = d0 + int(rng.choice(6, p=day_p))
                if monday.month == 12 and monday.day <= 25 <= monday.day + day - d0 and (day - d0 + monday.day) in (25, 26):
                    day = d0
                e = np.searchsorted(event_days, day, side="right") - 1
                rel_price = price_t[e] / price_t[0] / (1.025 ** years)
                attract = sku_w * rel_price ** elastic
                promo_disc, promo_code, uplift = np.zeros(n_sku), np.full(n_sku, "", dtype=object), np.ones(n_sku)
                for s, f, k, d, up, code in promos:
                    if s <= day <= f:
                        m = cat_idx == k
                        attract = np.where(m, attract * up ** .5, attract)
                        promo_disc[m], promo_code[m], uplift[m] = d, code, up ** .5
                total = attract.sum()
                n = min(1 + rng.poisson((lines_mean - 1) * total / sku_w.sum()), int((attract > 0).sum()), 16)
                pick = rng.choice(n_sku, n, replace=False, p=attract / total)
                qty = np.maximum(1, np.round(line_value * level ** .4 * uplift[pick] / price_t[0][pick]
                                             * rng.lognormal(0, .45, n))).astype(int)
                creep = rep_extra[c.sales_rep_id] * (1 + (years if c.sales_rep_id == "REP-05" else 0) * .6)
                extra = np.where(rng.random(n) < .35, rng.uniform(0, 2.2, n) * creep, 0)
                disc = np.round(c.contract_discount_pct * contract_share[pick] + promo_disc[pick] + extra, 3)
                order_no += 1
                for j, s in enumerate(pick):
                    out.append((order_no, day, c.customer_id, c.region, c.sales_rep_id, products.sku.iat[s], int(qty[j]),
                                price_t[e][s], cost_t[e][s], disc[j], promo_code[s]))
    df = pd.DataFrame(out, columns=["order_no", "day", "customer_id", "region", "sales_rep_id", "sku", "quantity",
                                    "list_price", "unit_cost", "discount_pct", "promo_code"])
    # Routine returns: small credits against recent sales
    ret = df.sample(frac=.005, random_state=SEED).copy()
    ret["quantity"] = -np.maximum(1, (ret["quantity"] * .3).astype(int))
    ret["order_no"] = np.arange(order_no + 1, order_no + 1 + len(ret))
    df = pd.concat([df, ret], ignore_index=True).sort_values(["day", "order_no"], kind="stable").reset_index(drop=True)
    renumber = {o: i + 1 for i, o in enumerate(df["order_no"].unique())}
    df["order_id"] = "SO" + (df["order_no"].map(renumber) + 100000).astype(str)
    line = df.groupby("order_id").cumcount() + 1
    df["invoice_line_id"] = df["order_id"] + "-" + line.astype(str).str.zfill(2)
    df["order_date"] = FIRST_WEEK + pd.to_timedelta(df["day"], unit="D")
    df["line_revenue"] = (df.quantity * df.list_price * (1 - df.discount_pct)).round(2)
    return df[["invoice_line_id", "order_id", "order_date", "customer_id", "region", "sales_rep_id", "sku", "quantity",
               "list_price", "unit_cost", "discount_pct", "promo_code", "line_revenue"]]


def build_targets(sales, products) -> pd.DataFrame:
    """Monthly targets by region and category for 2025 and 2026.

    Each target is the PRIOR year's actual plus a growth ambition fixed before the year starts, so it carries
    no knowledge of the year it is judging. 2024 has no prior year in the data, so it has no target.
    """
    ambition = {2025: 1.055, 2026: 1.06}
    margin = dict(zip(CATEGORIES, [.215, .140, .165, .175, .260, .255, .380]))
    s = sales.merge(products[["sku", "category"]], on="sku")
    s["year"], s["month"] = s.order_date.dt.year, s.order_date.dt.month
    rows = []
    for year, growth in ambition.items():
        prior = s[s.year == year - 1]
        shape = prior.groupby("month").line_revenue.sum() / prior.line_revenue.sum()
        for (region, category), value in prior.groupby(["region", "category"]).line_revenue.sum().items():
            for m in range(1, 13):
                rows.append((f"{year}-{m:02d}-01", region, category, round(value * growth * shape[m], -1), margin[category]))
    return pd.DataFrame(rows, columns=["month_start", "region", "category", "target_revenue_gbp", "target_margin_pct"])


def inject_faults(sales: pd.DataFrame, rng) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Damage the clean lines the way real branch exports get damaged, and log each fault."""
    df = sales.copy()
    df["week"] = (df.order_date - FIRST_WEEK).dt.days // 7
    log = []
    free = df.index[df.quantity > 0].to_numpy(copy=True)
    rng.shuffle(free)
    cursor = 0

    def take(n):
        nonlocal cursor
        cursor += n
        return free[cursor - n:cursor]

    def note(idx, fault):
        log.extend((i, fault) for i in df.loc[idx, "invoice_line_id"])

    # Unusual but well-formed transactions: these must be FLAGGED, not deleted
    small = df.index[(df.quantity.between(2, 12))].intersection(free[60000:])
    i = rng.choice(small, 90, replace=False); df.loc[i, "quantity"] *= 10; note(i, "quantity_keyed_x10")
    used = set(i)
    i = take(45); df.loc[i, "list_price"] = (df.loc[i, "list_price"] / 10).round(2); note(i, "price_keyed_wrong")
    i = take(75); df.loc[i, "discount_pct"] = rng.uniform(.32, .60, 75).round(3); note(i, "unauthorised_discount")
    i = take(35); df.loc[i, "unit_cost"] = (df.loc[i, "unit_cost"] * rng.uniform(1.6, 2.4, 35)).round(2); note(i, "cost_keyed_wrong")
    big = df.index[(df.quantity * df.list_price > 550)].difference(free[:cursor]).difference(pd.Index(list(used)))
    i = rng.choice(big, 28, replace=False); df.loc[i, "quantity"] *= -1; note(i, "large_credit")
    df["line_revenue"] = (df.quantity * df.list_price * (1 - df.discount_pct)).round(2)
    truth = df.drop(columns="week").copy()

    # Broken calculations and missing values: these must be REPAIRED
    cursor = max(cursor, 2000)
    for col in ["order_date", "quantity", "discount_pct", "unit_cost", "line_revenue"]:
        df[col] = df[col].astype(object)
    i = take(420)
    df.loc[i, "line_revenue"] = (sales.loc[i, "quantity"] * sales.loc[i, "list_price"]).round(2).where(
        rng.random(420) < .6, (sales.loc[i, "line_revenue"] * rng.uniform(.6, 1.5, 420)).round(2))
    changed = i[(df.loc[i, "line_revenue"].astype(float) - truth.loc[i, "line_revenue"]).abs() > .02]
    note(changed, "revenue_miscalculated")
    for col, n in [("region", 520), ("sales_rep_id", 380), ("discount_pct", 460), ("unit_cost", 540), ("quantity", 160),
                   ("line_revenue", 180), ("order_date", 120), ("customer_id", 120)]:
        i = take(n); df.loc[i, col] = None; note(i, f"missing_{col}")
    i = take(18); df.loc[i, "sku"] = "ZZZ-" + pd.Series(rng.integers(100, 999, 18), index=i).astype(str); note(i, "unknown_sku")
    i = take(14); df.loc[i, ["quantity", "line_revenue"]] = None; note(i, "unrecoverable_line")
    i = take(900); df.loc[i, "region"] = [s.upper() if rng.random() < .5 else f"  {s.lower()} " for s in df.loc[i, "region"].fillna("Midlands")]
    df.loc[i, "region"] = [v if pd.notna(s) else None for v, s in zip(df.loc[i, "region"], sales.loc[i, "region"])]
    i = take(400); df.loc[i, "sku"] = " " + df.loc[i, "sku"].str.lower()

    # Repeated rows
    exact = df.loc[take(1300)]; note(exact.index, "duplicate_same_file")
    late = df.loc[take(520)].copy(); late = late[late.week < N_WEEKS - 1]; note(late.index, "duplicate_next_file")
    late["week"] += 1
    fix = df.loc[take(60)].copy(); fix = fix[fix.week < N_WEEKS - 1]
    # an early wrong version of the line, then the corrected line in the following file
    wrong = fix.copy()
    wrong["quantity"] = wrong["quantity"].astype(int) + 3
    wrong["line_revenue"] = (wrong.quantity.astype(float) * wrong.list_price * (1 - wrong.discount_pct.astype(float))).round(2)
    df = df.drop(index=fix.index)
    note_ids = fix["invoice_line_id"]; log.extend((x, "corrected_later") for x in note_ids)
    fix["week"] += 1
    out = pd.concat([df, exact, late, wrong, fix], ignore_index=True)
    return out, pd.DataFrame(log, columns=["invoice_line_id", "fault"]), truth


def write_weekly_files(df: pd.DataFrame, rng) -> None:
    if RAW_WEEKLY.exists():
        shutil.rmtree(RAW_WEEKLY)
    RAW_WEEKLY.mkdir(parents=True)
    uk_dates = set(rng.choice(N_WEEKS, 12, replace=False))  # some branches export dd/mm/yyyy
    money_text = set(rng.choice(N_WEEKS, 9, replace=False))  # some export "£1,234.50"
    for w, g in df.groupby("week"):
        g = g.drop(columns="week").sort_values("invoice_line_id", kind="stable").copy()
        d = pd.to_datetime(g["order_date"])
        g["order_date"] = d.dt.strftime("%d/%m/%Y" if w in uk_dates else "%Y-%m-%d")
        if w in money_text:
            g["line_revenue"] = [None if pd.isna(v) else f"£{float(v):,.2f}" for v in g["line_revenue"]]
        monday = FIRST_WEEK + pd.Timedelta(days=int(w) * 7)
        g.to_csv(RAW_WEEKLY / f"sales_week_{monday:%Y-%m-%d}.csv", index=False)


def main() -> None:
    rng = np.random.default_rng(SEED)
    for d in (MASTER, REFERENCE):
        d.mkdir(parents=True, exist_ok=True)
    names = NameMaker(rng)
    reps, products = build_reps(), build_products()
    prices = build_price_history(products, rng)
    opps, history = build_pipeline(rng, names)
    customers, hidden = build_customers(rng, names, opps)
    sales = build_sales(rng, customers, hidden, products, prices)
    targets = build_targets(sales, products)
    raw, faults, truth = inject_faults(sales, rng)
    write_weekly_files(raw, rng)

    tables = dict(products=products.drop(columns=["base_unit_cost", "base_list_price"]), sales_reps=reps, customers=customers,
                  price_history=prices, promotions=build_promotions(), targets=targets, opportunities=opps,
                  opportunity_stages=history,
                  category_terms=pd.DataFrame(CONTRACT_SHARE.items(), columns=["category", "contract_discount_share"]))
    for name, t in tables.items():
        t.assign(data_source="SYNTHETIC").to_csv(MASTER / f"{name}.csv", index=False)
    faults.to_csv(REFERENCE / "injected_faults.csv", index=False)
    pd.DataFrame([dict(true_lines=len(truth), true_revenue_gbp=round(truth.line_revenue.sum(), 2),
                       true_cost_gbp=round((truth.quantity * truth.unit_cost).sum(), 2))]).to_csv(
        REFERENCE / "truth_totals.csv", index=False)
    print(f"{len(raw):,} raw lines in {N_WEEKS} weekly files; {len(customers)} customers; {len(opps)} opportunities; "
          f"{len(faults):,} injected faults")


if __name__ == "__main__":
    main()
