# VendorPreflight read-only CLI

A local XLSX inspection library and CLI, plus a supplied-text MSA notice comparison.
Runs are free and unlimited. The supported-format and resource limits below protect
your machine; they are not paid usage quotas.

This package never rewrites a workbook, creates an evidence attestation, signs an
answer, reads or writes a `.vpvault`, calls a model, sends network requests, reads
environment variables, or collects telemetry. Optional `--output` writes a **new
JSON report** with mode `0600`; existing files cannot be overwritten.

## Run an audited local checkout

Requires Node.js 22 or later. The release includes its pinned readable runtime
dependencies; no compilation or registry dependency installation is needed.

```sh
node bin/vendor-preflight.mjs questionnaire.xlsx --json

node bin/vendor-preflight.mjs questionnaire.xlsx --json \
  --sheet Questions --question-col B --answer-col C \
  --first-row 2 --last-row 300 --old-name "Former Customer" \
  --output local-report.json

node bin/vendor-preflight.mjs compare-msa agreement.txt questions.txt --json
```

The installed local executable has the same interface:

```text
vendor-preflight FILE.xlsx --json
vendor-preflight compare-msa AGREEMENT.txt QUESTIONS.txt --json
```

This documentation does not instruct you to download an unverified public npm
package. Inspect the checkout and its lockfile before preparing dependencies.

## What XLSX inspection actually checks

- Blank answers only within an explicit question/answer mapping. Unmapped blank
  coverage is `NOT_ASSESSED`.
- The complete `sheetProtection` attributes, including `algorithmName`, hash,
  salt and spin count when present. Password hashes are **not verified, cracked,
  replaced or removed**. A SHA-512 protection record does not encrypt the file.
- Protection styles inherited from `cellStyleXfs`, explicit cell styles, enabled
  row styles, column styles and the default style. `locked="0"` and `locked="false"`
  are recognized. `applyProtection="0"` inherits the base protection instead of
  applying the local protection child. Invalid or unresolved styles are reported.
- Formula cells, explicit shared/array formula ranges and merged non-anchor
  coordinates are excluded from writable positions. Formulas and cached results
  are never recalculated. Unsupported formula/merge ranges remain unchecked.
- Standard literal, simple same-sheet/cross-sheet and scoped named list rules.
  Resolved dropdown options are returned with exact case and whitespace preserved.
  Dynamic/extended formulas and unresolved lists are `UNCHECKED`.
- Five stated residue layers: worksheet cells and names (including hidden sheets,
  rows and columns); classic/threaded comments and authors; print headers/footers;
  document core/app/custom properties; threaded-comment person records.
- External-link parts/relationships and unsupported embedded media/object parts.

`structure[].listedCoordinates` contains observed cells plus mapped answer
positions. The default cap is 2,000 positions per sheet; the library accepts
`maxCoordinates` up to 10,000. Counts describe those observed/mapped positions.
Uninstantiated blank cells in a formatted row, column, or whole worksheet are not
enumerated. `omittedCoordinateCount` and `coordinateCoverage` explicitly identify
partial output. Row and column style defaults remain available for inspection.

The A+–F grade is an explainable **presence-based heuristic**. Every deduction is
listed. It is not a probability, certification, compliance verdict or guarantee
that the workbook is safe to send. A workbook can receive a high grade while
unsupported content or unmapped answers remain unchecked.

## Text MSA comparison

`compare-msa` reads exactly two UTF-8 `.txt` files: supplied agreement text first,
questionnaire text second. It looks for English incident, subprocessor and audit
notice wording and compares explicit timeframes, triggers and recipients.

The result preserves supplied excerpts. Missing fields, nonnumeric timing,
multiple possible source paragraphs and unsupported wording are marked unchecked.
Business days are not converted into calendar hours. This does not interpret
cross-references, PDFs, images or OCR, and does not decide legal compliance,
enforceability, contractual breach, evidence sufficiency or whether a claim is true.

## Library interfaces shared with the MCP package

```js
import { checkWorkbook } from 'vendor-preflight';
import { compareMsaTexts } from 'vendor-preflight/msa';
import { readLocalFile } from 'vendor-preflight/local-files';

const { bytes, path } = await readLocalFile('/approved/questionnaire.xlsx', {
  allowedRoots: ['/approved'],
  extensions: ['.xlsx'],
  maxBytes: 20 * 1024 * 1024,
});
const report = checkWorkbook(bytes, { maxCoordinates: 2000 });
const comparison = compareMsaTexts(agreementText, questionnaireText);
```

`readLocalFile` requires explicit absolute roots, resolves canonical paths, checks
the actual opened file identity and rejects secret directories, credential
filenames, file symlinks and directory-symlink escapes. Only `.xlsx` and `.txt`
extensions can be allowed. It has no implicit environment-based configuration.

## Boundaries and limits

XLSX: 20 MiB compressed; 100 MiB expanded; 20 MiB per entry; 2,500 ZIP entries;
100 sheets; 250,000 cells; 1,000,000 XML nodes; 5,000,000 bounded comparisons;
10,000 mapped rows; 1,000 values per resolved list range. MSA: 2 MiB per text input
and 5,000 nonblank lines, 16,000 characters per line, 500 supported questions and
128 KiB total JSON output. At most three MSA candidate snippets of 600 characters
are displayed per question; true candidate counts, original line numbers and
truncation flags remain visible. Requests beyond these bounds fail explicitly as
unsupported instead of silently omitting questions. Unsupported ZIP64/split/encrypted archives, macros,
unsafe/duplicate ZIP paths, XML DTD/entities and malformed inspected XML fail.

Reports omit raw workbook cell/metadata values and search phrases, but intentionally
include filenames, sheet names, coordinates, dropdown options and protection
attributes. MSA reports contain supplied excerpts. Those fields can be sensitive.
Keep reports local and review them before sharing. When a host uses the MCP
adapter, tool output can enter that host's model-provider context even though this
library has no network code.

Exit codes: `0` no listed warnings; `2` findings or unchecked MSA coverage; `1`
inspection failed. No return code certifies a file as safe or compliant.

## Verification and license

```sh
node --test test/*.test.mjs
```

Tests cover byte-identical XLSX inputs, immutable text inputs, JSON-only report
creation, style/protection semantics, cross-sheet dropdowns, formula/merge regions,
five-layer locations, resource limits and explicit filesystem confinement.

MIT applies to this package's own code. Runtime dependencies remain under their
upstream MIT licenses; see `THIRD-PARTY-NOTICES.md`. No production backend,
billing code, workbook writer, evidence signer or Fact Vault implementation is
part of this package.
