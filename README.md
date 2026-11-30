# 🏥 Healthcare IT Job Scanner

An automated, privacy-first job aggregation and semantic filtering pipeline tailored for **Healthcare IT & Clinical Informatics** roles across **100 major US & Canadian hospital systems and health authorities**.

Powered by **Playwright** (dual-engine Workday API + generic career portal scraper) and **Local LLMs via Ollama (`qwen2.5:14b`)**, this tool eliminates repetitive job board browsing by pre-filtering clinical/non-IT noise and evaluating full job descriptions against custom candidate criteria locally on your GPU—at **\$0 API cost**.

---

## ✨ Key Features

- **Curated 100-Organization Target Pool (`targets.json`)**: Direct endpoints for 12 Workday-powered healthcare giants and 88 hospital systems & Canadian provincial health authorities.
- **Dual-Engine Scraping Architecture**:
  - **Engine A (Workday CXS API)**: Directly queries Workday internal JSON endpoints for fast pagination and clean JD extraction, with automatic fallback redirection to Engine B if a portal changes structure.
  - **Engine B (Generic Web Crawler)**: Handles custom ATS portals (Taleo, SelectMinds, custom career pages) using headless Chromium.
- **Two-Stage Hybrid Filtering**:
  - **Stage 1 — Rule-Based Pre-Filter (`blacklist.json`)**: Instantly drops 80%+ of irrelevant postings using 334 categorized root keywords (`clinical_and_medical`, `facilities_and_clerical`, `senior_and_executive`, `web_ui_noise`) before touching the GPU.
  - **Stage 2 — Local LLM Semantic Evaluation**: Uses Ollama (`qwen2.5:14b`) in strict JSON mode to verify location eligibility, years of experience, certification-after-hire policies, and visa/work authorization rules.
- **Production-Grade Resilience**:
  - **Incremental Deduplication (`seen_jobs.json`)**: Tracks up to 15,000 processed postings across runs.
  - **Excel-Safe CSV Writer**: Automatically writes to `all_matched_backup.csv` if `all_matched.csv` is locked open in Excel.
  - **Graceful `Ctrl+C` Interruption**: Saves progress and generates a partial summary report even if stopped mid-scan.

---

## 🏗️ Architecture

```text
targets.json (100 Health Systems)
       │
       ├──► Engine A: Workday JSON API ──┐
       └──► Engine B: Headless Web     ──┼──► Deduplication (seen_jobs.json)
                                         │
                                         ▼
                             Stage 1: Blacklist Filter
                             (334 non-IT/senior terms)
                                         │
                                         ▼
                             Stage 2: Ollama (qwen2.5:14b)
                             Semantic JD & Rule Matching
                                         │
                                         ▼
                         all_matched.csv + Summary Report
```

---

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.10+
- [Ollama](https://ollama.com) installed locally with the `qwen2.5:14b` model (or any preferred JSON-capable model):
  ```bash
  ollama pull qwen2.5:14b
  ```

### 2. Installation
```bash
git clone https://github.com
cd healthcare-it-job-scanner

pip install -r requirements.txt
playwright install chromium
```

### 3. Configure Your Candidate Profile
Copy the example profile and customize your background, target locations, and dealbreakers:
```bash
cp profile.example.json profile.json
```

### 4. Run the Scanner
```bash
python main.py
```
Matched roles are appended in real time to `all_matched.csv`, and a formatted text report (`Matched_Jobs_YYYY-MM-DD_HHMM.txt`) is generated upon completion.

---

## 📁 Project Structure

```text
healthcare-it-job-scanner/
├── main.py                  # Dual-engine scraper & Ollama semantic analyzer
├── targets.json             # 100 verified US & Canadian healthcare career endpoints
├── blacklist.json           # 334 categorized root keywords for fast title filtering
├── profile.example.json     # Template for candidate background & screening rules
├── requirements.txt         # Python dependencies
├── .gitignore               # Excludes personal logs, CSVs, and private profile.json
└── README.md                # Project documentation
```

---

## ⚠️ Disclaimer
This tool is built for personal job search automation and educational purposes. Please respect website terms of service and keep request rates reasonable (built-in randomized delays are included).
