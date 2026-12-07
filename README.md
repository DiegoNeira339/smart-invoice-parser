# Smart Invoice Parser

Academic full-stack prototype for extracting structured information from Chilean invoice PDFs. It combines document processing, a REST API, relational storage and a web dashboard.

## Features

- Text extraction from digital PDFs using PyPDF.
- Local Transformer token classification for invoice identifiers, dates, issuer and customer details, amounts and line items.
- Date and amount normalization.
- SQLite persistence for invoices and their line items.
- Upload and synthetic invoice generation through a Flask API.
- Next.js dashboard for submitting documents and displaying results.

## Stack

Python, PyTorch, Flask, Flask-CORS, PyPDF, ReportLab, pandas, scikit-learn, SQLite, Next.js, React and TypeScript.

## Architecture

```text
PDF -> Text extraction -> Transformer NER -> Normalization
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
| `src/transformer_ner.py` | Transformer encoder, token classification and reconstruction of text spans and line items |
| `models/invoice_ner.pt` | Model weights and vocabulary for local CPU inference |
| `scripts/train_invoice_ner.py` | Synthetic annotation, training and evaluation script |
| `src/normalizer.py` | Field normalization and RUT checksum calculation |
| `src/database.py` | SQLite persistence |
| `src/evaluator.py` | Field-level comparison metrics |
| `frontend/` | Next.js interface |

## Local setup

From the repository root, create and activate a Python 3.11+ virtual environment. The first install command selects the PyTorch CPU build on Linux or Windows. On macOS, install from `requirements.txt` directly.

```bash
python -m venv .venv
# Activate .venv for your operating system before continuing.
python -m pip install "torch>=2.6,<3" --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
python app.py
```

In another terminal:

```bash
cd frontend
npm ci
npm run dev
```

The frontend expects the backend on localhost port 5000. Open the local URL printed by Next.js. The backend loads the bundled model on the first extraction and runs it locally on the CPU.

The Flask server binds to loopback by default. Set `FRONTEND_ORIGINS` to a comma-separated list of trusted frontend origins if you run the UI outside the default local origins on port 3000. Upload requests are limited to 10 MiB, including multipart overhead.

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| GET | / | Backend status |
| POST | /api/process-invoice | Process a submitted PDF |
| POST | /api/generate-invoice | Generate and process a synthetic invoice |

## Evaluation

The two-layer Transformer was trained from scratch on 640 generated Spanish-language examples. The generator assigns labels directly as it constructs the invoice text. Predictions are spans copied from the input text. Fields with low-confidence predictions are left blank. The model targets the layouts represented in the generator, including inline and stacked item rows.

```bash
python -m scripts.train_invoice_ner --evaluate-only  # Check the bundled checkpoint
python -m scripts.train_invoice_ner                 # Retrain and replace the local checkpoint
python main.py                                      # Compare the repository PDFs to the reference CSV
python -m unittest discover -s tests                 # Check a new layout against the bundled model
```

The first command reports exact match on 160 synthetic examples created with a dedicated evaluation seed. Those examples share layout families with training, so the results describe performance in this synthetic setting. The batch script skips metrics if `data/gold_standard.csv` is missing. Real-world accuracy needs manually verified annotations on diverse invoices.

The bundled checkpoint matched 1,753 of 1,760 header fields and all 160 item lists on the generated evaluation set. On the 30 repository PDFs with reference annotations, it matched 441 of 450 fields versus 346 of 450 for the previous rule-based extractor. The repository comparison ignores letter case and surrounding whitespace.

## Current status and roadmap

This is a local academic prototype, not a production-ready invoice service.

- [x] Run Transformer-based token classification locally for headers and line items.
- [x] Validate the RUT check digit on extracted values and report invalid values as missing.
- [ ] Add OCR for scanned PDFs and support diverse invoice layouts.
- [ ] Improve upload safety, API configuration and error handling.
- [ ] Expand evaluation to manually annotated invoices from varied layouts.
- [ ] Verify database behavior when processing the same document repeatedly.

Use synthetic documents or documents you have permission to process. Do not publish real customer invoices.

Academic project — Duoc UC, Computer Engineering.
