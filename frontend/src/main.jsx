import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Check,
  Database,
  Download,
  ChevronDown,
  Lock,
  Plus,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import { getConstraintProfile, parseAllowedValues, toggleAllowedValueDraft, validateGenerationSettings } from "./lib/constraints";
import "./styles/app.css";

const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";
const FIELD_TYPES = ["string", "integer", "float", "boolean", "date", "datetime", "categorical", "currency", "location", "email", "phone", "uuid"];
const SCENARIOS = [
  "card_testing",
  "account_takeover",
  "impossible_travel",
  "high_value_purchase",
  "merchant_category_anomaly",
  "rapid_transaction_burst",
];
const MODEL_OPTIONS = [
  { value: "gradient_boosting", label: "Gradient boosting", hint: "Best balance of precision/recall on imbalanced fraud data." },
  { value: "random_forest", label: "Random forest", hint: "Robust ensemble baseline, slightly less precise on rare patterns." },
  { value: "logistic_regression", label: "Logistic regression", hint: "Fast, interpretable linear baseline for comparison." },
];
function App() {
  const [schema, setSchema] = useState(null);
  const [activeEntity, setActiveEntity] = useState("customers");
  const [settings, setSettings] = useState({
    customers: 500,
    transactions: 5000,
    merchants: 100,
    fraudRate: 0.04,
    startDate: "2025-01-01",
    endDate: "2025-12-31",
    currency: "USD",
    fraudScenarios: SCENARIOS,
  });
  const [scenarioWeights, setScenarioWeights] = useState(() => Object.fromEntries(SCENARIOS.map((scenario) => [scenario, 1])));
  const [datasetName, setDatasetName] = useState("");
  const [validation, setValidation] = useState(null);
  const [job, setJob] = useState(null);
  const [summary, setSummary] = useState(null);
  const [quality, setQuality] = useState(null);
  const [model, setModel] = useState(null);
  const [modelType, setModelType] = useState("gradient_boosting");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    fetch(`${API_BASE}/api/schema/templates/banking-fraud`, { signal: controller.signal })
      .then((res) => res.json())
      .then(setSchema)
      .catch(() => setError("Backend is not reachable. Start FastAPI on port 8000, then refresh this page."))
      .finally(() => window.clearTimeout(timeout));
  }, []);

  const entities = useMemo(() => (schema ? Object.keys(schema.entities) : []), [schema]);
  const selectedFields = schema?.entities?.[activeEntity]?.fields || [];
  const optionalFields = selectedFields.filter((field) => !field.required && field.source !== "custom");
  const customFields = selectedFields.filter((field) => field.source === "custom");
  const requiredFields = selectedFields.filter((field) => field.required);
  const totalScenarioWeight = settings.fraudScenarios.reduce((sum, scenario) => sum + (scenarioWeights[scenario] || 0), 0) || 1;
  const fraudScenarioRates = Object.fromEntries(
    settings.fraudScenarios.map((scenario) => [scenario, settings.fraudRate * ((scenarioWeights[scenario] || 0) / totalScenarioWeight)])
  );

  function updateField(entity, index, patch) {
    setSchema((current) => {
      const next = structuredClone(current);
      next.entities[entity].fields[index] = { ...next.entities[entity].fields[index], ...patch };
      return next;
    });
  }

  function addCustomField(entity) {
    setSchema((current) => {
      const next = structuredClone(current);
      next.entities[entity].fields.push({
        name: `custom_${next.entities[entity].fields.length + 1}`,
        type: "categorical",
        required: false,
        enabled: true,
        description: "User-defined generated field",
        source: "custom",
        config: { values: ["segment_a", "segment_b"], nullRate: 0 },
      });
      return next;
    });
  }

  function removeCustomField(entity, index) {
    setSchema((current) => {
      const next = structuredClone(current);
      const item = next.entities[entity].fields[index];
      if (!item.required && item.source === "custom") {
        next.entities[entity].fields.splice(index, 1);
      }
      return next;
    });
  }

  async function validateSchema() {
    setError("");
    const res = await fetch(`${API_BASE}/api/schema/validate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schema }),
    });
    const data = await res.json();
    setValidation(data);
    return data.valid;
  }

  async function generate() {
    setError("");
    const settingsCheck = validateGenerationSettings(settings);
    if (!settingsCheck.valid) {
      setError(settingsCheck.errors.join(" "));
      return;
    }
    setBusy(true);
    setSummary(null);
    setQuality(null);
    setModel(null);
    try {
      const ok = await validateSchema();
      if (!ok) return;
      const res = await fetch(`${API_BASE}/api/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ schema, settings: { ...settings, fraudScenarioRates }, name: datasetName.trim() }),
      });
      if (!res.ok) throw new Error("Generation failed");
      const generatedJob = await res.json();
      setJob(generatedJob);
      await loadReports(generatedJob.datasetId);
    } catch (err) {
      setError(err.message || "Something went wrong while generating data.");
    } finally {
      setBusy(false);
    }
  }

  async function loadReports(datasetId) {
    const [summaryRes, qualityRes] = await Promise.all([
      fetch(`${API_BASE}/api/datasets/${datasetId}/summary`),
      fetch(`${API_BASE}/api/datasets/${datasetId}/quality-report`),
    ]);
    setSummary(await summaryRes.json());
    setQuality(await qualityRes.json());
  }

  async function trainModel() {
    if (!job?.datasetId) return;
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/datasets/${job.datasetId}/train-model?model=${modelType}`, { method: "POST" });
      setModel(await res.json());
    } finally {
      setBusy(false);
    }
  }

  if (!schema) {
    return (
      <main className="loading">
        {error ? (
          <div className="alert"><AlertTriangle size={18} /> {error}</div>
        ) : (
          "Loading banking fraud schema..."
        )}
      </main>
    );
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <h1>FraudForge</h1>
          <p className="platform-subtitle">Generate synthetic banking transaction data for fraud detection research</p>
        </div>
        <div className="status-pill">
          <ShieldCheck size={16} />
          Privacy-safe fake PII
        </div>
      </header>

      {error && <div className="alert"><AlertTriangle size={18} /> {error}</div>}

      <section className="workspace">
        <aside className="sidebar">
          <div className="panel-title"><Database size={18} /> Entities</div>
          {entities.map((entity) => (
            <button key={entity} className={activeEntity === entity ? "entity active" : "entity"} onClick={() => setActiveEntity(entity)}>
              <span>{schema.entities[entity].label}</span>
              <small>{schema.entities[entity].fields.filter((f) => f.enabled || f.required).length} fields</small>
            </button>
          ))}
        </aside>

        <section className="schema-panel">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Schema builder</p>
              <h2>{schema.entities[activeEntity].label}</h2>
            </div>
            <button className="button secondary" onClick={() => addCustomField(activeEntity)}>
              <Plus size={16} /> Add custom field
            </button>
          </div>

          <FieldSection
            title="Optional fields"
            hint="Toggle on or off to include in generation."
            fields={optionalFields}
            selectedFields={selectedFields}
            entity={activeEntity}
            onChange={updateField}
            onRemove={removeCustomField}
            emptyHint="This entity has no optional fields."
          />
          <FieldSection
            title="Custom fields"
            hint="Added by you — name, type, and constraints are fully editable."
            fields={customFields}
            selectedFields={selectedFields}
            entity={activeEntity}
            onChange={updateField}
            onRemove={removeCustomField}
            emptyHint='No custom fields yet. Use "Add custom field" above.'
          />
          <FieldSection
            title="Required fields"
            hint="Name, type, and required status can't be changed, but you can still edit allowed values, ranges, and defaults below."
            fields={requiredFields}
            selectedFields={selectedFields}
            entity={activeEntity}
            onChange={updateField}
            onRemove={removeCustomField}
            collapsible
          />
        </section>
      </section>

      <section className="controls-band">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Generation controls</p>
            <h2>Fraud Simulation Settings</h2>
          </div>
          <button className="button primary" onClick={generate} disabled={busy}>
            <Sparkles size={16} /> {busy ? "Working..." : "Generate Dataset"}
          </button>
        </div>

        <div className="settings-grid">
          <label className="wide-control">
            Dataset name
            <input
              type="text"
              value={datasetName}
              onChange={(event) => setDatasetName(event.target.value)}
              placeholder="Enter a name for your generated data"
              maxLength={60}
            />
          </label>
          <NumberInput label="Customers" value={settings.customers} onChange={(value) => setSettings({ ...settings, customers: value })} />
          <NumberInput label="Transactions" value={settings.transactions} onChange={(value) => setSettings({ ...settings, transactions: value })} />
          <NumberInput label="Merchants" value={settings.merchants} onChange={(value) => setSettings({ ...settings, merchants: value })} />
          <label>
            Fraud rate (%)
            <input type="number" min="0" max="50" step="0.1" value={Number((settings.fraudRate * 100).toFixed(2))} onChange={(event) => setSettings({ ...settings, fraudRate: Math.min(Math.max(Number(event.target.value), 0), 50) / 100 })} />
          </label>
          <label>
            Start date
            <input type="date" value={settings.startDate} onChange={(event) => setSettings({ ...settings, startDate: event.target.value })} />
          </label>
          <label>
            End date
            <input type="date" value={settings.endDate} onChange={(event) => setSettings({ ...settings, endDate: event.target.value })} />
          </label>
        </div>

        <div className="scenario-cards">
          {SCENARIOS.map((scenario) => {
            const selected = settings.fraudScenarios.includes(scenario);
            const weight = scenarioWeights[scenario] ?? 1;
            const effectiveRate = fraudScenarioRates[scenario] || 0;
            return (
              <div key={scenario} className={selected ? "scenario-card active" : "scenario-card"}>
                <label className="scenario-card-toggle">
                  <input
                    type="checkbox"
                    checked={selected}
                    onChange={(event) => {
                      const next = event.target.checked
                        ? [...settings.fraudScenarios, scenario]
                        : settings.fraudScenarios.filter((item) => item !== scenario);
                      setSettings({ ...settings, fraudScenarios: next });
                      if (event.target.checked) {
                        setScenarioWeights({ ...scenarioWeights, [scenario]: scenarioWeights[scenario] || 1 });
                      }
                    }}
                  />
                  <span>{scenario.replaceAll("_", " ")}</span>
                </label>
                <div className="scenario-card-slider-row">
                  <span className="scenario-card-slider-label">Weight</span>
                  <input
                    className="scenario-card-slider"
                    type="range"
                    min="0"
                    max="10"
                    step="1"
                    disabled={!selected}
                    value={weight}
                    onChange={(event) => setScenarioWeights({ ...scenarioWeights, [scenario]: Number(event.target.value) })}
                  />
                  <span className="scenario-card-weight-value">{weight}</span>
                  <span className="scenario-card-share">{(effectiveRate * 100).toFixed(2)}%</span>
                </div>
              </div>
            );
          })}
        </div>
        <p className="scenario-split">
          {settings.fraudScenarios.length
            ? "Drag each scenario's weight slider; the total fraud rate is distributed proportionally across selected scenarios."
            : "Select at least one fraud scenario to split the total fraud rate."}
        </p>
      </section>

      {validation && <ValidationPanel validation={validation} />}
      {summary && <Dashboard summary={summary} />}
      {summary && job?.datasetId && <EntityExplorer summary={summary} datasetId={job.datasetId} entities={entities} />}
      {quality && <QualityPanel quality={quality} />}
      {job?.datasetId && (
        <section className="report-band">
          <div className="section-heading">
            <div>
              <p className="eyebrow">ML baseline</p>
              <h2>Fraud Model Evaluation</h2>
            </div>
            <div className="model-train-controls">
              <select className="model-select" value={modelType} onChange={(event) => setModelType(event.target.value)} title={MODEL_OPTIONS.find((option) => option.value === modelType)?.hint}>
                {MODEL_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
              <button className="button secondary" onClick={trainModel} disabled={busy}>
                <Activity size={16} /> Train model
              </button>
            </div>
          </div>
          {model ? <ModelPanel model={model} /> : <p className="muted">Train a baseline model after generation to show precision, recall, F1, and confusion matrix.</p>}
          <div className="download-row">
            <a className="button secondary" href={`${API_BASE}/api/datasets/${job.datasetId}/download?format=csv`}><Download size={16} /> CSV zip</a>
            <a className="button secondary" href={`${API_BASE}/api/datasets/${job.datasetId}/download?format=json`}><Download size={16} /> JSON</a>
          </div>
        </section>
      )}
      {job?.datasetId && (
        <div className="sticky-action-bar">
          <span className="sticky-action-label">Dataset ready{job.datasetName ? `: ${job.datasetName}` : ""}</span>
          <button className="button secondary" onClick={trainModel} disabled={busy}>
            <Activity size={16} /> Train model
          </button>
          <a className="button primary" href={`${API_BASE}/api/datasets/${job.datasetId}/download?format=csv`}><Download size={16} /> CSV zip</a>
          <a className="button primary" href={`${API_BASE}/api/datasets/${job.datasetId}/download?format=json`}><Download size={16} /> JSON</a>
        </div>
      )}
    </main>
  );
}

function FieldSection({ title, hint, fields, selectedFields, entity, onChange, onRemove, collapsible = false, emptyHint }) {
  const body = (
    <div className="field-grid">
      {fields.length === 0 && <p className="muted field-section-empty">{emptyHint}</p>}
      {fields.map((field) => {
        const index = selectedFields.indexOf(field);
        return (
          <FieldEditor
            key={`${field.name}-${index}`}
            entity={entity}
            field={field}
            fields={selectedFields}
            onChange={(patch) => onChange(entity, index, patch)}
            onRemove={() => onRemove(entity, index)}
          />
        );
      })}
    </div>
  );

  if (collapsible) {
    return (
      <details className="field-section collapsible">
        <summary>
          <span className="field-section-title">
            <Lock size={14} /> {title} <span className="field-section-count">{fields.length}</span>
          </span>
          <span className="field-section-hint">{hint}</span>
          <ChevronDown size={16} className="field-section-chevron" />
        </summary>
        {body}
      </details>
    );
  }

  return (
    <div className="field-section">
      <div className="field-section-header">
        <span className="field-section-title">
          {title} <span className="field-section-count">{fields.length}</span>
        </span>
        <span className="field-section-hint">{hint}</span>
      </div>
      {body}
    </div>
  );
}

function FieldEditor({ entity, field, fields, onChange, onRemove }) {
  const config = field.config || {};
  const isCustom = field.source === "custom";
  const isLocked = field.required;
  const cardTypeField = fields.find((item) => item.name === "card_type");
  const constraintContext = {
    entity,
    cardTypeValues: cardTypeField?.config?.values || [],
  };
  const updateConfig = (patch) => onChange({ config: { ...config, ...patch } });
  return (
    <article className={isLocked ? "field-card required" : isCustom ? "field-card custom" : "field-card"}>
      <div className="field-head">
        {isLocked ? (
          <span className="locked-badge"><Lock size={13} /> Locked</span>
        ) : (
          <label className="toggle">
            <input
              type="checkbox"
              checked={field.enabled || field.required}
              onChange={(event) => onChange({ enabled: event.target.checked })}
            />
            <span>Enabled</span>
          </label>
        )}
        {isCustom && (
          <button className="icon-button" onClick={onRemove} title="Remove custom field">
            <Trash2 size={16} />
          </button>
        )}
      </div>
      {isCustom ? (
        <input className="field-name" value={field.name} onChange={(event) => onChange({ name: event.target.value })} />
      ) : (
        <p className="field-name field-name-static">{field.name}</p>
      )}
      {isCustom ? (
        <select value={field.type} onChange={(event) => onChange({ type: event.target.value })}>
          {FIELD_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
        </select>
      ) : (
        <p className="field-type-static">{field.type}</p>
      )}
      <p>{field.description}</p>
      <FieldConstraints entity={entity} field={field} config={config} context={constraintContext} updateConfig={updateConfig} updateField={onChange} />
    </article>
  );
}

function FieldConstraints({ entity, field, config, context, updateConfig, updateField }) {
  const profile = getConstraintProfile(field, context);
  const foreignKey = config.foreignKey;
  const conditionalRule = config.conditional;
  const dateBounds = profile.dateInputBounds;
  const rangeBounds = profile.rangeInputType === "number" ? profile.numberInputBounds : dateBounds;
  const [availableAllowedValues] = useState(() => [...(config.values || [])]);
  const [allowedValuesDraft, setAllowedValuesDraft] = useState(() => availableAllowedValues.join(", "));

  function updateValues(value) {
    const parsed = parseAllowedValues(value);
    if (parsed.length === 0) {
      setAllowedValuesDraft(availableAllowedValues.join(", "));
      updateConfig({ values: [...availableAllowedValues] });
      return;
    }
    setAllowedValuesDraft(value);
    updateConfig({ values: parsed });
  }

  function appendAllowedValue(value) {
    updateValues(toggleAllowedValueDraft(allowedValuesDraft, value));
  }

  function rangeValue(value) {
    if (value === "") {
      return undefined;
    }
    const numeric = Number(value);
    if (profile.rangeInputType === "number" && !Number.isNaN(numeric)) {
      const lowerBound = profile.numberInputBounds.min;
      return lowerBound === undefined ? numeric : Math.max(numeric, lowerBound);
    }
    return Number.isNaN(numeric) ? value : numeric;
  }

  return (
    <details className="constraints-panel">
      <summary>
        <span><SlidersHorizontal size={16} /> Field constraints</span>
        <ChevronDown size={16} />
      </summary>
      <div className="constraints-grid">
        {profile.showRequired && (
          <label className="check-line locked-line">
            <input
              type="checkbox"
              checked={field.required}
              disabled={profile.requiredLocked}
              onChange={(event) => {
                updateField({ required: event.target.checked, enabled: true });
                if (event.target.checked) {
                  updateConfig({ nullable: false, nullRate: 0 });
                }
              }}
            />
            Required {profile.requiredLocked ? "(locked)" : ""}
          </label>
        )}
        {profile.showNullable && (
          <label className="check-line">
            <input
              type="checkbox"
              checked={profile.nullableEnabled}
              onChange={(event) => {
                updateConfig({ nullable: event.target.checked, nullRate: event.target.checked ? Math.max(config.nullRate ?? 0.05, 0.05) : 0 });
                if (event.target.checked) {
                  updateField({ required: false, enabled: true });
                }
              }}
            />
            Nullable
          </label>
        )}
        {profile.showNullRate && (
          <label>
            Null rate
            <input type="number" min="0" max="1" step="0.05" value={config.nullRate ?? 0} onChange={(event) => updateConfig({ nullRate: Number(event.target.value), nullable: Number(event.target.value) > 0 })} />
          </label>
        )}
        {profile.showUnique && (
          <label className="check-line">
            <input type="checkbox" checked={Boolean(config.unique)} disabled={profile.uniqueLocked} onChange={(event) => updateConfig({ unique: event.target.checked })} />
            Unique {profile.uniqueLocked ? "(locked)" : ""}
          </label>
        )}
        {profile.showDefault && field.type === "boolean" && (
          <label>
            Default value
            <select value={String(config.default ?? "")} onChange={(event) => updateConfig({ default: event.target.value === "" ? "" : event.target.value === "true" })}>
              <option value="">None</option>
              <option value="true">true</option>
              <option value="false">false</option>
            </select>
          </label>
        )}
        {profile.showDefault && field.type !== "boolean" && (
          <label>
            Default value
            <input value={config.default ?? ""} onChange={(event) => updateConfig({ default: event.target.value })} placeholder="Optional fallback" />
          </label>
        )}
        {profile.showAllowedValues && (
          <label className="wide-control">
            Allowed values
            <input value={allowedValuesDraft} onChange={(event) => updateValues(event.target.value)} placeholder="Click chips below or type values" />
            <span className="allowed-values-list">
              {availableAllowedValues.map((value) => (
                <button type="button" className={parseAllowedValues(allowedValuesDraft).includes(String(value)) ? "value-chip selected" : "value-chip"} key={String(value)} title={`Add ${String(value)}`} onClick={() => appendAllowedValue(value)}>
                  {String(value)}
                </button>
              ))}
            </span>
            <small className="allowed-values-hint">Deselecting all chips resets to every value above &mdash; generation always needs at least one.</small>
          </label>
        )}
        {profile.showRange && (
          <>
            <label>
              Min
              <input {...rangeBounds} disabled={profile.showGenerationRangeBinding} type={profile.rangeInputType} value={config.min ?? ""} onChange={(event) => updateConfig({ min: rangeValue(event.target.value) })} />
            </label>
            <label>
              Max
              <input {...rangeBounds} disabled={profile.showGenerationRangeBinding} type={profile.rangeInputType} value={config.max ?? ""} onChange={(event) => updateConfig({ max: rangeValue(event.target.value) })} />
            </label>
          </>
        )}
        {profile.showDistribution && (
          <label>
            Distribution
            <select value={config.distribution ?? "uniform"} onChange={(event) => updateConfig({ distribution: event.target.value })}>
              <option value="uniform">uniform</option>
              <option value="normal">normal</option>
              <option value="lognormal">lognormal</option>
              <option value="weighted">weighted</option>
            </select>
          </label>
        )}
        {profile.showPattern && (
          <label className="wide-control">
            Regex / pattern
            <input value={config.pattern ?? ""} onChange={(event) => updateConfig({ pattern: event.target.value })} placeholder="Optional regular expression" />
          </label>
        )}
        {profile.showForeignKey && foreignKey && (
          <div className="constraint-note wide-control">
            Foreign key: <strong>{foreignKey.entity}.{foreignKey.field}</strong>
          </div>
        )}
        {profile.showConditional && conditionalRule && (
          <div className="constraint-note wide-control">
            Conditional validation: <strong>{conditionalRule}</strong>
          </div>
        )}
        {profile.showGenerationRangeBinding && (
          <div className="constraint-note wide-control">
            Min/Max are automatically linked to the dataset generation date range.
          </div>
        )}
        {profile.isSystemControlled && (
          <div className="constraint-note wide-control">
            System-controlled field: <strong>Generated by fraud simulation logic.</strong>
          </div>
        )}
      </div>
    </details>
  );
}

function NumberInput({ label, value, onChange }) {
  return (
    <label>
      {label}
      <input type="number" min="1" value={value} onChange={(event) => onChange(Number(event.target.value))} />
    </label>
  );
}

function ValidationPanel({ validation }) {
  return (
    <section className={validation.valid ? "validation ok" : "validation bad"}>
      {validation.valid ? <Check size={18} /> : <AlertTriangle size={18} />}
      <div>
        <strong>{validation.valid ? "Schema is valid" : "Schema needs attention"}</strong>
        {validation.errors?.map((error) => <p key={error}>{error}</p>)}
      </div>
    </section>
  );
}

const FRAUD_RATE_SCALE_MAX = 0.5;
const DASHBOARD_CHARTS = [
  { key: "volume", label: "Monthly volume" },
  { key: "category", label: "Fraud by category" },
  { key: "scenario", label: "Fraud by scenario" },
];

function Dashboard({ summary }) {
  const [chartView, setChartView] = useState(true);
  const [activeChart, setActiveChart] = useState("volume");
  const monthlyVolume = Object.entries(summary.volumeByMonth || {}).sort(([first], [second]) => first.localeCompare(second));
  const fraudByMonth = summary.fraudByMonth || {};
  const categoryStats = Object.entries(summary.fraudByCategoryStats || {}).sort(([firstCategory, firstStats], [secondCategory, secondStats]) => {
    const rateDiff = secondStats.fraudRate - firstStats.fraudRate;
    return rateDiff || firstCategory.localeCompare(secondCategory);
  });
  const scenarioStats = Object.entries(summary.fraudByScenarioStats || {}).sort(([firstScenario, firstStats], [secondScenario, secondStats]) => {
    const rateDiff = secondStats.fraudRate - firstStats.fraudRate;
    return rateDiff || firstScenario.localeCompare(secondScenario);
  });
  const maxVolume = Math.max(...monthlyVolume.map(([, count]) => count), 1);
  const monthlyFraudRates = Object.fromEntries(monthlyVolume.map(([month, count]) => [month, (fraudByMonth[month] || 0) / Math.max(count, 1)]));
  const fraudRateMarker = Math.min((summary.fraudRate / FRAUD_RATE_SCALE_MAX) * 100, 100);
  const categoryMaxRate = Math.max(...categoryStats.map(([, stats]) => stats.fraudRate), 0.0001);
  const scenarioMaxRate = Math.max(...scenarioStats.map(([, stats]) => stats.fraudRate), 0.0001);
  const scenarioTotalEvents = scenarioStats.reduce((sum, [, stats]) => sum + stats.fraudCount, 0);
  return (
    <section className="report-band">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Generated dataset</p>
          <h2>Dashboard Preview</h2>
        </div>
        {activeChart !== "volume" && (
          <button
            className={chartView ? "chart-toggle active" : "chart-toggle"}
            onClick={() => setChartView(!chartView)}
            aria-pressed={chartView}
            title={chartView ? "Switch to compact table view" : "Switch to bar chart view"}
          >
            <BarChart3 size={18} />
            {chartView ? "Chart view" : "Table view"}
          </button>
        )}
      </div>
      <div className="metric-grid">
        <Metric label="Transactions" value={summary.counts.transactions} />
        <Metric label="Fraud rate" value={`${(summary.fraudRate * 100).toFixed(2)}%`} accent />
        <Metric label="Avg amount" value={`$${summary.averageAmount}`} />
        <Metric label="Fraud events" value={summary.counts.fraud_events} />
      </div>

      <div className="entity-tabs dashboard-chart-tabs">
        {DASHBOARD_CHARTS.map((chart) => (
          <button
            key={chart.key}
            className={activeChart === chart.key ? "entity-tab active" : "entity-tab"}
            onClick={() => setActiveChart(chart.key)}
          >
            {chart.label}
          </button>
        ))}
      </div>

      {activeChart === "volume" && (
        <div className="chart-panel">
          {monthlyVolume.map(([month, count]) => (
            <div className="bar-row" key={month}>
              <span>{month}</span>
              <div className="bar-track">
                <i className="volume-bar" style={{ width: `${(count / maxVolume) * 100}%` }} />
              </div>
              <b>{count}</b>
              <div className="rate-spark" title={`${fraudByMonth[month] || 0} fraud events out of ${count} transactions`}>
                <div className="rate-spark-track">
                  <i style={{ width: `${Math.min((monthlyFraudRates[month] / FRAUD_RATE_SCALE_MAX) * 100, 100)}%` }} />
                  <span className="rate-spark-marker" style={{ left: `${fraudRateMarker}%` }} />
                </div>
                <em>{(monthlyFraudRates[month] * 100).toFixed(1)}%</em>
              </div>
            </div>
          ))}
          <div className="bar-row scale-row">
            <span />
            <span />
            <span />
            <div className="rate-spark">
              <div className="monthly-rate-scale">
                <span className="scale-tick">0%</span>
                <span className="scale-tick scale-tick-avg" title="The vertical line on each bar above marks this average position">
                  Avg {(summary.fraudRate * 100).toFixed(2)}%
                </span>
                <span className="scale-tick">50%</span>
              </div>
              <span />
            </div>
          </div>
          <div className="chart-legend">
            <span><i className="legend-volume" /> Total transactions</span>
            <span><i className="legend-fraud" /> Fraud rate (fixed 0-50% scale)</span>
          </div>
        </div>
      )}

      {activeChart === "category" && (
        <div className="chart-panel">
          <div className={chartView ? "category-row header" : "category-row compact header"}>
            <span />
            {chartView && <span />}
            <span className="col-label">Count</span>
            <span className="col-label">Rate</span>
          </div>
          {categoryStats.map(([category, stats]) => (
            <div className={chartView ? "category-row" : "category-row compact"} key={category}>
              <span>{category}</span>
              {chartView && (
                <div className="category-bar-track">
                  <i
                    className={`category-bar-fill tier-${fraudRateTier(stats.fraudRate)}`}
                    style={{ width: `${Math.min((stats.fraudRate / categoryMaxRate) * 100, 100)}%` }}
                  />
                </div>
              )}
              <b title={`${stats.fraudCount} of ${stats.transactionCount} ${category} transactions`}>{stats.fraudCount}</b>
              <span className={`category-stat tier-${fraudRateTier(stats.fraudRate)}`}>{(stats.fraudRate * 100).toFixed(2)}%</span>
            </div>
          ))}
        </div>
      )}

      {activeChart === "scenario" && (
        <div className="chart-panel">
          <div className={chartView ? "category-row header" : "category-row compact header"}>
            <span />
            {chartView && <span />}
            <span className="col-label">Events</span>
            <span className="col-label">Share</span>
          </div>
          {scenarioStats.map(([scenario, stats]) => (
            <div className={chartView ? "category-row" : "category-row compact"} key={scenario}>
              <span>{scenario.replaceAll("_", " ")}</span>
              {chartView && (
                <div className="category-bar-track">
                  <i
                    className={`category-bar-fill tier-${fraudRateTier(stats.fraudRate)}`}
                    style={{ width: `${Math.min((stats.fraudRate / scenarioMaxRate) * 100, 100)}%` }}
                  />
                </div>
              )}
              <b title={`${stats.fraudCount} of ${scenarioTotalEvents} total fraud events`}>{stats.fraudCount}</b>
              <span className={`category-stat tier-${fraudRateTier(stats.fraudRate)}`}>{(stats.fraudRate * 100).toFixed(2)}%</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function formatEntityLabel(entity) {
  return entity.replaceAll("_", " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

function fraudRateTier(rate) {
  if (rate >= 0.2) return "critical";
  if (rate >= 0.1) return "high";
  if (rate >= 0.05) return "medium";
  return "low";
}

function Metric({ label, value, accent = false }) {
  return <div className={accent ? "metric metric-accent" : "metric"}><span>{label}</span><strong>{value}</strong></div>;
}

function EntityExplorer({ summary, datasetId, entities }) {
  const [activeTab, setActiveTab] = useState(entities[0] || "transactions");
  const [cache, setCache] = useState({});
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (activeTab === "transactions") return;
    if (cache[activeTab]) return;
    setLoading(true);
    fetch(`${API_BASE}/api/datasets/${datasetId}/sample?entity=${activeTab}&limit=25`)
      .then((res) => res.json())
      .then((data) => setCache((current) => ({ ...current, [activeTab]: data.rows || [] })))
      .finally(() => setLoading(false));
  }, [activeTab, datasetId]);

  const rows = activeTab === "transactions" ? summary.sampleTransactions || [] : cache[activeTab] || [];

  return (
    <section className="report-band">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Generated rows</p>
          <h2>Entity Explorer</h2>
        </div>
      </div>
      <div className="entity-tabs">
        {entities.map((entity) => (
          <button key={entity} className={entity === activeTab ? "entity-tab active" : "entity-tab"} onClick={() => setActiveTab(entity)}>
            {formatEntityLabel(entity)}
          </button>
        ))}
      </div>
      {loading ? <p className="muted">Loading sample rows...</p> : <SampleTable rows={rows} />}
    </section>
  );
}

function SampleTable({ rows }) {
  const [page, setPage] = useState(0);
  const pageSize = 10;
  useEffect(() => setPage(0), [rows]);
  if (!rows.length) {
    return <p className="muted">No rows available for this entity.</p>;
  }
  const columns = Object.keys(rows[0]);
  const totalPages = Math.ceil(rows.length / pageSize);
  const pageRows = rows.slice(page * pageSize, page * pageSize + pageSize);
  return (
    <div className="sample-table-wrap">
      <table className="sample-table">
        <thead>
          <tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr>
        </thead>
        <tbody>
          {pageRows.map((row, index) => (
            <tr key={index}>
              {columns.map((column) => <td key={column}>{String(row[column])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      {totalPages > 1 && (
        <div className="sample-table-pagination">
          <button className="button secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</button>
          <span>Page {page + 1} of {totalPages}</span>
          <button className="button secondary" disabled={page >= totalPages - 1} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
    </div>
  );
}

const QUALITY_CATEGORIES = [
  { key: "completeness", label: "Data Completeness" },
  { key: "integrity", label: "Referential Integrity" },
  { key: "privacy", label: "Privacy & Business Rules" },
];

function QualityPanel({ quality }) {
  const groups = QUALITY_CATEGORIES.map((category) => ({
    ...category,
    checks: quality.checks.filter((check) => (check.category || "integrity") === category.key),
  })).filter((group) => group.checks.length > 0);

  return (
    <section className="report-band">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Validation and privacy</p>
          <h2>Quality Report</h2>
        </div>
        <div className="status-pill">{quality.passed} passed / {quality.failed} failed</div>
      </div>
      <div className="quality-groups">
        {groups.map((group) => {
          const groupPassed = group.checks.filter((check) => check.passed).length;
          return (
            <div className="quality-group" key={group.key}>
              <div className="quality-group-header">
                <h3>{group.label}</h3>
                <span className={groupPassed === group.checks.length ? "quality-group-count ok" : "quality-group-count bad"}>
                  {groupPassed}/{group.checks.length} passed
                </span>
              </div>
              <div className="quality-list">
                {group.checks.map((check) => (
                  <details key={check.name} open={!check.passed}>
                    <summary>{check.passed ? <Check size={16} /> : <AlertTriangle size={16} />} {check.name}</summary>
                    <p>{check.details}</p>
                  </details>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function ModelPanel({ model }) {
  return (
    <div>
      <div className="metric-grid">
        <Metric label="Precision" value={model.precision} />
        <Metric label="Recall" value={model.recall} />
        <Metric label="F1" value={model.f1} />
        <Metric label="ROC-AUC" value={model.rocAuc} />
      </div>
      <p className="muted"><strong>{model.model}</strong> &middot; decision threshold {model.threshold}</p>
      <p className="muted">{model.note}</p>
      <ConfusionMatrix matrix={model.confusionMatrix} />
    </div>
  );
}

function ConfusionMatrix({ matrix }) {
  const [[tn, fp], [fn, tp]] = matrix;
  const actualLegit = tn + fp;
  const actualFraud = fn + tp;
  const caughtPct = actualFraud ? Math.round((tp / actualFraud) * 100) : 0;
  const falseAlarmPct = actualLegit ? ((fp / actualLegit) * 100).toFixed(2) : "0.00";

  return (
    <div className="confusion-matrix">
      <div className="confusion-matrix-grid">
        <div className="confusion-corner" />
        <div className="confusion-col-header">Predicted legitimate</div>
        <div className="confusion-col-header">Predicted fraud</div>

        <div className="confusion-row-header">Actually legitimate</div>
        <div className="confusion-cell tone-good">
          <strong>{tn}</strong>
          <span>Correctly cleared</span>
        </div>
        <div className="confusion-cell tone-warn">
          <strong>{fp}</strong>
          <span>False alarm</span>
        </div>

        <div className="confusion-row-header">Actually fraud</div>
        <div className="confusion-cell tone-bad">
          <strong>{fn}</strong>
          <span>Missed fraud</span>
        </div>
        <div className="confusion-cell tone-good">
          <strong>{tp}</strong>
          <span>Caught fraud</span>
        </div>
      </div>
      <p className="confusion-summary">
        Caught <strong>{tp}</strong> of <strong>{actualFraud}</strong> actual fraud cases ({caughtPct}%) &middot;{" "}
        <strong>{fp}</strong> false alarm{fp === 1 ? "" : "s"} out of {actualLegit} legitimate transactions ({falseAlarmPct}%)
      </p>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
