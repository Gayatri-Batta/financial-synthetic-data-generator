from __future__ import annotations

from datetime import datetime
from typing import Any

from .generator import haversine_km

MODEL_LABELS = {
    "random_forest": "RandomForestClassifier",
    "gradient_boosting": "HistGradientBoostingClassifier",
    "logistic_regression": "LogisticRegression",
}


def build_feature_rows(dataset: dict[str, Any]) -> tuple[list[dict[str, Any]], list[bool]]:
    tables = dataset["tables"]
    merchants = {row["merchant_id"]: row for row in tables["merchants"]}
    accounts = {row["account_id"]: row for row in tables["accounts"]}
    customers = {row["customer_id"]: row for row in tables["customers"]}
    cards = {row["card_id"]: row for row in tables["cards"]}
    customer_by_card: dict[str, dict[str, Any]] = {}
    for card in tables["cards"]:
        account = accounts.get(card["account_id"])
        customer = customers.get(account["customer_id"]) if account else None
        customer_by_card[card["card_id"]] = customer or {}

    by_card: dict[str, list[dict[str, Any]]] = {}
    for tx in tables["transactions"]:
        by_card.setdefault(tx["card_id"], []).append(tx)

    feature_by_tx_id: dict[str, dict[str, Any]] = {}
    for card_id, txs in by_card.items():
        txs.sort(key=lambda row: row["transaction_time"])
        customer = customer_by_card.get(card_id, {})
        seen_devices: set[str] = set()
        seen_ips: set[str] = set()
        amounts_so_far: list[float] = []
        prev_time: datetime | None = None
        prev_lat: float | None = None
        prev_lon: float | None = None
        recent_times: list[datetime] = []

        for tx in txs:
            tx_time = datetime.fromisoformat(tx["transaction_time"])
            amount = float(tx.get("amount", 0))
            lat = tx.get("latitude")
            lon = tx.get("longitude")
            device_id = tx.get("device_id")
            ip_address = tx.get("ip_address")
            merchant = merchants.get(tx["merchant_id"], {})

            time_since_prev_minutes = (tx_time - prev_time).total_seconds() / 60 if prev_time else 1440.0
            if prev_lat is not None and lat is not None and lon is not None:
                distance_km = haversine_km(prev_lat, prev_lon, lat, lon)
            else:
                distance_km = 0.0
            implied_speed_kmh = distance_km / (time_since_prev_minutes / 60) if time_since_prev_minutes > 0.01 else 0.0

            recent_times = [t for t in recent_times if (tx_time - t).total_seconds() <= 900]
            tx_count_last_15min = len(recent_times)
            recent_times.append(tx_time)

            mean_amount = sum(amounts_so_far) / len(amounts_so_far) if amounts_so_far else amount
            variance = sum((a - mean_amount) ** 2 for a in amounts_so_far) / len(amounts_so_far) if amounts_so_far else 0.0
            std_amount = variance ** 0.5
            amount_zscore = (amount - mean_amount) / std_amount if std_amount > 1 else 0.0

            average_ticket = float(merchant.get("average_ticket_size") or 1)
            ticket_ratio = amount / average_ticket if average_ticket else amount

            feature_by_tx_id[tx["transaction_id"]] = {
                "amount": amount,
                "ticket_ratio": round(ticket_ratio, 3),
                "amount_zscore": round(amount_zscore, 3),
                "status": tx.get("status"),
                "channel": tx.get("channel", "unknown"),
                "payment_method": tx.get("payment_method", "unknown"),
                "merchant_category": merchant.get("merchant_category", "unknown"),
                "merchant_risk_level": merchant.get("risk_level", "unknown"),
                "merchant_online_only": bool(merchant.get("online_only")),
                "customer_risk_score": float(customer.get("risk_score") or 0),
                "customer_income_band": customer.get("income_band", "unknown"),
                "hour_of_day": tx_time.hour,
                "is_night": bool(tx_time.hour < 5 or tx_time.hour >= 23),
                "day_of_week": tx_time.weekday(),
                "is_new_device": device_id not in seen_devices,
                "is_new_ip": ip_address not in seen_ips,
                "minutes_since_prev_tx": round(min(time_since_prev_minutes, 10_000), 2),
                "distance_from_prev_tx_km": round(distance_km, 2),
                "implied_speed_kmh": round(min(implied_speed_kmh, 5000), 2),
                "tx_count_card_last_15min": tx_count_last_15min,
            }

            seen_devices.add(device_id)
            seen_ips.add(ip_address)
            amounts_so_far.append(amount)
            prev_time = tx_time
            prev_lat, prev_lon = lat, lon

    rows = []
    labels = []
    for tx in tables["transactions"]:
        rows.append(feature_by_tx_id[tx["transaction_id"]])
        labels.append(bool(tx.get("is_fraud")))
    return rows, labels


def best_threshold_for_f1(labels: list[bool], probabilities: list[float]) -> float:
    best_threshold = 0.5
    best_f1 = -1.0
    for step in range(5, 100, 5):
        threshold = step / 100
        predictions = [p >= threshold for p in probabilities]
        tp = sum(1 for y, p in zip(labels, predictions) if y and p)
        fp = sum(1 for y, p in zip(labels, predictions) if not y and p)
        fn = sum(1 for y, p in zip(labels, predictions) if y and not p)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        if f1 > best_f1:
            best_f1 = f1
            best_threshold = threshold
    return best_threshold


def build_pipeline(model_type: str):
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    if model_type == "gradient_boosting":
        return Pipeline(
            steps=[
                ("prep", DictVectorizer(sparse=False)),
                ("model", HistGradientBoostingClassifier(max_depth=6, learning_rate=0.08, max_iter=200, random_state=42)),
            ]
        )
    if model_type == "logistic_regression":
        return Pipeline(
            steps=[
                ("prep", DictVectorizer(sparse=False)),
                ("scale", StandardScaler()),
                ("model", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
            ]
        )
    return Pipeline(
        steps=[
            ("prep", DictVectorizer(sparse=False)),
            ("model", RandomForestClassifier(n_estimators=200, max_depth=10, min_samples_leaf=3, class_weight="balanced", random_state=42)),
        ]
    )


def train_fraud_model(dataset: dict[str, Any], model_type: str = "gradient_boosting") -> dict[str, Any]:
    if model_type not in MODEL_LABELS:
        model_type = "gradient_boosting"

    transactions = dataset["tables"]["transactions"]
    rows, labels = build_feature_rows(dataset)
    fraud_count = sum(labels)
    total = len(labels)
    if total == 0 or fraud_count == 0 or fraud_count == total:
        return {
            "model": "baseline-rule",
            "precision": 0,
            "recall": 0,
            "f1": 0,
            "rocAuc": 0,
            "threshold": 0.5,
            "confusionMatrix": [[total - fraud_count, 0], [fraud_count, 0]],
            "note": "Need both fraud and non-fraud transactions to train a meaningful model.",
        }

    try:
        from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
        from sklearn.model_selection import train_test_split
    except Exception:
        return heuristic_model_report(transactions)

    train_x, test_x, train_y, test_y = train_test_split(rows, labels, test_size=0.25, random_state=42, stratify=labels)
    fit_x, threshold_x, fit_y, threshold_y = train_test_split(train_x, train_y, test_size=0.2, random_state=42, stratify=train_y)

    pipeline = build_pipeline(model_type)
    pipeline.fit(fit_x, fit_y)
    threshold_probabilities = pipeline.predict_proba(threshold_x)[:, 1]
    threshold = best_threshold_for_f1(threshold_y, list(threshold_probabilities))

    pipeline = build_pipeline(model_type)
    pipeline.fit(train_x, train_y)
    probabilities = pipeline.predict_proba(test_x)[:, 1]
    predictions = [p >= threshold for p in probabilities]

    return {
        "model": MODEL_LABELS[model_type],
        "precision": round(precision_score(test_y, predictions, zero_division=0), 3),
        "recall": round(recall_score(test_y, predictions, zero_division=0), 3),
        "f1": round(f1_score(test_y, predictions, zero_division=0), 3),
        "rocAuc": round(roc_auc_score(test_y, probabilities), 3),
        "threshold": round(threshold, 2),
        "confusionMatrix": confusion_matrix(test_y, predictions).tolist(),
        "note": (
            "Trained on behavioral features: amount anomaly vs. card history, new device/IP, implied travel "
            "speed, transaction velocity, merchant risk, and customer risk profile. Decision threshold "
            f"tuned on a held-out split for best F1 ({round(threshold, 2)})."
        ),
    }


def heuristic_model_report(transactions: list[dict[str, Any]]) -> dict[str, Any]:
    labels = [bool(row.get("is_fraud")) for row in transactions]
    amounts = sorted(float(row.get("amount", 0)) for row in transactions)
    threshold = amounts[int(len(amounts) * 0.9)] if amounts else 0
    predictions = [float(row.get("amount", 0)) >= threshold for row in transactions]
    tp = sum(1 for y, p in zip(labels, predictions) if y and p)
    tn = sum(1 for y, p in zip(labels, predictions) if not y and not p)
    fp = sum(1 for y, p in zip(labels, predictions) if not y and p)
    fn = sum(1 for y, p in zip(labels, predictions) if y and not p)
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 2 * precision * recall / max(precision + recall, 0.0001)
    return {
        "model": "heuristic-high-amount-baseline",
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "rocAuc": 0,
        "threshold": 0.5,
        "confusionMatrix": [[tn, fp], [fn, tp]],
        "note": "scikit-learn is not installed, so a high-amount heuristic baseline was used.",
    }
