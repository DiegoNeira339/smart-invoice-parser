# Smart Invoice Parser

Academic full-stack prototype for extracting structured information from Chilean invoice PDFs. It combines document processing, a REST API, relational storage and a web dashboard.

## Features

- Text extraction from digital PDFs using PyPDF.
- Rule-based extraction of invoice identifiers, dates, issuer and customer details, amounts and line items.
- Date and amount normalization.
- SQLite persistence for invoices and their line items.
- Upload and synthetic invoice generation through a Flask API.
- Next.js dashboard for submitting documents and displaying results.

## Stack

Python, Flask, Flask-CORS, PyPDF, ReportLab, pandas, scikit-learn, SQLite, Next.js, React and TypeScript.

## Architecture

```text
PDF -> Text extraction -> Regex extraction -> Normalization
                                              |
                                      Flask API / SQLite
                                              |
                                       Next.js dashboard
```

| Path | Responsibility |
| --- | --- |
| `app.py` | REST API and synthetic document generation |
| `main.py` | Batch extraction and evaluation |
| `src/pdf_parser.py` | PDF text extraction |
| `src/transformer_ner.py` | Current regex-based entity extraction |
| `src/normalizer.py` | Field normalization and RUT checksum calculation |
| `src/database.py` | SQLite persistence |
| `src/evaluator.py` | Field-level comparison metrics |
| `frontend/` | Next.js interface |

## Local setup

From the repository root, create and activate a Python virtual environment, then install the dependencies inferred from the current imports:

```bash
python -m venv .venv
# Activate .venv for your operating system before continuing.
python -m pip install flask flask-cors pypdf reportlab pandas scikit-learn
python app.py
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

The frontend expects the backend on localhost port 5000. Open the local URL printed by Next.js. These instructions are derived from source inspection; dependency compatibility and end-to-end execution have not yet been verified.

The Flask server binds to loopback by default. Set `FRONTEND_ORIGINS` to a comma-separated list of trusted frontend origins if you run the UI outside the default local origins on port 3000. Upload requests are limited to 10 MiB, including multipart overhead.

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| GET | / | Backend status |
| POST | /api/process-invoice | Process a submitted PDF |
| POST | /api/generate-invoice | Generate and process a synthetic invoice |

## Evaluation

The batch script compares extracted fields against `data/gold_standard.csv` and skips metrics if that file is missing. Independent extraction accuracy requires a held-out dataset with manually verified annotations.

## Current status and roadmap

This is a local academic prototype, not a production-ready invoice service.

- [ ] Implement actual Transformer-based NER; the current extractor uses regex despite its filename.
- [x] Validate the RUT check digit on extracted values and report invalid values as missing.
- [ ] Add OCR for scanned PDFs and support diverse invoice layouts.
- [ ] Improve upload safety, API configuration and error handling.
- [ ] Add pinned Python dependencies, automated tests and independent evaluation.
- [ ] Verify database behavior when processing the same document repeatedly.

Use synthetic documents or documents you have permission to process. Do not publish real customer invoices.

Academic project — Duoc UC, Computer Engineering.
