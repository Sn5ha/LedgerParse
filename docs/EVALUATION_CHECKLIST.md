# Evaluation Rubric Checklist (100 marks)

`[x]` = done and verified in this project. `[ ]` = still to be done by you (cannot be done for you).

## A. Code - 25 marks
- [x] Application runs locally with `python app.py`
- [x] Upload (drag and drop), pasted text, extract, JSON, validation, side-by-side view, editing, CSV export
- [x] PDF text extraction (PyMuPDF), image OCR (Tesseract), scanned-PDF fallback
- [x] Regex extraction for all required fields, `null` when not found, fields marked for review
- [x] Pydantic schema, rule-based validation with Valid / Warning / Error
- [x] Exactly 15 sample invoices + expected JSON + expected validation (`samples/`)
- [x] 89 automated tests pass (`python -m pytest -q`)
- [x] Actual accuracy report (`ACCURACY_REPORT.md`)
- [x] **Push to GitHub and make the repository public; paste the URL here:** https://github.com/Sn5ha/LedgerParse
- [ ] **Rehearse the live demonstration** (see `docs/VIVA_GUIDE.md`, section 5)

## B. Engineering Decisions - 25 marks
- [x] Python justified (OCR/text ecosystem, readable) - README section 4
- [x] Flask justified (4 routes, no need for a big framework) - README section 4
- [x] OCR + Regex justified, trade-offs and limits stated - README sections 4 and 12
- [x] Simple modular structure: extraction / validation / export / app / frontend - README section 6
- [x] Restrictions respected: no LLM, no paid API, no ML, no DB, no React, no Docker needed locally, no auth
- [x] Scope kept small (no dashboards, no extra pages)

## C. Logical Thinking - 25 marks
- [x] Extraction logic is one small function per field - `extraction/data_extractor.py`
- [x] Independent validation functions - `validation/validator.py`
- [x] You can explain the code: `docs/VIVA_GUIDE.md` (modules, data flow, example per module)
- [x] Errors and limitations identified honestly (README section 12; 3 real OCR misses in section 11)
- [x] Improvements listed (VIVA_GUIDE section 4)
- [ ] **Read the modules once and be able to explain, in your own words:** `extract_total`, `check_total`, `words_to_lines`, `safe_text`

## D. Security and Safety - 25 marks
- [x] Environment configuration via `.env` / `.env.example` (no secrets needed or committed)
- [x] `.gitignore` (excludes `.env`, caches, temp files)
- [x] Secure file handling: extension + signature check, size limit, random temp names, automatic cleanup (tested)
- [x] Input validation: file type, text length, JSON shape, Pydantic types/dates/numbers
- [x] Safe error handling: generic messages, no stack traces, no invoice text in logs
- [x] CSV formula-injection protection (tested)
- [x] Browser protections: Content-Security-Policy, `nosniff`, no `innerHTML`
- [x] Deployment configuration: `Procfile`, `Dockerfile`, gunicorn command, documented
- [ ] Docker image build and any real deployment are **not verified** - do not claim them unless you do it
- [x] No exposed credentials in the repository
