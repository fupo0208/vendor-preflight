import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { execFile, spawn } from "node:child_process";
import { promisify } from "node:util";
import { builtinModules } from "node:module";
import { createHash } from "node:crypto";
import { buildPackages, packPackage, sha256, ROOT } from "../../scripts/build-npm-packages.mjs";
import { archive, parts } from "./fixture.mjs";

const exec = promisify(execFile);
const output = path.resolve(process.env.VP_NPM_TEST_OUT || path.join(ROOT, "dist", "npm-tests"));

async function filesIn(directory, prefix = "") {
  const output = [];
  for (const entry of await fs.readdir(directory, { withFileTypes: true })) {
    assert.equal(entry.isSymbolicLink(), false, `Unexpected symlink: ${prefix}${entry.name}`);
    const relative = prefix + entry.name;
    if (entry.isDirectory()) output.push(...await filesIn(path.join(directory, entry.name), relative + "/"));
    else {
      assert.ok(entry.isFile(), `Unexpected special file: ${relative}`);
      output.push(relative);
    }
  }
  return output.sort();
}

function startRpc(binary, allowedDir) {
  const child = spawn(process.execPath, [binary, "--allowed-dir", allowedDir], {
    cwd: allowedDir, stdio: ["pipe", "pipe", "pipe"],
  });
  const pending = new Map();
  let buffer = "", stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  child.stdout.on("data", (chunk) => {
    buffer += chunk.toString();
    let newline;
    while ((newline = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, newline);
      buffer = buffer.slice(newline + 1);
      if (!line) continue;
      try {
        const message = JSON.parse(line);
        pending.get(message.id)?.resolve(message);
      } catch (error) {
        for (const request of pending.values()) request.reject(error);
      }
    }
  });
  child.on("exit", (code) => {
    for (const request of pending.values()) request.reject(Error(`MCP exited ${code}: ${stderr}`));
  });
  let nextId = 1;
  return {
    child,
    stderr: () => stderr,
    notify(method) { child.stdin.write(JSON.stringify({ jsonrpc: "2.0", method }) + "\n"); },
    rpc(method, params) {
      return new Promise((resolve, reject) => {
        const id = nextId++;
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(Error(`No stdio response for ${method}: ${stderr}`));
        }, 15000);
        const finish = (callback) => (value) => {
          clearTimeout(timer); pending.delete(id); callback(value);
        };
        pending.set(id, { resolve: finish(resolve), reject: finish(reject) });
        child.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
      });
    },
  };
}

test("npm tarballs are self-contained, reproducible and actually run without registry dependencies", { timeout: 120000 }, async (t) => {
  const build = await buildPackages(output);
  const evidence = { formatVersion: 1, reportPath: build.reportPath, packages: [], validation: {} };
  const unpacked = {};
  await t.test("both actual tarballs contain exactly their audited manifest and preserve source bytes", async () => {
    for (const packed of build.packages) {
      const stage = path.join(build.stages, packed.name);
      const second = await packPackage(stage, path.join(build.stages, "repeated"), path.join(output, "npm-cache"));
      assert.equal(packed.sha256, second.sha256, `${packed.name} is not reproducible`);
      const extracted = path.join(build.stages, `unpacked-${packed.name}`);
      await fs.mkdir(extracted);
      const names = (await exec("tar", ["-tzf", packed.tarball])).stdout.trim().split("\n");
      assert.ok(names.every((name) => name.startsWith("package/") && !name.split("/").includes("..")));
      await exec("tar", ["-xzf", packed.tarball, "-C", extracted]);
      const root = path.join(extracted, "package");
      unpacked[packed.name] = root;
      const actual = await filesIn(root);
      const manifest = JSON.parse(await fs.readFile(path.join(root, "BUILD-MANIFEST.json")));
      assert.deepEqual(actual, [...manifest.files.map((item) => item.path), "BUILD-MANIFEST.json"].sort());
      assert.ok(actual.every((name) => !/(?:^|\/)(?:node_modules|test|\.git|\.env)(?:\/|$)|package-lock\.json|\.xlsx$|\.txt$|\.sqlite$/i.test(name)));
      for (const item of manifest.files) {
        const bytes = await fs.readFile(path.join(root, item.path));
        assert.equal(sha256(bytes), item.sha256, item.path);
        if (item.source) assert.equal(sha256(await fs.readFile(path.join(ROOT, item.source))), item.sha256, `Source changed: ${item.source}`);
      }
      const metadata = JSON.parse(await fs.readFile(path.join(root, "package.json")));
      assert.equal(metadata.private, false);
      assert.equal(metadata.publishConfig.access, "public");
      assert.equal(metadata.license, "MIT");
      assert.equal(metadata.scripts, undefined);
      for (const field of ["dependencies", "optionalDependencies", "peerDependencies", "devDependencies"]) {
        assert.equal(Object.keys(metadata[field] || {}).length, 0);
      }
      if (metadata.name === "vendor-preflight-mcp") assert.equal(metadata.mcpName, "io.github.fupo0208/vendor-preflight-mcp");
      const notice = await fs.readFile(path.join(root, "THIRD-PARTY-NOTICES.md")),
        noticeText = notice.toString();
      assert.match(noticeText, /fflate 0\.8\.4/);
      assert.match(noticeText, /@xmldom\/xmldom 0\.9\.12/);
      assert.doesNotMatch(noticeText, /saxes|xmlchars|@modelcontextprotocol\/server|zod|installs them separately/);
      for (const thirdParty of ["fflate", "xmldom"]) {
        assert.ok(noticeText.includes((await fs.readFile(path.join(root, "runtime/third-party", thirdParty, "LICENSE"), "utf8")).trim()));
      }
      for (const filename of actual.filter((name) => /\.(?:mjs|js)$/.test(name))) {
        const text = (await fs.readFile(path.join(root, filename), "utf8"))
          .replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
        const imports = [...text.matchAll(/(?:\bfrom\s+|\brequire\s*\(\s*|\bimport\s*\(\s*)["']([^"']+)["']/g)];
        for (const [, specifier] of imports) {
          if (specifier.startsWith("node:") || builtinModules.includes(specifier)) continue;
          assert.ok(specifier.startsWith("."), `Bare dependency ${specifier} in ${filename}`);
          const resolved = path.resolve(root, path.dirname(filename), specifier);
          assert.ok(resolved.startsWith(root + path.sep), `Import escapes tarball: ${filename}`);
          const candidates = [resolved, resolved + ".js", path.join(resolved, "index.js")];
          assert.ok((await Promise.all(candidates.map((name) => fs.stat(name).then((s) => s.isFile(), () => false)))).some(Boolean), `Missing import ${specifier} in ${filename}`);
        }
      }
      evidence.packages.push({ name: packed.name, tarball: packed.tarball, sha256: packed.sha256, reproducible: true, fileCount: actual.length, bytes: packed.size, unpackedBytes: packed.unpackedSize });
    }
  });
  const data = path.join(build.stages, "synthetic-inputs");
  await fs.mkdir(data);
  const protection = {
    algorithmName: "SHA-512",
    hashValue: createHash("sha512").update("SYNTHETIC protection hash; not a customer password").digest("base64"),
    saltValue: Buffer.alloc(16, 7).toString("base64"),
    spinCount: "100000",
  };
  const workbook = path.join(data, "sample.xlsx");
  const bytes = archive({
    "xl/worksheets/sheet1.xml": parts()["xl/worksheets/sheet1.xml"].replace(
      '<sheetProtection sheet="1"/>',
      '<sheetProtection sheet="1" ' + Object.entries(protection).map(([key, value]) => `${key}="${value}"`).join(" ") + "/>"
    ),
  });
  await fs.writeFile(workbook, bytes);
  await fs.writeFile(path.join(data, "msa.txt"), "For a confirmed security incident, notify the customer within 72 hours after confirmation.\n");
  await fs.writeFile(path.join(data, "question.txt"), "For a confirmed security incident, notify the customer within 24 hours after confirmation.\n");
  await t.test("unpacked CLI help, JSON inspection and exports work and leave the XLSX unchanged", async () => {
    const root = unpacked["vendor-preflight"], metadata = JSON.parse(await fs.readFile(path.join(root, "package.json")));
    const binary = path.join(root, metadata.bin["vendor-preflight"]);
    const help = await exec(process.execPath, [binary, "--help"], { cwd: data });
    assert.match(help.stdout, /offline, read-only/);
    const command = await exec(process.execPath, [binary, workbook, "--old-name", "AcmeOld", "--json"], { cwd: data }).catch((error) => error);
    assert.equal(command.code, 2);
    const report = JSON.parse(command.stdout);
    assert.equal(report.mode, "OFFLINE_READ_ONLY");
    assert.ok(report.findings.oldNameMatches.length > 0);
    for (const [key, value] of Object.entries(protection)) assert.equal(report.structure[0].sheetProtection[key], value);
    assert.match(report.structure[0].passwordHashVerification, /^NOT_PERFORMED\b/);
    assert.equal(sha256(await fs.readFile(workbook)), sha256(bytes));
    for (const target of Object.values(metadata.exports)) await fs.access(path.join(root, target));
    evidence.validation.cli = { help: true, json: true, workbookUnchanged: true, workbookSha256: sha256(bytes), sha512ProtectionAttributesPreserved: true };
  });
  await t.test("unpacked MCP initializes, lists exactly 3 read-only tools and runs each", async (st) => {
    const root = unpacked["vendor-preflight-mcp"], metadata = JSON.parse(await fs.readFile(path.join(root, "package.json")));
    const binary = path.join(root, metadata.bin["vendor-preflight-mcp"]);
    const help = await exec(process.execPath, [binary, "--help"], { cwd: data });
    assert.match(help.stdout, /No uploads/);
    const rpc = startRpc(binary, data);
    st.after(() => rpc.child.kill());
    const init = await rpc.rpc("initialize", { protocolVersion: "2025-11-25", capabilities: {}, clientInfo: { name: "unpacked-npm-test", version: "1.0.0" } });
    assert.equal(init.result.protocolVersion, "2025-11-25");
    rpc.notify("notifications/initialized");
    const tools = (await rpc.rpc("tools/list", {})).result.tools;
    assert.deepEqual(tools.map(({ name }) => name).sort(), ["compare_msa_notice_terms", "inspect_xlsx_questionnaire", "scan_workbook_hygiene_and_leaks"]);
    assert.ok(tools.every(({ annotations }) => annotations.readOnlyHint && !annotations.destructiveHint && !annotations.openWorldHint));
    for (const name of ["inspect_xlsx_questionnaire", "scan_workbook_hygiene_and_leaks"]) {
      const reply = await rpc.rpc("tools/call", { name, arguments: { workbookPath: "sample.xlsx", oldNames: ["AcmeOld"] } });
      assert.ok(!reply.error && !reply.result.isError);
      const payload = JSON.parse(reply.result.content[0].text);
      assert.equal(payload.report.mode, "OFFLINE_READ_ONLY");
      assert.ok(payload.report.findings.oldNameMatches.length > 0);
      for (const [key, value] of Object.entries(protection)) assert.equal(payload.report.structure[0].sheetProtection[key], value);
    }
    const compared = await rpc.rpc("tools/call", { name: "compare_msa_notice_terms", arguments: { firstTextPath: "msa.txt", secondTextPath: "question.txt" } });
    assert.equal(JSON.parse(compared.result.content[0].text).report.differenceCount, 1);
    assert.equal(sha256(await fs.readFile(workbook)), sha256(bytes));
    assert.equal(rpc.stderr(), "");
    evidence.validation.mcp = { initialize: true, toolCount: tools.length, allToolsCalled: true, workbookUnchanged: true, sha512ProtectionAttributesPreserved: true };
  });
  await t.test("offline npm install creates both working bins with no sibling or registry package", async () => {
    const install = path.join(build.stages, "installed");
    await fs.mkdir(install);
    await fs.writeFile(path.join(install, "package.json"), '{"private":true}\n');
    await exec("npm", ["install", "--prefix", install, ...build.packages.map((p) => p.tarball), "--offline", "--ignore-scripts", "--no-audit", "--no-fund", "--package-lock=false"], {
      cwd: install,
      env: { ...process.env, npm_config_cache: path.join(output, "npm-cache"), npm_config_userconfig: path.join(output, "empty.npmrc"), npm_config_globalconfig: path.join(output, "empty-global.npmrc"), npm_config_update_notifier: "false" },
    });
    const modules = (await fs.readdir(path.join(install, "node_modules"))).filter((name) => !name.startsWith(".")).sort();
    assert.deepEqual(modules, ["vendor-preflight", "vendor-preflight-mcp"]);
    for (const name of modules) {
      const help = await exec(path.join(install, "node_modules/.bin", name), ["--help"], { cwd: data });
      assert.ok(help.stdout.length > 100);
    }
    evidence.validation.offlineInstall = { packages: modules, bothBins: true, registryDependencies: 0 };
  });
  await t.test("source package pack guard refuses an incomplete source release", async () => {
    const child = await exec(process.execPath, [path.join(ROOT, "scripts/build-npm-packages.mjs"), "--refuse-source-pack"]).catch((error) => error);
    assert.equal(child.code, 1);
    assert.match(child.stderr, /publish only its self-contained tarball/);
    const root = JSON.parse(await fs.readFile(path.join(ROOT, "package.json")));
    assert.equal(root.private, true);
    assert.deepEqual(Object.keys(root.bin).sort(), ["vendor-preflight", "vendor-preflight-mcp"]);
  });
  const evidencePath = path.join(build.stages, "VALIDATION.json");
  await fs.writeFile(evidencePath, JSON.stringify(evidence, null, 2) + "\n");
  t.diagnostic(`Actual unpack/install evidence: ${evidencePath}`);
});
