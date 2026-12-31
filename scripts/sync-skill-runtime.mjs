#!/usr/bin/env node
// MIT. Generates the self-contained skill runtime from the canonical CLI files.
import fs from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";

const scriptPath = fileURLToPath(import.meta.url);
const root = path.resolve(path.dirname(scriptPath), "..");
const skill = path.join(root, "skills/excel-security-questionnaire-preflight");
const sourceFiles = [
  "vendor-preflight/bin/vendor-preflight.mjs",
  "vendor-preflight/src/checker.mjs",
  "vendor-preflight/src/local-files.mjs",
  "vendor-preflight/src/msa.mjs",
  "vendor-preflight/src/xml-reader.mjs",
  "vendor-preflight/LICENSE",
  "third-party/fflate/index.mjs",
  "third-party/fflate/package.json",
  "third-party/fflate/LICENSE",
  "third-party/xmldom/package.json",
  "third-party/xmldom/LICENSE",
  "third-party/xmldom/lib/conventions.js",
  "third-party/xmldom/lib/dom-parser.js",
  "third-party/xmldom/lib/dom.js",
  "third-party/xmldom/lib/entities.js",
  "third-party/xmldom/lib/errors.js",
  "third-party/xmldom/lib/grammar.js",
  "third-party/xmldom/lib/index.js",
  "third-party/xmldom/lib/sax.js",
].sort();

const entrySource = `#!/usr/bin/env node
// MIT. Generated thin entry; inspection logic is the canonical CLI below.
import { main } from "./vendor-preflight/bin/vendor-preflight.mjs";
import { safeText } from "./vendor-preflight/src/checker.mjs";

try {
  if (Number(process.versions.node.split(".")[0]) < 22) {
    throw Error("This skill requires Node.js 22 or newer.");
  }
  const args = process.argv.slice(2);
  if (args.some((arg) => arg === "--interactive" || arg.startsWith("--interactive=") ||
    arg === "--output" || arg.startsWith("--output="))) {
    throw Error("The skill entry is read-only: interactive mode and report-file output are disabled.");
  }
  if (!args.length || args.includes("--help") || args.includes("-h")) {
    console.log("Self-contained VendorPreflight skill | Node.js 22+ | read-only\\n" +
      "Usage: node SKILL/scripts/vendor-preflight.mjs FILE.xlsx --json\\n" +
      "       node SKILL/scripts/vendor-preflight.mjs compare-msa AGREEMENT.txt QUESTIONS.txt --json\\n" +
      "Optional XLSX flags: --old-name TEXT, --sheet NAME --question-col B --answer-col C, --first-row N --last-row N\\n" +
      "No global CLI, package installation, model call, upload, interactive mode, or report-file output.");
    process.exitCode = args.length ? 0 : 1;
  } else {
    process.exitCode = await main(args);
  }
} catch (error) {
  console.error("Inspection not completed: " + safeText(error.message));
  process.exitCode = 1;
}
`;

const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");
async function regularBytes(base, name) {
  const parts = name.split("/");
  let current = base;
  for (let i = 0; i < parts.length; i++) {
    current = path.join(current, parts[i]);
    const stat = await fs.lstat(current);
    if (stat.isSymbolicLink() || (i < parts.length - 1 ? !stat.isDirectory() : !stat.isFile())) {
      throw Error(`Expected a regular source path: ${name}`);
    }
  }
  return fs.readFile(current);
}

async function safeDestination(name) {
  const parts = name.split("/");
  let current = skill;
  const initial = await fs.lstat(current);
  if (!initial.isDirectory() || initial.isSymbolicLink()) throw Error("Unsafe skill directory");
  for (let i = 0; i < parts.length; i++) {
    current = path.join(current, parts[i]);
    const stat = await fs.lstat(current).catch((error) => {
      if (error.code === "ENOENT") return null;
      throw error;
    });
    if (stat && (stat.isSymbolicLink() || (i < parts.length - 1 ? !stat.isDirectory() : !stat.isFile()))) {
      throw Error(`Unsafe generated path: ${name}`);
    }
  }
  return current;
}

async function prepare() {
  const entries = [];
  const sources = [];
  for (const name of sourceFiles) {
    const bytes = await regularBytes(root, name);
    entries.push({ path: `scripts/${name}`, bytes });
    sources.push({ source: name, target: `scripts/${name}`, sha256: sha256(bytes), bytes: bytes.length });
  }
  const license = entries.find((entry) => entry.path === "scripts/vendor-preflight/LICENSE").bytes;
  entries.push({ path: "scripts/LICENSE", bytes: license });
  entries.push({ path: "scripts/vendor-preflight.mjs", bytes: Buffer.from(entrySource) });
  const dependencies = [];
  for (const directory of ["fflate", "xmldom"]) {
    const packageEntry = entries.find((entry) => entry.path === `scripts/third-party/${directory}/package.json`);
    const metadata = JSON.parse(packageEntry.bytes.toString("utf8"));
    if (metadata.license !== "MIT") throw Error(`Expected reviewed MIT dependency: ${directory}`);
    dependencies.push({ name: metadata.name, version: metadata.version, license: metadata.license,
      licensePath: `scripts/third-party/${directory}/LICENSE` });
  }
  const notices = `# Bundled runtime notices\n\nThe generated CLI copy and thin entry retain the MIT license in scripts/LICENSE.\nThe instruction text's MIT-0 license does not replace runtime or dependency licenses.\n\n` +
    dependencies.map((dependency) => `- ${dependency.name} ${dependency.version}: MIT. Preserve ${dependency.licensePath}.\n`).join("") +
    "\nSources: https://github.com/101arrowz/fflate and https://github.com/xmldom/xmldom.\n" +
    "Exact copied files and source hashes are recorded in runtime-manifest.json.\n";
  entries.push({ path: "scripts/THIRD-PARTY-NOTICES.md", bytes: Buffer.from(notices) });
  const manifest = {
    schemaVersion: 1,
    generator: "scripts/sync-skill-runtime.mjs",
    generatorSha256: sha256(await fs.readFile(scriptPath)),
    sourceDigest: sha256(Buffer.from(sources.map((entry) => `${entry.source}\0${entry.sha256}\n`).join(""))),
    sources,
    generated: entries.filter((entry) => !sources.some((source) => source.target === entry.path))
      .map((entry) => ({ path: entry.path, sha256: sha256(entry.bytes), bytes: entry.bytes.length })),
    dependencies,
    instructionLicense: "MIT-0 for SKILL.md only",
    runtimeLicense: "MIT; retain the copied dependency licenses",
    publicationStatus: "Local artifact only; no platform acceptance or release implied",
  };
  entries.push({ path: "runtime-manifest.json", bytes: Buffer.from(JSON.stringify(manifest, null, 2) + "\n") });
  return { entries, manifest };
}

async function main() {
  const args = process.argv.slice(2);
  if (args.some((arg) => !["--dry-run", "--check"].includes(arg)) || new Set(args).size !== args.length || args.length > 1) {
    throw Error("Use sync-skill-runtime.mjs [--dry-run | --check]");
  }
  const mode = args[0] || "--sync";
  const { entries, manifest } = await prepare();
  const plan = [];
  for (const entry of entries) {
    const destination = await safeDestination(entry.path);
    const current = await fs.readFile(destination).catch((error) => {
      if (error.code === "ENOENT") return null;
      throw error;
    });
    const same = current !== null && current.equals(entry.bytes);
    plan.push({ path: entry.path, status: same ? "unchanged" : current ? "update" : "create",
      sha256: sha256(entry.bytes), bytes: entry.bytes.length });
    if (!same && mode === "--sync") {
      await fs.mkdir(path.dirname(destination), { recursive: true });
      await fs.writeFile(destination, entry.bytes, { mode: 0o644 });
    }
  }
  // Detect source drift during the operation rather than binding mixed snapshots.
  for (const source of manifest.sources) {
    if (sha256(await regularBytes(root, source.source)) !== source.sha256) {
      throw Error(`Source changed during sync; rerun after it settles: ${source.source}`);
    }
  }
  const changed = plan.filter((entry) => entry.status !== "unchanged").length;
  console.log(JSON.stringify({ mode, sourceFiles: manifest.sources.length, generatedFiles: entries.length,
    sourceDigest: manifest.sourceDigest, changedFiles: changed, writesPerformed: mode === "--sync" ? changed : 0,
    passed: mode !== "--check" || changed === 0, plan }, null, 2));
  if (mode === "--check" && changed) process.exitCode = 1;
}

main().catch((error) => { console.error(error.message); process.exitCode = 1; });
