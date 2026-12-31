import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { compareMsaTexts } from "../src/msa.mjs";

const msa =
  "Notify the designated security contact within seventy-two (72) hours after a confirmed security incident.";
const question =
  "Will you notify all end-users within 24 hours after a suspected security incident?";

test("MSA supplied-text notice comparison exposes explicit differences without a legal verdict", () => {
  const result = compareMsaTexts(msa, question);
  assert.equal(result.differenceCount, 1);
  assert.deepEqual(
    result.comparisons[0].differences.map((item) => item.field),
    ["timeframe", "trigger", "recipient"],
  );
  assert.equal(result.comparisons[0].status, "WORDING_DIFFERENCE");
  assert.deepEqual(result.comparisons[0].msaExcerpts, [msa]);
  assert.match(result.limitations.join(" "), /no legal/);
});

test("MSA missing, ambiguous, nonnumeric and unrelated source text remains unchecked", () => {
  assert.equal(
    compareMsaTexts("", question).comparisons[0].status,
    "UNCHECKED",
  );
  assert.equal(
    compareMsaTexts(
      `${msa}\nAnother security incident notice applies within 24 hours.`,
      question,
    ).comparisons[0].status,
    "UNCHECKED",
  );
  assert.equal(
    compareMsaTexts(
      "Notify Customer promptly after a security incident.",
      question,
    ).comparisons[0].uncheckedFields.includes("timeframe"),
    true,
  );
  assert.equal(
    compareMsaTexts("All data is encrypted.", "Do you encrypt data?").status,
    "UNCHECKED",
  );
  assert.throws(
    () => compareMsaTexts("x".repeat(2 * 1024 * 1024 + 1), question),
    /LIMIT/,
  );
});

test("equivalent explicit calendar units match; business days are not converted into calendar hours", () => {
  const agreement =
    "Notify the designated security contact within 1 day after a confirmed security incident.";
  const ask =
    "Will you notify the designated security contact within 24 hours after a confirmed security incident?";
  assert.equal(
    compareMsaTexts(agreement, ask).comparisons[0].status,
    "MATCHED_EXTRACTED_FIELDS",
  );
  const business = compareMsaTexts(
    agreement.replace("1 day", "1 business day"),
    ask,
  );
  assert.equal(business.differenceCount, 1);
});

test("MSA preserves real input lines and bounds displayed candidates and snippet length", () => {
  const paragraph = msa + " " + "Synthetic context ".repeat(60);
  const source = `\n${paragraph}\n\n${paragraph}\n${paragraph}\n${paragraph}\n`;
  const result = compareMsaTexts(source, `\n\n${question}\n`);
  const row = result.comparisons[0];
  assert.equal(row.line, 3);
  assert.equal(row.candidateCount, 4);
  assert.equal(row.omittedCandidateCount, 1);
  assert.equal(row.msaExcerpts.length, 3);
  assert.deepEqual(row.msaExcerptLines, [2, 4, 5]);
  assert.ok(row.msaExcerpts.every((text) => text.length === 600));
  assert.deepEqual(row.msaExcerptTruncated, [true, true, true]);
  assert.equal(row.status, "UNCHECKED");
});

test("MSA repeated candidate amplification hits an explicit total-output hard cap", () => {
  const source = Array.from(
    { length: 40 },
    (_, index) => `${msa} Source ${index}: ${"context ".repeat(75)}`,
  ).join("\n");
  const questions = Array.from({ length: 150 }, () => question).join("\n");
  assert.ok(Buffer.byteLength(source) + Buffer.byteLength(questions) < 60000);
  assert.throws(
    () => compareMsaTexts(source, questions),
    /MSA_OUTPUT_LIMIT_EXCEEDED_UNSUPPORTED/,
  );
  const small = compareMsaTexts(
    source,
    Array.from({ length: 20 }, () => question).join("\n"),
  );
  assert.ok(Buffer.byteLength(JSON.stringify(small)) <= 128 * 1024);
  assert.ok(
    small.comparisons.every(
      (row) => row.candidateCount === 40 && row.msaExcerpts.length === 3,
    ),
  );
});

test("MSA excessive supported-question count fails as unsupported rather than pretending full coverage", () => {
  assert.throws(
    () =>
      compareMsaTexts(
        "",
        Array.from({ length: 501 }, () => question).join("\n"),
      ),
    /MSA_QUESTION_LIMIT_EXCEEDED_UNSUPPORTED|MSA_OUTPUT_LIMIT_EXCEEDED_UNSUPPORTED/,
  );
});

test("CLI compare-msa emits a new JSON report while keeping both selected text files byte-identical", async (t) => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "vpf-clean-msa-cli-"));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  const first = path.join(root, "agreement.txt"),
    second = path.join(root, "questions.txt"),
    output = path.join(root, "report.json");
  await fs.writeFile(first, msa);
  await fs.writeFile(second, question);
  const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
  const before = await Promise.all(
    [first, second].map(async (filename) => hash(await fs.readFile(filename))),
  );
  const result = spawnSync(
    process.execPath,
    [
      "bin/vendor-preflight.mjs",
      "compare-msa",
      first,
      second,
      "--json",
      "--output",
      output,
    ],
    {
      cwd: new URL("..", import.meta.url),
      encoding: "utf8",
    },
  );
  assert.equal(result.status, 2, result.stderr);
  assert.equal(JSON.parse(result.stdout).differenceCount, 1);
  assert.deepEqual(
    await Promise.all(
      [first, second].map(async (filename) =>
        hash(await fs.readFile(filename)),
      ),
    ),
    before,
  );
  assert.equal((await fs.stat(output)).mode & 0o777, 0o600);
  assert.deepEqual(
    JSON.parse(await fs.readFile(output, "utf8")),
    JSON.parse(result.stdout),
  );
});
