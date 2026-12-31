import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { checkWorkbook, LIMITS } from "../src/checker.mjs";
import { archive, parts, cell, mapping } from "./fixture.mjs";
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
test("mapped blanks and exact dropdowns, no formula-cache assumptions or raw value leaks", () => {
  const report = checkWorkbook(archive(), { mapping, oldNames: ["AcmeOld"] });
  assert.deepEqual(report.findings.blankAnswers, ["Questions!C4"]);
  assert.deepEqual(report.findings.invalidDropdowns, [
    {
      location: "Questions!C3",
      reason: "Value is not an exact dropdown option",
      allowedOptionCount: 3,
    },
  ]);
  assert.deepEqual(report.findings.formulaCells, ["Questions!C5"]);
  assert.equal(report.mapping.questionRows, 5);
  assert.equal(report.findings.comments.length, 1);
  assert.equal(report.findings.metadata.length, 2);
  assert.equal(report.findings.oldNameMatches.length, 3);
  for (const secret of [
    "CacheValueDoNotTrust",
    "CachedSecret",
    "AuthorSecret",
    "AcmeOld",
    "Partial",
  ])
    assert.ok(
      !JSON.stringify(report).includes(secret),
      secret + " must not be disclosed",
    );
});
test("no explicit mapping means no invented blank-answer completeness", () => {
  const report = checkWorkbook(archive());
  assert.equal(report.findings.blankAnswers.length, 0);
  assert.match(report.coverage.blankAnswers, /NOT_ASSESSED/);
  assert.equal(report.findings.invalidDropdowns.length, 1);
  assert.equal(report.findings.hiddenSheets.length, 1);
});
test("literal dropdown preserves case and whitespace; named and range lists work", () => {
  const raw = parts()
    [
      "xl/worksheets/sheet1.xml"
    ].replace("<formula1>Answers</formula1>", '<formula1>"Yes,No,NA"</formula1>')
    .replace("<t>Yes</t>", "<t>yes</t>");
  const result = checkWorkbook(archive({ "xl/worksheets/sheet1.xml": raw }));
  assert.equal(result.findings.invalidDropdowns.length, 2);
  const cross = raw.replace('"Yes,No,NA"', "Options!$A$1:$A$3");
  assert.equal(
    checkWorkbook(archive({ "xl/worksheets/sheet1.xml": cross })).findings
      .invalidDropdowns.length,
    2,
  );
});
test("dynamic lists and extended validation are clearly unchecked", () => {
  const source = parts()["xl/worksheets/sheet1.xml"];
  const dynamic = source.replace(
    "<formula1>Answers</formula1>",
    '<formula1>INDIRECT("Options!A1:A3")</formula1>',
  );
  const report = checkWorkbook(
    archive({ "xl/worksheets/sheet1.xml": dynamic }),
  );
  assert.equal(report.findings.invalidDropdowns.length, 0);
  assert.equal(report.findings.uncheckedValidations.length, 1);
  const extended = source.replace(
    '<dataValidation type="list"',
    '<dataValidation xmlns="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main" type="list"',
  );
  assert.equal(
    checkWorkbook(archive({ "xl/worksheets/sheet1.xml": extended })).findings
      .uncheckedValidations.length,
    1,
  );
});
test("scope-specific defined names take precedence and formulas in list ranges stay unchecked", () => {
  const source = parts();
  source["xl/workbook.xml"] = source["xl/workbook.xml"].replace(
    "</definedNames>",
    '<definedName name="Answers" localSheetId="0">"Maybe,Never"</definedName></definedNames>',
  );
  assert.equal(
    checkWorkbook(archive(source)).findings.invalidDropdowns.length,
    3,
  );
  const withFormula = parts()["xl/worksheets/sheet2.xml"].replace(
    cell("A1", "Yes"),
    '<c r="A1"><f>1+1</f><v>2</v></c>',
  );
  assert.equal(
    checkWorkbook(archive({ "xl/worksheets/sheet2.xml": withFormula })).findings
      .uncheckedValidations.length,
    1,
  );
});
test("threaded comments, custom props, people, formulas and sheet names included in literal scan", () => {
  const source = parts();
  source["xl/workbook.xml"] = source["xl/workbook.xml"]
    .replace('name="Options"', 'name="AcmeOld"')
    .replace("Options!", "AcmeOld!");
  source["xl/threadedComments/threadedComment1.xml"] =
    '<ThreadedComments><threadedComment ref="B4"><text>AcmeOld text</text></threadedComment></ThreadedComments>';
  source["xl/persons/person.xml"] =
    '<personList><person displayName="AcmeOld director" id="local-id"/></personList>';
  source["docProps/custom.xml"] =
    '<Properties><property name="Client"><value>AcmeOld</value></property></Properties>';
  const report = checkWorkbook(archive(source), {
    oldNames: ["AcmeOld", "CachedSecret"],
  });
  assert.equal(report.findings.comments.length, 2);
  assert.ok(report.findings.metadata.some((m) => m.kind === "custom-property"));
  assert.ok(report.findings.metadata.some((m) => m.kind === "comment-person"));
  assert.ok(
    report.findings.oldNameMatches.some((x) => x.endsWith("[formula text]")),
  );
  assert.ok(
    report.findings.oldNameMatches.some((x) => x.endsWith("[sheet name]")),
  );
});
test("rejects macros, unsafe paths, invalid XML, DTD and invalid cells", () => {
  assert.throws(
    () => checkWorkbook(archive({ "xl/vbaProject.bin": "bad" })),
    /Macro/,
  );
  assert.throws(
    () => checkWorkbook(archive({ "../escape.xml": "bad" })),
    /Unsafe/,
  );
  assert.throws(
    () => checkWorkbook(archive({ "xl/workbook.xml": "<workbook>" })),
    /malformed XML/,
  );
  assert.throws(
    () =>
      checkWorkbook(
        archive({
          "xl/workbook.xml":
            '<!DOCTYPE workbook [<!ENTITY ex "secret">]><workbook/>',
        }),
      ),
    /DTD/,
  );
  const source = parts()["xl/worksheets/sheet1.xml"].replace(
    'r="C2"',
    'r="XFE2"',
  );
  assert.throws(
    () => checkWorkbook(archive({ "xl/worksheets/sheet1.xml": source })),
    /invalid cell/,
  );
});
test("rejects truncated and encrypted ZIP headers before any inspection", () => {
  const original = archive();
  assert.throws(
    () => checkWorkbook(original.subarray(0, original.length - 22)),
    /Incomplete ZIP/,
  );
  const bytes = new Uint8Array(original),
    view = new DataView(bytes.buffer);
  view.setUint16(6, view.getUint16(6, true) | 1, true);
  let central = 0;
  while (
    central < bytes.length - 4 &&
    view.getUint32(central, true) !== 0x02014b50
  )
    central++;
  view.setUint16(central + 8, view.getUint16(central + 8, true) | 1, true);
  assert.throws(() => checkWorkbook(bytes), /Encrypted/);
});
test("rejects duplicate ZIP names and duplicate cell addresses", () => {
  const bytes = Buffer.from(archive()),
    from = Buffer.from("xl/worksheets/sheet2.xml"),
    to = Buffer.from("xl/worksheets/sheet1.xml");
  for (
    let at = bytes.indexOf(from);
    at >= 0;
    at = bytes.indexOf(from, at + to.length)
  )
    to.copy(bytes, at);
  assert.throws(
    () => checkWorkbook(bytes),
    /duplicate path|duplicate ZIP entry path/i,
  );
  const duplicate = parts()["xl/worksheets/sheet1.xml"].replace(
    'r="C3"',
    'r="C2"',
  );
  assert.throws(
    () => checkWorkbook(archive({ "xl/worksheets/sheet1.xml": duplicate })),
    /duplicate cell/,
  );
});
test("total-cell budget applies across sheets, including hidden sheets", () => {
  const ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
  const sheet = Array.from(
    { length: 125001 },
    (_, i) => '<c r="A' + (i + 1) + '"><v>1</v></c>',
  ).join("");
  const xml =
    '<worksheet xmlns="' +
    ns +
    '"><sheetData><row r="1">' +
    sheet +
    "</row></sheetData></worksheet>";
  assert.throws(
    () =>
      checkWorkbook(
        archive({
          "xl/worksheets/sheet1.xml": xml,
          "xl/worksheets/sheet2.xml": xml,
        }),
      ),
    /Total cell count/,
  );
});
test("expanded ZIP entry limit stops highly compressed data", () => {
  const bomb = archive({ "discarded.bin": "0".repeat(LIMITS.entry + 1) });
  assert.ok(bomb.length < LIMITS.compressed);
  assert.throws(() => checkWorkbook(bomb), /Expanded ZIP/);
});
test("mapping bounds fail explicitly", () => {
  assert.throws(
    () =>
      checkWorkbook(archive(), { mapping: { ...mapping, answerColumn: "B" } }),
    /distinct valid/,
  );
  assert.throws(
    () => checkWorkbook(archive(), { mapping: { ...mapping, lastRow: 20000 } }),
    /10,000/,
  );
});
test("real CLI invocation leaves workbook bytes unchanged, emits JSON, makes no network imports", async () => {
  const directory = await fs.mkdtemp(
    path.join(os.tmpdir(), "vendor-preflight-test-"),
  );
  const file = path.join(directory, "synthetic.xlsx"),
    bytes = archive();
  try {
    await fs.writeFile(file, bytes);
    const result = spawnSync(
      process.execPath,
      [
        "bin/vendor-preflight.mjs",
        file,
        "--json",
        "--sheet",
        "Questions",
        "--question-col",
        "B",
        "--answer-col",
        "C",
        "--first-row",
        "2",
        "--last-row",
        "6",
      ],
      { cwd: new URL("..", import.meta.url), encoding: "utf8" },
    );
    assert.equal(result.status, 2, result.stderr);
    assert.equal(JSON.parse(result.stdout).findings.blankAnswers.length, 1);
    assert.equal(hash(await fs.readFile(file)), hash(bytes));
    for (const source of [
      "../src/checker.mjs",
      "../bin/vendor-preflight.mjs",
    ]) {
      const content = await fs.readFile(
        new URL(source, import.meta.url),
        "utf8",
      );
      assert.ok(
        !/\bfetch\s*\(|from ['"](?:node:)?(?:http|https|net|tls)['"]|https?\.request/.test(
          content,
        ),
      );
    }
  } finally {
    await fs.rm(directory, { recursive: true, force: true });
  }
});
test("npm-style symlink bin really executes the CLI", async () => {
  const directory = await fs.mkdtemp(
    path.join(os.tmpdir(), "vendor-preflight-bin-"),
  );
  try {
    const link = path.join(directory, "vendor-preflight");
    await fs.symlink(
      new URL("../bin/vendor-preflight.mjs", import.meta.url),
      link,
    );
    const result = spawnSync(process.execPath, [link, "--help"], {
      encoding: "utf8",
    });
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /offline, read-only XLSX/);
  } finally {
    await fs.rm(directory, { recursive: true, force: true });
  }
});
