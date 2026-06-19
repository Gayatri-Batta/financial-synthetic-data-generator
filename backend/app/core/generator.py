from __future__ import annotations

import csv
import json
import math
import random
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .schema import (
    CUSTOMER_OCCUPATIONS,
    CUSTOMER_SEGMENTS,
    CUSTOMER_TYPES,
    INCOME_BANDS,
    KYC_STATUSES,
    PREFERRED_CHANNELS,
    ENTITY_ORDER,
    enabled_fields,
    get_template,
    validate_schema,
)


FIRST_NAMES = ["Ava", "Mia", "Noah", "Liam", "Emma", "Olivia", "Sophia", "Ethan", "Mason", "Ivy", "Aria", "Lucas"]
LAST_NAMES = ["Patel", "Johnson", "Garcia", "Kim", "Brown", "Shah", "Nguyen", "Smith", "Davis", "Wilson", "Singh", "Chen"]
CITIES = [
    ("New York", "NY", "US", 40.7128, -74.0060),
    ("Los Angeles", "CA", "US", 34.0522, -118.2437),
    ("Chicago", "IL", "US", 41.8781, -87.6298),
    ("Dallas", "TX", "US", 32.7767, -96.7970),
    ("Seattle", "WA", "US", 47.6062, -122.3321),
    ("London", "England", "GB", 51.5072, -0.1276),
    ("Toronto", "ON", "CA", 43.6532, -79.3832),
    ("Mumbai", "MH", "IN", 19.0760, 72.8777),
]
CUSTOMER_LOCATIONS = [
    ("New York", "NY", "US", 40.7128, -74.0060),
    ("Los Angeles", "CA", "US", 34.0522, -118.2437),
    ("Chicago", "IL", "US", 41.8781, -87.6298),
    ("Dallas", "TX", "US", 32.7767, -96.7970),
    ("Seattle", "WA", "US", 47.6062, -122.3321),
    ("Phoenix", "AZ", "US", 33.4484, -112.0740),
    ("Atlanta", "GA", "US", 33.7490, -84.3880),
    ("Denver", "CO", "US", 39.7392, -104.9903),
]
CUSTOMER_COUNTRY_SCOPE = "US-only"
INCOME_WEIGHTS = [8, 18, 24, 20, 17, 9, 4]
RISK_BUCKETS = [(1, 20), (21, 40), (41, 60), (61, 80), (81, 100)]
RISK_WEIGHTS = [28, 34, 22, 11, 5]
KYC_WEIGHTS = [88, 7, 4, 1]
INCOME_SPEND_ANCHOR = {
    "under_25k": 35,
    "25k_49k": 55,
    "50k_74k": 80,
    "75k_99k": 110,
    "100k_149k": 160,
    "150k_249k": 240,
    "250k_plus": 380,
}
INCOME_BALANCE_BASE = {
    "under_25k": 600,
    "25k_49k": 1100,
    "50k_74k": 1800,
    "75k_99k": 2600,
    "100k_149k": 4200,
    "150k_249k": 7500,
    "250k_plus": 15000,
}
INCOME_CREDIT_LIMIT_RANGE = {
    "under_25k": (500, 2500),
    "25k_49k": (500, 5000),
    "50k_74k": (1000, 9000),
    "75k_99k": (1500, 13000),
    "100k_149k": (2500, 18000),
    "150k_249k": (4000, 25000),
    "250k_plus": (6000, 30000),
}
IMPOSSIBLE_TRAVEL_MIN_KM = 300
IMPOSSIBLE_TRAVEL_MIN_SPEED_KMH = 800
MERCHANT_WORDS = ["Nova", "Metro", "Summit", "River", "Atlas", "Bright", "Urban", "Prime", "Harbor", "Nexa"]
MERCHANT_SUFFIX = ["Market", "Fuel", "Travel", "Electronics", "Dining", "Games", "Luxury", "Pharmacy", "Utilities"]
MERCHANT_CATEGORIES = ["grocery", "fuel", "travel", "electronics", "restaurant", "gaming", "luxury", "pharmacy", "utilities", "other"]
CARD_TESTING_BURST_SIZE = (3, 8)
CARD_TESTING_GAP_SECONDS = (10, 90)
RAPID_BURST_SIZE = (3, 6)
RAPID_BURST_GAP_SECONDS = (60, 900)
FRAUD_REASONS = {
    "card_testing": "Multiple low-value authorization attempts detected in a short time window.",
    "account_takeover": "Transaction behavior differs sharply from the customer's normal device and location profile.",
    "impossible_travel": "Customer appears to transact from distant locations within an unrealistic time interval.",
    "high_value_purchase": "Transaction amount is unusually high for the account and merchant category.",
    "merchant_category_anomaly": "Merchant category is rare for this customer and carries elevated fraud risk.",
    "rapid_transaction_burst": "A burst of transactions occurred faster than typical customer behavior.",
}


def parse_date(value: str, default: date) -> date:
    try:
        return date.fromisoformat(value)
    except Exception:
        return default


def random_datetime(start: date, end: date) -> datetime:
    start_dt = datetime.combine(start, datetime.min.time())
    end_dt = datetime.combine(end, datetime.max.time())
    seconds = max(1, int((end_dt - start_dt).total_seconds()))
    return start_dt + timedelta(seconds=random.randint(0, seconds))


def random_datetime_between(start: datetime, end: datetime) -> datetime:
    span = (end - start).total_seconds()
    if span <= 0:
        return start
    return start + timedelta(seconds=random.uniform(0, span))


def birth_date_for_age(min_age: int = 18, max_age: int = 90) -> date:
    today = date.today()
    try:
        latest = today.replace(year=today.year - min_age)
    except ValueError:
        latest = today.replace(year=today.year - min_age, day=28)
    try:
        earliest = today.replace(year=today.year - max_age)
    except ValueError:
        earliest = today.replace(year=today.year - max_age, day=28)
    return earliest + timedelta(days=random.randint(0, max(1, (latest - earliest).days)))


def add_years(value: datetime, years: int) -> datetime:
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def weighted_risk_score() -> int:
    low, high = random.choices(RISK_BUCKETS, weights=RISK_WEIGHTS, k=1)[0]
    return random.randint(low, high)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius_km * math.asin(min(1, math.sqrt(a)))


def occupation_for_age(age: int) -> str:
    weights = []
    for occupation in CUSTOMER_OCCUPATIONS:
        weight = 1.0
        if occupation == "retired":
            weight = 40.0 if age >= 65 else (4.0 if age >= 55 else 0.1)
        elif occupation == "student":
            weight = 30.0 if age <= 23 else (3.0 if age <= 28 else 0.1)
        elif occupation == "unemployed":
            weight = 1.5
        weights.append(weight)
    return random.choices(CUSTOMER_OCCUPATIONS, weights=weights, k=1)[0]


def income_band_for_occupation(occupation: str) -> str:
    weights = list(INCOME_WEIGHTS)
    if occupation in {"retired", "student", "unemployed"}:
        weights = [weights[0] * 4, weights[1] * 2.5, weights[2], weights[3] * 0.4, weights[4] * 0.15, weights[5] * 0.05, weights[6] * 0.02]
    return random.choices(INCOME_BANDS, weights=weights, k=1)[0]


def synthetic_phone(index: int) -> str:
    if CUSTOMER_COUNTRY_SCOPE != "US-only":
        raise ValueError("Country-aware phone generation is not implemented for non-US customer data.")
    area = 200 + (index // 10000) % 800
    line = index % 10000
    return f"+1-555-{area:03d}-{line:04d}"


def money(minimum: float, maximum: float) -> float:
    value = random.lognormvariate(math.log(max(minimum, 1)), 1.0)
    return round(min(max(value, minimum), maximum), 2)


def account_balance(overdraft_limit: float, income_band: str | None = None, risk_score: int | None = None) -> float:
    if overdraft_limit > 0 and random.random() < 0.08:
        return round(-random.uniform(1, overdraft_limit), 2)
    center = INCOME_BALANCE_BASE.get(income_band, 1800)
    if risk_score is not None:
        center *= max(0.6, 1 - (risk_score / 250))
    base = random.lognormvariate(math.log(max(center, 1)), 1.25)
    return round(min(max(base, 0), 100000), 2)


def credit_limit_for(income_band: str | None, risk_score: int | None) -> float:
    low, high = INCOME_CREDIT_LIMIT_RANGE.get(income_band, (500, 30000))
    if risk_score is not None:
        high = max(low + 1, high * max(0.5, 1 - (risk_score / 200)))
    return money(low, high)


def random_ip() -> str:
    return f"10.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"


def random_device_id() -> str:
    return f"dev_{uuid.uuid4().hex[:12]}"


def amount_for(merchant: dict[str, Any], profile: dict[str, Any], fraud_type: str | None = None) -> float:
    anchor = 0.6 * float(merchant.get("average_ticket_size", 50)) + 0.4 * float(profile.get("typical_amount_anchor", 80))
    anchor = max(anchor, 2)
    if fraud_type == "card_testing":
        return round(random.uniform(1, 8), 2)
    if fraud_type == "high_value_purchase":
        value = anchor * random.uniform(5, 15)
        return round(min(max(value, 1200), 5000), 2)
    if fraud_type == "rapid_transaction_burst":
        value = anchor * random.uniform(1.5, 3)
        return round(min(max(value, 1), 5000), 2)
    value = random.lognormvariate(math.log(anchor), 0.6)
    return round(min(max(value, 1), 5000), 2)


def maybe_null(config: dict[str, Any]) -> bool:
    null_rate = config.get("nullRate", config.get("null_rate", 0))
    return random.random() < float(null_rate or 0)


def custom_value(field: dict[str, Any], row_index: int) -> Any:
    config = field.get("config", {})
    if maybe_null(config):
        return None
    if "default" in config and config["default"] not in ("", None):
        return config["default"]
    field_type = field["type"]
    if field_type == "uuid":
        return str(uuid.uuid4())
    if field_type == "email":
        return f"user{row_index}.{uuid.uuid4().hex[:6]}@synthetic.bank"
    if field_type == "phone":
        return f"+1-555-{random.randint(100, 999)}-{random.randint(1000, 9999)}"
    if field_type == "boolean":
        return random.choice([True, False])
    if field_type == "integer":
        return random.randint(int(config.get("min", 0)), int(config.get("max", 100)))
    if field_type in {"float", "currency"}:
        return round(random.uniform(float(config.get("min", 0)), float(config.get("max", 1000))), 2)
    if field_type == "categorical":
        return random.choice(config.get("values", ["A", "B"]))
    if field_type == "date":
        return str(date.today() - timedelta(days=random.randint(1, 3650)))
    if field_type == "datetime":
        return (datetime.now() - timedelta(days=random.randint(1, 365))).isoformat(timespec="seconds")
    if field_type == "location":
        city = random.choice(CITIES)
        return f"{city[0]}, {city[1]}, {city[2]}"
    return f"{field['name']}_{row_index}_{uuid.uuid4().hex[:6]}"


def keep_enabled(row: dict[str, Any], fields: list[dict[str, Any]], row_index: int) -> dict[str, Any]:
    selected: dict[str, Any] = {}
    for item in fields:
        name = item["name"]
        selected[name] = row[name] if name in row else custom_value(item, row_index)
    return selected


def fraud_type_for(scenarios: list[str]) -> str:
    return random.choice(scenarios or list(FRAUD_REASONS.keys()))


def weighted_fraud_type_for(scenarios: list[str], scenario_rates: dict[str, float] | None = None) -> str:
    selected = scenarios or list(FRAUD_REASONS.keys())
    if not scenario_rates:
        return fraud_type_for(selected)
    weights = [max(float(scenario_rates.get(scenario, 0)), 0) for scenario in selected]
    if not any(weights):
        return fraud_type_for(selected)
    return random.choices(selected, weights=weights, k=1)[0]


def fraud_reason_for(
    fraud_type: str,
    transaction: dict[str, Any],
    merchant: dict[str, Any],
    card: dict[str, Any],
    detected_at: datetime,
    burst_size: int | None = None,
    burst_span_seconds: float | None = None,
    is_new_device: bool | None = None,
    distance_km: float | None = None,
    implied_speed_kmh: float | None = None,
) -> str:
    amount = f"{transaction.get('currency', 'USD')} {float(transaction.get('amount', 0)):.2f}"
    merchant_category = merchant.get("merchant_category", "unknown")
    channel = transaction.get("channel", "unknown")
    payment_method = transaction.get("payment_method", "unknown")
    tx_time = transaction.get("transaction_time", "unknown time")
    detected_text = detected_at.isoformat(timespec="seconds")
    card_status = card.get("status", "unknown")
    card_type = card.get("card_type", "unknown")
    city = merchant.get("city", "unknown city")
    country = merchant.get("country", "unknown country")

    if fraud_type == "card_testing":
        reason = f"Card testing pattern: low-value {amount} {channel} transaction at {merchant_category} merchant in {city}, detected at {detected_text} after authorization at {tx_time}."
        if burst_size:
            reason += f" Part of a {burst_size}-transaction burst spanning {int(burst_span_seconds or 0)} seconds on the same card."
        return reason
    if fraud_type == "account_takeover":
        reason = f"Account takeover signal: {amount} {payment_method} transaction used a {card_type} card with status {card_status}, differing from expected customer behavior."
        if is_new_device:
            reason += " Device and IP were not previously seen on this card."
        return reason
    if fraud_type == "impossible_travel":
        reason = f"Impossible travel signal: transaction occurred at merchant location {city}, {country} at {tx_time}, creating an unrealistic travel pattern for the cardholder."
        if distance_km and implied_speed_kmh:
            reason += f" Implied travel of {distance_km:.0f} km at {implied_speed_kmh:.0f} km/h since the prior transaction."
        return reason
    if fraud_type == "high_value_purchase":
        return f"High-value suspicious purchase: {amount} transaction exceeds normal synthetic spend for merchant category {merchant_category} via {channel}."
    if fraud_type == "merchant_category_anomaly":
        return f"Merchant category anomaly: {amount} transaction appears in unusual category {merchant_category} for this card context using {payment_method}."
    if fraud_type == "rapid_transaction_burst":
        reason = f"Rapid transaction burst: {amount} transaction was flagged as part of a fast sequence on card ending {str(transaction.get('card_id', ''))[-6:]}."
        if burst_size:
            reason += f" Burst of {burst_size} transactions spanning {int(burst_span_seconds or 0)} seconds with varied merchants and amounts."
        return reason
    return FRAUD_REASONS.get(fraud_type, "Synthetic fraud pattern identified from transaction context.")


def build_dataset(schema: dict[str, Any] | None, settings: dict[str, Any]) -> dict[str, Any]:
    schema = schema or get_template()
    validation = validate_schema(schema)
    if not validation["valid"]:
        raise ValueError("; ".join(validation["errors"]))

    random.seed(settings.get("seed") or 42)
    customer_count = int(settings.get("customers", 500))
    transaction_count = int(settings.get("transactions", 5000))
    merchant_count = max(25, min(500, int(settings.get("merchants", customer_count / 2))))
    fraud_rate = min(max(float(settings.get("fraudRate", 0.03)), 0), 0.5)
    start = parse_date(settings.get("startDate", ""), date.today() - timedelta(days=180))
    end = parse_date(settings.get("endDate", ""), date.today())
    currency = settings.get("currency", "USD")
    scenarios = settings.get("fraudScenarios") or list(FRAUD_REASONS.keys())
    scenario_rates = settings.get("fraudScenarioRates")
    generation_start = datetime.combine(start, datetime.min.time())
    generation_end = datetime.combine(end, datetime.max.time())

    customers: list[dict[str, Any]] = []
    customer_home_locations: list[tuple] = []
    for index in range(customer_count):
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        home_location = random.choice(CUSTOMER_LOCATIONS)
        city, state, country, *_ = home_location
        kyc_status = random.choices(KYC_STATUSES, weights=KYC_WEIGHTS, k=1)[0]
        dob = birth_date_for_age(18, 90)
        age = (date.today() - dob).days // 365
        occupation = occupation_for_age(age)
        base = {
            "customer_id": str(uuid.uuid4()),
            "full_name": f"{first} {last}",
            "date_of_birth": str(dob),
            "email": f"{first.lower()}.{last.lower()}.{index}.{uuid.uuid4().hex[:5]}@synthetic.bank",
            "phone": synthetic_phone(index),
            "address": f"{random.randint(100, 9999)} {random.choice(['Main', 'Oak', 'Lake', 'Cedar', 'Market'])} St",
            "city": city,
            "state": state,
            "country": country,
            "created_at": random_datetime(start, end).isoformat(timespec="seconds"),
            "occupation": occupation,
            "income_band": income_band_for_occupation(occupation),
            "risk_score": weighted_risk_score(),
            "kyc_status": kyc_status,
            "customer_type": "individual",
            "customer_segment": random.choices(CUSTOMER_SEGMENTS, weights=[72, 19, 8, 1], k=1)[0],
            "preferred_channel": random.choices(PREFERRED_CHANNELS, weights=[56, 31, 8, 5], k=1)[0],
        }
        customers.append(keep_enabled(base, enabled_fields(schema, "customers"), index))
        customer_home_locations.append(home_location)

    accounts: list[dict[str, Any]] = []
    for index, customer in enumerate(customers):
        kyc_status = customer.get("kyc_status")
        if kyc_status == "rejected":
            account_status = random.choices(["frozen", "closed"], [65, 35])[0]
        elif kyc_status in {"pending_review", "manual_review"}:
            account_status = random.choices(["active", "frozen"], [70, 30])[0]
        else:
            account_status = random.choices(["active", "frozen", "closed"], [96, 3, 1])[0]
        overdraft_limit = round(random.choice([0, 0, 0, 250, 500, 1000, 2500, 5000]), 2)
        customer_created_at = datetime.fromisoformat(customer["created_at"])
        open_window_start = max(customer_created_at, generation_start)
        opened_at = random_datetime_between(open_window_start, max(open_window_start, generation_end))
        base = {
            "account_id": str(uuid.uuid4()),
            "customer_id": customer["customer_id"],
            "account_type": random.choice(["checking", "savings", "credit"]),
            "currency": currency,
            "opened_at": opened_at.isoformat(timespec="seconds"),
            "status": account_status,
            "balance": account_balance(overdraft_limit, customer.get("income_band"), customer.get("risk_score")),
            "branch_code": f"BR-{random.randint(1000, 9999)}",
            "overdraft_limit": overdraft_limit,
            "interest_rate": round(random.uniform(0, 8), 2),
            "account_tier": random.choice(["standard", "gold", "platinum"]),
        }
        accounts.append(keep_enabled(base, enabled_fields(schema, "accounts"), index))

    customers_by_id = {customer["customer_id"]: customer for customer in customers}

    cards: list[dict[str, Any]] = []
    for index, account in enumerate(accounts):
        account_opened_at = datetime.fromisoformat(account["opened_at"])
        issue_window_end = max(account_opened_at, generation_end)
        span_seconds = max(1, int((issue_window_end - account_opened_at).total_seconds()))
        issued = account_opened_at + timedelta(seconds=int(random.betavariate(1.5, 4) * span_seconds))
        owner = customers_by_id.get(account["customer_id"], {})
        card_type = random.choice(["debit", "credit", "prepaid"])
        credit_limit = credit_limit_for(owner.get("income_band"), owner.get("risk_score")) if card_type == "credit" else None
        daily_limit_max = min(10000, credit_limit) if card_type == "credit" else 5000
        base = {
            "card_id": str(uuid.uuid4()),
            "account_id": account["account_id"],
            "card_type": card_type,
            "issued_at": issued.isoformat(timespec="seconds"),
            "expiry_date": str(add_years(issued, random.randint(3, 5)).date()),
            "status": random.choices(["active", "blocked", "frozen", "expired", "cancelled"], [91, 3, 2, 3, 1])[0],
            "card_network": random.choice(["visa", "mastercard", "amex", "discover"]),
            "credit_limit": credit_limit,
            "daily_limit": money(100, daily_limit_max),
            "is_contactless_enabled": random.choice([True, False]),
        }
        cards.append(keep_enabled(base, enabled_fields(schema, "cards"), index))

    merchants: list[dict[str, Any]] = []
    for index in range(merchant_count):
        city, state, country, *_ = random.choice(CITIES)
        category = random.choice(MERCHANT_CATEGORIES)
        base = {
            "merchant_id": str(uuid.uuid4()),
            "merchant_name": f"{random.choice(MERCHANT_WORDS)} {random.choice(MERCHANT_SUFFIX)} {index + 1}",
            "merchant_category": category,
            "country": country,
            "city": city,
            "risk_level": random.choices(["low", "medium", "high"], [75, 18, 7])[0],
            "online_only": random.choice([True, False]),
            "merchant_size": random.choice(["small", "mid_market", "enterprise"]),
            "average_ticket_size": money(5, 1000),
        }
        merchants.append(keep_enabled(base, enabled_fields(schema, "merchants"), index))

    merchants_by_category: dict[str, list[dict[str, Any]]] = {}
    for merchant in merchants:
        merchants_by_category.setdefault(merchant["merchant_category"], []).append(merchant)

    def merchant_for_category(category: str) -> dict[str, Any]:
        pool = merchants_by_category.get(category) or merchants
        return random.choice(pool)

    def category_outside_mix(category_mix: dict[str, float]) -> str:
        remaining = [category for category in MERCHANT_CATEGORIES if category not in category_mix]
        return random.choice(remaining or MERCHANT_CATEGORIES)

    accounts_by_id = {account["account_id"]: account for account in accounts}
    card_customer_id = {card["card_id"]: accounts_by_id[card["account_id"]]["customer_id"] for card in cards}

    profiles: dict[str, dict[str, Any]] = {}
    for index, customer in enumerate(customers):
        income_band = customer.get("income_band")
        anchor = INCOME_SPEND_ANCHOR.get(income_band, 80) * random.uniform(0.7, 1.3)
        favored_categories = random.sample(MERCHANT_CATEGORIES, k=min(4, len(MERCHANT_CATEGORIES)))
        zipf_weights = [40, 25, 15, 10][: len(favored_categories)]
        profiles[customer["customer_id"]] = {
            "home_city": customer_home_locations[index],
            "preferred_channel": customer.get("preferred_channel", "mobile"),
            "category_mix": dict(zip(favored_categories, zipf_weights)),
            "typical_amount_anchor": anchor,
        }

    card_baselines: dict[str, dict[str, Any]] = {}
    for card in cards:
        profile = profiles[card_customer_id[card["card_id"]]]
        device_pool = [random_device_id() for _ in range(random.randint(1, 3))]
        ip_pool = [random_ip() for _ in range(random.randint(1, 2))]
        card_baselines[card["card_id"]] = {
            "known_devices": set(device_pool),
            "known_ips": set(ip_pool),
        }

    def eligible_window(card: dict[str, Any]) -> tuple[datetime, datetime] | None:
        issued_at = datetime.fromisoformat(card["issued_at"])
        expiry_end = datetime.combine(date.fromisoformat(card["expiry_date"]), datetime.max.time())
        window_start = max(generation_start, issued_at)
        window_end = min(generation_end, expiry_end)
        return None if window_start > window_end else (window_start, window_end)

    card_windows = {card["card_id"]: eligible_window(card) for card in cards}
    eligible_cards = [card for card in cards if card_windows[card["card_id"]]]

    def pick_card() -> tuple[dict[str, Any], tuple[datetime, datetime]]:
        pool = eligible_cards or cards
        card = random.choice(pool)
        window = card_windows.get(card["card_id"]) or (generation_start, generation_end)
        return card, window

    transactions: list[dict[str, Any]] = []
    fraud_events: list[dict[str, Any]] = []

    def append_transaction(
        card: dict[str, Any],
        merchant: dict[str, Any],
        tx_time: datetime,
        is_fraud: bool,
        fraud_type: str | None,
        channel: str | None = None,
        device_id: str | None = None,
        ip_address: str | None = None,
        city_tuple: tuple | None = None,
    ) -> dict[str, Any]:
        profile = profiles[card_customer_id[card["card_id"]]]
        baseline = card_baselines[card["card_id"]]
        if city_tuple is None:
            city_tuple = profile["home_city"]
        city, state, country, lat, lon = city_tuple
        if device_id is None:
            device_id = random.choice(list(baseline["known_devices"])) if baseline["known_devices"] else random_device_id()
        if ip_address is None:
            ip_address = random.choice(list(baseline["known_ips"])) if baseline["known_ips"] else random_ip()
        if channel is None:
            channel_pool = ["pos", "ecommerce", "atm", "mobile_wallet"]
            weights = [3 if option == profile["preferred_channel"] else 1 for option in channel_pool]
            channel = random.choices(channel_pool, weights=weights, k=1)[0]
        amount = amount_for(merchant, profile, fraud_type)
        base = {
            "transaction_id": str(uuid.uuid4()),
            "card_id": card["card_id"],
            "merchant_id": merchant["merchant_id"],
            "transaction_time": tx_time.isoformat(timespec="seconds"),
            "amount": amount,
            "currency": currency,
            "status": random.choices(["completed", "pending", "failed", "reversed"], [88, 5, 5, 2])[0],
            "is_fraud": is_fraud,
            "channel": channel,
            "payment_method": random.choice(["chip", "tap", "swipe", "manual_entry", "tokenized"]),
            "device_id": device_id,
            "ip_address": ip_address,
            "latitude": round(lat + random.uniform(-0.25, 0.25), 6),
            "longitude": round(lon + random.uniform(-0.25, 0.25), 6),
            "authorization_code": uuid.uuid4().hex[:8].upper(),
            "failure_reason": None,
        }
        if base["status"] == "failed":
            base["failure_reason"] = random.choice(["insufficient_funds", "card_blocked", "limit_exceeded", "suspected_fraud", "network_error"])
        tx = keep_enabled(base, enabled_fields(schema, "transactions"), len(transactions))
        transactions.append(tx)
        if not is_fraud:
            baseline["known_devices"].add(device_id)
            if len(baseline["known_devices"]) > 3:
                baseline["known_devices"] = set(list(baseline["known_devices"])[-3:])
            baseline["known_ips"].add(ip_address)
            if len(baseline["known_ips"]) > 2:
                baseline["known_ips"] = set(list(baseline["known_ips"])[-2:])
        return tx

    def record_fraud_event(row: dict[str, Any], merchant: dict[str, Any], card: dict[str, Any], fraud_type: str, fraud_time: datetime, **reason_kwargs: Any) -> None:
        detected_upper = min(fraud_time + timedelta(minutes=240), generation_end)
        detected = random_datetime_between(fraud_time, max(fraud_time, detected_upper))
        event_base = {
            "fraud_event_id": str(uuid.uuid4()),
            "transaction_id": row["transaction_id"],
            "fraud_type": fraud_type,
            "fraud_reason": fraud_reason_for(fraud_type, row, merchant, card, detected, **reason_kwargs),
            "detected_at": detected.isoformat(timespec="seconds"),
            "analyst_note": f"Synthetic alert linked to {fraud_type.replace('_', ' ')} pattern.",
            "severity": random.choices(["low", "medium", "high", "critical"], [10, 35, 40, 15])[0],
            "confidence_score": round(random.uniform(0.55, 0.99), 3),
            "case_status": random.choice(["open", "triaged", "confirmed", "false_positive", "closed"]),
        }
        fraud_events.append(keep_enabled(event_base, enabled_fields(schema, "fraud_events"), len(fraud_events)))

    target_fraud_rows = round(transaction_count * fraud_rate)
    incidents = []
    fraud_row_total = 0
    extra_anchor_rows = 0
    max_incidents = target_fraud_rows + max(CARD_TESTING_BURST_SIZE[1], RAPID_BURST_SIZE[1]) + 5
    while fraud_row_total < target_fraud_rows and len(incidents) < max_incidents:
        fraud_type = weighted_fraud_type_for(scenarios, scenario_rates)
        if fraud_type == "card_testing":
            size = random.randint(*CARD_TESTING_BURST_SIZE)
        elif fraud_type == "rapid_transaction_burst":
            size = random.randint(*RAPID_BURST_SIZE)
        else:
            size = 1
        incidents.append({"fraud_type": fraud_type, "size": size})
        fraud_row_total += size
        if fraud_type == "impossible_travel":
            extra_anchor_rows += 1

    normal_row_total = max(0, transaction_count - fraud_row_total - extra_anchor_rows)

    events = [{"kind": "normal"} for _ in range(normal_row_total)] + [{"kind": "incident", **incident} for incident in incidents]
    random.shuffle(events)

    for event in events:
        if event["kind"] == "normal":
            card, window = pick_card()
            profile = profiles[card_customer_id[card["card_id"]]]
            tx_time = random_datetime_between(*window)
            if random.random() < 0.7:
                category = random.choices(list(profile["category_mix"].keys()), weights=list(profile["category_mix"].values()), k=1)[0]
            else:
                category = random.choice(MERCHANT_CATEGORIES)
            merchant = merchant_for_category(category)
            append_transaction(card, merchant, tx_time, False, None)
            continue

        fraud_type = event["fraud_type"]
        size = event["size"]
        card, window = pick_card()
        profile = profiles[card_customer_id[card["card_id"]]]

        if fraud_type == "card_testing":
            current_time = random_datetime_between(*window)
            base_time = current_time
            for _ in range(size):
                merchant = random.choice(merchants)
                row = append_transaction(card, merchant, current_time, True, fraud_type)
                burst_span = (current_time - base_time).total_seconds()
                record_fraud_event(row, merchant, card, fraud_type, current_time, burst_size=size, burst_span_seconds=burst_span)
                current_time = min(current_time + timedelta(seconds=random.randint(*CARD_TESTING_GAP_SECONDS)), window[1])
            continue

        if fraud_type == "rapid_transaction_burst":
            current_time = random_datetime_between(*window)
            base_time = current_time
            for _ in range(size):
                category = category_outside_mix(profile["category_mix"]) if random.random() < 0.3 else random.choice(MERCHANT_CATEGORIES)
                merchant = merchant_for_category(category)
                row = append_transaction(card, merchant, current_time, True, fraud_type)
                burst_span = (current_time - base_time).total_seconds()
                record_fraud_event(row, merchant, card, fraud_type, current_time, burst_size=size, burst_span_seconds=burst_span)
                current_time = min(current_time + timedelta(seconds=random.randint(*RAPID_BURST_GAP_SECONDS)), window[1])
            continue

        if fraud_type == "account_takeover":
            tx_time = random_datetime_between(*window)
            merchant = random.choice(merchants)
            channel_pool = [option for option in ["pos", "ecommerce", "atm", "mobile_wallet"] if option != profile["preferred_channel"]]
            channel = random.choice(channel_pool or ["ecommerce"])
            row = append_transaction(card, merchant, tx_time, True, fraud_type, channel=channel, device_id=random_device_id(), ip_address=random_ip())
            record_fraud_event(row, merchant, card, fraud_type, tx_time, is_new_device=True)
            continue

        if fraud_type == "impossible_travel":
            home_city_tuple = profile["home_city"]
            home_lat, home_lon = home_city_tuple[3], home_city_tuple[4]
            candidates = [city for city in CITIES if haversine_km(home_lat, home_lon, city[3], city[4]) >= IMPOSSIBLE_TRAVEL_MIN_KM]
            distant_city = random.choice(candidates or CITIES)
            distance_km = haversine_km(home_lat, home_lon, distant_city[3], distant_city[4])
            target_gap_seconds = max(60, int((distance_km / IMPOSSIBLE_TRAVEL_MIN_SPEED_KMH) * 3600 * random.uniform(0.2, 0.8)))

            anomaly_time = random_datetime_between(*window)
            anchor_time = max(window[0], anomaly_time - timedelta(seconds=target_gap_seconds))
            actual_gap_hours = max((anomaly_time - anchor_time).total_seconds(), 1) / 3600
            implied_speed = distance_km / actual_gap_hours

            anchor_category = random.choice(list(profile["category_mix"].keys()) or MERCHANT_CATEGORIES)
            anchor_merchant = merchant_for_category(anchor_category)
            append_transaction(card, anchor_merchant, anchor_time, False, None, city_tuple=home_city_tuple)

            distant_merchant = random.choice(merchants)
            row = append_transaction(card, distant_merchant, anomaly_time, True, fraud_type, city_tuple=distant_city)
            record_fraud_event(row, distant_merchant, card, fraud_type, anomaly_time, distance_km=distance_km, implied_speed_kmh=implied_speed)
            continue

        if fraud_type == "merchant_category_anomaly":
            tx_time = random_datetime_between(*window)
            category = category_outside_mix(profile["category_mix"])
            merchant = merchant_for_category(category)
            row = append_transaction(card, merchant, tx_time, True, fraud_type)
            record_fraud_event(row, merchant, card, fraud_type, tx_time)
            continue

        if fraud_type == "high_value_purchase":
            tx_time = random_datetime_between(*window)
            merchant = random.choice(merchants)
            row = append_transaction(card, merchant, tx_time, True, fraud_type)
            record_fraud_event(row, merchant, card, fraud_type, tx_time)
            continue

    tables = {
        "customers": customers,
        "accounts": accounts,
        "cards": cards,
        "merchants": merchants,
        "transactions": transactions,
        "fraud_events": fraud_events,
    }
    return {"schema": schema, "settings": settings, "tables": tables}


def summarize(dataset: dict[str, Any]) -> dict[str, Any]:
    txs = dataset["tables"]["transactions"]
    frauds = [tx for tx in txs if tx.get("is_fraud")]
    merchants_by_id = {m["merchant_id"]: m for m in dataset["tables"]["merchants"]}
    by_category: dict[str, int] = {}
    category_totals: dict[str, int] = {}
    volume_by_month: dict[str, int] = {}
    fraud_by_month: dict[str, int] = {}
    fraud_by_scenario: dict[str, int] = {}
    amounts = [float(tx["amount"]) for tx in txs]
    for tx in txs:
        merchant = merchants_by_id.get(tx["merchant_id"], {})
        category = merchant.get("merchant_category", "unknown")
        category_totals[category] = category_totals.get(category, 0) + 1
        if tx.get("is_fraud"):
            by_category[category] = by_category.get(category, 0) + 1
        month = str(tx["transaction_time"])[:7]
        volume_by_month[month] = volume_by_month.get(month, 0) + 1
        if tx.get("is_fraud"):
            fraud_by_month[month] = fraud_by_month.get(month, 0) + 1

    for event in dataset["tables"].get("fraud_events", []):
        scenario = event.get("fraud_type", "unknown")
        fraud_by_scenario[scenario] = fraud_by_scenario.get(scenario, 0) + 1

    fraud_by_category = {
        category: {
            "fraudCount": by_category.get(category, 0),
            "transactionCount": total,
            "fraudRate": round(by_category.get(category, 0) / max(total, 1), 4),
        }
        for category, total in sorted(category_totals.items())
    }
    scenario_total = sum(fraud_by_scenario.values())
    fraud_by_scenario_stats = {
        scenario: {
            "fraudCount": count,
            "fraudRate": round(count / max(scenario_total, 1), 4),
        }
        for scenario, count in sorted(fraud_by_scenario.items())
    }

    return {
        "counts": {entity: len(dataset["tables"][entity]) for entity in ENTITY_ORDER},
        "fraudRate": round(len(frauds) / max(len(txs), 1), 4),
        "totalAmount": round(sum(amounts), 2),
        "averageAmount": round(sum(amounts) / max(len(amounts), 1), 2),
        "amountMin": min(amounts) if amounts else 0,
        "amountMax": max(amounts) if amounts else 0,
        "fraudByCategory": {category: by_category[category] for category in sorted(by_category)},
        "fraudByCategoryStats": fraud_by_category,
        "fraudByScenarioStats": fraud_by_scenario_stats,
        "volumeByMonth": {month: volume_by_month[month] for month in sorted(volume_by_month)},
        "fraudByMonth": {month: fraud_by_month.get(month, 0) for month in sorted(volume_by_month)},
        "sampleTransactions": txs[:25],
    }


def sample_rows(dataset: dict[str, Any], entity: str, limit: int = 25) -> list[dict[str, Any]]:
    if entity not in dataset["tables"]:
        raise ValueError(f"Unknown entity: {entity}")
    return dataset["tables"][entity][:limit]


def slugify(value: str | None, fallback: str = "dataset", max_length: int = 60) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    return cleaned[:max_length].strip("-") or fallback


def dataset_dir_for(dataset_id: str, output_dir: Path) -> Path:
    direct = output_dir / dataset_id
    if direct.exists():
        return direct
    matches = sorted(output_dir.glob(f"*__{dataset_id}"))
    return matches[0] if matches else direct


def write_dataset(dataset_id: str, dataset: dict[str, Any], output_dir: Path, name: str | None = None) -> Path:
    dir_name = f"{slugify(name)}__{dataset_id}" if name else dataset_id
    dataset_dir = output_dir / dir_name
    dataset_dir.mkdir(parents=True, exist_ok=True)
    for entity, rows in dataset["tables"].items():
        csv_path = dataset_dir / f"{entity}.csv"
        if rows:
            with csv_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
                writer.writeheader()
                writer.writerows(rows)
        else:
            csv_path.write_text("", encoding="utf-8")
    (dataset_dir / "dataset.json").write_text(json.dumps(dataset, indent=2), encoding="utf-8")
    return dataset_dir
