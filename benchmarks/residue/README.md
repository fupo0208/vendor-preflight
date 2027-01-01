# Five places a former customer's name can survive in an XLSX

The visible answer cells in this original **SYNTHETIC** workbook do not contain the
name being searched. `Synthetic Former Client` is deliberately placed elsewhere.
The public, offline CLI finds **11 locations across the five groups below**, while
leaving the XLSX byte-for-byte unchanged. The sample answers are demonstration
text, not claims about any company's security.

**This is detection, not automatic redaction.** The CLI does not remove names,
comments, properties or worksheets, and does not write back to the workbook.

- [Synthetic XLSX fixture](synthetic-five-layer-residue.xlsx)
- [Actual CLI JSON report](cli-report.json)
- [ZIP/XML-to-report verification](verification.json)
- [Reproducible generator](generate.mjs) and [XLSX SHA-256](SHA256SUMS)

## What the example proves

| Group | Deliberate residue in the ZIP/XML | Actual `oldNameMatches` locations |
|---|---|---|
| 1. Hidden / veryHidden tabs | `xl/workbook.xml` records the two visibility states; both hidden worksheet XML parts contain the old name in A1. | `HiddenArchive!A1`, `VeryHiddenArchive!A1` |
| 2. Classic and threaded comments | Classic note text and author, threaded comment text, and its person display name. | `xl/comments1.xml!C2`, `xl/comments1.xml [comment author]`, `xl/threadedComments/threadedComment1.xml!C3`, `xl/persons/person.xml [comment person]` |
| 3. Print headers / footers | `oddHeader` and `oddFooter` in `xl/worksheets/sheet1.xml`. | `Questions![oddHeader]`, `Questions![oddFooter]` |
| 4. Core metadata | `creator` and `lastModifiedBy` in `docProps/core.xml`. | `docProps/core.xml [creator]`, `docProps/core.xml [lastModifiedBy]` |
| 5. Custom properties | The `PreviousCustomer` property's value in `docProps/custom.xml`. | `docProps/custom.xml [custom-property]` |

These are this example's five groups. The CLI's `coverage.leakLayers` groups core,
app and custom properties together and lists threaded-comment persons separately;
this example separates core/custom and keeps persons with comments. Nothing is
added to, or hidden from, the actual report to force a five-group count.

The generator checks both the package XML and the corresponding locations in the
CLI report. It also compares the SHA-256 before and after inspection. It uses only
this repository's public code and bundled MIT dependencies; no backend writer,
commercial engine, model, upload, account or new dependency is involved.

## Reproduce from the repository root

Use Node.js 22 or later. No dependency installation is required.

```sh
node benchmarks/residue/generate.mjs
```

This writes the synthetic XLSX, CLI report, verification JSON and checksum **only
inside this example directory**, replacing those generated example files on repeat
runs. The fixture is deterministic. The CLI report's `checkedAt` timestamp changes
on each actual run.

To run the same read-only check directly:

```sh
node vendor-preflight/bin/vendor-preflight.mjs \
  benchmarks/residue/synthetic-five-layer-residue.xlsx \
  --old-name "Synthetic Former Client" \
  --sheet Questions --question-col B --answer-col C \
  --first-row 2 --last-row 3 --json
```

The expected exit code is **2: review findings**, not a failed inspection. The
unmodified CLI's JSON is saved as `cli-report.json`; `verification.json` connects
its 11 matching locations to the source XML. The generator does not call any
cleanup API or alter the supplied CLI.

## Review and remove residue manually, then scan again

Work on a separate copy and confirm that the workbook owner permits each change.
Menu names vary between spreadsheet applications and versions.

1. **Hidden tabs:** inspect both `HiddenArchive` and `VeryHiddenArchive`, including
   their cells and tab names. A `veryHidden` tab is not shown in Excel's ordinary
   Unhide dialog. An authorized maintainer must use an editor that exposes that
   visibility setting (for example, Excel's worksheet Properties in the Visual
   Basic Editor). Remove or replace obsolete content; check formulas and links
   before deleting a sheet.
2. **Comments:** inspect both classic Notes and threaded Comments, their authors,
   and resolved threads. Delete obsolete comments with the spreadsheet editor;
   merely resolving a thread need not remove it. After saving, check whether
   threaded-comment person records still contain the former name.
3. **Headers and footers:** inspect Page Setup / Header-Footer and print preview.
   Also inspect first-page and even-page variants where present. Edit the unwanted
   text and save the copy.
4. **Core properties:** inspect document author and last-saved-by information.
   Excel's Document Inspector / Document Properties and Personal Information can
   help remove this data from a copy. The application may add the current author
   again when saving, so recheck the saved file.
5. **Custom properties:** inspect Advanced Properties / Custom. Remove or replace
   the obsolete `PreviousCustomer` property, then save. Do not assume that editing
   the visible title removes custom properties.

Run the CLI again on the **saved copy**, with the exact former name and any known
variants supplied using additional `--old-name` flags. Review `oldNameMatches`
and all other findings. A report can still exit 2 because comments or metadata
remain even when the searched name has no matches. Do not claim a file is safe
solely because its name-match list is empty or its hygiene grade is high.

## Coverage limits

- Matching is case-insensitive literal text supplied by the user. It does not
  discover unknown client names, infer spelling variants or decide what must be
  removed.
- Core metadata coverage is limited to fields supported by the public checker;
  this example demonstrates `creator` and `lastModifiedBy`, not every possible
  core-property field. App metadata and other supported locations are described
  in the [CLI documentation](../../vendor-preflight/README.md).
- Images, logos, screenshot text and embedded objects are not decoded or OCR'd.
  A name stored in a picture can remain undetected. This is an XLSX example, not a
  PDF or DOCX residue scan.
- Formula results are not recalculated. Excel rendering, repair prompts and
  version-specific threaded-comment presentation are not validated by this run.
- A maintainer can inspect the XML paths above, but deleting arbitrary ZIP parts
  can break relationships or the workbook. This example provides no ZIP redactor.
- Reports omit raw cell/metadata values and search phrases, but filenames, sheet
  names and supported dropdown options can still reveal information. Keep reports
  from real customer files private until reviewed.

## License

The original synthetic XLSX and generated JSON/checksum data are dedicated under
[CC0-1.0](LICENSE-DATA.txt). The generator and this documentation use the
repository's [MIT license](../../LICENSE). Bundled dependencies retain their own
licenses; the CC0 dedication does not apply to their code.
