const NUMERIC_TYPES = new Set(["integer", "float"]);
const DATE_TYPES = new Set(["date", "datetime"]);
const VALUE_TYPES = new Set(["categorical", "currency"]);
const PATTERN_TYPES = new Set(["string", "email", "phone"]);
const UNIQUE_TYPES = new Set(["uuid", "string", "email", "phone"]);

export function getConstraintProfile(field, context = {}) {
  const config = field.config || {};
  const cardTypeValues = context.cardTypeValues || [];
  const creditLimitApplies = context.entity !== "cards"
    || field.name !== "credit_limit"
    || cardTypeValues.length === 0
    || cardTypeValues.includes("credit");
  const isPrimaryId = Boolean(config.lockedUnique && config.unique);
  const isForeignKey = Boolean(config.foreignKey);
  const isSystemControlled = Boolean(config.systemControlled);
  const nullableEnabled = Boolean(config.nullable ?? ((config.nullRate ?? 0) > 0));
  const isNumeric = NUMERIC_TYPES.has(field.type);
  const isDate = DATE_TYPES.has(field.type);
  const hasValues = VALUE_TYPES.has(field.type);
  const hasPattern = PATTERN_TYPES.has(field.type);

  return {
    isPrimaryId,
    isForeignKey,
    isSystemControlled,
    nullableEnabled,
    requiredLocked: Boolean(config.lockedRequired),
    uniqueLocked: Boolean(config.lockedUnique),
    showRequired: !isSystemControlled && creditLimitApplies,
    showNullable: !config.lockedRequired && !isSystemControlled && creditLimitApplies,
    showNullRate: nullableEnabled && !isSystemControlled && creditLimitApplies,
    showUnique: !isForeignKey && !isSystemControlled && creditLimitApplies && (isPrimaryId || UNIQUE_TYPES.has(field.type)),
    showDefault: config.allowDefaultFallback !== false && !isPrimaryId && !isForeignKey && !isSystemControlled && creditLimitApplies,
    showAllowedValues: hasValues && creditLimitApplies,
    showRange: (isNumeric || isDate) && !config.bindToGenerationRange && !config.bindToGenerationEnd && !config.relativeDate && creditLimitApplies,
    rangeInputType: isDate ? "date" : "number",
    showDistribution: isNumeric && creditLimitApplies,
    showPattern: hasPattern && creditLimitApplies,
    showForeignKey: isForeignKey,
    showConditional: Boolean(config.conditional) && creditLimitApplies,
    showGenerationRangeBinding: Boolean(config.bindToGenerationRange),
    showRelativeDateRule: Boolean(config.relativeDate),
    showDateSuggestions: Boolean(config.suggestedMin || config.suggestedMax),
    dateInputBounds: isDate ? { min: config.suggestedMin || undefined, max: config.suggestedMax || undefined } : {},
    numberInputBounds: isNumeric ? { min: config.minAllowed ?? undefined } : {},
  };
}

export function parseAllowedValues(value) {
  return value.split(",").map((item) => item.trim()).filter(Boolean);
}

export function addAllowedValueDraft(draft, value) {
  const current = parseAllowedValues(draft);
  const nextValue = String(value);
  if (!current.includes(nextValue)) {
    current.push(nextValue);
  }
  return current.join(", ");
}

export function toggleAllowedValueDraft(draft, value) {
  const current = parseAllowedValues(draft);
  const nextValue = String(value);
  const next = current.includes(nextValue)
    ? current.filter((item) => item !== nextValue)
    : [...current, nextValue];
  return next.join(", ");
}

export function validateGenerationSettings(settings) {
  const errors = [];
  if (settings.startDate && settings.endDate && settings.startDate > settings.endDate) {
    errors.push("Start date must be on or before the end date.");
  }
  if ((settings.fraudRate || 0) > 0 && (!settings.fraudScenarios || settings.fraudScenarios.length === 0)) {
    errors.push("Select at least one fraud scenario when the fraud rate is above 0%.");
  }
  if (Number(settings.customers) < 10) {
    errors.push("Customers must be at least 10.");
  }
  if (Number(settings.transactions) < 50) {
    errors.push("Transactions must be at least 50.");
  }
  if (Number(settings.merchants) < 5) {
    errors.push("Merchants must be at least 5.");
  }
  return { valid: errors.length === 0, errors };
}
