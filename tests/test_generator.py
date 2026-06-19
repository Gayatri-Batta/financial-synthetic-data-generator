import sys
from pathlib import Path
from datetime import date, datetime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.generator import build_dataset, haversine_km, summarize
from app.core.quality import quality_report
from app.core.schema import get_template, validate_schema


def field_for(schema, entity, name):
    return next(field for field in schema["entities"][entity]["fields"] if field["name"] == name)


def years_ago(years):
    today = date.today()
    try:
        return today.replace(year=today.year - years).isoformat()
    except ValueError:
        return today.replace(year=today.year - years, day=28).isoformat()


def test_template_contains_required_entities():
    schema = get_template()
    result = validate_schema(schema)
    assert result["valid"], result
    assert set(schema["entities"]) == {
        "customers",
        "accounts",
        "cards",
        "merchants",
        "transactions",
        "fraud_events",
    }


def test_required_field_cannot_be_disabled():
    schema = get_template()
    field_for(schema, "transactions", "transaction_id")["enabled"] = False
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transaction_id" in error for error in result["errors"])


def test_custom_field_is_generated():
    schema = get_template()
    schema["entities"]["customers"]["fields"].append(
        {
            "name": "customer_lifecycle_stage",
            "type": "categorical",
            "required": False,
            "enabled": True,
            "description": "Custom lifecycle field",
            "source": "custom",
            "config": {"values": ["new", "active", "dormant"], "nullRate": 0},
        }
    )
    dataset = build_dataset(schema, {"customers": 20, "transactions": 100, "fraudRate": 0.1, "seed": 7})
    assert "customer_lifecycle_stage" in dataset["tables"]["customers"][0]


def test_relationship_integrity_and_quality_report():
    dataset = build_dataset(get_template(), {"customers": 30, "transactions": 200, "fraudRate": 0.08, "seed": 11})
    report = quality_report(dataset)
    assert report["failed"] == 0
    fraud_tx_ids = {event["transaction_id"] for event in dataset["tables"]["fraud_events"]}
    tx_ids = {tx["transaction_id"] for tx in dataset["tables"]["transactions"]}
    assert fraud_tx_ids.issubset(tx_ids)


def test_entity_specific_constraints_are_enforced():
    schema = get_template()
    amount = field_for(schema, "transactions", "amount")
    amount["config"]["min"] = -10
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transactions.amount min" in error for error in result["errors"])


def test_foreign_key_relationship_is_locked():
    schema = get_template()
    card_id = field_for(schema, "transactions", "card_id")
    card_id["config"]["foreignKey"] = {"entity": "customers", "field": "customer_id"}
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transactions.card_id must reference cards.card_id" in error for error in result["errors"])


def test_required_field_cannot_be_nullable():
    schema = get_template()
    transaction_id = field_for(schema, "transactions", "transaction_id")
    transaction_id["config"]["nullable"] = True
    transaction_id["config"]["nullRate"] = 0.1
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transactions.transaction_id cannot be both required and nullable" in error for error in result["errors"])


def test_user_required_optional_field_cannot_also_be_nullable():
    schema = get_template()
    risk_score = field_for(schema, "customers", "risk_score")
    risk_score["required"] = True
    risk_score["config"]["nullable"] = True
    risk_score["config"]["nullRate"] = 0.2
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("customers.risk_score cannot be both required and nullable" in error for error in result["errors"])


def test_primary_ids_are_required_unique_and_locked():
    schema = get_template()
    customer_id = field_for(schema, "customers", "customer_id")
    assert customer_id["required"] is True
    assert customer_id["config"]["unique"] is True
    assert customer_id["config"]["lockedUnique"] is True
    customer_id["config"]["unique"] = False
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("customers.customer_id is a primary ID and must be unique" in error for error in result["errors"])


def test_currency_uses_allowed_codes_not_numeric_rules():
    schema = get_template()
    currency = field_for(schema, "transactions", "currency")
    assert currency["config"]["values"] == ["USD", "EUR", "GBP", "CAD", "AUD", "INR"]
    currency["config"]["min"] = 1
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transactions.currency is currency-coded" in error for error in result["errors"])


def test_date_and_cross_field_rules_are_enforced():
    schema = get_template()
    dob = field_for(schema, "customers", "date_of_birth")
    dob["config"]["suggestedMax"] = years_ago(17)
    expiry = field_for(schema, "cards", "expiry_date")
    expiry["config"]["baseField"] = "opened_at"
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("customers.date_of_birth" in error for error in result["errors"])
    assert any("cards.expiry_date must be generated relative to issued_at" in error for error in result["errors"])


def test_card_expiry_date_uses_relative_validity_period():
    schema = get_template()
    expiry = field_for(schema, "cards", "expiry_date")
    assert expiry["config"]["relativeDate"] is True
    assert expiry["config"]["baseField"] == "issued_at"
    assert expiry["config"]["minYears"] == 3
    assert expiry["config"]["maxYears"] == 5
    assert "min" not in expiry["config"]
    assert "max" not in expiry["config"]

    expiry["config"]["minYears"] = 2
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("cards.expiry_date validity period must be between 3 and 5 years" in error for error in result["errors"])


def test_date_of_birth_selected_min_max_must_respect_age_bounds():
    schema = get_template()
    dob = field_for(schema, "customers", "date_of_birth")
    dob["config"]["min"] = years_ago(91)
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("min cannot be earlier than current date minus 90 years" in error for error in result["errors"])

    schema = get_template()
    dob = field_for(schema, "customers", "date_of_birth")
    dob["config"]["max"] = years_ago(17)
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("max cannot be later than current date minus 18 years" in error for error in result["errors"])


def test_failure_reason_conditional_validation_is_enforced():
    schema = get_template()
    failure_reason = field_for(schema, "transactions", "failure_reason")
    assert failure_reason["config"]["nullable"] is True
    failure_reason["config"]["nullable"] = False
    failure_reason["config"].pop("conditional", None)
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transactions.failure_reason must be nullable" in error for error in result["errors"])
    assert any("transactions.failure_reason needs conditional validation" in error for error in result["errors"])


def test_customer_schema_defaults_are_refined():
    schema = get_template()
    assert field_for(schema, "customers", "customer_id")["config"]["unique"] is True
    assert field_for(schema, "customers", "customer_id")["config"]["lockedUnique"] is True
    assert "default" not in field_for(schema, "customers", "full_name")["config"]
    assert field_for(schema, "customers", "full_name")["config"]["allowDefaultFallback"] is False
    assert "min" not in field_for(schema, "customers", "date_of_birth")["config"]
    assert "max" not in field_for(schema, "customers", "date_of_birth")["config"]
    assert field_for(schema, "customers", "date_of_birth")["config"]["suggestedMin"] == years_ago(90)
    assert field_for(schema, "customers", "date_of_birth")["config"]["suggestedMax"] == years_ago(18)
    assert field_for(schema, "customers", "created_at")["config"]["bindToGenerationRange"] is True
    assert field_for(schema, "customers", "email")["config"]["pattern"] == r"^[^@\s]+@synthetic\.bank$"
    assert field_for(schema, "customers", "email")["config"]["allowDefaultFallback"] is False
    assert field_for(schema, "customers", "phone")["config"]["pattern"] == r"^\+1-555-\d{3}-\d{4}$"
    assert field_for(schema, "customers", "phone")["config"]["countryScope"] == "US-only"
    assert field_for(schema, "customers", "phone")["config"]["countryField"] == "country"
    assert field_for(schema, "customers", "phone")["config"]["allowDefaultFallback"] is False
    assert field_for(schema, "customers", "country")["config"]["values"] == ["US"]
    assert field_for(schema, "customers", "country")["config"]["countryScope"] == "US-only"
    assert "small_business" not in field_for(schema, "customers", "customer_segment")["config"]["values"]
    assert field_for(schema, "customers", "income_band")["config"]["distribution"] == "weighted"
    assert field_for(schema, "customers", "risk_score")["config"]["distribution"] == "weighted"
    assert field_for(schema, "customers", "customer_type")["config"]["values"] == ["individual"]


def test_generated_customers_follow_refined_rules():
    settings = {"customers": 250, "transactions": 50, "fraudRate": 0.05, "seed": 24, "startDate": "2025-01-01", "endDate": "2025-03-31"}
    dataset = build_dataset(get_template(), settings)
    customers = dataset["tables"]["customers"]
    today = date.today()
    emails = [row["email"] for row in customers]
    phones = [row["phone"] for row in customers]
    assert len(emails) == len(set(emails))
    assert len(phones) == len(set(phones))
    for row in customers:
        dob = date.fromisoformat(row["date_of_birth"])
        age = (today - dob).days // 365
        created_at = datetime.fromisoformat(row["created_at"]).date()
        assert 18 <= age <= 90
        assert dob <= today
        assert date(2025, 1, 1) <= created_at <= date(2025, 3, 31)
        assert row["email"].endswith("@synthetic.bank")
        assert row["phone"].startswith("+1-555-")
        assert row["country"] == "US"
        assert row["customer_type"] == "individual"
        assert row["customer_segment"] != "small_business"
        assert row["income_band"] in field_for(get_template(), "customers", "income_band")["config"]["values"]
        assert 1 <= row["risk_score"] <= 100


def test_us_only_phone_requires_us_only_customer_country():
    schema = get_template()
    field_for(schema, "customers", "country")["config"]["values"] = ["US", "CA"]
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("customers.country must be explicitly US-only" in error for error in result["errors"])

    schema = get_template()
    field_for(schema, "customers", "phone")["config"]["countryScope"] = "country-aware"
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("customers.phone keeps a US-only regex" in error for error in result["errors"])


def test_rejected_kyc_customers_do_not_get_active_accounts():
    dataset = build_dataset(get_template(), {"customers": 2000, "transactions": 20, "fraudRate": 0.05, "seed": 3})
    customers_by_id = {row["customer_id"]: row for row in dataset["tables"]["customers"]}
    rejected_accounts = [
        account
        for account in dataset["tables"]["accounts"]
        if customers_by_id[account["customer_id"]].get("kyc_status") == "rejected"
    ]
    assert rejected_accounts
    assert all(account["status"] != "active" for account in rejected_accounts)


def test_account_balance_schema_depends_on_overdraft_limit():
    schema = get_template()
    balance = field_for(schema, "accounts", "balance")
    assert balance["config"]["min"] == 0
    assert balance["config"]["minField"] == "overdraft_limit"
    assert balance["config"]["distribution"] == "lognormal"

    balance["config"]["min"] = -5000
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("accounts.balance min must be 0" in error for error in result["errors"])


def test_generated_account_balances_respect_overdraft_limit():
    dataset = build_dataset(get_template(), {"customers": 1000, "transactions": 20, "fraudRate": 0.05, "seed": 12})
    accounts = dataset["tables"]["accounts"]
    assert all(account["balance"] >= -account["overdraft_limit"] for account in accounts)
    assert all(account["balance"] >= 0 for account in accounts if account["overdraft_limit"] == 0)
    assert len({account["balance"] for account in accounts}) > 50


def test_generated_card_expiry_dates_are_three_to_five_years_after_issue():
    dataset = build_dataset(get_template(), {"customers": 200, "transactions": 20, "fraudRate": 0.05, "seed": 19})
    for card in dataset["tables"]["cards"]:
        issued_at = datetime.fromisoformat(card["issued_at"])
        expiry_date = date.fromisoformat(card["expiry_date"])
        min_expiry = issued_at.replace(year=issued_at.year + 3).date()
        max_expiry = issued_at.replace(year=issued_at.year + 5).date()
        assert min_expiry <= expiry_date <= max_expiry


def test_card_limit_schema_rules_are_credit_aware_and_positive():
    schema = get_template()
    credit_limit = field_for(schema, "cards", "credit_limit")
    daily_limit = field_for(schema, "cards", "daily_limit")
    assert credit_limit["config"]["min"] > 0
    assert credit_limit["config"]["max"] > 0
    assert credit_limit["config"]["nullable"] is True
    assert credit_limit["config"]["appliesWhen"] == {"field": "card_type", "equals": "credit"}
    assert daily_limit["config"]["min"] > 0
    assert daily_limit["config"]["max"] > 0
    assert daily_limit["config"]["maxField"] == "credit_limit"

    credit_limit["config"]["min"] = 0
    daily_limit["config"]["maxField"] = None
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("cards.credit_limit min and max must be positive values" in error for error in result["errors"])
    assert any("cards.daily_limit must not exceed credit_limit" in error for error in result["errors"])


def test_generated_card_limits_follow_card_type_rules():
    dataset = build_dataset(get_template(), {"customers": 500, "transactions": 20, "fraudRate": 0.05, "seed": 29})
    cards = dataset["tables"]["cards"]
    assert {card["card_type"] for card in cards} >= {"debit", "credit", "prepaid"}
    for card in cards:
        assert card["daily_limit"] > 0
        if card["card_type"] == "credit":
            assert card["credit_limit"] > 0
            assert card["daily_limit"] <= card["credit_limit"]
        else:
            assert card["credit_limit"] is None


def test_merchant_name_hides_default_fallback():
    schema = get_template()
    assert field_for(schema, "merchants", "merchant_name")["config"]["allowDefaultFallback"] is False


def test_fraud_type_hides_default_fallback():
    schema = get_template()
    assert field_for(schema, "fraud_events", "fraud_type")["config"]["allowDefaultFallback"] is False


def test_fraud_reason_hides_default_fallback():
    schema = get_template()
    assert field_for(schema, "fraud_events", "fraud_reason")["config"]["allowDefaultFallback"] is False


def test_merchant_category_includes_other_option():
    schema = get_template()
    assert "other" in field_for(schema, "merchants", "merchant_category")["config"]["values"]


def test_merchant_size_uses_consistent_machine_safe_values():
    schema = get_template()
    assert field_for(schema, "merchants", "merchant_size")["config"]["values"] == ["small", "mid_market", "enterprise"]


def test_average_ticket_size_defaults_to_lognormal_distribution():
    schema = get_template()
    average_ticket_size = field_for(schema, "merchants", "average_ticket_size")
    assert average_ticket_size["config"]["distribution"] == "lognormal"


def test_transaction_amount_must_be_strictly_positive():
    schema = get_template()
    amount = field_for(schema, "transactions", "amount")
    assert amount["config"]["min"] == 1
    assert amount["config"]["minAllowed"] == 1

    amount["config"]["min"] = 0
    amount["config"]["max"] = 0
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("transactions.amount min must be at least 1" in error for error in result["errors"])
    assert any("transactions.amount max must be at least 1" in error for error in result["errors"])


def test_generated_transaction_amounts_are_strictly_positive():
    dataset = build_dataset(get_template(), {"customers": 100, "transactions": 500, "fraudRate": 0.1, "seed": 41})
    assert all(transaction["amount"] >= 1 for transaction in dataset["tables"]["transactions"])


def test_generated_transaction_times_stay_within_card_validity_and_generation_range():
    settings = {"customers": 150, "transactions": 500, "fraudRate": 0.1, "seed": 43, "startDate": "2025-01-01", "endDate": "2025-06-30"}
    dataset = build_dataset(get_template(), settings)
    cards_by_id = {card["card_id"]: card for card in dataset["tables"]["cards"]}
    generation_start = datetime.fromisoformat(f"{settings['startDate']}T00:00:00")
    generation_end = datetime.fromisoformat(f"{settings['endDate']}T23:59:59.999999")
    for transaction in dataset["tables"]["transactions"]:
        card = cards_by_id[transaction["card_id"]]
        tx_time = datetime.fromisoformat(transaction["transaction_time"])
        issued_at = datetime.fromisoformat(card["issued_at"])
        expiry_end = datetime.combine(date.fromisoformat(card["expiry_date"]), datetime.max.time())
        assert generation_start <= tx_time <= generation_end
        assert issued_at <= tx_time <= expiry_end


def test_detected_at_schema_is_bound_to_transaction_time_and_dataset_end():
    schema = get_template()
    detected_at = field_for(schema, "fraud_events", "detected_at")
    assert detected_at["config"]["afterField"] == "transaction_time"
    assert detected_at["config"]["max"] == "generation_end"
    assert detected_at["config"]["bindToGenerationEnd"] is True

    detected_at["config"]["min"] = "2025-01-01"
    detected_at["config"]["max"] = "2025-02-01"
    result = validate_schema(schema)
    assert not result["valid"]
    assert any("fraud_events.detected_at must not use an arbitrary min date range" in error for error in result["errors"])
    assert any("fraud_events.detected_at must not be later than the dataset end date" in error for error in result["errors"])


def test_generated_detected_at_stays_between_transaction_time_and_dataset_end():
    settings = {"customers": 200, "transactions": 700, "fraudRate": 0.3, "seed": 47, "startDate": "2025-01-01", "endDate": "2025-01-03"}
    dataset = build_dataset(get_template(), settings)
    transactions = {transaction["transaction_id"]: transaction for transaction in dataset["tables"]["transactions"]}
    generation_end = datetime.fromisoformat(f"{settings['endDate']}T23:59:59.999999")
    assert dataset["tables"]["fraud_events"]
    for event in dataset["tables"]["fraud_events"]:
        detected_at = datetime.fromisoformat(event["detected_at"])
        transaction_time = datetime.fromisoformat(transactions[event["transaction_id"]]["transaction_time"])
        assert transaction_time <= detected_at <= generation_end


def test_fraud_reason_uses_scenario_and_transaction_context():
    settings = {
        "customers": 120,
        "transactions": 300,
        "fraudRate": 0.5,
        "seed": 53,
        "fraudScenarios": ["high_value_purchase"],
    }
    dataset = build_dataset(get_template(), settings)
    transactions = {transaction["transaction_id"]: transaction for transaction in dataset["tables"]["transactions"]}
    merchants = {merchant["merchant_id"]: merchant for merchant in dataset["tables"]["merchants"]}
    assert dataset["tables"]["fraud_events"]
    event = dataset["tables"]["fraud_events"][0]
    transaction = transactions[event["transaction_id"]]
    merchant = merchants[transaction["merchant_id"]]
    reason = event["fraud_reason"]
    assert event["fraud_type"] == "high_value_purchase"
    assert "High-value suspicious purchase" in reason
    assert str(transaction["amount"]) in reason
    assert merchant["merchant_category"] in reason
    assert transaction["channel"] in reason


def test_summary_sorts_monthly_volume_and_reports_category_fraud_rates():
    dataset = {
        "tables": {
            "customers": [],
            "accounts": [],
            "cards": [],
            "merchants": [
                {"merchant_id": "m1", "merchant_category": "grocery"},
                {"merchant_id": "m2", "merchant_category": "fuel"},
            ],
            "transactions": [
                {"transaction_id": "t1", "merchant_id": "m1", "transaction_time": "2025-03-01T10:00:00", "amount": 10, "is_fraud": True},
                {"transaction_id": "t2", "merchant_id": "m1", "transaction_time": "2025-01-01T10:00:00", "amount": 20, "is_fraud": False},
                {"transaction_id": "t3", "merchant_id": "m2", "transaction_time": "2025-02-01T10:00:00", "amount": 30, "is_fraud": True},
                {"transaction_id": "t4", "merchant_id": "m2", "transaction_time": "2025-02-02T10:00:00", "amount": 40, "is_fraud": False},
            ],
            "fraud_events": [
                {"fraud_event_id": "f1", "transaction_id": "t1", "fraud_type": "card_testing"},
                {"fraud_event_id": "f2", "transaction_id": "t3", "fraud_type": "account_takeover"},
                {"fraud_event_id": "f3", "transaction_id": "t5", "fraud_type": "card_testing"},
            ],
        }
    }
    summary = summarize(dataset)
    assert list(summary["volumeByMonth"]) == ["2025-01", "2025-02", "2025-03"]
    assert summary["fraudByMonth"] == {"2025-01": 0, "2025-02": 1, "2025-03": 1}
    assert summary["fraudByCategoryStats"]["grocery"] == {"fraudCount": 1, "transactionCount": 2, "fraudRate": 0.5}
    assert summary["fraudByCategoryStats"]["fuel"] == {"fraudCount": 1, "transactionCount": 2, "fraudRate": 0.5}
    assert summary["fraudByScenarioStats"]["card_testing"] == {"fraudCount": 2, "fraudRate": 0.6667}
    assert summary["fraudByScenarioStats"]["account_takeover"] == {"fraudCount": 1, "fraudRate": 0.3333}


def test_selected_scenario_rates_can_weight_fraud_type_generation():
    dataset = build_dataset(
        get_template(),
        {
            "customers": 100,
            "transactions": 200,
            "fraudRate": 0.4,
            "seed": 61,
            "fraudScenarios": ["card_testing", "high_value_purchase"],
            "fraudScenarioRates": {"card_testing": 0, "high_value_purchase": 0.4},
        },
    )
    fraud_types = {event["fraud_type"] for event in dataset["tables"]["fraud_events"]}
    assert fraud_types == {"high_value_purchase"}


def test_fraud_rate_setting_matches_actual_fraud_row_rate():
    dataset = build_dataset(get_template(), {"customers": 300, "transactions": 3000, "fraudRate": 0.08, "seed": 71})
    txs = dataset["tables"]["transactions"]
    actual_rate = sum(1 for tx in txs if tx["is_fraud"]) / len(txs)
    assert abs(actual_rate - 0.08) < 0.01
    assert len(dataset["tables"]["fraud_events"]) == sum(1 for tx in txs if tx["is_fraud"])


def test_card_issued_at_can_fall_within_generation_window():
    settings = {"customers": 300, "transactions": 50, "fraudRate": 0.05, "seed": 81, "startDate": "2025-01-01", "endDate": "2025-12-31"}
    dataset = build_dataset(get_template(), settings)
    generation_start = datetime.fromisoformat("2025-01-01T00:00:00")
    cards = dataset["tables"]["cards"]
    assert any(datetime.fromisoformat(card["issued_at"]) >= generation_start for card in cards)


def test_account_opened_at_on_or_after_customer_created_at():
    dataset = build_dataset(get_template(), {"customers": 300, "transactions": 50, "fraudRate": 0.05, "seed": 82})
    customers_by_id = {row["customer_id"]: row for row in dataset["tables"]["customers"]}
    for account in dataset["tables"]["accounts"]:
        opened_at = datetime.fromisoformat(account["opened_at"])
        created_at = datetime.fromisoformat(customers_by_id[account["customer_id"]]["created_at"])
        assert opened_at >= created_at


def test_card_issued_at_on_or_after_account_opened_at():
    dataset = build_dataset(get_template(), {"customers": 300, "transactions": 50, "fraudRate": 0.05, "seed": 83})
    accounts_by_id = {row["account_id"]: row for row in dataset["tables"]["accounts"]}
    for card in dataset["tables"]["cards"]:
        issued_at = datetime.fromisoformat(card["issued_at"])
        opened_at = datetime.fromisoformat(accounts_by_id[card["account_id"]]["opened_at"])
        assert issued_at >= opened_at


def test_balance_and_credit_limit_correlate_with_income_band():
    dataset = build_dataset(get_template(), {"customers": 800, "transactions": 50, "fraudRate": 0.05, "seed": 84})
    customers_by_id = {row["customer_id"]: row for row in dataset["tables"]["customers"]}
    accounts_by_id = {row["account_id"]: row for row in dataset["tables"]["accounts"]}

    def balances_for(income_band):
        return [
            row["balance"]
            for row in dataset["tables"]["accounts"]
            if customers_by_id[row["customer_id"]]["income_band"] == income_band
        ]

    low_balances = balances_for("under_25k")
    high_balances = balances_for("250k_plus")
    assert low_balances and high_balances
    assert sum(high_balances) / len(high_balances) > sum(low_balances) / len(low_balances)

    def credit_limits_for(income_band):
        return [
            row["credit_limit"]
            for row in dataset["tables"]["cards"]
            if row["credit_limit"] is not None
            and customers_by_id[accounts_by_id[row["account_id"]]["customer_id"]]["income_band"] == income_band
        ]

    low_limits = credit_limits_for("under_25k")
    high_limits = credit_limits_for("250k_plus")
    assert low_limits and high_limits
    assert sum(high_limits) / len(high_limits) > sum(low_limits) / len(low_limits)


def test_occupation_skews_with_age():
    dataset = build_dataset(get_template(), {"customers": 1000, "transactions": 20, "fraudRate": 0.05, "seed": 85})
    today = date.today()

    def ages_for(occupation):
        return [
            (today - date.fromisoformat(row["date_of_birth"])).days / 365
            for row in dataset["tables"]["customers"]
            if row["occupation"] == occupation
        ]

    retired_ages = ages_for("retired")
    student_ages = ages_for("student")
    assert retired_ages and student_ages
    assert sum(retired_ages) / len(retired_ages) > sum(student_ages) / len(student_ages)


def test_card_testing_produces_clustered_low_value_burst():
    dataset = build_dataset(
        get_template(),
        {"customers": 150, "transactions": 600, "fraudRate": 0.3, "seed": 86, "fraudScenarios": ["card_testing"]},
    )
    quality = quality_report(dataset)
    assert quality["failed"] == 0
    by_card: dict[str, list[datetime]] = {}
    tx_by_id = {tx["transaction_id"]: tx for tx in dataset["tables"]["transactions"]}
    for event in dataset["tables"]["fraud_events"]:
        tx = tx_by_id[event["transaction_id"]]
        assert tx["amount"] <= 8
        by_card.setdefault(tx["card_id"], []).append(datetime.fromisoformat(tx["transaction_time"]))
    found_tight_cluster = False
    for times in by_card.values():
        times.sort()
        cluster = [times[0]]
        for current in times[1:]:
            if (current - cluster[-1]).total_seconds() <= 600:
                cluster.append(current)
            else:
                if len(cluster) >= 3:
                    found_tight_cluster = True
                cluster = [current]
        if len(cluster) >= 3:
            found_tight_cluster = True
    assert found_tight_cluster


def test_rapid_transaction_burst_has_varied_merchants_and_amounts():
    dataset = build_dataset(
        get_template(),
        {"customers": 150, "transactions": 600, "fraudRate": 0.3, "seed": 87, "fraudScenarios": ["rapid_transaction_burst"]},
    )
    tx_by_id = {tx["transaction_id"]: tx for tx in dataset["tables"]["transactions"]}
    by_card: dict[str, list[dict]] = {}
    for event in dataset["tables"]["fraud_events"]:
        tx = tx_by_id[event["transaction_id"]]
        by_card.setdefault(tx["card_id"], []).append(tx)
    burst_cards = [rows for rows in by_card.values() if len(rows) >= 3]
    assert burst_cards
    found_variety = False
    for rows in burst_cards:
        merchant_ids = {row["merchant_id"] for row in rows}
        amounts = [row["amount"] for row in rows]
        if len(merchant_ids) > 1 and (max(amounts) - min(amounts)) > 1:
            found_variety = True
    assert found_variety


def test_impossible_travel_violates_speed_threshold():
    dataset = build_dataset(
        get_template(),
        {"customers": 150, "transactions": 600, "fraudRate": 0.3, "seed": 88, "fraudScenarios": ["impossible_travel"]},
    )
    tx_by_id = {tx["transaction_id"]: tx for tx in dataset["tables"]["transactions"]}
    by_card: dict[str, list[dict]] = {}
    for tx in dataset["tables"]["transactions"]:
        by_card.setdefault(tx["card_id"], []).append(tx)

    fraud_events = [event for event in dataset["tables"]["fraud_events"] if event["fraud_type"] == "impossible_travel"]
    assert fraud_events
    violated_speed_limit = False
    for event in fraud_events:
        tx = tx_by_id[event["transaction_id"]]
        tx_time = datetime.fromisoformat(tx["transaction_time"])
        others = [
            other
            for other in by_card[tx["card_id"]]
            if other["transaction_id"] != tx["transaction_id"]
        ]
        if not others:
            continue
        nearest = min(others, key=lambda other: abs(datetime.fromisoformat(other["transaction_time"]) - tx_time))
        gap_hours = max(abs((datetime.fromisoformat(nearest["transaction_time"]) - tx_time).total_seconds()), 1) / 3600
        distance_km = haversine_km(tx["latitude"], tx["longitude"], nearest["latitude"], nearest["longitude"])
        if distance_km / gap_hours > 500:
            violated_speed_limit = True
    assert violated_speed_limit


def test_account_takeover_uses_unseen_device_for_card():
    dataset = build_dataset(
        get_template(),
        {"customers": 150, "transactions": 600, "fraudRate": 0.3, "seed": 89, "fraudScenarios": ["account_takeover"]},
    )
    tx_by_id = {tx["transaction_id"]: tx for tx in dataset["tables"]["transactions"]}
    by_card: dict[str, list[dict]] = {}
    for tx in dataset["tables"]["transactions"]:
        by_card.setdefault(tx["card_id"], []).append(tx)

    fraud_events = [event for event in dataset["tables"]["fraud_events"] if event["fraud_type"] == "account_takeover"]
    assert fraud_events
    for event in fraud_events:
        tx = tx_by_id[event["transaction_id"]]
        known_devices = {other["device_id"] for other in by_card[tx["card_id"]] if not other["is_fraud"]}
        known_ips = {other["ip_address"] for other in by_card[tx["card_id"]] if not other["is_fraud"]}
        assert tx["device_id"] not in known_devices
        assert tx["ip_address"] not in known_ips


def test_merchant_category_anomaly_deviates_from_card_dominant_category():
    dataset = build_dataset(
        get_template(),
        {"customers": 200, "transactions": 800, "fraudRate": 0.3, "seed": 90, "fraudScenarios": ["merchant_category_anomaly"]},
    )
    tx_by_id = {tx["transaction_id"]: tx for tx in dataset["tables"]["transactions"]}
    merchants_by_id = {m["merchant_id"]: m for m in dataset["tables"]["merchants"]}
    by_card: dict[str, list[dict]] = {}
    for tx in dataset["tables"]["transactions"]:
        by_card.setdefault(tx["card_id"], []).append(tx)

    fraud_events = [event for event in dataset["tables"]["fraud_events"] if event["fraud_type"] == "merchant_category_anomaly"]
    assert fraud_events
    checked = 0
    deviated = 0
    for event in fraud_events:
        tx = tx_by_id[event["transaction_id"]]
        others = [other for other in by_card[tx["card_id"]] if other["transaction_id"] != tx["transaction_id"]]
        if len(others) < 3:
            continue
        category_counts: dict[str, int] = {}
        for other in others:
            category = merchants_by_id[other["merchant_id"]]["merchant_category"]
            category_counts[category] = category_counts.get(category, 0) + 1
        dominant_category = max(category_counts, key=category_counts.get)
        anomaly_category = merchants_by_id[tx["merchant_id"]]["merchant_category"]
        checked += 1
        if anomaly_category != dominant_category:
            deviated += 1
    assert checked > 0
    assert deviated / checked > 0.7


def test_high_value_purchase_exceeds_card_typical_spend():
    dataset = build_dataset(
        get_template(),
        {"customers": 150, "transactions": 600, "fraudRate": 0.3, "seed": 91, "fraudScenarios": ["high_value_purchase"]},
    )
    tx_by_id = {tx["transaction_id"]: tx for tx in dataset["tables"]["transactions"]}
    by_card: dict[str, list[dict]] = {}
    for tx in dataset["tables"]["transactions"]:
        by_card.setdefault(tx["card_id"], []).append(tx)

    fraud_events = [event for event in dataset["tables"]["fraud_events"] if event["fraud_type"] == "high_value_purchase"]
    assert fraud_events
    checked = 0
    for event in fraud_events:
        tx = tx_by_id[event["transaction_id"]]
        other_amounts = sorted(
            other["amount"] for other in by_card[tx["card_id"]] if not other["is_fraud"]
        )
        if not other_amounts:
            continue
        median = other_amounts[len(other_amounts) // 2]
        assert tx["amount"] >= 2 * median
        checked += 1
    assert checked > 0


def test_non_fraud_amount_correlates_with_merchant_average_ticket_size():
    dataset = build_dataset(get_template(), {"customers": 300, "transactions": 4000, "fraudRate": 0, "seed": 92})
    merchants = dataset["tables"]["merchants"]
    merchants_by_id = {m["merchant_id"]: m for m in merchants}
    amounts_by_merchant: dict[str, list[float]] = {}
    for tx in dataset["tables"]["transactions"]:
        amounts_by_merchant.setdefault(tx["merchant_id"], []).append(tx["amount"])

    ticket_sizes = sorted(m["average_ticket_size"] for m in merchants)
    median_ticket = ticket_sizes[len(ticket_sizes) // 2]
    high_ticket_amounts = []
    low_ticket_amounts = []
    for merchant in merchants:
        amounts = amounts_by_merchant.get(merchant["merchant_id"], [])
        if not amounts:
            continue
        if merchant["average_ticket_size"] >= median_ticket:
            high_ticket_amounts.extend(amounts)
        else:
            low_ticket_amounts.extend(amounts)
    assert high_ticket_amounts and low_ticket_amounts
    assert sum(high_ticket_amounts) / len(high_ticket_amounts) > sum(low_ticket_amounts) / len(low_ticket_amounts)


def _minimal_quality_dataset():
    return {
        "tables": {
            "customers": [{"customer_id": "c1", "email": "a@synthetic.bank", "created_at": "2025-01-05T00:00:00"}],
            "accounts": [{"account_id": "a1", "customer_id": "c1", "opened_at": "2025-01-10T00:00:00"}],
            "cards": [{"card_id": "card1", "account_id": "a1", "issued_at": "2025-01-15T00:00:00"}],
            "merchants": [{"merchant_id": "m1"}],
            "transactions": [
                {
                    "transaction_id": "t1",
                    "card_id": "card1",
                    "merchant_id": "m1",
                    "is_fraud": False,
                    "transaction_time": "2025-01-20T00:00:00",
                }
            ],
            "fraud_events": [],
        }
    }


def test_quality_report_flags_account_opened_before_customer_created():
    dataset = _minimal_quality_dataset()
    dataset["tables"]["accounts"][0]["opened_at"] = "2025-01-01T00:00:00"
    report = quality_report(dataset)
    check = next(item for item in report["checks"] if item["name"] == "Account opened after customer onboarding")
    assert check["passed"] is False


def test_quality_report_flags_card_issued_before_account_opened():
    dataset = _minimal_quality_dataset()
    dataset["tables"]["cards"][0]["issued_at"] = "2025-01-01T00:00:00"
    report = quality_report(dataset)
    check = next(item for item in report["checks"] if item["name"] == "Card issued within account lifetime")
    assert check["passed"] is False


def test_quality_report_card_testing_burst_clustering_check():
    dataset = _minimal_quality_dataset()
    dataset["tables"]["transactions"].append(
        {
            "transaction_id": "t2",
            "card_id": "card1",
            "merchant_id": "m1",
            "is_fraud": True,
            "transaction_time": "2025-01-20T00:01:00",
        }
    )
    dataset["tables"]["transactions"].append(
        {
            "transaction_id": "t3",
            "card_id": "card1",
            "merchant_id": "m1",
            "is_fraud": True,
            "transaction_time": "2025-01-20T05:00:00",
        }
    )
    dataset["tables"]["fraud_events"] = [
        {"fraud_event_id": "f1", "transaction_id": "t2", "fraud_type": "card_testing"},
        {"fraud_event_id": "f2", "transaction_id": "t3", "fraud_type": "card_testing"},
    ]
    report = quality_report(dataset)
    check = next(item for item in report["checks"] if item["name"] == "Card-testing bursts are temporally clustered")
    assert check["passed"] is False
