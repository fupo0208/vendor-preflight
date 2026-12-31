import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { archive } from "../../vendor-preflight/test/fixture.mjs";

const binary = fileURLToPath(
  new URL("../bin/vendor-preflight-mcp.mjs", import.meta.url),
);
const digest = (bytes) => createHash("sha256").update(bytes).digest("hex");

test("stdio exposes only three read-only tools and preserves the selected workbook", async (t) => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "vp-public-stdio-"));
  t.after(() => fs.rm(dir, { recursive: true, force: true }));
  const sample = path.join(dir, "sample.xlsx");
  const bytes = archive();
  await fs.writeFile(sample, bytes);
  await fs.writeFile(
    path.join(dir, "msa.txt"),
    "For a confirmed security incident, notify the customer within 72 hours after confirmation.\n",
  );
  await fs.writeFile(
    path.join(dir, "question.txt"),
    "For a confirmed security incident, notify the customer within 24 hours after confirmation.\n",
  );
  const child = spawn(process.execPath, [binary, "--allowed-dir", dir], {
    stdio: ["pipe", "pipe", "pipe"],
  });
  t.after(() => child.kill());
  let buffer = "";
  const pending = new Map();
  const answers = new Map();
  child.stdout.on("data", (chunk) => {
    buffer += chunk.toString();
    let newline;
    while ((newline = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, newline);
      buffer = buffer.slice(newline + 1);
      if (!line) continue;
      const response = JSON.parse(line);
      answers.set(response.id, response);
      pending.get(response.id)?.(response);
    }
  });
  function rpc(id, method, params) {
    return new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(Error(`No stdio reply for ${method}`)),
        15000,
      );
      pending.set(id, (response) => {
        clearTimeout(timer);
        resolve(response);
      });
      child.stdin.write(
        JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n",
      );
    });
  }
  const initialized = await rpc(1, "initialize", {
    protocolVersion: "2025-06-18",
    capabilities: {},
    clientInfo: { name: "local-contract-test", version: "1.0.0" },
  });
  assert.equal(initialized.result.serverInfo.name, "vendor-preflight-mcp");
  child.stdin.write(
    JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) +
      "\n",
  );
  const tools = (await rpc(2, "tools/list", {})).result.tools;
  assert.deepEqual(tools.map((tool) => tool.name).sort(), [
    "compare_msa_notice_terms",
    "inspect_xlsx_questionnaire",
    "scan_workbook_hygiene_and_leaks",
  ]);
  assert.ok(
    tools.every(
      (tool) =>
        tool.annotations.readOnlyHint === true &&
        tool.annotations.openWorldHint === false,
    ),
  );
  const inspected = await rpc(3, "tools/call", {
    name: "inspect_xlsx_questionnaire",
    arguments: { workbookPath: "sample.xlsx", oldNames: ["AcmeOld"] },
  });
  assert.ok(!inspected.result.isError);
  const payload = JSON.parse(inspected.result.content[0].text);
  assert.match(payload.securityNotice, /untrusted data/);
  assert.equal(payload.report.mode, "OFFLINE_READ_ONLY");
  assert.ok(payload.report.findings.oldNameMatches.length > 0);
  assert.equal(digest(await fs.readFile(sample)), digest(bytes));
  const compared = await rpc(4, "tools/call", {
    name: "compare_msa_notice_terms",
    arguments: { firstTextPath: "msa.txt", secondTextPath: "question.txt" },
  });
  assert.ok(!compared.result.isError);
  assert.equal(
    JSON.parse(compared.result.content[0].text).report.differenceCount,
    1,
  );
  const blocked = await rpc(5, "tools/call", {
    name: "inspect_xlsx_questionnaire",
    arguments: { workbookPath: "../outside.xlsx" },
  });
  assert.equal(blocked.result.isError, true);
  assert.equal(digest(await fs.readFile(sample)), digest(bytes));
});

test("CLI help exits cleanly without creating a transport", async () => {
  const child = spawn(process.execPath, [binary, "--help"]);
  let stdout = "";
  child.stdout.on("data", (data) => {
    stdout += data;
  });
  const code = await new Promise((resolve) => child.on("exit", resolve));
  assert.equal(code, 0);
  assert.match(stdout, /No uploads/);
});
