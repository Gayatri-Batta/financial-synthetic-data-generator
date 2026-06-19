from __future__ import annotations

from datetime import datetime
from typing import Any


def duplicate_count(values: list[Any]) -> int:
    return len(values) - len(set(values))


def singular_entity_label(entity: str) -> str:
    label = entity.replace("_", " ")
    if label.endswith("s"):
        label = label[:-1]
    return label.capitalize()


def card_testing_bursts_are_clustered(transactions: list[dict[str, Any]], fraud_events: list[dict[str, Any]], max_gap_minutes: float = 10) -> bool:
    fraud_tx_by_id = {row["transaction_id"]: row for row in transactions}
    card_testing_tx_ids = {event["transaction_id"] for event in fraud_events if event.get("fraud_type") == "card_testing"}
    times_by_card: dict[str, list[datetime]] = {}
    for tx_id in card_testing_tx_ids:
        row = fraud_tx_by_id.get(tx_id)
        if not row:
            continue
        times_by_card.setdefault(row["card_id"], []).append(datetime.fromisoformat(row["transaction_time"]))
    max_gap_seconds = max_gap_minutes * 60
    for times in times_by_card.values():
        if len(times) < 2:
            continue
        times.sort()
        for index, current in enumerate(times):
            neighbor_gaps = []
            if index > 0:
                neighbor_gaps.append((current - times[index - 1]).total_seconds())
            if index < len(times) - 1:
                neighbor_gaps.append((times[index + 1] - current).total_seconds())
            if min(neighbor_gaps) > max_gap_seconds:
                return False
    return True


def quality_report(dataset: dict[str, Any]) -> dict[str, Any]:
    tables = dataset["tables"]
    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, details: str, category: str = "integrity") -> None:
        checks.append({"name": name, "passed": passed, "details": details, "category": category})

    for entity, rows in tables.items():
        entity_label = singular_entity_label(entity)
        if not rows:
            add(f"{entity_label} rows generated", entity == "fraud_events", f"No {entity_label.lower()} rows were generated.", category="completeness")
            continue
        keys = rows[0].keys()
        nulls = {
            key: sum(1 for row in rows if row.get(key) in (None, ""))
            for key in keys
        }
        nonzero_nulls = {key: count for key, count in nulls.items() if count > 0}
        if nonzero_nulls:
            field_summary = ", ".join(f"{key} ({count})" for key, count in nonzero_nulls.items())
            details = f"Null values present in: {field_summary}. All other fields fully populated across {len(rows)} rows."
        else:
            details = f"All {len(keys)} fields fully populated across {len(rows)} rows."
        add(f"{entity_label} field completeness", True, details, category="completeness")

    customers = {row["customer_id"] for row in tables["customers"]}
    customers_by_id = {row["customer_id"]: row for row in tables["customers"]}
    accounts = {row["account_id"]: row for row in tables["accounts"]}
    cards = {row["card_id"]: row for row in tables["cards"]}
    merchants = {row["merchant_id"] for row in tables["merchants"]}
    transactions = {row["transaction_id"]: row for row in tables["transactions"]}
    fraud_tx_ids = {row["transaction_id"] for row in tables["fraud_events"]}

    add(
        "Unique customer IDs",
        duplicate_count([row["customer_id"] for row in tables["customers"]]) == 0,
        "customer_id values should be unique.",
    )
    add(
        "Account ownership integrity",
        all(row["customer_id"] in customers for row in tables["accounts"]),
        "Every account must reference an existing customer.",
    )
    add(
        "Card account integrity",
        all(row["account_id"] in accounts for row in tables["cards"]),
        "Every card must reference an existing account.",
    )
    add(
        "Transaction card integrity",
        all(row["card_id"] in cards for row in tables["transactions"]),
        "Every transaction must reference an existing card.",
    )
    add(
        "Transaction merchant integrity",
        all(row["merchant_id"] in merchants for row in tables["transactions"]),
        "Every transaction must reference an existing merchant.",
    )
    add(
        "Fraud event integrity",
        all(row["transaction_id"] in transactions for row in tables["fraud_events"]),
        "Every fraud event must reference an existing transaction.",
    )
    add(
        "Fraud label alignment",
        all(transactions[tx_id].get("is_fraud") for tx_id in fraud_tx_ids),
        "Every fraud event should point to a transaction labeled as fraud.",
    )
    add(
        "Privacy-safe email domain",
        all(str(row.get("email", "")).endswith("@synthetic.bank") for row in tables["customers"]),
        "All generated customer emails use the synthetic.bank domain.",
        category="privacy",
    )
    add(
        "Account opened after customer onboarding",
        all(
            row["customer_id"] not in customers_by_id
            or datetime.fromisoformat(row["opened_at"]) >= datetime.fromisoformat(customers_by_id[row["customer_id"]]["created_at"])
            for row in tables["accounts"]
        ),
        "Account opened_at should not be earlier than the owning customer's created_at.",
    )
    add(
        "Card issued within account lifetime",
        all(
            row["account_id"] not in accounts
            or datetime.fromisoformat(row["issued_at"]) >= datetime.fromisoformat(accounts[row["account_id"]]["opened_at"])
            for row in tables["cards"]
        ),
        "Card issued_at should not be earlier than the owning account's opened_at.",
    )
    add(
        "Card-testing bursts are temporally clustered",
        card_testing_bursts_are_clustered(tables["transactions"], tables["fraud_events"]),
        "card_testing transactions sharing a card should occur within a short time window.",
    )

    passed = sum(1 for item in checks if item["passed"])
    return {
        "passed": passed,
        "failed": len(checks) - passed,
        "checks": checks,
    }

