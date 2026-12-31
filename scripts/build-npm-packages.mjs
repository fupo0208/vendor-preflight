#!/usr/bin/env node
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

const exec = promisify(execFile);
export const ROOT = fileURLToPath(new URL("../", import.meta.url));
export const PACKAGES = ["vendor-preflight", "vendor-preflight-mcp"];
export const CHECKER_FILES = [
  "vendor-preflight/src/checker.mjs",
  "vendor-preflight/src/local-files.mjs",
  "vendor-preflight/src/msa.mjs",
  "vendor-preflight/src/xml-reader.mjs",
  "vendor-preflight/LICENSE",
];
export const THIRD_PARTY_FILES = [
  "third-party/fflate/index.mjs",
  "third-party/fflate/package.json",
  "third-party/fflate/LICENSE",
  "third-party/xmldom/package.json",
  "third-party/xmldom/LICENSE",
  ...["conventions", "dom", "errors", "entities", "index", "dom-parser", "sax", "grammar"]
    .map((name) => `third-party/xmldom/lib/${name}.js`),
];
export const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");

async function sourceFile(relative) {
  const source = path.join(ROOT, relative);
  if (!(await fs.lstat(source)).isFile()) throw Error(`Expected regular file: ${relative}`);
  return fs.readFile(source);
}

export async function stagePackage(name, parent) {
  if (!PACKAGES.includes(name)) throw Error("Unsupported package name.");
  const target = path.join(parent, name);
  await fs.mkdir(target, { recursive: false, mode: 0o755 });
  const metadataBytes = await sourceFile(`${name}/package.json`);
  const metadata = JSON.parse(metadataBytes);
  if (metadata.name !== name || metadata.private !== false || metadata.license !== "MIT") {
    throw Error(`Public MIT source metadata required for ${name}.`);
  }
  for (const key of ["dependencies", "optionalDependencies", "peerDependencies", "bundleDependencies", "bundledDependencies"]) {
    if (Object.keys(metadata[key] || {}).length) throw Error(`${name} has registry dependencies: ${key}`);
  }
  const files = [...CHECKER_FILES, ...THIRD_PARTY_FILES];
  if (name === "vendor-preflight") files.push("vendor-preflight/bin/vendor-preflight.mjs");
  else files.push("vendor-preflight-mcp/bin/vendor-preflight-mcp.mjs", "vendor-preflight-mcp/src/server.mjs", "vendor-preflight-mcp/LICENSE");
  const manifest = {
    formatVersion: 1,
    package: name,
    version: metadata.version,
    sourceMetadataSha256: sha256(metadataBytes),
    runtimeDependencies: [],
    files: [],
  };
  async function write(relative, bytes, source = null, executable = false) {
    const filename = path.join(target, relative);
    await fs.mkdir(path.dirname(filename), { recursive: true, mode: 0o755 });
    await fs.writeFile(filename, bytes, { flag: "wx", mode: executable ? 0o755 : 0o644 });
    await fs.chmod(filename, executable ? 0o755 : 0o644);
    manifest.files.push({ path: relative, source, sha256: sha256(bytes), bytes: bytes.length });
  }
  for (const relative of files.sort()) {
    await write(`runtime/${relative}`, await sourceFile(relative), relative, relative.includes("/bin/"));
  }
  for (const basename of ["README.md", "LICENSE"]) {
    await write(basename, await sourceFile(`${name}/${basename}`), `${name}/${basename}`);
  }
  let notices = "# Third-party notices\n\nThis package vendors the following MIT-licensed source. No runtime package is fetched from npm. Original license texts follow; each runtime copy also retains its own LICENSE.\n";
  for (const [directory, repository] of [["fflate", "https://github.com/101arrowz/fflate"], ["xmldom", "https://github.com/xmldom/xmldom"]]) {
    const upstream = JSON.parse(await sourceFile(`third-party/${directory}/package.json`));
    const license = await sourceFile(`third-party/${directory}/LICENSE`);
    if (upstream.license !== "MIT" || !license.toString().includes("Permission is hereby granted")) {
      throw Error(`${directory} is not verified MIT source.`);
    }
    notices += `\n## ${upstream.name} ${upstream.version}\n\nSource: ${repository}\nVendored path: runtime/third-party/${directory}\n\n${license.toString().trim()}\n`;
  }
  await write("THIRD-PARTY-NOTICES.md", Buffer.from(notices));
  const stageMetadata = {
    ...metadata,
    bin: { [name]: `runtime/${name}/bin/${name}.mjs` },
    files: ["runtime/", "README.md", "LICENSE", "THIRD-PARTY-NOTICES.md", "BUILD-MANIFEST.json"],
  };
  delete stageMetadata.scripts;
  delete stageMetadata.devDependencies;
  if (stageMetadata.exports) {
    stageMetadata.exports = Object.fromEntries(Object.entries(stageMetadata.exports)
      .map(([key, value]) => [key, value.replace(/^\.\//, `./runtime/${name}/`)]));
  }
  if (name === "vendor-preflight-mcp" && stageMetadata.mcpName !== "io.github.fupo0208/vendor-preflight-mcp") {
    throw Error("MCP registry name is not the approved identity.");
  }
  await write("package.json", Buffer.from(JSON.stringify(stageMetadata, null, 2) + "\n"));
  manifest.files.sort((a, b) => a.path.localeCompare(b.path, "en"));
  await fs.writeFile(path.join(target, "BUILD-MANIFEST.json"), JSON.stringify(manifest, null, 2) + "\n", { flag: "wx", mode: 0o644 });
  return { target, manifest };
}

export async function packPackage(stage, destination, cache) {
  await fs.mkdir(destination, { recursive: true, mode: 0o755 });
  await fs.mkdir(cache, { recursive: true, mode: 0o700 });
  const { stdout } = await exec("npm", ["pack", stage, "--json", "--ignore-scripts", "--offline", "--pack-destination", destination], {
    cwd: stage,
    env: {
      ...process.env,
      npm_config_cache: cache,
      npm_config_userconfig: path.join(cache, "empty.npmrc"),
      npm_config_globalconfig: path.join(cache, "empty-global.npmrc"),
      npm_config_update_notifier: "false",
      npm_config_audit: "false",
      npm_config_fund: "false",
    },
    maxBuffer: 4 * 1024 * 1024,
  });
  const [result] = JSON.parse(stdout);
  const tarball = path.join(destination, result.filename);
  return { ...result, tarball, sha256: sha256(await fs.readFile(tarball)) };
}

export async function buildPackages(out) {
  const output = path.resolve(out);
  await fs.mkdir(output, { recursive: true, mode: 0o755 });
  const run = await fs.mkdtemp(path.join(output, "build-"));
  const records = [];
  for (const name of PACKAGES) {
    const stage = await stagePackage(name, run);
    records.push(await packPackage(stage.target, path.join(run, "tarballs"), path.join(output, "npm-cache")));
  }
  const report = { formatVersion: 1, stages: run, packages: records };
  const reportPath = path.join(run, "PACK-RESULTS.json");
  await fs.writeFile(reportPath, JSON.stringify(report, null, 2) + "\n", { flag: "wx", mode: 0o644 });
  return { reportPath, ...report };
}

async function main(args) {
  if (args.includes("--refuse-source-pack")) throw Error("Do not pack or publish a source subdirectory. Run node scripts/build-npm-packages.mjs --out PATH, then publish only its self-contained tarball.");
  if (args.includes("--help")) {
    console.log("Usage: node scripts/build-npm-packages.mjs [--out DIRECTORY]\nBuilds two self-contained local npm tarballs. Offline; never publishes or changes runtime source.");
    return;
  }
  let out = path.join(ROOT, "dist", "npm");
  for (let index = 0; index < args.length; index++) {
    if (args[index] === "--out" && args[index + 1]) out = args[++index];
    else throw Error(`Unknown or incomplete option: ${args[index]}`);
  }
  console.log(JSON.stringify(await buildPackages(out), null, 2));
}

if (process.argv[1] && (await fs.realpath(process.argv[1]).catch(() => null)) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
