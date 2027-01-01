# VendorPreflight for Python

Local, read-only checks for `.xlsx` questionnaires and controlled `.docx` files, plus a conservative comparison of supplied English MSA notice clauses. Runtime uses only the Python standard library. It makes no network requests, uploads, model calls or source-file changes.

These diagnostics are not independent verification, certification, legal advice, or a clean bill of health.

- [VendorPreflight](https://vendorpreflight.com)
- [Public benchmark matrix](https://vendorpreflight.com/benchmarks/security-questionnaire-lock-and-ai-writeback-matrix)
- [Public source and CC0 examples](https://github.com/fupo0208/vendor-preflight)

## Install and use

Requires Python 3.10 or newer. The secure local-file CLI targets macOS and POSIX systems with `O_NOFOLLOW` and directory file descriptors. Unsupported platforms fail closed for file operations. No third-party runtime dependency is installed.

Standard PyPI installation:

```sh
python -m pip install vendor-preflight
vendor-preflight questionnaire.xlsx --old-name "Former customer" --json
vendor-preflight report.docx --old-name "Former customer" --json
vendor-preflight questionnaire.xlsx --sheet Questions --question-col A --answer-col B --first-row 2 --last-row 50 --json
vendor-preflight questionnaire.xlsx --json --output new-private-report.json
vendor-preflight compare-msa AGREEMENT.txt QUESTIONS.txt --json
```

To install a reviewed local build without an index or dependency downloads:

```sh
python -m pip install --no-index --no-deps ./vendor_preflight-1.0.0-py3-none-any.whl
```

Without `--json`, the CLI prints a compact check/count/status table, or an MSA line/difference/unchecked/status table. `--json` retains the detailed structured report.

`--old-name` can be repeated up to 20 times (200 characters each). Phrase matching is literal and Unicode case-insensitive, not fuzzy matching or automatic discovery. For XLSX blank-answer checks, provide an explicit sheet, question column and answer column; unmapped questions are not guessed. First row defaults to 2, last row to the highest observed cell, bounded to 10,000 mapped rows. DOCX mapping flags are rejected.

Exit codes: **0** means no listed findings within the stated coverage, **2** means findings, differences or unchecked/out-of-scope MSA content require review, and **1** means failure or unsupported input. A protected cell is a structural observation; it is not automatically a warning unless it affects a mapped answer. A failed inspection is never reported as clean.

The input file is opened read-only. Optional output must be a new `.json` in an existing directory; it is created exclusively with mode `0600`. Existing files, source files and symlinks are never overwritten. The CLI authorizes only each explicitly named input/output's containing directory for that operation. The Python file helpers require explicit absolute allowed roots. Known credential paths and `.vpvault` are rejected. Do not place private reports in shared folders.

## What is checked

- **XLSX structure:** visible, hidden and veryHidden sheets; observed hidden rows/columns; cell, row, column and base-style protection; formulas including shared/array ranges; merged anchors; mapped blanks. This diagnoses potential writable positions and never unlocks or fills a cell.
- **Dropdowns:** standard and x14 lists with literal values, simple cross-sheet ranges and scoped names. Values must match exactly. Formula-derived lists, ambiguous names and unsupported references are explicitly unchecked. No formula is recalculated.
- **Old names:** supplied phrases in cells/sheet names, comments/authors, print headers/footers, core/app/custom metadata and threaded-comment person records. Five-layer CC0 fixture: 11 known matches. It does not remove anything. Images, charts, embeddings, caches and OCR are not interpreted and are flagged where present.
- **DOCX:** every OPC XML part is parsed, including headers, footnotes, glossary and XML declared at nonstandard part names. Existing insert/delete/move/property-change/range revision markup is counted separately from the tracking setting. Protection, permission markers, table counts and content-control locks/dropdowns are reported. Unknown/custom XML semantics and non-XML parts remain unchecked. No rendering or content-control filling is performed.
- **MSA text:** supplied UTF-8 `.txt` only; English incident, subprocessor and audit-notice topics; explicit timeframe, trigger and recipient fields. `90 days` versus `30 days` remains visible in structured differences and source line numbers. Business days are never silently converted into calendar time. Multiple clauses, missing fields, mixed topics, unmatched lines and legal cross-references are not guessed. Matching extracted fields is not a legal equivalence verdict.

## Languages and the separate hosted service

Local OOXML structure diagnostics and literal old-name matching work with Unicode text in **English (`en`), Japanese (`ja`), German (`de`), French (`fr`), Korean (`ko`), Portuguese (`pt`) and Spanish (`es`), plus Arabic (`ar`)**. The checks inspect supported file structures and supplied literal phrases; they do not translate documents or promise semantic questionnaire understanding in these languages. **MSA notice comparison uses English rules only.**

The separate [VendorPreflight hosted service](https://vendorpreflight.com) supports those eight languages for its supported cross-lingual evidence workflow. It offers **two-pass multimodal evidence verification**, review of conflicting signed-MSA commitments, and original-file export for supported `.xlsx` and controlled-table `.docx` files. Supported locks, dropdowns, formulas and embedded charts are preserved during writeback. This is bounded format support, not a guarantee for every Office feature or a legal conclusion.

Hosted processing uploads the files the user selects and follows the service's [processing and retention terms](https://vendorpreflight.com/trust). The Python package stays offline and read-only: it does not include that hosted workflow, multimodal model calls, translation or writeback. Zero upload applies to local inspection.

## Privacy and report compatibility

Reports use **`schemaVersion: "python-1"`**. This is not the npm JSON schema. The Python implementation adds DOCX and x14 coverage, and further limits report content. It omits filenames, sheet names, original document text, search phrases, customer names, editor identities, dropdown option text, protection hashes, salts and environment data. MSA output includes only numeric time fields and fixed known trigger/recipient phrases, with source line numbers. Keep it local: structure, counts and the input SHA-256 can still reveal information about a document.

Locations remain independently checkable: `sheetN` follows the 1-based workbook order; `partN` follows the 1-based Unicode-codepoint-sorted **non-directory** ZIP entry order; `elementIndex` is 1-based among matching elements in that XML part; DOCX table indexes follow table element order. XLSX rows and cell addresses are preserved. No source-content excerpts or arbitrary part names are needed. At most 2,000 coordinates per sheet are listed by default (Python API supports up to 10,000); omissions are counted. Other listed findings still retain their locations.

## Resource and format boundaries

Defaults: 20 MiB compressed input, 100 MiB expanded bytes, 20 MiB per entry, 2,500 ZIP entries, compression ratio 250, 500,000 XML nodes, depth 64, 40 MiB decoded XML characters including markup, 5 million counted comparisons, 250,000 cells and 100 sheets. XML is UTF-8 only. DTD/entity declarations, encrypted ZIP, ZIP64, macros, duplicate/unsafe ZIP paths and unsupported compression fail explicitly. There is no extraction and no external relationship fetching. MSA limits: 2 MiB per input, 5,000 non-empty lines, 16,000 characters per line, 500 relevant questions, 3 shown candidate line indexes and 128 KiB compact JSON output. General JSON output is bounded to 4 MiB.

These boundaries intentionally reject some valid but unsupported Office packages. They do not establish malware safety. Visual fidelity, password correctness, external targets, semantic customer-name variants and text in images are outside scope. This package neither provides the hosted paid service nor contains production filling, payment, signing or private-vault code.

## Development and attribution

Build tooling is setuptools/PEP 621; the runtime is standard library only. Tests use `unittest`, synthetic in-memory malicious fixtures and the public CC0 samples. Test setup replaces socket connect/DNS functions with denials; the offline wheel smoke harness also denies network in the child process. No test invokes a model or private service. Run:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m build --no-isolation
```

The public MIT Node checker, local-file boundary and MSA rules at `fupo0208/vendor-preflight` informed this separate Python implementation. MIT license: see `LICENSE`. Public synthetic fixtures retain CC0-1.0; see `tests/fixtures/CC0-NOTICE.txt`. Existing npm packages and MCP release binaries are not modified by this build.

Author: VendorPreflight — support@vendorpreflight.com
