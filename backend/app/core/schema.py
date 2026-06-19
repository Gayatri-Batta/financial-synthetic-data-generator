from __future__ import annotations

from copy import deepcopy
from datetime import date
from typing import Any


SUPPORTED_FIELD_TYPES = {
    "string",
    "integer",
    "float",
    "boolean",
    "date",
    "datetime",
    "categorical",
    "currency",
    "location",
    "email",
    "phone",
    "uuid",
}
SUPPORTED_DISTRIBUTIONS = {"uniform", "normal", "lognormal", "weighted"}
PRIMARY_ID_FIELDS = {
    ("customers", "customer_id"),
    ("accounts", "account_id"),
    ("cards", "card_id"),
    ("merchants", "merchant_id"),
    ("transactions", "transaction_id"),
    ("fraud_events", "fraud_event_id"),
}
CURRENCY_CODES = ["USD", "EUR", "GBP", "CAD", "AUD", "INR"]
CUSTOMER_OCCUPATIONS = [
    "software_engineer",
    "data_analyst",
    "teacher",
    "registered_nurse",
    "accountant",
    "sales_manager",
    "consultant",
    "small_business_owner",
    "operations_manager",
    "driver",
    "designer",
    "retired",
    "student",
    "unemployed",
]
INCOME_BANDS = ["under_25k", "25k_49k", "50k_74k", "75k_99k", "100k_149k", "150k_249k", "250k_plus"]
KYC_STATUSES = ["verified", "pending_review", "manual_review", "rejected"]
CUSTOMER_TYPES = ["individual"]
CUSTOMER_SEGMENTS = ["mass_market", "affluent", "premium", "private_client"]
PREFERRED_CHANNELS = ["mobile", "web", "branch", "phone"]

ENTITY_ORDER = [
    "customers",
    "accounts",
    "cards",
    "merchants",
    "transactions",
    "fraud_events",
]
FOREIGN_KEY_RULES = {
    ("accounts", "customer_id"): ("customers", "customer_id"),
    ("cards", "account_id"): ("accounts", "account_id"),
    ("transactions", "card_id"): ("cards", "card_id"),
    ("transactions", "merchant_id"): ("merchants", "merchant_id"),
    ("fraud_events", "transaction_id"): ("transactions", "transaction_id"),
}
ENTITY_FIELD_RULES = {
    ("customers", "risk_score"): {"min": 1, "max": 100},
    ("customers", "date_of_birth"): {"minAge": 18, "maxAge": 90, "noFuture": True},
    ("accounts", "balance"): {"min": 0, "max": 100000},
    ("accounts", "overdraft_limit"): {"min": 0},
    ("accounts", "interest_rate"): {"min": 0, "max": 25},
    ("cards", "credit_limit"): {"min": 0.01},
    ("cards", "daily_limit"): {"min": 0.01},
    ("merchants", "average_ticket_size"): {"min": 0},
    ("transactions", "amount"): {"min": 1},
    ("transactions", "latitude"): {"min": -90, "max": 90},
    ("transactions", "longitude"): {"min": -180, "max": 180},
    ("fraud_events", "confidence_score"): {"min": 0, "max": 1},
}
DATE_ORDER_RULES = [
    ("customers", "date_of_birth", "created_at"),
    ("accounts", "opened_at", None),
    ("cards", "issued_at", "expiry_date"),
    ("transactions", "transaction_time", None),
    ("fraud_events", "detected_at", None),
]


def years_ago(years: int) -> str:
    today = date.today()
    try:
        return today.replace(year=today.year - years).isoformat()
    except ValueError:
        return today.replace(year=today.year - years, day=28).isoformat()


FIELD_DEFAULTS: dict[tuple[str, str], dict[str, Any]] = {
    ("customers", "full_name"): {"allowDefaultFallback": False},
    ("customers", "address"): {"allowDefaultFallback": False},
    ("customers", "city"): {"allowDefaultFallback": False},
    ("customers", "state"): {"allowDefaultFallback": False},
    ("customers", "country"): {"allowDefaultFallback": False, "values": ["US"], "countryScope": "US-only"},
    ("customers", "email"): {"unique": True, "pattern": r"^[^@\s]+@synthetic\.bank$", "allowDefaultFallback": False},
    ("customers", "phone"): {"unique": True, "pattern": r"^\+1-555-\d{3}-\d{4}$", "countryScope": "US-only", "countryField": "country", "allowDefaultFallback": False},
    ("customers", "date_of_birth"): {"noFuture": True, "allowDefaultFallback": False},
    ("customers", "created_at"): {"min": "generation_start", "max": "generation_end", "bindToGenerationRange": True, "allowDefaultFallback": False},
    ("customers", "occupation"): {"values": CUSTOMER_OCCUPATIONS},
    ("customers", "income_band"): {"values": INCOME_BANDS, "distribution": "weighted"},
    ("customers", "risk_score"): {"distribution": "weighted"},
    ("customers", "kyc_status"): {"values": KYC_STATUSES},
    ("customers", "customer_type"): {"values": CUSTOMER_TYPES},
    ("customers", "customer_segment"): {"values": CUSTOMER_SEGMENTS},
    ("customers", "preferred_channel"): {"values": PREFERRED_CHANNELS},
    ("accounts", "currency"): {"values": CURRENCY_CODES},
    ("accounts", "opened_at"): {"min": "generation_start", "max": "generation_end"},
    ("accounts", "balance"): {"min": 0, "max": 100000, "distribution": "lognormal", "minField": "overdraft_limit", "conditional": "Minimum is 0 without overdraft; when overdraft_limit is enabled, minimum is -overdraft_limit."},
    ("accounts", "branch_code"): {"pattern": r"^BR-\d{4}$"},
    ("cards", "issued_at"): {"min": "generation_start", "max": "generation_end"},
    ("cards", "expiry_date"): {
        "relativeDate": True,
        "baseField": "issued_at",
        "minYears": 3,
        "maxYears": 5,
        "conditional": "Generated from issued_at using a validity period between 3 and 5 years.",
    },
    ("cards", "credit_limit"): {
        "min": 500,
        "max": 30000,
        "distribution": "normal",
        "nullable": True,
        "nullRate": 0,
        "appliesWhen": {"field": "card_type", "equals": "credit"},
        "conditional": "Only populated for card_type=credit; debit and prepaid cards use null.",
    },
    ("cards", "daily_limit"): {"min": 100, "max": 10000, "distribution": "normal", "maxField": "credit_limit"},
    ("merchants", "merchant_name"): {"allowDefaultFallback": False},
    ("merchants", "average_ticket_size"): {"min": 1, "max": 1000, "distribution": "lognormal"},
    ("transactions", "transaction_time"): {"min": "generation_start", "max": "generation_end"},
    ("transactions", "amount"): {"min": 1, "max": 5000, "minAllowed": 1, "distribution": "lognormal"},
    ("transactions", "currency"): {"values": CURRENCY_CODES},
    ("transactions", "is_fraud"): {"systemControlled": True},
    ("transactions", "device_id"): {"pattern": r"^dev_[a-f0-9]{12}$"},
    ("transactions", "ip_address"): {"pattern": r"^\d{1,3}(\.\d{1,3}){3}$"},
    ("transactions", "authorization_code"): {"pattern": r"^[A-F0-9]{8}$"},
    ("transactions", "failure_reason"): {"nullable": True, "nullRate": 0.8, "conditional": "Required only when status is failed; otherwise null."},
    ("fraud_events", "transaction_id"): {"conditional": "Must reference a transaction where is_fraud is true."},
    ("fraud_events", "fraud_type"): {"allowDefaultFallback": False},
    ("fraud_events", "fraud_reason"): {"allowDefaultFallback": False},
    ("fraud_events", "detected_at"): {
        "afterField": "transaction_time",
        "max": "generation_end",
        "bindToGenerationEnd": True,
        "conditional": "Detected timestamp must be on or after transaction_time and no later than the dataset end date.",
    },
    ("fraud_events", "confidence_score"): {"min": 0, "max": 1, "distribution": "uniform"},
    ("fraud_events", "analyst_note"): {"nullable": True, "nullRate": 0.35},
}


def field(
    name: str,
    field_type: str,
    required: bool,
    description: str,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "type": field_type,
        "required": required,
        "enabled": True,
        "description": description,
        "config": config or {},
        "source": "template",
    }


BANKING_FRAUD_TEMPLATE: dict[str, Any] = {
    "domain": "banking-fraud",
    "entities": {
        "customers": {
            "label": "Customers",
            "fields": [
                field("customer_id", "uuid", True, "Stable synthetic customer identifier"),
                field("full_name", "string", True, "Synthetic customer full name"),
                field("date_of_birth", "date", True, "Synthetic birth date"),
                field("email", "email", True, "Synthetic email address"),
                field("phone", "phone", True, "Synthetic phone number"),
                field("address", "string", True, "Synthetic street address"),
                field("city", "string", True, "Customer city"),
                field("state", "string", True, "Customer state or region"),
                field("country", "string", True, "Customer country"),
                field("created_at", "datetime", True, "Customer onboarding timestamp"),
                field("occupation", "categorical", False, "Customer occupation", {"values": CUSTOMER_OCCUPATIONS}),
                field("income_band", "categorical", False, "Annual income range", {"values": INCOME_BANDS, "distribution": "weighted"}),
                field("risk_score", "integer", False, "Internal customer risk score", {"min": 1, "max": 100, "distribution": "weighted"}),
                field("kyc_status", "categorical", False, "KYC verification status", {"values": KYC_STATUSES}),
                field("customer_type", "categorical", False, "Customer legal type", {"values": CUSTOMER_TYPES}),
                field("customer_segment", "categorical", False, "Individual banking segment", {"values": CUSTOMER_SEGMENTS}),
                field("preferred_channel", "categorical", False, "Preferred service channel", {"values": PREFERRED_CHANNELS}),
            ],
        },
        "accounts": {
            "label": "Accounts",
            "fields": [
                field("account_id", "uuid", True, "Synthetic account identifier"),
                field("customer_id", "uuid", True, "Owner customer identifier"),
                field("account_type", "categorical", True, "Account product type", {"values": ["checking", "savings", "credit"]}),
                field("currency", "currency", True, "Account currency"),
                field("opened_at", "datetime", True, "Account open timestamp"),
                field("status", "categorical", True, "Account status", {"values": ["active", "frozen", "closed"]}),
                field(
                    "balance",
                    "float",
                    False,
                    "Synthetic current balance",
                    {
                        "min": 0,
                        "max": 100000,
                        "distribution": "lognormal",
                        "minField": "overdraft_limit",
                        "conditional": "Minimum is 0 without overdraft; when overdraft_limit is enabled, minimum is -overdraft_limit.",
                    },
                ),
                field("branch_code", "string", False, "Synthetic branch code"),
                field("overdraft_limit", "float", False, "Allowed overdraft limit", {"min": 0, "max": 5000}),
                field("interest_rate", "float", False, "Interest rate percentage", {"min": 0, "max": 8}),
                field("account_tier", "categorical", False, "Account service tier", {"values": ["standard", "gold", "platinum"]}),
            ],
        },
        "cards": {
            "label": "Cards",
            "fields": [
                field("card_id", "uuid", True, "Synthetic card identifier"),
                field("account_id", "uuid", True, "Linked account identifier"),
                field("card_type", "categorical", True, "Card type", {"values": ["debit", "credit", "prepaid"]}),
                field("issued_at", "datetime", True, "Card issue timestamp"),
                field("expiry_date", "date", True, "Card expiry date"),
                field("status", "categorical", True, "Card status", {"values": ["active", "blocked", "frozen", "expired", "cancelled"]}),
                field("card_network", "categorical", False, "Card network", {"values": ["visa", "mastercard", "amex", "discover"]}),
                field("credit_limit", "float", False, "Credit limit for credit cards", {"min": 500, "max": 30000}),
                field("daily_limit", "float", False, "Daily spending limit", {"min": 100, "max": 10000}),
                field("is_contactless_enabled", "boolean", False, "Contactless payment flag"),
            ],
        },
        "merchants": {
            "label": "Merchants",
            "fields": [
                field("merchant_id", "uuid", True, "Synthetic merchant identifier"),
                field("merchant_name", "string", True, "Synthetic merchant name"),
                field("merchant_category", "categorical", True, "Merchant category code group", {"values": ["grocery", "fuel", "travel", "electronics", "restaurant", "gaming", "luxury", "pharmacy", "utilities", "other"]}),
                field("country", "string", True, "Merchant country"),
                field("city", "string", True, "Merchant city"),
                field("risk_level", "categorical", False, "Merchant risk level", {"values": ["low", "medium", "high"]}),
                field("online_only", "boolean", False, "Online-only merchant flag"),
                field("merchant_size", "categorical", False, "Merchant size", {"values": ["small", "mid_market", "enterprise"]}),
                field("average_ticket_size", "float", False, "Expected transaction amount", {"min": 1, "max": 1000, "distribution": "lognormal"}),
            ],
        },
        "transactions": {
            "label": "Transactions",
            "fields": [
                field("transaction_id", "uuid", True, "Synthetic transaction identifier"),
                field("card_id", "uuid", True, "Linked card identifier"),
                field("merchant_id", "uuid", True, "Linked merchant identifier"),
                field("transaction_time", "datetime", True, "Transaction timestamp"),
                field("amount", "float", True, "Transaction amount", {"min": 1, "max": 5000}),
                field("currency", "currency", True, "Transaction currency"),
                field("status", "categorical", True, "Transaction status", {"values": ["completed", "pending", "failed", "reversed"]}),
                field("is_fraud", "boolean", True, "Fraud label"),
                field("channel", "categorical", False, "Transaction channel", {"values": ["pos", "ecommerce", "atm", "mobile_wallet"]}),
                field("payment_method", "categorical", False, "Payment method", {"values": ["chip", "tap", "swipe", "manual_entry", "tokenized"]}),
                field("device_id", "string", False, "Synthetic device identifier"),
                field("ip_address", "string", False, "Synthetic IP address"),
                field("latitude", "float", False, "Synthetic latitude", {"min": -90, "max": 90}),
                field("longitude", "float", False, "Synthetic longitude", {"min": -180, "max": 180}),
                field("authorization_code", "string", False, "Synthetic authorization code"),
                field("failure_reason", "categorical", False, "Failure reason when applicable", {"values": ["insufficient_funds", "card_blocked", "limit_exceeded", "suspected_fraud", "network_error", None]}),
            ],
        },
        "fraud_events": {
            "label": "Fraud Events",
            "fields": [
                field("fraud_event_id", "uuid", True, "Synthetic fraud event identifier"),
                field("transaction_id", "uuid", True, "Linked fraudulent transaction identifier"),
                field("fraud_type", "categorical", True, "Fraud scenario label", {"values": ["card_testing", "account_takeover", "impossible_travel", "high_value_purchase", "merchant_category_anomaly", "rapid_transaction_burst"]}),
                field("fraud_reason", "string", True, "Human-readable fraud reason"),
                field("detected_at", "datetime", True, "Detection timestamp"),
                field("analyst_note", "string", False, "Synthetic analyst note"),
                field("severity", "categorical", False, "Case severity", {"values": ["low", "medium", "high", "critical"]}),
                field("confidence_score", "float", False, "Fraud confidence score", {"min": 0.5, "max": 1.0}),
                field("case_status", "categorical", False, "Case workflow status", {"values": ["open", "triaged", "confirmed", "false_positive", "closed"]}),
            ],
        },
    },
}


def apply_constraint_defaults(schema: dict[str, Any]) -> dict[str, Any]:
    for entity, entity_config in schema["entities"].items():
        for item in entity_config["fields"]:
            name = item["name"]
            config = item.setdefault("config", {})
            if item.get("required"):
                config.setdefault("nullable", False)
                config.setdefault("nullRate", 0)
                config.setdefault("lockedRequired", True)
            if (entity, name) in PRIMARY_ID_FIELDS:
                config.update({"unique": True, "lockedUnique": True, "lockedRequired": True, "nullable": False, "nullRate": 0})
            if (entity, name) in FOREIGN_KEY_RULES:
                fk_entity, fk_field = FOREIGN_KEY_RULES[(entity, name)]
                config.update({"foreignKey": {"entity": fk_entity, "field": fk_field}, "unique": False, "nullable": False, "nullRate": 0, "lockedRequired": True})
            if item["type"] == "currency":
                config.setdefault("values", CURRENCY_CODES)
            if item["type"] in {"integer", "float"}:
                config.setdefault("distribution", "uniform")
            for key, value in FIELD_DEFAULTS.get((entity, name), {}).items():
                config.setdefault(key, value)
            if (entity, name) == ("customers", "date_of_birth"):
                config.setdefault("suggestedMin", years_ago(90))
                config.setdefault("suggestedMax", years_ago(18))
    return schema


def get_template() -> dict[str, Any]:
    return apply_constraint_defaults(deepcopy(BANKING_FRAUD_TEMPLATE))


def enabled_fields(schema: dict[str, Any], entity: str) -> list[dict[str, Any]]:
    return [
        item
        for item in schema["entities"][entity]["fields"]
        if item.get("enabled", True) or item.get("required", False)
    ]


def validate_schema(schema: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    template = get_template()

    if schema.get("domain") != "banking-fraud":
        errors.append("Only the banking-fraud domain is supported in v1.")

    for entity in ENTITY_ORDER:
        if entity not in schema.get("entities", {}):
            errors.append(f"Missing entity: {entity}")
            continue

        fields = schema["entities"][entity].get("fields", [])
        names = [item.get("name") for item in fields]
        if len(names) != len(set(names)):
            errors.append(f"{entity} has duplicate field names.")

        template_required = {
            item["name"]
            for item in template["entities"][entity]["fields"]
            if item["required"]
        }
        template_by_name = {
            item["name"]: item
            for item in template["entities"][entity]["fields"]
        }
        provided = {item.get("name"): item for item in fields}
        for required_name in template_required:
            item = provided.get(required_name)
            if not item:
                errors.append(f"{entity}.{required_name} is required and cannot be removed.")
            elif not item.get("enabled", True):
                errors.append(f"{entity}.{required_name} is required and cannot be disabled.")
            elif item.get("required") is not True:
                errors.append(f"{entity}.{required_name} required status is locked.")

        for item in fields:
            name = item.get("name", "")
            field_type = item.get("type")
            config = item.get("config", {})
            template_item = template_by_name.get(name)
            if not name.replace("_", "").isalnum():
                errors.append(f"{entity}.{name} must use only letters, numbers, and underscores.")
            if template_item and template_item["required"]:
                if field_type != template_item["type"]:
                    errors.append(f"{entity}.{name} type is locked as {template_item['type']}.")
            if field_type not in SUPPORTED_FIELD_TYPES:
                errors.append(f"{entity}.{name} has unsupported type: {field_type}.")
            null_rate = config.get("nullRate", config.get("null_rate", 0))
            nullable = bool(config.get("nullable", null_rate > 0))
            if (entity, name) in PRIMARY_ID_FIELDS:
                if config.get("unique") is not True:
                    errors.append(f"{entity}.{name} is a primary ID and must be unique.")
                if item.get("required") is not True or config.get("lockedRequired") is not True:
                    errors.append(f"{entity}.{name} required status is locked.")
                if config.get("lockedUnique") is not True:
                    errors.append(f"{entity}.{name} unique status is locked.")
            if (entity, name) in FOREIGN_KEY_RULES and config.get("unique"):
                errors.append(f"{entity}.{name} is a foreign key and must not be unique by default.")
            if item.get("required") and (nullable or null_rate):
                errors.append(f"{entity}.{name} cannot be both required and nullable.")
            if not isinstance(null_rate, (int, float)) or not 0 <= null_rate <= 1:
                errors.append(f"{entity}.{name} null rate must be between 0 and 1.")
            if config.get("unique") and field_type == "categorical":
                warnings.append(f"{entity}.{name} is categorical and unique values may be exhausted for large datasets.")
            if field_type in {"categorical", "currency"} and item.get("enabled", True):
                values = config.get("values", [])
                if not isinstance(values, list) or len(values) == 0:
                    errors.append(f"{entity}.{name} allowed values need at least one value.")
                if len(values) != len(set(map(str, values))):
                    errors.append(f"{entity}.{name} allowed values must be unique.")
            if field_type == "currency":
                if set(config.get("values", [])) - set(CURRENCY_CODES):
                    errors.append(f"{entity}.{name} contains unsupported currency codes.")
                if any(key in config for key in ("min", "max", "distribution")):
                    errors.append(f"{entity}.{name} is currency-coded and must not use min, max, or distribution.")
            if field_type in {"integer", "float"}:
                minimum = config.get("min")
                maximum = config.get("max")
                if minimum is not None and maximum is not None and minimum > maximum:
                    errors.append(f"{entity}.{name} min cannot be greater than max.")
                distribution = config.get("distribution")
                if distribution and distribution not in SUPPORTED_DISTRIBUTIONS:
                    errors.append(f"{entity}.{name} has unsupported distribution: {distribution}.")
                rule = ENTITY_FIELD_RULES.get((entity, name))
                if rule:
                    if minimum is not None and "min" in rule and minimum < rule["min"]:
                        errors.append(f"{entity}.{name} min must be at least {rule['min']}.")
                    if maximum is not None and "max" in rule and maximum > rule["max"]:
                        errors.append(f"{entity}.{name} max must be at most {rule['max']}.")
            if field_type in {"date", "datetime"}:
                minimum = config.get("min")
                maximum = config.get("max")
                symbolic = {"generation_start", "generation_end"}
                if minimum and maximum and minimum not in symbolic and maximum not in symbolic and str(minimum) > str(maximum):
                    errors.append(f"{entity}.{name} date min cannot be after date max.")
                if field_type in {"date", "datetime"} and any(key in config for key in ("distribution", "values")):
                    errors.append(f"{entity}.{name} date fields can only use min and max date constraints.")
            if (entity, name) in FOREIGN_KEY_RULES:
                expected_entity, expected_field = FOREIGN_KEY_RULES[(entity, name)]
                foreign_key = config.get("foreignKey") or {"entity": expected_entity, "field": expected_field}
                if foreign_key.get("entity") != expected_entity or foreign_key.get("field") != expected_field:
                    errors.append(f"{entity}.{name} must reference {expected_entity}.{expected_field}.")
            pattern = config.get("pattern")
            if pattern is not None and field_type not in {"string", "email", "phone"}:
                errors.append(f"{entity}.{name} pattern is only valid for string, email, and phone fields.")
            if name == "failure_reason" and entity == "transactions":
                allowed = set(map(str, config.get("values", [])))
                if "suspected_fraud" not in allowed:
                    warnings.append("transactions.failure_reason usually should include suspected_fraud.")
                if not config.get("nullable"):
                    errors.append("transactions.failure_reason must be nullable by default.")
                if not config.get("conditional"):
                    errors.append("transactions.failure_reason needs conditional validation for failed status.")
            if (entity, name) == ("transactions", "is_fraud") and not config.get("systemControlled"):
                errors.append("transactions.is_fraud must be system-controlled.")
            if (entity, name) == ("customers", "email") and config.get("pattern") != r"^[^@\s]+@synthetic\.bank$":
                errors.append("customers.email must validate the synthetic.bank domain.")
            if (entity, name) == ("customers", "phone") and config.get("pattern") != r"^\+1-555-\d{3}-\d{4}$":
                errors.append("customers.phone is explicitly US-only and must use the +1-555 pattern.")
            if (entity, name) == ("customers", "phone"):
                if config.get("countryScope") != "US-only" or config.get("countryField") != "country":
                    errors.append("customers.phone keeps a US-only regex, so it must declare countryScope=US-only and countryField=country.")
            if (entity, name) == ("customers", "country"):
                if config.get("countryScope") != "US-only" or config.get("values") != ["US"]:
                    errors.append("customers.country must be explicitly US-only while phone uses the US-only regex.")
            if (entity, name) == ("customers", "date_of_birth"):
                if not config.get("noFuture"):
                    errors.append("customers.date_of_birth must not allow future dates.")
                if config.get("suggestedMin") != years_ago(90) or config.get("suggestedMax") != years_ago(18):
                    errors.append("customers.date_of_birth must expose dynamic 18-90 age suggestions.")
                if config.get("min") and config.get("max") and str(config["min"]) > str(config["max"]):
                    errors.append("customers.date_of_birth min cannot be after max.")
                if config.get("min") and str(config["min"]) < years_ago(90):
                    errors.append("customers.date_of_birth min cannot be earlier than current date minus 90 years.")
                if config.get("max") and str(config["max"]) > years_ago(18):
                    errors.append("customers.date_of_birth max cannot be later than current date minus 18 years.")
            if (entity, name) == ("customers", "created_at"):
                if config.get("min") != "generation_start" or config.get("max") != "generation_end" or not config.get("bindToGenerationRange"):
                    errors.append("customers.created_at must be automatically bound to the dataset generation date range.")
            customer_allowed_values = {
                "occupation": CUSTOMER_OCCUPATIONS,
                "income_band": INCOME_BANDS,
                "kyc_status": KYC_STATUSES,
                "customer_type": CUSTOMER_TYPES,
                "customer_segment": CUSTOMER_SEGMENTS,
                "preferred_channel": PREFERRED_CHANNELS,
            }
            if entity == "customers" and name in customer_allowed_values:
                if config.get("values") != customer_allowed_values[name]:
                    errors.append(f"customers.{name} must use the approved machine-safe values.")
            if (entity, name) == ("customers", "income_band") and config.get("distribution") != "weighted":
                errors.append("customers.income_band must use weighted distribution.")
            if (entity, name) == ("customers", "risk_score") and config.get("distribution") != "weighted":
                errors.append("customers.risk_score must use weighted distribution.")
            if entity == "customers" and item.get("required") and config.get("lockedRequired") and name not in {"customer_id", "email", "phone"}:
                if config.get("allowDefaultFallback") is not False:
                    errors.append(f"customers.{name} must not expose default fallback controls.")
            if (entity, name) == ("accounts", "balance"):
                if config.get("min") != 0:
                    errors.append("accounts.balance min must be 0 when overdraft is not applied.")
                if config.get("minField") != "overdraft_limit":
                    errors.append("accounts.balance must derive overdraft minimum from overdraft_limit.")
                if config.get("distribution") not in {"lognormal", "weighted"}:
                    errors.append("accounts.balance must use a realistic non-uniform distribution.")
            if (entity, name) == ("cards", "expiry_date"):
                if config.get("relativeDate") is not True or config.get("baseField") != "issued_at":
                    errors.append("cards.expiry_date must be generated relative to issued_at.")
                if config.get("minYears") != 3 or config.get("maxYears") != 5:
                    errors.append("cards.expiry_date validity period must be between 3 and 5 years.")
                if any(key in config for key in ("min", "max")):
                    errors.append("cards.expiry_date must not use absolute min/max dates.")
            if (entity, name) == ("cards", "credit_limit"):
                if config.get("min", 0) <= 0 or config.get("max", 0) <= 0:
                    errors.append("cards.credit_limit min and max must be positive values.")
                if config.get("appliesWhen") != {"field": "card_type", "equals": "credit"}:
                    errors.append("cards.credit_limit controls must apply only when card_type is credit.")
                if not config.get("nullable"):
                    errors.append("cards.credit_limit must be nullable for non-credit cards.")
            if (entity, name) == ("cards", "daily_limit") and config.get("maxField") != "credit_limit":
                errors.append("cards.daily_limit must not exceed credit_limit.")
            if (entity, name) == ("cards", "daily_limit"):
                if config.get("min", 0) <= 0 or config.get("max", 0) <= 0:
                    errors.append("cards.daily_limit min and max must be positive values.")
            if (entity, name) == ("transactions", "amount"):
                if config.get("min", 0) < 1:
                    errors.append("transactions.amount min must be at least 1.")
                if config.get("max", 0) < 1:
                    errors.append("transactions.amount max must be at least 1.")
            if (entity, name) == ("fraud_events", "detected_at"):
                if config.get("afterField") != "transaction_time":
                    errors.append("fraud_events.detected_at must not be earlier than transaction_time.")
                if config.get("max") != "generation_end" or not config.get("bindToGenerationEnd"):
                    errors.append("fraud_events.detected_at must not be later than the dataset end date.")
                if "min" in config:
                    errors.append("fraud_events.detected_at must not use an arbitrary min date range.")

        entity_field_names = {item.get("name") for item in fields if item.get("enabled", True) or item.get("required")}
        for rule_entity, earlier, later in DATE_ORDER_RULES:
            if entity != rule_entity:
                continue
            if earlier not in entity_field_names:
                errors.append(f"{entity}.{earlier} is needed for valid date sequencing.")
            if later and later not in entity_field_names:
                errors.append(f"{entity}.{later} is needed for valid date sequencing.")

        if entity == "transactions":
            status = provided.get("status", {})
            failure_reason = provided.get("failure_reason", {})
            status_values = set(status.get("config", {}).get("values", []))
            if "failed" in status_values and failure_reason and not failure_reason.get("enabled", True):
                warnings.append("transactions.failure_reason is disabled, but status can be failed.")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }
