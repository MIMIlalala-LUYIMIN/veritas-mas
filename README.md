# Veritas-MAS

Veritas-MAS is a local-first, bilingual workspace for organizing case materials, checking cited records, and preparing questions for human review. It does not decide legal outcomes.

## Quick start

Python 3.10 or newer is required. The core runtime and fictional walkthrough have no third-party dependencies.

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: . .venv/bin/activate
python -m pip install -e .
veritas-mas serve
```

Open the loopback address printed by the command. The service binds to the local computer and runs the fictional example without credentials or a provider call.

```sh
veritas-mas demo F02 --out review.md
veritas-mas demo F03 --format html --out review.html
```

The web desk also accepts pasted statements and TXT, Markdown, CSV, JSON, and DOCX files. PDF and media support are optional:

```sh
python -m pip install -e ".[pdf]"
python -m pip install -e ".[media]"
python -m pip install -e ".[dev]"
python -m pytest
```

Provider access is explicit. Enable the local server's provider mode or pass `--provider` to `run`, then set `OPENAI_BASE_URL`, `OPENAI_MODEL`, and optionally `OPENAI_API_KEY` in the process environment. Compatible chat-completions and responses-style endpoints are supported. No provider is called by the default demo or test suite.

## How it works

```mermaid
flowchart LR
  I[Statements and optional records] --> R1[Route 1 · context and citations]
  R1 -->|search key from inspected original| R2[Route 2 · scoped second-hop record check]
  R1 --> A[Symmetric review]
  R2 --> A
  A --> H[Human-reviewed evidence report]
```

With no dossier, the limited-information path checks numbered transcript passages and states what evidence remains missing. With records, the context reviewer passes observed keys to two separate dossier specialists. Every search, read, calculation, and exact quotation stays bound to one case ID. Neither absence of a record nor a video/audio pattern establishes intent.

The event stream is also an audit trail. Reports export to Markdown, stand-alone printable HTML, or JSON. API credentials are held in memory for one run and are excluded from trace events and reports.

## Fictional examples

All bundled cases are original teaching scenarios with invented organizations, people, and records:

- F02: a door controller clock and a later maintenance note.
- F03: a monitor purchase, discount, and payer records.
- CN01: a payment, return offset, and balance confirmation.
- CN02: a Chinese handover statement without an external dossier.

The guided walkthrough is fixture-specific. Edited or uploaded input runs in offline collection mode; this mode does not claim to assess truthfulness.

## Academic context

The related research literature includes RLTD (Pérez-Rosas et al., ACM ICMI 2015, DOI 10.1145/2818346.2820758). The dataset is not included. Researchers must obtain it independently from its authors and follow the original access and use terms.

## Boundaries

This tool is for organizing case materials, cross-checking records, and preparing questions. It is not legal advice or a basis for a judicial decision. Its relative support score is not a calibrated probability. A qualified legal professional must independently review every conclusion against the original case file.

The application parses documents locally. Users remain responsible for authority to process, protect, and retain the material they provide.

## Offline acceptance checks

Run `python -B -m pytest` from this directory. The release audit checks every shipped file; it rejects caches, generated exports, binary assets and local configuration as well as sensitive text. A developer environment may keep an ignored virtual environment locally, but move it outside the release directory for the final distribution audit.

The browser regression requires installed Chrome and the Playwright Node package. Set `VERITAS_TEST_PYTHON` to the Python executable and `VERITAS_TEST_OUTPUT` to an evidence directory outside this release, then run `node tests/chrome_offline.cjs`. It disables external DNS, blocks non-loopback requests and preserves the local HTTP/SSE connection. It exercises both desktop sizes, every fictional case, uploaded transcript and dossier routing, replay controls, audit views, themes and all exports. Screenshots and results are written only to the configured evidence directory.

Provider compatibility is covered by synthetic wire fixtures; live provider and optional media decoding require separate acceptance. Offline scores are teaching fixtures or neutral placeholders, not legal findings.

## Interface languages

The web workspace opens in English by default. Use the English / 中文 selector to switch, or open `/?lang=en` and `/?lang=zh` directly. Interface labels, generated review commentary and exported report headings follow the selected language. Original statements, records, citations and tool observations retain their source language. Switching languages starts a fresh workspace; export any completed report first.

## License

The original platform code, documentation and fictional demo cases are provided under the MIT License; see [LICENSE](LICENSE) for the full terms and copyright notice. Optional dependencies retain their own licenses. Uploaded case materials remain subject to their owners' rights and are not licensed by this project.
