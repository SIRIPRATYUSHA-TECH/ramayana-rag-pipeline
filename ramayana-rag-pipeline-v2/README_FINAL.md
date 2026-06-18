# Ramayana Source Extraction, Translation & Structuring for RAG

This project extracts, cleans, translates, and structures the Telugu Valmiki Ramayana Q&A workbook into retrieval-ready English chunks suitable for Retrieval-Augmented Generation (RAG) systems.

The pipeline processes the source document sequentially, preserves contextual structure, and generates organized output with metadata for efficient indexing and retrieval.

## Overview

The source document is a Telugu Ramayana Q&A workbook covering all six Kandas:

- Bala Kanda
- Ayodhya Kanda
- Aranya Kanda
- Kishkindha Kanda
- Sundara Kanda
- Yuddha Kanda

The content is extracted, normalized, translated into English, and converted into structured chunks for downstream retrieval applications.

---

## Pipeline

```text
ramayana.pdf
   │
   ├── pdf_extract.py
   ├── segment.py
   ├── clean.py
   ├── translate_preface.py
   ├── translate.py
   ├── chunk_builder.py
   ├── qa_validator.py
   ├── provenance.py
   └── retrieval_eval.py
```

### Processing Stages

1. Text Extraction
   - Extracts Telugu text from the PDF.
   - Preserves page-level provenance information.

2. Segmentation
   - Detects chapter boundaries.
   - Organizes content into chapter records and preface content.

3. Cleaning & Normalization
   - Removes OCR noise and formatting artifacts.
   - Standardizes terminology and spelling variations.

4. Translation
   - Translates Telugu content into English using DeepSeek.
   - Applies glossary-based consistency checks.

5. Chunk Generation
   - Creates retrieval-ready chunks with metadata.
   - Produces JSONL output suitable for RAG pipelines.

6. Validation
   - Verifies translation completeness and chunk integrity.

7. Provenance & Evaluation
   - Generates lineage metadata and retrieval-quality reports.

---

## Setup

### 1. Install Poppler

#### macOS

```bash
brew install poppler
```

#### Ubuntu / Debian

```bash
sudo apt-get install poppler-utils
```

#### Windows

1. Download Poppler for Windows:
   https://github.com/oschwartz10612/poppler-windows/releases

2. Extract the downloaded archive.

3. Add the `Library\\bin` (or `bin`) directory to your system PATH.

4. Verify installation:

```bash
pdftotext -v
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate:

**Linux/macOS**

```bash
source .venv/bin/activate
```

**Windows**

```bash
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file:

```env
DEEPSEEK_API_KEY=your_api_key
```

### 5. Add the Source Document

Place `ramayana.pdf` in the project root directory.

---

## Running the Pipeline

```bash
python run_pipeline.py --pdf ramayana.pdf
```

Run without translation:

```bash
python run_pipeline.py --pdf ramayana.pdf --skip-translate
```

Process a limited number of chapters:

```bash
python run_pipeline.py --pdf ramayana.pdf --limit 3
```

Force a full rebuild:

```bash
python run_pipeline.py --pdf ramayana.pdf --force
```

Run tests:

```bash
pytest tests/ -v
```

---

## Output Structure

| File | Description |
|------|-------------|
| `data/output/chunks.jsonl` | Primary retrieval-ready output |
| `data/output/chunks_preview.md` | Human-readable chunk preview |
| `data/output/chunks_by_kanda/` | Kanda-wise chunk files |
| `data/output/qa_report.json` | Validation results |
| `data/output/provenance_manifest.json` | Processing lineage and metadata |
| `data/output/retrieval_eval_report.json` | Retrieval quality metrics |

---

## Chunk Format

```json
{
  "chunk_id": "kanda01_bala_ch003_sarga013-018",
  "chunk_type": "chapter",
  "kanda": "Bala Kanda",
  "chapter_number": 3,
  "title": "Vishvamitra's Arrival and Rama's Mission",
  "summary": "...",
  "source_pages": [12, 14],
  "language": "en",
  "text": "...",
  "word_count": 412
}
```

---

## Chunking Strategy

The project uses one chunk per chapter.

- Preserves complete question-answer context.
- Maintains semantic coherence.
- Produces chunks suitable for embedding and retrieval.
- Keeps chapter-level metadata intact.

The preface is stored as a separate chunk.

---

## Project Structure

| Module | Purpose |
|---------|---------|
| `pdf_extract.py` | PDF text extraction |
| `segment.py` | Chapter segmentation |
| `clean.py` | Text cleaning and normalization |
| `translate_preface.py` | Preface translation |
| `translate.py` | Chapter translation |
| `transliterate.py` | Name normalization |
| `chunk_builder.py` | Chunk generation |
| `qa_validator.py` | Validation checks |
| `provenance.py` | Provenance tracking |
| `retrieval_eval.py` | Retrieval evaluation |
| `deepseek_client.py` | API client |
| `pipeline.py` | Pipeline orchestration |
| `run_pipeline.py` | Command-line entry point |

---

## Notes

- Translation is performed using DeepSeek models.
- All generated chunks retain source references and metadata.
- Outputs are designed for direct integration with RAG and search systems.
