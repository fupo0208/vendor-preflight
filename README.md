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
review, approval and customer-workbook export. The $49/$199/$299 one-time passes
cover hosted project allowances. Paying is not required to use these local MIT
tools. Hosted processing has its own upload and retention terms.

Reports and grades describe supported structures and literal matches, not
legal conclusions, security compliance or guaranteed confidentiality.

## License

MIT for the CLI/MCP code; the skill instructions state their own MIT-0 license.
Dependency licenses and notices remain with their original modules. No
third-party CAIQ, HECVAT or SIG questionnaire template is included.

## Directory listing

[View the Glama listing](https://glama.ai/mcp/servers/fupo0208/vendor-preflight) for source and directory metadata. The tools run locally over stdio; this project has no hosted HTTP MCP endpoint. A directory score is not a security certification.

The [AI Catalog](.well-known/ai-catalog.json) describes this local server without advertising a remote endpoint. Its installation metadata remains in [server.json](server.json).
