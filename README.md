# FraudForge

A full-stack tool for generating realistic, privacy-safe synthetic banking transaction data with genuine behavioral fraud patterns built in.
[Watch the Demo Video Here](https://github.com/user-attachments/assets/3b765b33-e5e1-4ae9-a5b7-b4802b4039ce)

## The Problem

Fraud detection models are only as good as the data they are trained on, but that data is hard to come by. Real banking transaction records are sensitive, regulated, and rarely shareable, which makes them a poor fit for research, classroom exercises, hackathons, or early-stage model prototyping. The usual workaround is a synthetic dataset, but most synthetic fraud generators take a shortcut: they pick a random row and slap an `is_fraud = true` label on it. The label exists, but the underlying transaction looks no different from a normal one. A model trained on that kind of data cannot actually learn anything, because there is no real signal to find.

The harder, more useful problem is generating a dataset where fraud is a genuine behavioral deviation rather than a coin flip: a transaction that breaks from a customer's spending habits, comes from a device that has never touched that card before, or implies travel that is physically impossible given the time between purchases. That is the gap FraudForge fills.

## The Solution

FraudForge generates a fully relational synthetic banking dataset (customers, accounts, cards, merchants, transactions, and fraud events) where every fraud scenario is grounded in a behavioral baseline built for each customer and card. Instead of relabeling a random row, the generator tracks what a card normally looks like (its typical spend, known devices and IPs, home location, favored merchant categories) and then deliberately breaks one of those patterns to produce each fraud case. The result is a dataset that a machine learning model can actually learn from, which the app proves by training a baseline classifier on the data it just generated and reporting real precision, recall, and F1 numbers.

On top of the data generation, FraudForge gives users a configurable schema builder, automated data quality and privacy checks, and a one-click export to CSV or JSON, so the whole workflow from "describe what I need" to "train a model on it" happens in one place.

## Key Features

### Schema builder
- Starts from a banking-fraud domain template covering six entities: customers, accounts, cards, merchants, transactions, and fraud events.
- Fields are grouped into Required (locked to keep the dataset relationally valid), Optional (can be toggled on or off), and Custom (fully user-defined, with name, type, and constraints all editable).
- Per-field constraint controls cover required and nullable rules, null rate, uniqueness, allowed values, numeric ranges, distributions, foreign keys, and conditional rules, all surfaced through a type-aware UI rather than raw JSON editing.

### Behavioral fraud generation
- Builds a per-customer profile (home location, device and IP pool, favored merchant categories, income-correlated typical spend) and a per-card baseline that both evolve as normal transactions are generated.
- Six fraud scenarios are modeled as real deviations from those baselines instead of relabeled rows: card testing bursts, account takeover through unrecognized devices or IPs, impossible travel detected through geographic distance and implied travel speed, high-value purchase spikes, merchant category anomalies, and rapid transaction bursts.
- Each scenario's share of the total fraud rate can be tuned independently through per-scenario weight sliders, rather than splitting the rate equally across whatever scenarios are selected.
- Generated datasets can be given a custom name, which is used for the on-disk folder and downloaded file names instead of a raw identifier.

### Data quality, privacy, and reporting
- An automated quality report checks referential integrity (every account points to a real customer, every transaction to a real card and merchant, and so on), field completeness, and privacy rules such as synthetic-only email domains.
- A dashboard shows monthly transaction volume and fraud rate trends, fraud distribution by merchant category and by fraud scenario, and overall dataset KPIs.
- An Entity Explorer lets users page through sample rows from any of the six generated tables directly in the browser.

### Machine learning baseline
- Trains a fraud classifier directly on the generated dataset using engineered behavioral features: amount anomaly relative to a card's own history, new device or IP flags, implied travel speed, transaction velocity, and merchant and customer risk attributes.
- Three model choices are available (gradient boosting, random forest, and logistic regression), each with its decision threshold tuned for the best F1 score on a held-out split rather than a naive 0.5 cutoff.
- Results are shown as precision, recall, F1, and ROC-AUC, along with a labeled, color-coded confusion matrix and a plain-language summary of how many fraud cases were caught versus missed.

### Export
- Generated datasets can be downloaded as a CSV zip (one file per entity) or as a single combined JSON file.

## Tech Stack

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![React](https://img.shields.io/badge/React_19-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite_6-646CFF?logo=vite&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)

| Layer | Technology | Notes |
|---|---|---|
| Backend API | FastAPI, Pydantic | Request handling and schema validation |
| Data generation | Python standard library | Relational dataset and behavioral fraud engine, no external dependencies |
| Machine learning | scikit-learn | RandomForestClassifier, HistGradientBoostingClassifier, and LogisticRegression, with a heuristic fallback if scikit-learn is unavailable |
| Frontend | React 19, Vite, lucide-react | Schema builder, dashboard, and reporting UI |
| Styling | Plain CSS, Source Sans 3 typeface | No UI framework dependency |
| Storage | Local filesystem | Each dataset is written to its own folder under `backend/data/generated`, with per-entity CSV files and a combined `dataset.json` |
| Testing | pytest, with Node used for frontend pure functions | A single test command covers backend logic and frontend constraint/validation functions |

## Project Structure

```
backend/
  app/
    main.py            FastAPI app and API routes
    core/
      schema.py        Banking-fraud schema template and validation rules
      generator.py     Dataset generation engine and behavioral fraud logic
      quality.py       Data quality and privacy checks
      ml.py            Feature engineering and model training
  data/generated/      Generated datasets (created at runtime)
frontend/
  src/
    main.jsx           React application
    lib/constraints.js Field constraint logic and settings validation
    styles/app.css     Application styles
tests/
  test_generator.py            Backend generation and quality tests
  test_frontend_constraints.py Frontend pure-function tests (run via Node)
```

## Setup

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Backend URL: `http://127.0.0.1:8000`

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Frontend URL: `http://127.0.0.1:5173`

## Tests and Build

```powershell
pip install -r backend/requirements-dev.txt
python -m pytest tests
cd frontend
npm install
npm run build
```

## Usage Walkthrough

1. Open the frontend and review the suggested banking schema across all six entities.
2. Open a field's constraints panel to adjust its type-aware controls: allowed values, ranges, nullable and null rate, distributions, and foreign keys.
3. Toggle a few optional fields off, then add a custom field, for example a categorical `customer_lifecycle_stage`.
4. Name the dataset, set the transaction count and fraud rate, and choose a date range.
5. Select fraud scenarios and adjust their relative weights with the sliders. Each scenario's effective share of the total fraud rate updates live.
6. Generate the dataset.
7. Review the dashboard: KPIs, the monthly fraud-rate trend, and fraud broken down by category and by scenario.
8. Open the Entity Explorer and page through sample rows for any entity, including fraud events.
9. Check the quality report and privacy checks.
10. Train the fraud model, compare the available model options, and review the confusion matrix and the tuned decision threshold.
11. Download the dataset as a CSV zip or as JSON.
