import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def node_profile(field, context=None):
    script = f"""
      import {{ getConstraintProfile }} from './frontend/src/lib/constraints.js';
      const field = {json.dumps(field)};
      const context = {json.dumps(context or {})};
      console.log(JSON.stringify(getConstraintProfile(field, context)));
    """
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    )
    return json.loads(result.stdout)


def node_validate_settings(settings):
    script = f"""
      import {{ validateGenerationSettings }} from './frontend/src/lib/constraints.js';
      const settings = {json.dumps(settings)};
      console.log(JSON.stringify(validateGenerationSettings(settings)));
    """
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    )
    return json.loads(result.stdout)


def node_toggle_value(draft, value):
    script = f"""
      import {{ toggleAllowedValueDraft }} from './frontend/src/lib/constraints.js';
      console.log(toggleAllowedValueDraft({json.dumps(draft)}, {json.dumps(value)}));
    """
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    )
    return result.stdout.strip()


def test_primary_id_controls_are_locked():
    profile = node_profile({
        "name": "transaction_id",
        "type": "uuid",
        "required": True,
        "source": "template",
        "config": {"unique": True, "lockedUnique": True, "lockedRequired": True},
    })
    assert profile["showUnique"] is True
    assert profile["uniqueLocked"] is True
    assert profile["requiredLocked"] is True
    assert profile["showRange"] is False


def test_currency_shows_allowed_values_only():
    profile = node_profile({
        "name": "currency",
        "type": "currency",
        "required": True,
        "source": "template",
        "config": {"values": ["USD", "EUR"]},
    })
    assert profile["showAllowedValues"] is True
    assert profile["showRange"] is False
    assert profile["showDistribution"] is False


def test_nullable_controls_gate_null_rate():
    profile = node_profile({
        "name": "analyst_note",
        "type": "string",
        "required": False,
        "source": "template",
        "config": {"nullable": False, "nullRate": 0},
    })
    assert profile["showNullable"] is True
    assert profile["showNullRate"] is False


def test_user_required_optional_field_still_shows_nullable_for_switching():
    profile = node_profile({
        "name": "risk_score",
        "type": "integer",
        "required": True,
        "source": "template",
        "config": {"nullable": True, "nullRate": 0.2, "min": 1, "max": 100},
    })
    assert profile["requiredLocked"] is False
    assert profile["showRequired"] is True
    assert profile["showNullable"] is True
    assert profile["nullableEnabled"] is True
    assert profile["showNullRate"] is True


def test_boolean_avoids_range_and_allowed_values():
    profile = node_profile({
        "name": "online_only",
        "type": "boolean",
        "required": False,
        "source": "template",
        "config": {},
    })
    assert profile["showDefault"] is True
    assert profile["showRange"] is False
    assert profile["showAllowedValues"] is False


def test_required_customer_generated_field_hides_default_fallback():
    profile = node_profile({
        "name": "full_name",
        "type": "string",
        "required": True,
        "source": "template",
        "config": {"allowDefaultFallback": False, "lockedRequired": True},
    })
    assert profile["showDefault"] is False
    assert profile["requiredLocked"] is True


def test_generation_range_binding_is_exposed():
    profile = node_profile({
        "name": "created_at",
        "type": "datetime",
        "required": True,
        "source": "template",
        "config": {"min": "generation_start", "max": "generation_end", "bindToGenerationRange": True},
    })
    assert profile["showRange"] is False
    assert profile["showGenerationRangeBinding"] is True


def test_date_of_birth_calendar_uses_90_year_min_and_18_year_max():
    profile = node_profile({
        "name": "date_of_birth",
        "type": "date",
        "required": True,
        "source": "template",
        "config": {"suggestedMin": "1936-06-17", "suggestedMax": "2008-06-17", "noFuture": True},
    })
    assert profile["showRange"] is True
    assert profile["showDateSuggestions"] is True
    assert profile["dateInputBounds"] == {"min": "1936-06-17", "max": "2008-06-17"}


def test_relative_date_rule_hides_absolute_range_controls():
    profile = node_profile({
        "name": "expiry_date",
        "type": "date",
        "required": True,
        "source": "template",
        "config": {"relativeDate": True, "baseField": "issued_at", "minYears": 3, "maxYears": 5},
    })
    assert profile["showRange"] is False
    assert profile["showRelativeDateRule"] is True


def test_credit_limit_controls_only_show_when_credit_card_type_is_allowed():
    field = {
        "name": "credit_limit",
        "type": "float",
        "required": False,
        "source": "template",
        "config": {
            "min": 500,
            "max": 30000,
            "distribution": "normal",
            "appliesWhen": {"field": "card_type", "equals": "credit"},
        },
    }
    profile = node_profile(field, {"entity": "cards", "cardTypeValues": ["debit", "prepaid"]})
    assert profile["showRange"] is False
    assert profile["showDistribution"] is False
    assert profile["showDefault"] is False

    profile = node_profile(field, {"entity": "cards", "cardTypeValues": ["debit", "credit", "prepaid"]})
    assert profile["showRange"] is True
    assert profile["showDistribution"] is True


def test_average_ticket_size_keeps_distribution_choice_available():
    profile = node_profile({
        "name": "average_ticket_size",
        "type": "float",
        "required": False,
        "source": "template",
        "config": {"min": 1, "max": 1000, "distribution": "lognormal"},
    })
    assert profile["showDistribution"] is True


def test_transaction_amount_numeric_inputs_have_minimum_one():
    profile = node_profile({
        "name": "amount",
        "type": "float",
        "required": True,
        "source": "template",
        "config": {"min": 1, "max": 5000, "minAllowed": 1, "distribution": "lognormal"},
    })
    assert profile["showRange"] is True
    assert profile["numberInputBounds"] == {"min": 1}


def test_detected_at_hides_arbitrary_date_range_controls():
    profile = node_profile({
        "name": "detected_at",
        "type": "datetime",
        "required": True,
        "source": "template",
        "config": {"afterField": "transaction_time", "max": "generation_end", "bindToGenerationEnd": True},
    })
    assert profile["showRange"] is False


def test_allowed_value_chips_toggle_multiple_values():
    draft = node_toggle_value("", "software_engineer")
    draft = node_toggle_value(draft, "data_analyst")
    assert draft == "software_engineer, data_analyst"
    draft = node_toggle_value(draft, "software_engineer")
    assert draft == "data_analyst"


BASE_SETTINGS = {
    "customers": 500,
    "transactions": 5000,
    "merchants": 100,
    "fraudRate": 0.04,
    "startDate": "2025-01-01",
    "endDate": "2025-12-31",
    "fraudScenarios": ["card_testing"],
}


def test_validate_generation_settings_flags_start_after_end():
    result = node_validate_settings({**BASE_SETTINGS, "startDate": "2025-12-31", "endDate": "2025-01-01"})
    assert result["valid"] is False
    assert any("date" in error.lower() for error in result["errors"])


def test_validate_generation_settings_requires_a_scenario_when_fraud_rate_positive():
    result = node_validate_settings({**BASE_SETTINGS, "fraudRate": 0.05, "fraudScenarios": []})
    assert result["valid"] is False
    assert any("scenario" in error.lower() for error in result["errors"])


def test_validate_generation_settings_allows_zero_scenarios_when_fraud_rate_zero():
    result = node_validate_settings({**BASE_SETTINGS, "fraudRate": 0, "fraudScenarios": []})
    assert result["valid"] is True


def test_validate_generation_settings_enforces_minimum_counts():
    result = node_validate_settings({**BASE_SETTINGS, "customers": 1, "transactions": 10, "merchants": 1})
    assert result["valid"] is False
    assert len(result["errors"]) == 3
