# VendorPreflight local tools

> **Supply-Chain Security Notice** — The official source is
> [fupo0208/vendor-preflight](https://github.com/fupo0208/vendor-preflight).
> GitHub installation and SHA-256-checked `.mcpb` Release assets provide
> independent distribution routes. Public npm packages are official only when
> their maintainer is `vendorpreflight` and their repository points here. Do not
> trust a similar package name or a search result alone. Both official npm packages
> are published at `1.0.0`; the GitHub and MCPB routes remain available independently.

Read-only Excel security-questionnaire inspection, shared by a CLI, a stdio
MCP server, and an Agent Skill. The repository contains no hosted application,
workbook export engine, PDF/image verification pipeline, or evidence signer.

| Directory | Purpose |
| --- | --- |
| `vendor-preflight` | Offline XLSX inspector and local text notice comparison |
| `vendor-preflight-mcp` | Three read-only stdio MCP tools using the same inspector |
| `skills/excel-security-questionnaire-preflight` | Self-contained local skill with readable scripts and explicitly selected local files |

The MIT functionality has no account, paid license check, usage quota, or
synthetic-only gate. ZIP/XML safety bounds and documented unsupported Excel
features apply equally to all files. Neither tool calls a model or an external
service. An MCP host may send returned data to its own model provider.

## Seven-language regulations and local checker index

Start with the relevant regulation or framework context, then inspect the
workbook locally. The browser checker sends **0 file bytes** to the server and
needs no account. Japanese and German guides link to the shared English checker;
French, Korean, Portuguese and Arabic have localized checker pages.

| Language | Regulation / framework context and practical guide | Zero-upload Excel checker |
| --- | --- | --- |
| English | [NIS2 text](https://eur-lex.europa.eu/eli/dir/2022/2555/oj/eng) · [SOC 2 / ISO evidence in locked Excel](https://vendorpreflight.com/soc2-iso-locked-excel-questionnaire) | [Check locally](https://vendorpreflight.com/security-questionnaire-checker#free-checker) |
| 日本語 | [個人情報保護法・関連法令](https://www.ppc.go.jp/personalinfo/legal/) · [日本語規程から英語質問票へ、原文引用を確認](https://vendorpreflight.com/ja/security-checksheet-japanese-policy-verbatim-citation) | [無料ローカル検査（英語UI）](https://vendorpreflight.com/#free-checker) |
| Deutsch | [NIS2-Richtlinie](https://eur-lex.europa.eu/eli/dir/2022/2555/oj/deu) · [Richtlinie vs. Betriebsnachweis](https://vendorpreflight.com/de/nis2-richtlinie-vs-betriebsnachweis-excel) | [Lokal prüfen (englische Oberfläche)](https://vendorpreflight.com/#free-checker) |
| Français | [Règlement DORA](https://eur-lex.europa.eu/eli/reg/2022/2554/oj/fra) · [Questionnaires NIS2 / DORA](https://vendorpreflight.com/fr/questionnaire-securite-fournisseur-excel) | [Vérifier sans téléverser](https://vendorpreflight.com/fr/questionnaire-securite-fournisseur-excel#free-checker) |
| 한국어 | [개인정보 보호법](https://www.law.go.kr/법령/개인정보보호법) · [공급업체 보안 점검표](https://vendorpreflight.com/ko/vendor-security-checklist-excel) | [업로드 없는 로컬 검사](https://vendorpreflight.com/ko/vendor-security-checklist-excel#free-checker) |
| Português | [Lei Geral de Proteção de Dados — LGPD](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm) · [Questionário de fornecedores](https://vendorpreflight.com/pt/questionario-seguranca-fornecedores-lgpd-excel) | [Inspecionar sem enviar](https://vendorpreflight.com/pt/questionario-seguranca-fornecedores-lgpd-excel#free-checker) |
| العربية | [بوابة حماية البيانات الشخصية — PDPL](https://dgp.sdaia.gov.sa/wps/portal/pdp/home) · [جاهزية جداول SACS-210 المنضبطة قبل التدقيق](https://vendorpreflight.com/ar/aramco-sacs210-ccc-readiness-docx) | [افحص Excel محلياً دون رفع](https://vendorpreflight.com/ar#free-checker) |

These links explain context, not legal advice, regulatory approval or a
compliance certificate. Frameworks such as SOC 2, ISO and SACS-210 are distinct
from legislation. Local structure checks do not assess full regulatory compliance.

## Same-source CC0 before / after files and reproducible checks

The following **synthetic, CC0-1.0** files are byte-for-byte copies of the samples
served by the verified hosted release. They include real OOXML structures, not
screenshots: an Excel pair and a controlled bilingual Word table pair.

| Format | Before | After | Live source |
| --- | --- | --- | --- |
| `.xlsx` | [Blank questionnaire](benchmarks/samples/cc0-synthetic-enterprise-questionnaire-before.xlsx) | [Example completed workbook](benchmarks/samples/cc0-synthetic-enterprise-questionnaire-after.xlsx) | [Before](https://vendorpreflight.com/assets/samples/cc0-synthetic-enterprise-questionnaire-before.xlsx) · [After](https://vendorpreflight.com/assets/samples/cc0-synthetic-enterprise-questionnaire-after.xlsx) |
| Controlled `.docx` | [Blank bilingual table](benchmarks/samples/cc0-synthetic-controlled-bilingual-report-before.docx) | [Example completed table](benchmarks/samples/cc0-synthetic-controlled-bilingual-report-after.docx) | [Before](https://vendorpreflight.com/assets/samples/cc0-synthetic-controlled-bilingual-report-before.docx) · [After](https://vendorpreflight.com/assets/samples/cc0-synthetic-controlled-bilingual-report-after.docx) |

See [sample provenance and SHA-256](benchmarks/samples/provenance.json),
[checksums](benchmarks/samples/SHA256SUMS) and the [CC0 dedication](benchmarks/samples/LICENSE).
The published Node.js CLI/MCP inspects `.xlsx`; these Word files demonstrate the
separate hosted controlled-table workflow and do not add Word support to the Node.js CLI.

- [SheetJS / ExcelJS XML round-trip evidence](benchmarks/roundtrip/): pinned
  versions, the exact read/write commands, and measured changes to sheet locks,
  dropdown XML, charts and formulas. Results apply to this fixture and tested
  configuration; they do not characterize every version or integration.
- [Five-layer former-client residue example](benchmarks/residue/): synthetic
  hidden sheets, comments, print headers/footers, core metadata and custom
  properties. Reproduce the read-only scan, review the reported locations,
  remove unwanted text in your authoring tool and scan again. A clean literal
  scan is not proof of complete anonymization.

Observed default read/write results on this synthetic fixture:

| Library and input | SHA-512 protection XML | Extended `x14` dropdown | Embedded chart | `COUNTIF` formulas |
| --- | --- | --- | --- | --- |
| SheetJS CE 0.20.3, original sample | 3 → 0 | 1 → 0 | 1 → 0 | 3 → 3 |
| ExcelJS 4.4.0, original sample | Read stops at the sample's `dc:rights` metadata; no output was produced | — | — | — |
| ExcelJS 4.4.0, explicitly derived sample with only `dc:rights` removed | All 3 protection attribute sets retained | 1 → 0 | 1 → 0 | 3 → 3 |

The separate standard-dropdown control is retained by ExcelJS and lost in this
SheetJS round trip. The [full comparison](benchmarks/roundtrip/) includes that
control, exact XML evidence and the derivation steps. Protection values in these
CC0 fixtures are synthetic markers; this measures XML preservation, not password
cracking or password strength. No library source or runtime is changed here.

## Local checkout

Review the source first. With Node.js 22+, no dependency installation or
compilation is required:

```sh
node vendor-preflight/bin/vendor-preflight.mjs --help
node vendor-preflight-mcp/bin/vendor-preflight-mcp.mjs --help
npm test
```

Use only documents you own or are explicitly authorized to process. Select the
local files and permitted directories yourself. Reports may contain filenames,
sheet names, dropdown values and text excerpts; review them before sharing or
using an MCP host. The actual checks run offline.

## Published npm packages

Both packages are maintained by [`vendorpreflight`](https://www.npmjs.com/~vendorpreflight)
and point to this repository. Node.js 22+ is required.

```sh
npx vendor-preflight --help
npx vendor-preflight-mcp --help
npm install --global --ignore-scripts vendor-preflight@1.0.0 vendor-preflight-mcp@1.0.0
```

Before starting the MCP server, explicitly choose its permitted local directory:

```sh
npx vendor-preflight-mcp --allowed-dir /path/to/questionnaires
```

Package pages: [CLI 1.0.0](https://www.npmjs.com/package/vendor-preflight/v/1.0.0)
and [MCP 1.0.0](https://www.npmjs.com/package/vendor-preflight-mcp/v/1.0.0).
Installation can use the network; the three inspections run locally without
model calls, uploads, or workbook edits. A host may still send reports to its model.

## GitHub distribution

The root is private to npm publishing and exposes both executables for GitHub
installation. Review a release or immutable commit before running downloaded code.

```sh
npx -y github:fupo0208/vendor-preflight --help
npx -y -p github:fupo0208/vendor-preflight vendor-preflight-mcp --help
```

Installation downloads code; subsequent inspection runs offline. The two runtime
dependencies, fflate and xmldom, are vendored as readable MIT source with their
original licenses. There are no registry runtime dependencies.

For an agent skill, inspect `skills/excel-security-questionnaire-preflight` first.
Its instructions invoke the accompanying local Node script, never silently
download and run remote code. The separate `skills` installer is third-party
software, not part of this repository.

## Released MCP bundle and skill

[Download `vendor-preflight-mcp.mcpb` (0.1.0)](https://github.com/fupo0208/vendor-preflight/releases/download/mcp-v0.1.0/vendor-preflight-mcp.mcpb)
from the [GitHub Release](https://github.com/fupo0208/vendor-preflight/releases/tag/mcp-v0.1.0).
Verify this exact SHA-256 before importing it into a compatible desktop host:

```text
dbba1a7732a4e4ab53d5cc1f1ac213ad6a3c05056b9d3f04f5d6c2b19e848a51
```

The bundle version is separate from the npm package version. This checksum
identifies the artifact; it is not a digital signature or platform endorsement.
The official [MCP Registry record](https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.fupo0208/vendor-preflight-mcp)
is active under `io.github.fupo0208/vendor-preflight-mcp`.

The self-contained skill is published at
[ClawHub](https://clawhub.ai/fupo0208/excel-security-questionnaire-preflight).
You can also add the repository skill with the separate Skills installer:

```sh
npx skills add fupo0208/vendor-preflight --skill excel-security-questionnaire-preflight
```

Review that third-party installer separately. The installed skill invokes its
bundled readable scripts; none of these channels adds workbook writing, PDF
inspection, vault decryption, or paid entitlement requirements.

## Building release artifacts

The source subdirectories use shared relative imports. Build self-contained npm
artifacts instead of publishing a source subdirectory:

```sh
node scripts/build-npm-packages.mjs --out /tmp/vendorpreflight-npm-build
```

The staging build copies runtime source without transformation, retains original
licenses, removes lifecycle scripts and emits per-file SHA-256 manifests. Each
tarball must be unpacked and tested before publishing. `.mcpb` releases contain
the same read-only MCP runtime, require Node.js 22+, and ask for one permitted
local directory. Verify the final asset against the SHA-256 in the release.

## Hosted software

[VendorPreflight](https://vendorpreflight.com) provides separate hosted evidence
review, approval and original-file export. [Try the first 10 substantive security
questions free](https://vendorpreflight.com/workspace), skipping company-name and
other identity/header rows, with an unwatermarked export in supported `.xlsx`
and controlled-table `.docx` formats. Supported sheet locks, dropdowns, formulas
and embedded charts are preserved. Optional signed MSA evidence helps flag
conflicting commitments for review; it does not provide legal conclusions.

The **$49 Single Project Pass** includes hosted multimodal processing with no
API key setup. The $49/$199/$299 one-time passes cover their stated project
allowances. Hosted processing supports English, Japanese, German, French,
Korean, Portuguese, Spanish and Arabic. Paying is not required to use these
local MIT tools. Online trials and hosted processing upload selected files and
have their own [retention and processing terms](https://vendorpreflight.com/trust);
the zero-upload claim applies to the local checker.

Reports and grades describe supported structures and literal matches, not
legal conclusions, security compliance or guaranteed confidentiality.

## License

MIT for the CLI/MCP code; the skill instructions state their own MIT-0 license.
Dependency licenses and notices remain with their original modules. No
third-party CAIQ, HECVAT or SIG questionnaire template is included. The synthetic
samples and fixture data in `benchmarks/` use the stated CC0-1.0 dedication;
benchmark scripts use MIT. These additions do not republish npm 1.0.0 packages
or replace the `mcp-v0.1.0` Release asset and checksum above.

## Directory listing

[View the Glama listing](https://glama.ai/mcp/servers/fupo0208/vendor-preflight) for source and directory metadata. The tools run locally over stdio; this project has no hosted HTTP MCP endpoint. A directory score is not a security certification.

The [AI Catalog](.well-known/ai-catalog.json) describes this local server without advertising a remote endpoint. Its installation metadata remains in [server.json](server.json).


## Python package

The separate [Python package](python/) adds offline, read-only `.xlsx` and
controlled `.docx` diagnostics, plus supplied-text English MSA notice comparison.
It uses the Python standard library only and returns the distinct `python-1`
JSON schema or a compact terminal table. It makes no network requests, uploads,
model calls or original-file edits.

```sh
python -m pip install vendor-preflight
vendor-preflight questionnaire.xlsx --old-name "Former customer" --json
vendor-preflight report.docx --json
vendor-preflight compare-msa AGREEMENT.txt QUESTIONS.txt --json
```

Requires Python 3.10+; secure local-file commands require supported POSIX file
operations. [The Python README](python/README.md) documents local-wheel
installation, coverage, privacy, explicit XLSX mapping and resource limits.
Unicode structure and literal-phrase checks cover EN/JA/DE/FR/KO/PT/ES/AR text;
this is not a claim of multilingual semantic understanding. MSA rules are English
only. The separate hosted eight-language, two-pass multimodal evidence and
supported original-file export workflow is described there with its upload
boundary. This Python addition does not republish either npm package or replace
the existing MCP release asset.
