#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { zipSync } from "../third-party/fflate/index.mjs";

const ROOT = fileURLToPath(new URL("../", import.meta.url));
const FILENAME = "vendor-preflight-mcp.mcpb";
const DOWNLOAD_URL = `https://github.com/fupo0208/vendor-preflight/releases/download/mcp-v0.1.0/${FILENAME}`;
const RUNTIME_FILES = [
  "vendor-preflight/src/checker.mjs",
  "vendor-preflight/src/local-files.mjs",
  "vendor-preflight/src/msa.mjs",
  "vendor-preflight/src/xml-reader.mjs",
  "vendor-preflight/LICENSE",
  "vendor-preflight-mcp/bin/vendor-preflight-mcp.mjs",
  "vendor-preflight-mcp/src/server.mjs",
  "vendor-preflight-mcp/LICENSE",
  "third-party/fflate/index.mjs",
  "third-party/fflate/package.json",
  "third-party/fflate/LICENSE",
  "third-party/xmldom/package.json",
  "third-party/xmldom/LICENSE",
  ...["conventions", "dom", "errors", "entities", "index", "dom-parser", "sax", "grammar"]
    .map((name) => `third-party/xmldom/lib/${name}.js`),
];
const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");
const json = (value) => Buffer.from(JSON.stringify(value, null, 2) + "\n");

async function readSource(relative) {
  const filename = path.join(ROOT, relative);
  if (!(await fs.lstat(filename)).isFile()) throw Error(`Expected regular source file: ${relative}`);
  const real = await fs.realpath(filename);
  const root = await fs.realpath(ROOT);
  if (!real.startsWith(root + path.sep)) throw Error(`Source escapes the repository: ${relative}`);
  return fs.readFile(filename);
}

function checkManifest(manifest) {
  const config = manifest.user_config?.allowed_directory;
  const expectedArgs = [
    "${__dirname}/runtime/vendor-preflight-mcp/bin/vendor-preflight-mcp.mjs",
    "--allowed-dir", "${user_config.allowed_directory}",
  ];
  if (manifest.manifest_version !== "0.3" || manifest.version !== "0.1.0" ||
      manifest.name !== "vendor-preflight-mcp" || manifest.license !== "MIT" ||
      manifest.server?.type !== "node" || manifest.server.mcp_config?.command !== "node" ||
      manifest.server.entry_point !== "runtime/vendor-preflight-mcp/bin/vendor-preflight-mcp.mjs" ||
      JSON.stringify(manifest.server.mcp_config.args) !== JSON.stringify(expectedArgs) ||
      manifest.compatibility?.runtimes?.node !== ">=22" ||
      !config || config.type !== "directory" || config.required !== true ||
      config.multiple !== false || Object.hasOwn(config, "default") ||
      Object.keys(manifest.user_config).length !== 1 ||
      typeof manifest.description !== "string" || manifest.description.length > 100) {
    throw Error("MCPB manifest no longer matches the explicit local-directory distribution contract.");
  }
}

async function writeImmutable(filename, bytes) {
  try {
    await fs.writeFile(filename, bytes, { flag: "wx", mode: 0o644 });
    return false;
  } catch (error) {
    if (error.code !== "EEXIST") throw error;
    if (!(await fs.readFile(filename)).equals(bytes)) {
      throw Error(`Refusing to overwrite finalized output: ${filename}. Use a fresh output directory.`);
    }
    return true;
  }
}

export async function buildMcpb(outputDirectory) {
  const manifestBytes = await readSource("mcpb/manifest.json");
  const manifest = JSON.parse(manifestBytes);
  checkManifest(manifest);
  for (const directory of ["fflate", "xmldom"]) {
    const metadata = JSON.parse(await readSource(`third-party/${directory}/package.json`));
    const license = await readSource(`third-party/${directory}/LICENSE`);
    if (metadata.license !== "MIT" || !license.toString().includes("Permission is hereby granted")) {
      throw Error(`Missing original MIT license for ${directory}.`);
    }
  }
  const runtimeMetadata = JSON.parse(await readSource("vendor-preflight-mcp/package.json"));
  const entries = new Map();
  const files = [];
  const add = (name, bytes, source = null) => {
    if (entries.has(name)) throw Error(`Duplicate bundle entry: ${name}`);
    entries.set(name, bytes);
    files.push({ path: name, source, bytes: bytes.length, sha256: sha256(bytes) });
  };
  add("manifest.json", manifestBytes, "mcpb/manifest.json");
  for (const relative of RUNTIME_FILES) add(`runtime/${relative}`, await readSource(relative), relative);
  for (const name of ["LICENSE", "THIRD-PARTY-NOTICES.md"]) add(name, await readSource(name), name);
  add("package.json", json({
    name: manifest.name, version: manifest.version, private: true, type: "module",
    license: "MIT", engines: { node: ">=22" },
    description: manifest.description,
  }));
  files.sort((a, b) => a.path < b.path ? -1 : a.path > b.path ? 1 : 0);
  entries.set("BUILD-MANIFEST.json", json({
    formatVersion: 1, bundleVersion: manifest.version,
    runtimeVersion: runtimeMetadata.version, runtimeDependencies: [], files,
  }));

  // MCPB is ZIP. Fix order, timestamp, permissions and compression so identical
  // allowlisted source produces identical bytes across time zones and systems.
  const zipEntries = Object.fromEntries([...entries].sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0)
    .map(([name, bytes]) => [name, [bytes, {
      level: 9, mtime: new Date(1980, 0, 1, 0, 0, 0), os: 3,
      attrs: (name.includes("/bin/") ? 0o100755 : 0o100644) << 16,
    }]]));
  const bytes = Buffer.from(zipSync(zipEntries));
  if (!bytes.equals(Buffer.from(zipSync(zipEntries)))) throw Error("MCPB build is not deterministic.");
  const output = path.resolve(outputDirectory);
  await fs.mkdir(output, { recursive: true, mode: 0o755 });
  const artifact = path.join(output, FILENAME);
  const reused = await writeImmutable(artifact, bytes);
  // Compute the checksum from the finalized file, never a staging directory.
  const finalized = await fs.readFile(artifact);
  const fileSha256 = sha256(finalized);
  const server = {
    $schema: "https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json",
    name: "io.github.fupo0208/vendor-preflight-mcp",
    description: manifest.description,
    version: manifest.version,
    repository: { url: "https://github.com/fupo0208/vendor-preflight", source: "github" },
    packages: [{
      registryType: "mcpb", identifier: DOWNLOAD_URL, version: manifest.version,
      fileSha256, transport: { type: "stdio" },
    }],
  };
  await writeImmutable(path.join(output, "server.json"), json(server));
  await writeImmutable(path.join(output, "SHA256SUMS"), Buffer.from(`${fileSha256}  ${FILENAME}\n`));
  const result = {
    formatVersion: 1, filename: FILENAME, bytes: finalized.length, sha256: fileSha256,
    manifestVersion: manifest.manifest_version, bundleVersion: manifest.version,
    runtimeVersion: runtimeMetadata.version, entries: entries.size,
    runtimeDependencies: [], deterministic: true, downloadUrl: DOWNLOAD_URL,
  };
  await writeImmutable(path.join(output, "BUILD-RESULT.json"), json(result));
  return { artifact, reused, ...result };
}

async function main(args) {
  if (args.includes("--help")) {
    console.log("Usage: node scripts/build-mcpb.mjs [--out DIRECTORY]\nBuilds an offline, self-contained, deterministic MCPB. Never publishes. Existing differing output is not overwritten.");
    return;
  }
  let output = path.join(ROOT, "dist", "mcpb");
  for (let index = 0; index < args.length; index++) {
    if (args[index] === "--out" && args[index + 1]) output = args[++index];
    else throw Error(`Unknown or incomplete option: ${args[index]}`);
  }
  console.log(JSON.stringify(await buildMcpb(output), null, 2));
}

if (process.argv[1] && (await fs.realpath(process.argv[1]).catch(() => null)) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
