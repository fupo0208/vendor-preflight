# An OOXML save is not a preservation guarantee

Use a ZIP/XML comparison of the actual returned file when workbook fidelity matters. This experiment measures the default file-read/file-write paths of **SheetJS Community Edition 0.20.3** and **ExcelJS 4.4.0** on one synthetic CC0 workbook. It does not rank the products or evaluate every configuration.

**The unmodified public sample does not load in ExcelJS 4.4.0:** its `docProps/core.xml` contains a `dc:rights` element, and that parser rejects it. No ExcelJS output exists for that primary test. The ExcelJS export results below therefore use a clearly identified derivative that removes only that element. This metadata compatibility result says nothing about all official Excel templates, nor does this experiment certify the sample against every OOXML schema rule.

## What was tested

The primary input is the exact [published before workbook](../samples/cc0-synthetic-enterprise-questionnaire-before.xlsx), also available [from the live site](https://vendorpreflight.com/assets/samples/cc0-synthetic-enterprise-questionnaire-before.xlsx).

SHA-256: `4a5bda57f8f8fde70306d9f843555f91a6c4286e4d81f98b7157715376671156`.

It contains three worksheets with `SHA-512` protection XML, one x14 cross-sheet list validation over `C5:C14`, one embedded chart, and three `COUNTIF` formulas. The protection hash/salt attributes are **synthetic markers**. This is a structural preservation test, not password cracking, password strength measurement, or a claim that worksheet protection provides confidentiality.

Three inputs are generated or selected by the script:

| Input | Changes to the public file |
| --- | --- |
| `published-x14` | None. Exact source bytes. |
| `metadata-compatible-x14` | Remove only `dc:rights` from `docProps/core.xml`. All other ZIP entry payloads remain identical. The derivative remains CC0. |
| `standard-control` | Starting from the metadata-compatible derivative, replace its one x14 validation extension with a native inline list validation on the same `C5:C14` cells. All other ZIP entry payloads remain identical. |

The original file has **no native/standard validation element**. The separate standard control avoids treating an absent feature as a successful preservation test. It tests an inline list, not every type of native or cross-sheet validation.

## Observed results

Run: 2027-01-01, Node 24.18.0. The script made no cell edits. Counts refer to actual output ZIP contents, not library object models.

| Input / library | Exact SHA-512 protection XML attributes | x14 list validation | Native list validation | Embedded chart part | COUNTIF formulas |
| --- | --- | --- | --- | --- | --- |
| Original / SheetJS 0.20.3 | 0 of 3 retained | 0 of 1 retained | Not present in input | 0 of 1 retained | 3 of 3 retained |
| Original / ExcelJS 4.4.0 | No output: read rejected `dc:rights` | No output | No output | No output | No output |
| Metadata-compatible x14 / SheetJS 0.20.3 | 0 of 3 retained | 0 of 1 retained | Not present in input | 0 of 1 retained | 3 of 3 retained |
| Metadata-compatible x14 / ExcelJS 4.4.0 | **3 of 3 retained** | 0 of 1 retained | Not present in input | 0 of 1 retained | 3 of 3 retained |
| Standard control / SheetJS 0.20.3 | 0 of 3 retained | Not present in input | 0 of 10 cells retained | 0 of 1 retained | 3 of 3 retained |
| Standard control / ExcelJS 4.4.0 | **3 of 3 retained** | Not present in input | **All 10 cells retained** | 0 of 1 retained | 3 of 3 retained |

ExcelJS wrote two overlapping native validation rules (`C10:C14` and `C5:C14`) with identical list values. The comparison checks cell coverage and values, so it does not mislabel that representation change as lost validation. The three protection XML records were byte-for-byte equal at the attribute-value level in the ExcelJS derivatives. Do not summarize these results as “both libraries remove locks.”

Evidence: [machine-readable results](results/results.json), [independent ZIP recheck](results/independent-recheck.json), and the small `*.xml-diff.txt` files in [results](results/). Password-hash/salt marker values are omitted from displayed excerpts; exact attribute fingerprints remain in the data.

## Reproduce

Requirements: Node 22+ and Python 3.9+. Installation uses the network; the experiment itself does not. Run from this directory:

```sh
npm ci --prefix dev --ignore-scripts --no-audit --no-fund --cache generated/npm-cache
node run.mjs
python3 recheck.py
```

An optional file argument changes the input path, but this fixture-specific experiment expects the named worksheets and metadata of the supplied CC0 workbook. It is not a generic upload processor.

This run was also executed with network access denied to the entire process tree on macOS:

```sh
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' node run.mjs
```

The file-write operations are exactly:

```js
const workbook = XLSX.readFile(input);
XLSX.writeFile(workbook, output);
```

```js
const workbook = new ExcelJS.Workbook();
await workbook.xlsx.readFile(input);
await workbook.xlsx.writeFile(output);
```

`inspect.py` then independently reads each exported ZIP using Python's standard `zipfile` and namespace-aware `ElementTree`. It inspects protection attributes, validation definitions and covered cells, chart parts, and formula strings. Generated workbooks and dependencies stay under ignored directories. `results/` is the shareable evidence snapshot; output ZIP timestamps and full-file hashes may differ on another run while the feature findings remain reproducible.

## Sources, versions, and limits

- SheetJS installation documentation recommends the official **0.20.3 CDN tarball**, which is pinned directly rather than using the older npm `xlsx` registry package: [Node installation](https://docs.sheetjs.com/docs/getting-started/installation/nodejs/) and [write options](https://docs.sheetjs.com/docs/api/write-options/). License: Apache-2.0.
- ExcelJS **4.4.0** was the npm `latest` version when checked: [registry metadata](https://registry.npmjs.org/exceljs/latest), [versioned read/write documentation](https://github.com/exceljs/exceljs/blob/v4.4.0/README.md#reading-xlsx), and [MIT license](https://github.com/exceljs/exceljs/blob/v4.4.0/LICENSE).
- [sources.json](sources.json) records the checks; the isolated [dependency lock](dev/package-lock.json) pins actual downloads and integrity values. These are benchmark-only dependencies and do not change the released CLI/MCP packages.
- This tests basic default calls, not paid editions, manual reconstruction, raw ZIP patching, alternative options, other versions, or all possible workbooks. It does not measure PDF rendering, visual layout, formula recalculation, AI answer accuracy, or legal compliance. Retaining formula text does not establish that its cached displayed value is current.
- Removing chart/validation parts in these specific exports is an observed structural result. It is not a security-vulnerability finding or an evaluation of either project's overall quality. Both projects provide useful documented APIs.
- No commercial VendorPreflight writeback code is imported. This directory only contains the experiment and its inspection code; the source fixtures and derived workbooks are CC0-1.0, and the harness uses this repository's MIT license.
