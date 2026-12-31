import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { checkWorkbook } from "../src/checker.mjs";
import { archive, parts, cell, mapping } from "./fixture.mjs";

const NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const styles = `<styleSheet xmlns="${NS}"><cellStyleXfs count="2"><xf><protection locked="1"/></xf><xf><protection locked="0"/></xf></cellStyleXfs><cellXfs count="5"><xf xfId="0"/><xf xfId="0" applyProtection="1"><protection locked="0"/></xf><xf xfId="1"/><xf xfId="1" applyProtection="0"><protection locked="1"/></xf><xf xfId="0" applyProtection="1"><protection locked="1"/></xf></cellXfs></styleSheet>`;
const styled = (at, index, value = "Yes") =>
  cell(at, value).replace("<c ", `<c s="${index}" `);

test("real SHA-512 attributes, style inheritance, row/column defaults, array formula region and merged slaves", () => {
  const sheet =
    `<worksheet xmlns="${NS}"><cols><col min="3" max="3" style="2"/></cols><sheetData>` +
    `<row r="2">${cell("B2", "Question")}${styled("C2", 0)}</row>` +
    `<row r="3" customFormat="1" s="4">${cell("B3", "Question")}${cell("C3", "Yes")}</row>` +
    `<row r="4" customFormat="1" s="1">${cell("B4", "Question")}${cell("C4", "Yes")}</row>` +
    `<row r="5" customFormat="0" s="4">${cell("B5", "Question")}${cell("C5", "Yes")}</row>` +
    `<row r="6">${cell("B6", "Question")}<c r="C6" s="1"><f t="array" ref="C6:D7">SUM(A1:A2)</f><v>1</v></c></row>` +
    `<row r="7">${cell("B7", "Question")}${styled("D7", 1, "cached")}</row>` +
    `<row r="8">${cell("B8", "Question")}${styled("E8", 3)}${styled("F8", 1)}</row>` +
    '</sheetData><sheetProtection algorithmName="SHA-512" hashValue="not-a-validated-password-hash" saltValue="salt" spinCount="100000" sheet="1" objects="1" scenarios="1"/>' +
    '<mergeCells><mergeCell ref="E8:F8"/></mergeCells></worksheet>';
  const bytes = archive({
    "xl/styles.xml": styles,
    "xl/worksheets/sheet1.xml": sheet,
  });
  const hash = (value) => createHash("sha256").update(value).digest("hex");
  const before = hash(bytes);
  const report = checkWorkbook(bytes, { mapping: { ...mapping, lastRow: 8 } });
  const result = report.structure[0];
  assert.equal(result.sheetProtection.algorithmName, "SHA-512");
  assert.equal(
    result.sheetProtection.hashValue,
    "not-a-validated-password-hash",
  );
  assert.equal(result.sheetProtection.spinCount, "100000");
  assert.match(result.passwordHashVerification, /NOT_PERFORMED/);
  const coordinates = new Map(
    result.listedCoordinates.map((item) => [item.address, item]),
  );
  assert.equal(coordinates.get("C2").reason, "LOCKED_CELL");
  assert.equal(coordinates.get("C3").styleSource, "row");
  assert.equal(coordinates.get("C3").reason, "LOCKED_CELL");
  assert.equal(coordinates.get("C4").writable, true);
  assert.equal(coordinates.get("C5").styleSource, "column");
  assert.equal(coordinates.get("C5").writable, true);
  assert.equal(coordinates.get("C6").reason, "FORMULA_OR_FORMULA_RANGE");
  assert.equal(coordinates.get("C7").reason, "FORMULA_OR_FORMULA_RANGE");
  assert.equal(coordinates.get("D7").reason, "FORMULA_OR_FORMULA_RANGE");
  assert.equal(
    coordinates.get("E8").writable,
    true,
    "applyProtection=0 inherits unlocked base style",
  );
  assert.equal(coordinates.get("F8").reason, "MERGED_NON_ANCHOR");
  assert.equal(
    hash(bytes),
    before,
    "inspection cannot mutate the original ZIP bytes",
  );
});

test("sheet=0 is inactive; unknown styles are explicitly unresolved on an active protected sheet", () => {
  const source = parts()["xl/worksheets/sheet1.xml"];
  const inactive = checkWorkbook(
    archive({
      "xl/worksheets/sheet1.xml": source.replace('sheet="1"', 'sheet="0"'),
    }),
  );
  assert.equal(inactive.structure[0].protectionActive, false);
  assert.equal(
    inactive.structure[0].listedCoordinates.find((c) => c.address === "C2")
      .writable,
    true,
  );
  const unknown = checkWorkbook(
    archive({
      "xl/worksheets/sheet1.xml": source.replace('r="C2"', 'r="C2" s="999"'),
    }),
  );
  assert.equal(
    unknown.structure[0].listedCoordinates.find((c) => c.address === "C2")
      .reason,
    "UNRESOLVED_STYLE",
  );
});

test("supported cross-sheet and scoped named dropdown options are returned; dynamic lists stay unchecked", () => {
  const source = parts();
  source["xl/workbook.xml"] = source["xl/workbook.xml"].replace(
    "</definedNames>",
    '<definedName name="LocalAnswers" localSheetId="1">"Yes,No,NA"</definedName></definedNames>',
  );
  source["xl/worksheets/sheet1.xml"] = source[
    "xl/worksheets/sheet1.xml"
  ].replace(">Answers<", ">'OPTIONS'!LocalAnswers<");
  const report = checkWorkbook(archive(source));
  assert.deepEqual(report.structure[0].dropdowns[0].options, [
    "Yes",
    "No",
    "NA",
  ]);
  const dynamic = checkWorkbook(
    archive({
      "xl/worksheets/sheet1.xml": source["xl/worksheets/sheet1.xml"].replace(
        "'OPTIONS'!LocalAnswers",
        'INDIRECT("Options!A1:A3")',
      ),
    }),
  );
  assert.equal(dynamic.structure[0].dropdowns[0].status, "UNCHECKED");
  assert.equal(dynamic.structure[0].dropdowns[0].options, null);
});

test("five defined leakage layers include hidden rows/columns, print headers, custom props and relationship-named comments", () => {
  const source = parts();
  source["xl/worksheets/sheet1.xml"] = source["xl/worksheets/sheet1.xml"]
    .replace(
      "<sheetData>",
      '<cols><col min="3" max="3" hidden="1"/></cols><sheetData>',
    )
    .replace('<row r="6">', '<row r="6" hidden="1">')
    .replace(
      "</worksheet>",
      "<headerFooter><oddHeader>FormerCo [TODO]</oddHeader></headerFooter></worksheet>",
    );
  source["docProps/custom.xml"] =
    '<Properties><property name="Client"><value>FormerCo</value></property></Properties>';
  source["xl/persons/person.xml"] =
    '<personList><person displayName="FormerCo reviewer"/></personList>';
  source["xl/notes/review.xml"] =
    '<ThreadedComments><threadedComment ref="C4"><text>FormerCo [TODO]</text></threadedComment></ThreadedComments>';
  source["[Content_Types].xml"] = source["[Content_Types].xml"].replace(
    "</Types>",
    '<Override PartName="/xl/notes/review.xml" ContentType="application/vnd.ms-excel.threadedcomments+xml"/></Types>',
  );
  const report = checkWorkbook(archive(source), { oldNames: ["FormerCo"] });
  assert.equal(report.coverage.leakLayers.length, 5);
  assert.equal(report.findings.hiddenRows.length, 1);
  assert.equal(report.findings.hiddenColumns.length, 1);
  assert.equal(report.findings.headersFooters.length, 1);
  assert.equal(report.findings.comments.length, 2);
  assert.ok(
    report.findings.oldNameMatches.some((item) => item.includes("oddHeader")),
  );
  assert.ok(
    report.findings.oldNameMatches.some((item) =>
      item.includes("custom-property"),
    ),
  );
  assert.ok(
    report.findings.oldNameMatches.some((item) =>
      item.includes("comment person"),
    ),
  );
  assert.equal(report.findings.placeholderMatches.length, 2);
  assert.ok(!JSON.stringify(report).includes("FormerCo"));
  assert.equal(
    report.hygiene.score,
    Math.max(
      0,
      100 - report.hygiene.deductions.reduce((n, d) => n + d.points, 0),
    ),
  );
  assert.match(report.hygiene.method, /heuristic/);
});

test("coordinate caps disclose omitted positions and never pretend to enumerate a whole formatted column", () => {
  const report = checkWorkbook(archive(), { maxCoordinates: 2 });
  const sheet = report.structure[0];
  assert.equal(sheet.listedCoordinates.length, 2);
  assert.ok(sheet.omittedCoordinateCount > 0);
  assert.match(sheet.coordinateCoverage, /PARTIAL_REPORT/);
  assert.throws(
    () => checkWorkbook(archive(), { maxCoordinates: 0 }),
    /Coordinate report limit/,
  );
});
