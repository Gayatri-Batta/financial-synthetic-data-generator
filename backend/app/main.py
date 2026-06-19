from __future__ import annotations

import json
import uuid
import zipfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .core.generator import build_dataset, dataset_dir_for, sample_rows, slugify, summarize, write_dataset
from .core.ml import train_fraud_model
from .core.quality import quality_report
from .core.schema import get_template, validate_schema


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "generated"
DATA_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Banking Fraud Synthetic Data Generator", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATASETS: dict[str, dict[str, Any]] = {}
JOBS: dict[str, dict[str, Any]] = {}


class SchemaPayload(BaseModel):
    schema_: dict[str, Any] = Field(alias="schema")


class GeneratePayload(BaseModel):
    schema_: dict[str, Any] = Field(alias="schema")
    settings: dict[str, Any]
    name: str | None = None


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/schema/templates/banking-fraud")
def banking_fraud_template() -> dict[str, Any]:
    return get_template()


@app.post("/api/schema/validate")
def validate(payload: SchemaPayload) -> dict[str, Any]:
    return validate_schema(payload.schema_)


@app.post("/api/generate")
def generate(payload: GeneratePayload) -> dict[str, Any]:
    validation = validate_schema(payload.schema_)
    if not validation["valid"]:
        raise HTTPException(status_code=422, detail=validation)

    job_id = str(uuid.uuid4())
    dataset_id = str(uuid.uuid4())
    display_name = (payload.name or "").strip() or None
    JOBS[job_id] = {"jobId": job_id, "status": "running", "progress": 10, "datasetId": None, "datasetName": display_name}
    try:
        dataset = build_dataset(payload.schema_, payload.settings)
        dataset["name"] = display_name
        write_dataset(dataset_id, dataset, DATA_DIR, name=display_name)
        DATASETS[dataset_id] = dataset
        JOBS[job_id] = {"jobId": job_id, "status": "completed", "progress": 100, "datasetId": dataset_id, "datasetName": display_name}
    except Exception as exc:
        JOBS[job_id] = {"jobId": job_id, "status": "failed", "progress": 100, "datasetId": None, "datasetName": display_name, "error": str(exc)}
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return JOBS[job_id]


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> dict[str, Any]:
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
    return JOBS[job_id]


@app.get("/api/datasets/{dataset_id}/summary")
def dataset_summary(dataset_id: str) -> dict[str, Any]:
    dataset = get_dataset(dataset_id)
    return summarize(dataset)


@app.get("/api/datasets/{dataset_id}/quality-report")
def dataset_quality(dataset_id: str) -> dict[str, Any]:
    dataset = get_dataset(dataset_id)
    return quality_report(dataset)


@app.get("/api/datasets/{dataset_id}/sample")
def dataset_sample(dataset_id: str, entity: str, limit: int = 25) -> dict[str, Any]:
    dataset = get_dataset(dataset_id)
    try:
        rows = sample_rows(dataset, entity, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"entity": entity, "rows": rows}


@app.post("/api/datasets/{dataset_id}/train-model")
def dataset_train_model(dataset_id: str, model: str = "gradient_boosting") -> dict[str, Any]:
    dataset = get_dataset(dataset_id)
    return train_fraud_model(dataset, model_type=model)


@app.get("/api/datasets/{dataset_id}/download")
def download(dataset_id: str, format: str = "csv") -> FileResponse:
    dataset = get_dataset(dataset_id)
    dataset_dir = dataset_dir_for(dataset_id, DATA_DIR)
    download_name = f"{slugify(dataset.get('name'))}-{dataset_id[:8]}"
    if format == "json":
        return FileResponse(dataset_dir / "dataset.json", filename=f"{download_name}.json", media_type="application/json")
    if format != "csv":
        raise HTTPException(status_code=400, detail="Supported formats are csv and json")
    zip_path = dataset_dir / "dataset_csv.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for csv_file in dataset_dir.glob("*.csv"):
            archive.write(csv_file, arcname=csv_file.name)
    return FileResponse(zip_path, filename=f"{download_name}_csv.zip", media_type="application/zip")


def get_dataset(dataset_id: str) -> dict[str, Any]:
    if dataset_id in DATASETS:
        return DATASETS[dataset_id]
    dataset_path = dataset_dir_for(dataset_id, DATA_DIR) / "dataset.json"
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found")
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    DATASETS[dataset_id] = dataset
    return dataset

