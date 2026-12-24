"""
Synthetic Data Generator — Thames & Shire Wholesale Ltd
=====================================================
Generates clearly labelled SYNTHETIC UK food & drinks wholesale data
for an independent portfolio project resembling Booker Group's business model.

Covers:
  - 2025-01-01 to 2026-12-20 (~103 full weeks)
  - 6 UK regions, 4 customer segments, 10 sales reps, 80 SKUs across 7 categories
  - Price history / supplier cost inflation events & promotional campaigns
  - Monthly revenue & margin targets (by region x segment)
  - B2B sales pipeline opportunities (new business, stages, win/loss reasons)
  - Weekly raw sales CSV batches WITH intentionally injected data quality issues
    (duplicates, missing values, revenue calc mismatches, unusual transactions,
    inconsistent casing/whitespace) for the ETL automation script to catch & clean.

All figures are 100% SYNTHETIC.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Dict, Any

import numpy as np
import pandas as pd

SEED = 20261223
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
BATCH_DIR = RAW_DIR / "weekly_batches"


def build_sales_reps() -> pd.DataFrame:
    reps = [
        ("REP-01", "Oliver Bennett", "London & South East", "Senior Account Manager", 3_150_000, "2020-03-15"),
        ("REP-02", "Priya Patel", "London & South East", "Key Account Manager", 2_850_000, "2021-06-01"),
        ("REP-03", "James Gallagher", "Midlands", "Senior Account Manager", 2_100_000, "2019-11-12"),
        ("REP-04", "Hannah Brooks", "Midlands", "Territory Manager", 1_650_000, "2022-04-04"),
        ("REP-05", "Callum Davies", "North West", "Senior Account Manager", 1_950_000, "2020-09-21"),
        ("REP-06", "Sophie Turner", "North West", "Territory Manager", 1_550_000, "2023-01-16"),
        ("REP-07", "Liam Hughes", "North East & Yorkshire", "Territory Manager", 1_600_000, "2021-10-01"),
        ("REP-08", "Ewan MacLeod", "Scotland & Wales", "Senior Account Manager", 1_750_000, "2019-07-08"),
        ("REP-09", "Charlotte Green", "South West", "Territory Manager", 1_500_000, "2022-08-22"),
        ("REP-10", "Noah Richardson", "South West", "New Business Exec", 1_250_000, "2024-02-05"),
    ]
    df = pd.DataFrame(
        reps,
        columns=[
            "sales_rep_id",
            "sales_rep_name",
            "region",
            "role",
            "annual_quota_gbp",
            "hire_date",
        ],
    )
    df["data_source"] = "SYNTHETIC"
    return df


def build_products() -> pd.DataFrame:
    # (sku, name, category, sub_category, pack_size, base_cost, base_price, unit_type)
    catalog = [
        # Ambient & Dry Goods
        ("AMB-001", "Italian Arborio Risotto Rice 5kg", "Ambient & Dry Goods", "Rice & Grains", "1 x 5kg", 8.90, 12.60, "Bag"),
        ("AMB-002", "Basmati Long Grain Rice 20kg", "Ambient & Dry Goods", "Rice & Grains", "1 x 20kg", 22.40, 30.80, "Sack"),
        ("AMB-003", "Bronze-Die Penne Pasta 3kg", "Ambient & Dry Goods", "Pasta", "4 x 3kg", 15.60, 22.40, "Case"),
        ("AMB-004", "Spaghetti No.5 Catering Pack 3kg", "Ambient & Dry Goods", "Pasta", "4 x 3kg", 14.80, 21.10, "Case"),
        ("AMB-005", "San Marzano Chopped Tomatoes 2.55kg", "Ambient & Dry Goods", "Canned Goods", "6 x 2.55kg", 18.20, 25.90, "Case"),
        ("AMB-006", "Extra Virgin Olive Oil 5L", "Ambient & Dry Goods", "Oils & Fats", "1 x 5L", 28.50, 36.40, "Tin"),
        ("AMB-007", "Rapeseed Catering Oil 20L", "Ambient & Dry Goods", "Oils & Fats", "1 x 20L", 25.80, 32.20, "Drum"),
        ("AMB-008", "Strong White Bread Flour 16kg", "Ambient & Dry Goods", "Baking", "1 x 16kg", 10.90, 15.20, "Sack"),
        ("AMB-009", "Caster Sugar Catering Bag 25kg", "Ambient & Dry Goods", "Baking", "1 x 25kg", 19.60, 25.40, "Sack"),
        ("AMB-010", "Sea Salt Flakes Tub 1.5kg", "Ambient & Dry Goods", "Seasoning", "1 x 1.5kg", 9.20, 14.50, "Tub"),
        ("AMB-011", "Chicken Bouillon Paste 1kg", "Ambient & Dry Goods", "Sauces & Stocks", "2 x 1kg", 16.40, 24.10, "Case"),
        ("AMB-012", "Classic Mayonnaise Tub 10L", "Ambient & Dry Goods", "Sauces & Stocks", "1 x 10L", 16.80, 23.60, "Tub"),
        ("AMB-013", "Tomato Ketchup Squeezy 910g", "Ambient & Dry Goods", "Sauces & Stocks", "10 x 910g", 18.50, 25.80, "Case"),
        ("AMB-014", "Baked Beans in Sauce 2.62kg", "Ambient & Dry Goods", "Canned Goods", "6 x 2.62kg", 14.20, 19.80, "Case"),
        ("AMB-015", "Fairtrade Espresso Beans 1kg", "Ambient & Dry Goods", "Hot Beverages", "6 x 1kg", 54.00, 74.50, "Case"),
        ("AMB-016", "English Breakfast Tea Bags 1100s", "Ambient & Dry Goods", "Hot Beverages", "1 x 1100", 14.60, 21.80, "Bag"),
        # Chilled & Dairy (classic margin pressure!)
        ("CHD-001", "British Whole Milk 2L", "Chilled & Dairy", "Milk", "6 x 2L", 9.40, 11.40, "Case"),
        ("CHD-002", "Semi-Skimmed Milk Pergal 13.6L", "Chilled & Dairy", "Milk", "1 x 13.6L", 13.80, 16.90, "Box"),
        ("CHD-003", "Salted Butter Blocks 250g", "Chilled & Dairy", "Butter", "40 x 250g", 44.50, 52.80, "Case"),
        ("CHD-004", "Unsalted Pastry Butter 2kg", "Chilled & Dairy", "Butter", "5 x 2kg", 46.20, 55.40, "Case"),
        ("CHD-005", "Mature Cheddar Block 5kg", "Chilled & Dairy", "Cheese", "1 x 5kg", 28.90, 35.60, "Block"),
        ("CHD-006", "Grated Mozzarella 2kg", "Chilled & Dairy", "Cheese", "6 x 2kg", 56.40, 69.20, "Case"),
        ("CHD-007", "Parmigiano Reggiano Wedge 1kg", "Chilled & Dairy", "Cheese", "1 x 1kg", 18.60, 25.40, "Wedge"),
        ("CHD-008", "Double Cream 2.27L", "Chilled & Dairy", "Cream", "6 x 2.27L", 31.80, 38.60, "Case"),
        ("CHD-009", "Free-Range Medium Eggs", "Chilled & Dairy", "Eggs", "15 Dozen", 24.60, 29.80, "Box"),
        ("CHD-010", "Greek Style Natural Yoghurt 1kg", "Chilled & Dairy", "Yoghurt", "6 x 1kg", 14.90, 20.60, "Case"),
        ("CHD-011", "Clotted Cream Portion 40g", "Chilled & Dairy", "Cream", "48 x 40g", 18.40, 26.20, "Case"),
        # Fresh Meat & Poultry
        ("FMP-001", "British Beef Ribeye Primal 3kg", "Fresh Meat & Poultry", "Beef", "1 x 3kg", 54.00, 67.50, "Pack"),
        ("FMP-002", "Prime Beef Steak Mince 5kg", "Fresh Meat & Poultry", "Beef", "2 x 5kg", 62.50, 77.90, "Case"),
        ("FMP-003", "Aged Sirloin Steak 227g", "Fresh Meat & Poultry", "Beef", "12 x 227g", 58.20, 74.80, "Case"),
        ("FMP-004", "Beef Burger Patties 170g", "Fresh Meat & Poultry", "Beef", "48 x 170g", 44.00, 56.80, "Case"),
        ("FMP-005", "Red Tractor Chicken Breast 5kg", "Fresh Meat & Poultry", "Poultry", "1 x 5kg", 26.40, 33.90, "Tray"),
        ("FMP-006", "Whole Roasting Chickens 1.6kg", "Fresh Meat & Poultry", "Poultry", "6 x 1.6kg", 24.80, 32.10, "Case"),
        ("FMP-007", "Chicken Wings Uncooked 5kg", "Fresh Meat & Poultry", "Poultry", "1 x 5kg", 14.20, 19.60, "Tray"),
        ("FMP-008", "Dry-Cured Back Bacon 2.27kg", "Fresh Meat & Poultry", "Pork", "4 x 2.27kg", 48.00, 61.50, "Case"),
        ("FMP-009", "Cumberland Pork Sausages 4.54kg", "Fresh Meat & Poultry", "Pork", "1 x 4.54kg", 21.60, 29.40, "Box"),
        ("FMP-010", "Welsh Lamb Leg Boneless 2.5kg", "Fresh Meat & Poultry", "Lamb", "1 x 2.5kg", 38.80, 49.90, "Pack"),
        # Beers, Wines & Spirits
        ("BWS-001", "Premium Lager 50L Keg", "Beers, Wines & Spirits", "Draught Beer", "1 x 50L", 128.00, 152.00, "Keg"),
        ("BWS-002", "British Session IPA 50L Keg", "Beers, Wines & Spirits", "Draught Beer", "1 x 50L", 136.00, 165.00, "Keg"),
        ("BWS-003", "Traditional Cask Ale 9 Gal", "Beers, Wines & Spirits", "Draught Beer", "1 x 40.9L", 86.00, 108.00, "Firkin"),
        ("BWS-004", "Lager Bottles 330ml Case", "Beers, Wines & Spirits", "Packaged Beer", "24 x 330ml", 21.50, 27.90, "Case"),
        ("BWS-005", "Orchard Apple Cider 500ml", "Beers, Wines & Spirits", "Cider", "12 x 500ml", 18.40, 24.20, "Case"),
        ("BWS-006", "Marlborough Sauvignon Blanc 75cl", "Beers, Wines & Spirits", "Wine", "6 x 75cl", 37.80, 52.50, "Case"),
        ("BWS-007", "Pinot Grigio Delle Venezie 75cl", "Beers, Wines & Spirits", "Wine", "6 x 75cl", 29.40, 41.90, "Case"),
        ("BWS-008", "Rioja Crianza Red Wine 75cl", "Beers, Wines & Spirits", "Wine", "6 x 75cl", 39.20, 54.80, "Case"),
        ("BWS-009", "House Malbec Mendoza 75cl", "Beers, Wines & Spirits", "Wine", "6 x 75cl", 34.50, 48.90, "Case"),
        ("BWS-010", "Prosecco DOC Extra Dry 75cl", "Beers, Wines & Spirits", "Sparkling", "6 x 75cl", 38.00, 54.20, "Case"),
        ("BWS-011", "London Dry Gin 70cl", "Beers, Wines & Spirits", "Spirits", "6 x 70cl", 84.00, 114.00, "Case"),
        ("BWS-012", "Triple-Distilled Vodka 70cl", "Beers, Wines & Spirits", "Spirits", "6 x 70cl", 72.00, 96.50, "Case"),
        ("BWS-013", "Single Malt Scotch Whisky 70cl", "Beers, Wines & Spirits", "Spirits", "6 x 70cl", 148.00, 198.00, "Case"),
        ("BWS-014", "Spiced Rum 70cl", "Beers, Wines & Spirits", "Spirits", "6 x 70cl", 78.50, 105.00, "Case"),
        ("BWS-015", "Alcohol-Free Lager 330ml", "Beers, Wines & Spirits", "Low & No", "24 x 330ml", 19.20, 26.80, "Case"),
        # Soft Drinks & Mixers
        ("SFT-001", "Classic Cola Cans 330ml", "Soft Drinks & Mixers", "Carbonates", "24 x 330ml", 10.20, 14.80, "Case"),
        ("SFT-002", "Zero Sugar Cola Glass 330ml", "Soft Drinks & Mixers", "Carbonates", "24 x 330ml", 13.80, 19.90, "Case"),
        ("SFT-003", "Cloudy Lemonade Glass 275ml", "Soft Drinks & Mixers", "Carbonates", "24 x 275ml", 14.40, 21.20, "Case"),
        ("SFT-004", "Botanical Tonic Water 200ml", "Soft Drinks & Mixers", "Mixers", "24 x 200ml", 12.10, 18.60, "Case"),
        ("SFT-005", "Light Ginger Beer 200ml", "Soft Drinks & Mixers", "Mixers", "24 x 200ml", 12.60, 19.10, "Case"),
        ("SFT-006", "Fresh Orange Juice 1L", "Soft Drinks & Mixers", "Juices", "12 x 1L", 16.50, 23.40, "Case"),
        ("SFT-007", "Apple & Elderflower Pressé 275ml", "Soft Drinks & Mixers", "Juices", "12 x 275ml", 10.40, 15.80, "Case"),
        ("SFT-008", "Still Spring Water 500ml", "Soft Drinks & Mixers", "Water", "24 x 500ml", 5.80, 9.60, "Case"),
        ("SFT-009", "Sparkling Mineral Water 750ml", "Soft Drinks & Mixers", "Water", "12 x 750ml", 8.90, 14.40, "Case"),
        ("SFT-010", "Energy Drink Cans 250ml", "Soft Drinks & Mixers", "Energy", "24 x 250ml", 18.40, 25.90, "Case"),
        # Frozen Foods
        ("FRZ-001", "Skin-On Steak Cut Chips 2.5kg", "Frozen Foods", "Chips & Potato", "4 x 2.5kg", 14.80, 21.40, "Case"),
        ("FRZ-002", "Crispy Coated Fries 9mm 2.5kg", "Frozen Foods", "Chips & Potato", "4 x 2.5kg", 13.90, 20.10, "Case"),
        ("FRZ-003", "Sweet Potato Fries 2.5kg", "Frozen Foods", "Chips & Potato", "4 x 2.5kg", 22.80, 32.50, "Case"),
        ("FRZ-004", "Battered Cod Fillets 140-170g", "Frozen Foods", "Seafood", "24 x fillet", 38.40, 52.80, "Case"),
        ("FRZ-005", "King Prawns Raw Peeled 1kg", "Frozen Foods", "Seafood", "5 x 1kg", 48.00, 66.50, "Case"),
        ("FRZ-006", "All-Butter Croissants Unbaked", "Frozen Foods", "Bakery", "70 x 70g", 21.20, 31.40, "Case"),
        ("FRZ-007", "Vegan Chocolate Fudge Cake 14ptn", "Frozen Foods", "Desserts", "1 x 14ptn", 11.40, 17.80, "Cake"),
        ("FRZ-008", "Sticky Toffee Pudding Portions", "Frozen Foods", "Desserts", "12 x 160g", 15.60, 24.20, "Case"),
        ("FRZ-009", "Vanilla Pod Dairy Ice Cream 4.5L", "Frozen Foods", "Ice Cream", "1 x 4.5L", 11.80, 18.60, "Nap"),
        ("FRZ-010", "Garden Peas Catering Bag 2.5kg", "Frozen Foods", "Vegetables", "4 x 2.5kg", 11.20, 16.80, "Case"),
        # Catering Supplies & Disposables (high margin cross-sell!)
        ("CAT-001", "Compostable Kraft Takeaway Box", "Catering Supplies", "Packaging", "250 x Box", 24.00, 39.50, "Case"),
        ("CAT-002", "12oz Double-Wall Coffee Cups", "Catering Supplies", "Packaging", "500 x Cup", 29.50, 48.90, "Case"),
        ("CAT-003", "2-Ply White Cocktail Napkins", "Catering Supplies", "Tableware", "2000 x Napkin", 12.80, 22.50, "Case"),
        ("CAT-004", "Heavy-Duty Catering Foil 450mm", "Catering Supplies", "Kitchen Wrap", "1 x 75m", 9.60, 16.90, "Roll"),
        ("CAT-005", "Commercial Clingfilm 450mm", "Catering Supplies", "Kitchen Wrap", "1 x 300m", 10.40, 18.20, "Roll"),
        ("CAT-006", "Food-Safe Sanitiser Spray 750ml", "Catering Supplies", "Hygiene", "6 x 750ml", 11.20, 20.40, "Case"),
        ("CAT-007", "Commercial Dishwasher Detergent 5L", "Catering Supplies", "Hygiene", "2 x 5L", 16.50, 28.80, "Case"),
        ("CAT-008", "Blue Nitrile Powder-Free Gloves", "Catering Supplies", "Hygiene", "10 x 100", 26.80, 45.60, "Case"),
    ]
    df = pd.DataFrame(
        catalog,
        columns=[
            "sku",
            "product_name",
            "category",
            "sub_category",
            "pack_size",
            "base_unit_cost",
            "base_list_price",
            "unit_type",
        ],
    )
    df["supplier"] = [
        f"SUP-{(i % 14) + 1:02d}" for i in range(len(df))
    ]
    df["base_margin_pct"] = (
        (df["base_list_price"] - df["base_unit_cost"]) / df["base_list_price"]
    ).round(4)
    df["is_active"] = True
    df["data_source"] = "SYNTHETIC"
    return df


def build_price_history(products: pd.DataFrame) -> pd.DataFrame:
    """
    Create quarterly/event-based supplier cost & list price changes from 2025-01-01 to 2026-12-31.
    Intentionally creates realistic margin erosion in Chilled & Dairy, Fresh Meat & Poultry,
    and Oils/Coffee where cost inflation outpaces list price increases.
    """
    periods = [
        ("2025-01-01", "Baseline 2025", {}),
        (
            "2025-04-01",
            "Spring 2025 Wage & Energy Adjustment",
            {
                "Ambient & Dry Goods": (0.025, 0.020),
                "Chilled & Dairy": (0.048, 0.022),
                "Fresh Meat & Poultry": (0.040, 0.025),
                "Beers, Wines & Spirits": (0.032, 0.028),
                "Soft Drinks & Mixers": (0.022, 0.025),
                "Frozen Foods": (0.030, 0.028),
                "Catering Supplies": (0.015, 0.030),
            },
        ),
        (
            "2025-10-01",
            "Autumn 2025 Commodity Reset",
            {
                "Ambient & Dry Goods": (0.032, 0.026),
                "Chilled & Dairy": (0.055, 0.028),
                "Fresh Meat & Poultry": (0.052, 0.030),
                "Beers, Wines & Spirits": (0.024, 0.026),
                "Soft Drinks & Mixers": (0.018, 0.022),
                "Frozen Foods": (0.026, 0.024),
                "Catering Supplies": (0.012, 0.025),
            },
        ),
        (
            "2026-04-01",
            "UK Duty & Dairy Cost Increase Apr 2026",
            {
                "Ambient & Dry Goods": (0.020, 0.024),
                "Chilled & Dairy": (0.062, 0.026),
                "Fresh Meat & Poultry": (0.045, 0.028),
                "Beers, Wines & Spirits": (0.038, 0.032),
                "Soft Drinks & Mixers": (0.020, 0.028),
                "Frozen Foods": (0.022, 0.026),
                "Catering Supplies": (0.010, 0.032),
            },
        ),
        (
            "2026-09-01",
            "Autumn 2026 Recovery Pricing",
            {
                "Ambient & Dry Goods": (0.012, 0.018),
                "Chilled & Dairy": (0.028, 0.020),
                "Fresh Meat & Poultry": (0.025, 0.022),
                "Beers, Wines & Spirits": (0.015, 0.022),
                "Soft Drinks & Mixers": (0.010, 0.018),
                "Frozen Foods": (0.014, 0.020),
                "Catering Supplies": (0.008, 0.020),
            },
        ),
    ]

    rng = np.random.default_rng(SEED + 7)
    rows = []
    # Track cumulative cost/price per SKU
    cur_cost = dict(zip(products["sku"], products["base_unit_cost"]))
    cur_price = dict(zip(products["sku"], products["base_list_price"]))

    for eff_date, event_name, cat_deltas in periods:
        for _, p in products.iterrows():
            sku = p["sku"]
            cat = p["category"]
            old_cost = cur_cost[sku]
            old_price = cur_price[sku]
            if cat in cat_deltas:
                c_mu, p_mu = cat_deltas[cat]
                # Extra spike on olive oil, rapeseed oil, butter, coffee, ribeye
                extra_c = 0.025 if sku in {"AMB-006", "AMB-007", "AMB-015", "CHD-003", "CHD-004", "FMP-001"} else 0.0
                c_chg = max(-0.01, rng.normal(c_mu + extra_c, 0.008))
                p_chg = max(0.0, rng.normal(p_mu, 0.006))
                new_cost = round(old_cost * (1 + c_chg), 2)
                new_price = round(old_price * (1 + p_chg), 2)
            else:
                c_chg = 0.0
                p_chg = 0.0
                new_cost = round(old_cost, 2)
                new_price = round(old_price, 2)

            cur_cost[sku] = new_cost
            cur_price[sku] = new_price

            rows.append(
                {
                    "effective_date": eff_date,
                    "event_name": event_name,
                    "sku": sku,
                    "category": cat,
                    "prev_unit_cost": round(old_cost, 2),
                    "unit_cost": new_cost,
                    "cost_change_pct": round((new_cost / old_cost) - 1, 4) if old_cost else 0.0,
                    "prev_list_price": round(old_price, 2),
                    "list_price": new_price,
                    "price_change_pct": round((new_price / old_price) - 1, 4) if old_price else 0.0,
                    "list_margin_pct": round((new_price - new_cost) / new_price, 4),
                    "data_source": "SYNTHETIC",
                }
            )
    return pd.DataFrame(rows)


def build_promotions() -> pd.DataFrame:
    promos = [
        ("PROMO-01", "Dry Jan Low & No Bundle", "2025-01-06", "2025-02-02", "Soft Drinks & Mixers", 0.08, "Multi-buy"),
        ("PROMO-02", "Spring Menu Refresh", "2025-03-17", "2025-04-13", "Ambient & Dry Goods", 0.07, "Price Off"),
        ("PROMO-03", "Bank Holiday Beer Push", "2025-05-05", "2025-06-01", "Beers, Wines & Spirits", 0.11, "Volume Rebate"),
        ("PROMO-04", "Summer Patio & BBQ", "2025-07-07", "2025-08-17", "Fresh Meat & Poultry", 0.09, "Bundle"),
        ("PROMO-05", "Back-to-Business Hygiene", "2025-09-08", "2025-10-05", "Catering Supplies", 0.10, "Cross-Sell"),
        ("PROMO-06", "Festive Hospitality Peak", "2025-11-17", "2025-12-21", "Beers, Wines & Spirits", 0.12, "Volume Rebate"),
        ("PROMO-07", "New Year Value Staples", "2026-01-12", "2026-02-08", "Ambient & Dry Goods", 0.08, "Price Off"),
        ("PROMO-08", "Easter Roast & Dessert", "2026-03-23", "2026-04-12", "Frozen Foods", 0.09, "Bundle"),
        ("PROMO-09", "Euro Summer Pubs Offer", "2026-06-08", "2026-07-19", "Beers, Wines & Spirits", 0.14, "Volume Rebate"),
        ("PROMO-10", "Mixers & Softs Summer", "2026-07-06", "2026-08-16", "Soft Drinks & Mixers", 0.10, "Multi-buy"),
        ("PROMO-11", "Autumn Margin Builder", "2026-09-14", "2026-10-11", "Catering Supplies", 0.08, "Cross-Sell"),
        ("PROMO-12", "Christmas Drinks & Wine", "2026-11-16", "2026-12-20", "Beers, Wines & Spirits", 0.13, "Volume Rebate"),
    ]
    df = pd.DataFrame(
        promos,
        columns=[
            "promo_code",
            "promo_name",
            "start_date",
            "end_date",
            "target_category",
            "promo_discount_pct",
            "mechanic",
        ],
    )
    df["data_source"] = "SYNTHETIC"
    return df


def build_customers(reps: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED + 1)

    regions_cities = {
        "London & South East": ["London", "Brighton", "Reading", "Guildford", "Oxford", "Croydon"],
        "Midlands": ["Birmingham", "Nottingham", "Leicester", "Coventry", "Derby"],
        "North West": ["Manchester", "Liverpool", "Chester", "Preston", "Lancaster"],
        "North East & Yorkshire": ["Leeds", "Sheffield", "Newcastle", "York", "Hull"],
        "Scotland & Wales": ["Edinburgh", "Glasgow", "Cardiff", "Aberdeen", "Swansea"],
        "South West": ["Bristol", "Bath", "Exeter", "Plymouth", "Bournemouth"],
    }
    region_weights = [0.27, 0.18, 0.17, 0.13, 0.13, 0.12]

    segment_specs = {
        "Restaurants": (["Casual Dining", "Fine Dining", "QSR & Takeaway"], 0.30),
        "Hotels": (["Boutique Hotel", "Hotel Group", "Country House"], 0.18),
        "Pubs & Bars": (["Freehouse", "Managed Pub Group", "Gastropub"], 0.28),
        "Retail Stores": (["Convenience Store", "Forecourt", "Specialist Grocer"], 0.24),
    }

    name_pools = {
        "Restaurants": [
            "Saffron Table", "Harbour Kitchen", "Bistro Verde", "Copper Kettle", "The Olive Press",
            "Oak & Ember", "Market Square Brasserie", "Basil & Rye", "Lantern House", "Millstone Grill",
            "Coriander Leaf", "No.14 Dining Room", "Riverbank Eatery", "Cinnamon & Salt", "Bella Piazza",
            "Spice Merchant", "The Fig Tree", "Terrace Kitchen", "Juniper Bistro", "Quay Diner",
        ],
        "Hotels": [
            "Grand Regency Hotel", "St James Suites", "Belgravia Manor", "Clifton Arms Hotel",
            "Meadowbrook Lodge", "Harbourview Inn", "Kensington Court Hotel", "Highland Gate Hotel",
            "Crown & Anchor Suites", "Abbey Park Hotel", "Westminster Residence", "Castleview Hotel",
        ],
        "Pubs & Bars": [
            "The Red Lion", "The Crown & Thistle", "The White Hart", "The Fox & Hound",
            "The Old Bell", "The Plough Inn", "The Coach & Horses", "The Royal Oak",
            "The Swan & Cygnet", "The King's Head", "The George & Dragon", "The Ship Inn",
            "The Barleycorn", "The Anchor Tap", "The Copper Bar", "The Railway Arms",
        ],
        "Retail Stores": [
            "Cornerstone Express", "Premier Local", "High Street Pantry", "Village Grocer",
            "City Fresh Mart", "Parkside Convenience", "Station News & Food", "Meadows Farm Shop",
            "Greenfield Mini-Mart", "Harbour Road Stores", "Clocktower Market", "Orchard Delicatessen",
        ],
    }

    reps_by_region = reps.groupby("region")["sales_rep_id"].apply(list).to_dict()
    seg_names = list(segment_specs.keys())
    seg_probs = [segment_specs[s][1] for s in seg_names]
    reg_names = list(regions_cities.keys())

    rows = []
    n_customers = 180
    for i in range(1, n_customers + 1):
        seg = rng.choice(seg_names, p=seg_probs)
        sub_seg = rng.choice(segment_specs[seg][0])
        region = rng.choice(reg_names, p=region_weights)
        city = rng.choice(regions_cities[region])
        rep_id = rng.choice(reps_by_region[region])

        base_name = name_pools[seg][(i - 1) % len(name_pools[seg])]
        cust_name = f"{base_name} - {city}" if i > 18 else f"{base_name} ({city})"
        if any(r["customer_name"] == cust_name for r in rows):
            cust_name = f"{base_name} {city} #{i}"

        # Account tier impacts revenue scale & discount negotiating power
        tier = rng.choice(["Platinum", "Gold", "Silver", "Bronze"], p=[0.12, 0.25, 0.38, 0.25])
        # Some Platinum/Pub Group customers are aggressive margin drainers
        base_discount = {
            "Platinum": rng.uniform(0.06, 0.14),
            "Gold": rng.uniform(0.03, 0.08),
            "Silver": rng.uniform(0.01, 0.05),
            "Bronze": rng.uniform(0.0, 0.025),
        }[tier]
        if sub_seg in ("Managed Pub Group", "Hotel Group") and rng.random() < 0.55:
            base_discount += rng.uniform(0.04, 0.07)

        # Onboarding dates spread before 2025 + cohorts joining during 2025/2026
        roll = rng.random()
        if roll < 0.68:
            join_date = pd.Timestamp("2022-01-01") + pd.Timedelta(days=int(rng.integers(0, 1080)))
        elif roll < 0.88:
            join_date = pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(rng.integers(0, 350)))
        else:
            join_date = pd.Timestamp("2026-01-01") + pd.Timedelta(days=int(rng.integers(0, 290)))

        # Churn / inactivity simulation (~14% of existing customers become inactive)
        churn_date = None
        if join_date < pd.Timestamp("2026-04-01") and rng.random() < 0.16:
            earliest = max(join_date + pd.Timedelta(days=90), pd.Timestamp("2025-05-01"))
            latest = pd.Timestamp("2026-09-15")
            if earliest < latest:
                churn_date = earliest + pd.Timedelta(days=int(rng.integers(0, (latest - earliest).days)))

        credit_terms = int(rng.choice([14, 30, 45, 60], p=[0.20, 0.45, 0.25, 0.10]))
        order_freq_weekly = {
            "Platinum": rng.uniform(1.0, 1.8),
            "Gold": rng.uniform(0.6, 1.1),
            "Silver": rng.uniform(0.35, 0.65),
            "Bronze": rng.uniform(0.18, 0.38),
        }[tier]

        rows.append(
            {
                "customer_id": f"CUST-{i:04d}",
                "customer_name": cust_name,
                "customer_segment": seg,
                "sub_segment": sub_seg,
                "account_tier": tier,
                "region": region,
                "city": city,
                "sales_rep_id": rep_id,
                "onboarded_date": join_date.strftime("%Y-%m-%d"),
                "expected_churn_date": churn_date.strftime("%Y-%m-%d") if churn_date is not None else "",
                "contract_discount_pct": round(float(base_discount), 4),
                "payment_terms_days": credit_terms,
                "base_weekly_order_prob": round(float(min(0.95, order_freq_weekly)), 3),
                "data_source": "SYNTHETIC",
            }
        )

    return pd.DataFrame(rows)


def generate_sales_and_weekly_batches(
    customers: pd.DataFrame,
    products: pd.DataFrame,
    price_history: pd.DataFrame,
    promotions: pd.DataFrame,
    reps: pd.DataFrame,
) -> pd.DataFrame:
    """
    Generate realistic invoice line-items across 103 weeks (2025-01-01 to 2026-12-20).
    Writes raw weekly CSVs with realistic data quality glitches injected for ETL testing.
    """
    rng = np.random.default_rng(SEED + 2)
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    # Clear old batches
    for old_f in BATCH_DIR.glob("*.csv"):
        old_f.unlink()

    # Segment -> Category affinity weights (creates realistic cross-sell gaps!)
    cat_list = products["category"].unique().tolist()
    affinity = {
        "Restaurants": {
            "Ambient & Dry Goods": 0.24,
            "Chilled & Dairy": 0.20,
            "Fresh Meat & Poultry": 0.22,
            "Beers, Wines & Spirits": 0.10,
            "Soft Drinks & Mixers": 0.08,
            "Frozen Foods": 0.12,
            "Catering Supplies": 0.04,
        },
        "Hotels": {
            "Ambient & Dry Goods": 0.18,
            "Chilled & Dairy": 0.20,
            "Fresh Meat & Poultry": 0.15,
            "Beers, Wines & Spirits": 0.20,
            "Soft Drinks & Mixers": 0.10,
            "Frozen Foods": 0.09,
            "Catering Supplies": 0.08,
        },
        "Pubs & Bars": {
            "Ambient & Dry Goods": 0.08,
            "Chilled & Dairy": 0.07,
            "Fresh Meat & Poultry": 0.11,
            "Beers, Wines & Spirits": 0.42,
            "Soft Drinks & Mixers": 0.18,
            "Frozen Foods": 0.10,
            "Catering Supplies": 0.04,
        },
        "Retail Stores": {
            "Ambient & Dry Goods": 0.24,
            "Chilled & Dairy": 0.21,
            "Fresh Meat & Poultry": 0.06,
            "Beers, Wines & Spirits": 0.16,
            "Soft Drinks & Mixers": 0.19,
            "Frozen Foods": 0.11,
            "Catering Supplies": 0.03,
        },
    }

    # Intentionally exclude 1–2 secondary categories for ~35% of customers to create real cross-sell opps
    cust_blocked_cats: Dict[str, set] = {}
    for _, c in customers.iterrows():
        blocked = set()
        if rng.random() < 0.45:
            candidates = ["Catering Supplies", "Frozen Foods", "Soft Drinks & Mixers", "Ambient & Dry Goods"]
            if c["customer_segment"] == "Pubs & Bars":
                candidates = ["Catering Supplies", "Chilled & Dairy", "Ambient & Dry Goods"]
            elif c["customer_segment"] == "Retail Stores":
                candidates = ["Catering Supplies", "Fresh Meat & Poultry"]
            n_block = 1 if rng.random() < 0.72 else 2
            blocked = set(rng.choice(candidates, size=min(n_block, len(candidates)), replace=False))
        cust_blocked_cats[c["customer_id"]] = blocked

    # Pre-index price lookup by sorted effective date
    ph = price_history.copy()
    ph["effective_date"] = pd.to_datetime(ph["effective_date"])
    eff_dates = sorted(ph["effective_date"].unique())
    price_lookup: Dict[pd.Timestamp, Dict[str, tuple]] = {}
    for d in eff_dates:
        sub = ph[ph["effective_date"] == d]
        price_lookup[d] = {
            r["sku"]: (float(r["unit_cost"]), float(r["list_price"])) for _, r in sub.iterrows()
        }

    def get_sku_price_cost(dt: pd.Timestamp, sku: str) -> tuple:
        active_d = eff_dates[0]
        for d in eff_dates:
            if d <= dt:
                active_d = d
            else:
                break
        return price_lookup[active_d][sku]

    # Pre-index promotions
    promos_df = promotions.copy()
    promos_df["start_date"] = pd.to_datetime(promos_df["start_date"])
    promos_df["end_date"] = pd.to_datetime(promos_df["end_date"])

    # Pre-index SKUs by category
    skus_by_cat = {
        cat: products[products["category"] == cat]["sku"].tolist() for cat in cat_list
    }
    sku_cat_map = dict(zip(products["sku"], products["category"]))

    # UK wholesale seasonality multiplier by month
    month_seasonality = {
        1: 0.79, 2: 0.85, 3: 0.94, 4: 0.98, 5: 1.05, 6: 1.11,
        7: 1.14, 8: 1.10, 9: 0.97, 10: 1.00, 11: 1.12, 12: 1.28,
    }

    # Build weeks starting Monday 2024-12-30 (clipped to 2025-01-01..2026-12-20)
    start_date = pd.Timestamp("2025-01-01")
    end_date = pd.Timestamp("2026-12-20")
    week_starts = pd.date_range("2024-12-30", "2026-12-14", freq="7D")

    order_counter = 100001
    line_counter = 1
    total_clean_rows = 0
    injected_stats = {"duplicates": 0, "missing_values": 0, "revenue_mismatch": 0, "anomalies": 0, "casing_issues": 0}

    customers_list = customers.to_dict("records")

    for w_idx, w_start in enumerate(week_starts, start=1):
        w_end = min(w_start + pd.Timedelta(days=6), end_date)
        mid_dt = max(start_date, min(end_date, w_start + pd.Timedelta(days=3)))
        yr = mid_dt.year
        # Healthy ~9.5% organic YoY growth in 2026 over 2025
        yoy_factor = 1.0 if yr == 2025 else 1.095
        season = month_seasonality[mid_dt.month]
        # Slight upward trend within each year
        trend = 1.0 + (w_idx - 1) * 0.0005

        active_promos = promos_df[
            (promos_df["start_date"] <= w_end) & (promos_df["end_date"] >= w_start)
        ]
        promo_by_cat = {
            r["target_category"]: (r["promo_code"], float(r["promo_discount_pct"]))
            for _, r in active_promos.iterrows()
        }

        week_rows: List[Dict[str, Any]] = []

        for c in customers_list:
            join_dt = pd.Timestamp(c["onboarded_date"])
            if join_dt > w_end:
                continue
            churn_str = c["expected_churn_date"]
            if churn_str and pd.Timestamp(churn_str) < w_start:
                continue

            # Probability this customer orders this week
            p_order = c["base_weekly_order_prob"] * (0.78 + 0.22 * season) * (0.98 if yr == 2025 else 1.03)
            # Platinum customers can place 2 orders in busy weeks
            n_orders = 0
            if rng.random() < min(0.96, p_order):
                n_orders = 1
                if c["account_tier"] == "Platinum" and rng.random() < 0.28 * season:
                    n_orders = 2
                elif c["account_tier"] == "Gold" and rng.random() < 0.12 * season:
                    n_orders = 2

            for _ in range(n_orders):
                # Order date Mon-Sat (rarely Sunday)
                day_offset = int(rng.choice([0, 1, 2, 3, 4, 5, 6], p=[0.18, 0.20, 0.19, 0.19, 0.16, 0.06, 0.02]))
                order_dt = w_start + pd.Timedelta(days=day_offset)
                if order_dt < start_date:
                    order_dt = start_date
                if order_dt > end_date:
                    order_dt = end_date

                order_id = f"ORD-{order_counter}"
                order_counter += 1

                # Order size (number of SKUs / basket lines)
                base_lines = {"Platinum": 5, "Gold": 4, "Silver": 3, "Bronze": 2}[c["account_tier"]]
                n_lines = int(max(1, rng.poisson(base_lines)))
                n_lines = min(n_lines, 9)

                # Weighted category selection excluding customer's cross-sell gap categories
                blocked = cust_blocked_cats[c["customer_id"]]
                seg_aff = affinity[c["customer_segment"]]
                avail_cats = [k for k in cat_list if k not in blocked]
                probs = np.array([seg_aff[k] for k in avail_cats], dtype=float)
                # Bump category probability if on promotion!
                for idx_c, k in enumerate(avail_cats):
                    if k in promo_by_cat:
                        probs[idx_c] *= 1.38
                probs = probs / probs.sum()

                chosen_skus = []
                for _ in range(n_lines):
                    chosen_cat = rng.choice(avail_cats, p=probs)
                    sku = rng.choice(skus_by_cat[chosen_cat])
                    if sku not in chosen_skus:
                        chosen_skus.append(sku)

                for sku in chosen_skus:
                    cat = sku_cat_map[sku]
                    unit_cost, list_price = get_sku_price_cost(order_dt, sku)

                    # Quantity scaled by tier + seasonality + YoY
                    tier_qty = {"Platinum": 10.0, "Gold": 6.0, "Silver": 3.5, "Bronze": 2.2}[c["account_tier"]]
                    # Smaller qty on expensive kegs/spirits, larger on soft drinks/chips
                    if list_price > 100:
                        tier_qty *= 0.42
                    elif list_price > 50:
                        tier_qty *= 0.68
                    elif list_price < 20:
                        tier_qty *= 1.35

                    on_promo = cat in promo_by_cat and rng.random() < 0.72
                    promo_lift = 1.32 if on_promo else 1.0
                    qty = int(max(1, round(rng.gamma(shape=2.1, scale=(tier_qty * season * yoy_factor * trend * promo_lift) / 2.1))))

                    promo_code = ""
                    promo_disc = 0.0
                    if on_promo:
                        promo_code, promo_disc = promo_by_cat[cat]

                    # Combine contract discount + promo discount (capped logically normally, outliers injected below)
                    disc_pct = min(0.24, c["contract_discount_pct"] + promo_disc + rng.uniform(-0.005, 0.015))
                    disc_pct = max(0.0, round(float(disc_pct), 4))

                    # Small negotiation variance on unit price (~ +/- 1.5%)
                    unit_price = round(list_price * rng.uniform(0.985, 1.015), 2)
                    line_rev = round(qty * unit_price * (1.0 - disc_pct), 2)

                    # Intentional business anomalies (~0.45%): credit notes, extreme discounts, bulk spikes
                    if rng.random() < 0.0018:
                        # Credit note / return
                        qty = -int(rng.integers(1, 5))
                        line_rev = round(qty * unit_price * (1.0 - disc_pct), 2)
                        injected_stats["anomalies"] += 1
                    elif rng.random() < 0.0016:
                        # Extreme unapproved discount (> 28%)
                        disc_pct = round(float(rng.uniform(0.29, 0.42)), 4)
                        line_rev = round(qty * unit_price * (1.0 - disc_pct), 2)
                        injected_stats["anomalies"] += 1
                    elif rng.random() < 0.0011:
                        # Massive bulk order outlier
                        qty = qty * int(rng.integers(6, 11))
                        line_rev = round(qty * unit_price * (1.0 - disc_pct), 2)
                        injected_stats["anomalies"] += 1

                    week_rows.append(
                        {
                            "invoice_line_id": f"LN-{line_counter:07d}",
                            "order_id": order_id,
                            "order_date": order_dt.strftime("%Y-%m-%d"),
                            "customer_id": c["customer_id"],
                            "customer_segment": c["customer_segment"],
                            "region": c["region"],
                            "sales_rep_id": c["sales_rep_id"],
                            "sku": sku,
                            "category": cat,
                            "quantity": qty,
                            "list_price": list_price,
                            "unit_price": unit_price,
                            "unit_cost": unit_cost,
                            "discount_pct": disc_pct,
                            "promo_code": promo_code,
                            "line_revenue": line_rev,
                            "payment_terms_days": c["payment_terms_days"],
                            "data_source": "SYNTHETIC",
                        }
                    )
                    line_counter += 1

        if not week_rows:
            continue

        total_clean_rows += len(week_rows)
        df_w = pd.DataFrame(week_rows)

        # ---- Inject realistic raw data quality issues for Python ETL to catch ----
        # 1. Duplicate rows (~1.0%)
        n_dups = max(1, int(len(df_w) * 0.01))
        dup_sample = df_w.sample(n=min(n_dups, len(df_w)), random_state=SEED + w_idx)
        df_w = pd.concat([df_w, dup_sample], ignore_index=True)
        injected_stats["duplicates"] += len(dup_sample)

        # 2. Missing values (~0.6% spread across discount_pct, region, unit_cost, sales_rep_id)
        for col, rate in [("discount_pct", 0.0022), ("region", 0.0018), ("unit_cost", 0.0015), ("sales_rep_id", 0.0012)]:
            mask = rng.random(len(df_w)) < rate
            if mask.any():
                df_w.loc[mask, col] = np.nan
                injected_stats["missing_values"] += int(mask.sum())

        # 3. Revenue calculation mismatches (~0.5%)
        rev_mask = (rng.random(len(df_w)) < 0.0045) & (df_w["quantity"] > 0)
        if rev_mask.any():
            df_w.loc[rev_mask, "line_revenue"] = (
                df_w.loc[rev_mask, "line_revenue"] * rng.uniform(1.06, 1.24, size=int(rev_mask.sum()))
            ).round(2)
            injected_stats["revenue_mismatch"] += int(rev_mask.sum())

        # 4. Inconsistent casing / trailing spaces (~0.5%)
        case_mask = (rng.random(len(df_w)) < 0.005) & df_w["region"].notna()
        if case_mask.any():
            df_w.loc[case_mask, "region"] = df_w.loc[case_mask, "region"].apply(
                lambda s: f"  {str(s).lower()} "
            )
            injected_stats["casing_issues"] += int(case_mask.sum())

        # Shuffle rows lightly
        df_w = df_w.sample(frac=1.0, random_state=SEED + w_idx).reset_index(drop=True)
        iso_year, iso_week, _ = mid_dt.isocalendar()
        fname = f"sales_{iso_year}_W{iso_week:02d}_{w_start.strftime('%Y%m%d')}.csv"
        df_w.to_csv(BATCH_DIR / fname, index=False)

    print(
        f"Generated {len(list(BATCH_DIR.glob('*.csv')))} weekly CSV batches "
        f"({total_clean_rows:,} base lines) | Injected issues: {injected_stats}"
    )
    return pd.DataFrame([injected_stats])


def build_targets(customers: pd.DataFrame) -> pd.DataFrame:
    """
    Generate realistic monthly sales & gross margin targets (2025-01 to 2026-12)
    per region x customer_segment, calibrated against seasonality & growth.
    (Targets are finalised cleanly after ETL runs in a companion helper, or generated
    directly here based on realistic business budgets — we'll calibrate gently so
    attainment lands realistically around 94%–106% across regions!)
    """
    rng = np.random.default_rng(SEED + 99)
    regions = sorted(customers["region"].unique())
    segments = sorted(customers["customer_segment"].unique())
    months = pd.date_range("2025-01-01", "2026-12-01", freq="MS")

    rows = []
    for m in months:
        for reg in regions:
            for seg in segments:
                rows.append(
                    {
                        "month_start": m.strftime("%Y-%m-%d"),
                        "year": m.year,
                        "month": m.month,
                        "region": reg,
                        "customer_segment": seg,
                        # Placeholders overwritten during calibration after ETL clean sales exist
                        "target_revenue_gbp": 0.0,
                        "target_gross_margin_pct": round(float(rng.uniform(0.215, 0.255)), 4),
                        "data_source": "SYNTHETIC",
                    }
                )
    return pd.DataFrame(rows)


def build_pipeline(reps: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    """
    Generate 220 B2B sales pipeline opportunities across 2025-2026 with stages,
    probabilities, expected/weighted values, win/loss outcomes, and lost reasons.
    """
    rng = np.random.default_rng(SEED + 42)
    stages = [
        ("Lead / Qualified", 0.15),
        ("Discovery & Tasting", 0.30),
        ("Proposal & Pricing", 0.55),
        ("Negotiation & Contract", 0.80),
        ("Closed Won", 1.00),
        ("Closed Lost", 0.00),
    ]
    lost_reasons = [
        "Price / Margin Competitiveness",
        "Locked in Incumbent Contract",
        "Credit Terms Rejected",
        "Delivery Slot Availability",
        "Range Gap (Specialist SKU)",
        "No Decision / Timing Deferred",
    ]
    lost_weights = [0.34, 0.24, 0.12, 0.11, 0.10, 0.09]
    lead_sources = ["Field Prospecting", "Inbound Website", "Customer Referral", "Trade Show", "Telesales"]
    segments = ["Restaurants", "Hotels", "Pubs & Bars", "Retail Stores"]
    seg_deal_range = {
        "Restaurants": (35_000, 145_000),
        "Hotels": (75_000, 290_000),
        "Pubs & Bars": (50_000, 210_000),
        "Retail Stores": (40_000, 165_000),
    }

    prospect_prefixes = [
        "Crown", "Harbour", "Oakfield", "Beacon", "Grove", "Abbey", "Mercer", "Quayside",
        "Albion", "Savoy", "Waverley", "Thistle", "Cotswold", "Mayfair", "Camden", "Shire",
        "Vanguard", "Foundry", "Pinnacle", "Alder", "Elmwood", "Linden", "Bridge", "Moorland",
    ]
    prospect_suffixes = {
        "Restaurants": ["Kitchen", "Brasserie", "Bistro", "Grill", "Dining"],
        "Hotels": ["Hotel Group", "Manor Hotel", "Suites", "Inn & Spa"],
        "Pubs & Bars": ["Pub Co", "Taproom", "Tavern", "Arms", "Bar Group"],
        "Retail Stores": ["Express", "Stores", "Market", "Grocers", "Mart"],
    }

    rep_records = reps.to_dict("records")
    rows = []

    for i in range(1, 241):
        rep = rep_records[int(rng.integers(0, len(rep_records)))]
        seg = rng.choice(segments, p=[0.30, 0.19, 0.29, 0.22])
        lo, hi = seg_deal_range[seg]
        # Log-uniform feel
        val = round(float(rng.uniform(lo, hi) * (1.15 if rep["region"] == "London & South East" else 0.95)), -2)
        prospect = f"{rng.choice(prospect_prefixes)} {rng.choice(prospect_suffixes[seg])} #{i:03d}"

        # Create date spanning Jan 2025 – Dec 2026
        created_dt = pd.Timestamp("2025-01-05") + pd.Timedelta(days=int(rng.integers(0, 705)))
        cycle_days = int(rng.integers(18, 95))
        expected_close_dt = created_dt + pd.Timedelta(days=cycle_days)

        # Older deals are closed (Won or Lost); recent deals are still open in pipeline
        if expected_close_dt < pd.Timestamp("2026-11-15"):
            # Rep skill variation for win rate (28% to 54%)
            base_win_p = 0.42 + (0.06 if "Senior" in rep["role"] else -0.02) + (0.04 if "Key" in rep["role"] else 0.0)
            if rng.random() < base_win_p:
                stage, prob = "Closed Won", 1.00
                lost_reason = ""
            else:
                stage, prob = "Closed Lost", 0.00
                lost_reason = rng.choice(lost_reasons, p=lost_weights)
            status = stage
        else:
            stage, prob = stages[int(rng.choice([0, 1, 2, 3], p=[0.24, 0.30, 0.26, 0.20]))]
            status = "Open"
            lost_reason = ""

        # If expected close exceeds end of Q1 2027, cap nicely
        if expected_close_dt > pd.Timestamp("2027-03-31"):
            expected_close_dt = pd.Timestamp("2027-03-28")

        rows.append(
            {
                "opportunity_id": f"OPP-{i:04d}",
                "prospect_name": prospect,
                "customer_segment": seg,
                "region": rep["region"],
                "sales_rep_id": rep["sales_rep_id"],
                "sales_rep_name": rep["sales_rep_name"],
                "lead_source": rng.choice(lead_sources, p=[0.32, 0.20, 0.18, 0.12, 0.18]),
                "stage": stage,
                "status": status,
                "probability": prob,
                "deal_value_gbp": val,
                "weighted_value_gbp": round(val * prob, 2),
                "created_date": created_dt.strftime("%Y-%m-%d"),
                "expected_close_date": expected_close_dt.strftime("%Y-%m-%d"),
                "sales_cycle_days": cycle_days,
                "lost_reason": lost_reason,
                "data_source": "SYNTHETIC",
            }
        )

    return pd.DataFrame(rows)


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    BATCH_DIR.mkdir(parents=True, exist_ok=True)

    reps = build_sales_reps()
    products = build_products()
    price_history = build_price_history(products)
    promotions = build_promotions()
    customers = build_customers(reps)
    targets = build_targets(customers)
    pipeline = build_pipeline(reps, customers)

    reps.to_csv(RAW_DIR / "dim_sales_reps.csv", index=False)
    products.to_csv(RAW_DIR / "dim_products.csv", index=False)
    price_history.to_csv(RAW_DIR / "fact_price_history.csv", index=False)
    promotions.to_csv(RAW_DIR / "dim_promotions.csv", index=False)
    customers.to_csv(RAW_DIR / "dim_customers.csv", index=False)
    targets.to_csv(RAW_DIR / "fact_targets_template.csv", index=False)
    pipeline.to_csv(RAW_DIR / "fact_pipeline.csv", index=False)

    generate_sales_and_weekly_batches(customers, products, price_history, promotions, reps)

    print(f"Master tables saved to {RAW_DIR}:")
    print(f"  Reps: {len(reps)} | Products: {len(products)} | Customers: {len(customers)}")
    print(f"  Price History: {len(price_history)} | Promos: {len(promotions)} | Pipeline Opps: {len(pipeline)}")


if __name__ == "__main__":
    main()
