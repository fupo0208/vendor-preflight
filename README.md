# VendorPreflight local tools

Read-only Excel security-questionnaire inspection, shared by a CLI, a stdio
MCP server, and an Agent Skill. The repository contains no hosted application,
workbook export engine, PDF/image verification pipeline, or evidence signer.

| Directory | Purpose |
| --- | --- |
| `vendor-preflight` | Offline XLSX inspector and local text notice comparison |
| `vendor-preflight-mcp` | Three read-only stdio MCP tools using the same inspector |
| `skills/excel-security-questionnaire-preflight` | Agent instructions requiring user-approved installation and explicitly selected local files |

The MIT functionality has no account, paid license check, usage quota, or
synthetic-only gate. ZIP/XML safety bounds and documented unsupported Excel
features apply equally to all files. Neither tool calls a model or an external
service. An MCP host may send returned data to its own model provider.

## Local checkout

Review the source and dependency lockfile first. With Node.js 22+:

```sh
npm ci --ignore-scripts
node vendor-preflight/bin/vendor-preflight.mjs --help
node vendor-preflight-mcp/bin/vendor-preflight-mcp.mjs --help
npm test
```

Dependency installation requires npm access unless dependencies are cached.
The actual checks run offline. Ask for consent before installing this tool on
someone else's computer; do not auto-install it from an agent instruction.

## Hosted software

[VendorPreflight](https://vendorpreflight.com) provides separate hosted evidence
review, approval and customer-workbook export. The $49/$199/$299 one-time passes
cover hosted project allowances. Paying is not required to use these local MIT
tools. Hosted processing has its own upload and retention terms.

Reports and grades describe supported structures and literal matches, not
legal conclusions, security compliance or guaranteed confidentiality.

## License

MIT for this repository's code. Dependency licenses and notices remain with
their original modules. No third-party CAIQ, HECVAT or SIG template is included.
