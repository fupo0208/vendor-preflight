import { zipSync, strToU8 } from "../../third-party/fflate/index.mjs";
const ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
export const escapeXml = (s) =>
  s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll('"', "&quot;");
export const cell = (at, value) =>
  '<c r="' +
  at +
  '" t="inlineStr"><is><t>' +
  escapeXml(value) +
  "</t></is></c>";
export function parts(overrides = {}) {
  return {
    "[Content_Types].xml":
      '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>',
    "xl/workbook.xml":
      '<workbook xmlns="' +
      ns +
      '" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Questions" sheetId="1" r:id="rId1"/><sheet name="Options" sheetId="2" state="hidden" r:id="rId2"/></sheets><definedNames><definedName name="Answers">Options!$A$1:$A$3</definedName></definedNames></workbook>',
    "xl/_rels/workbook.xml.rels":
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>',
    "xl/worksheets/sheet1.xml":
      '<worksheet xmlns="' +
      ns +
      '"><sheetData>' +
      '<row r="2">' +
      cell("B2", "Is MFA enabled?") +
      cell("C2", "Yes") +
      "</row>" +
      '<row r="3">' +
      cell("B3", "Do you test backups?") +
      cell("C3", "Partial") +
      "</row>" +
      '<row r="4">' +
      cell("B4", "Do you have a DPO?") +
      "</row>" +
      '<row r="5">' +
      cell("B5", "Calculated answer") +
      '<c r="C5" t="str"><f>IF(1=1,"CachedSecret","")</f><v>CacheValueDoNotTrust</v></c></row>' +
      '<row r="6">' +
      cell("B6", "Historical AcmeOld customer") +
      cell("C6", "No") +
      "</row>" +
      '</sheetData><sheetProtection sheet="1"/><mergeCells count="1"><mergeCell ref="E1:F1"/></mergeCells>' +
      '<dataValidations count="1"><dataValidation type="list" sqref="C2:C6"><formula1>Answers</formula1></dataValidation></dataValidations></worksheet>',
    "xl/worksheets/sheet2.xml":
      '<worksheet xmlns="' +
      ns +
      '"><sheetData><row r="1">' +
      cell("A1", "Yes") +
      '</row><row r="2">' +
      cell("A2", "No") +
      '</row><row r="3">' +
      cell("A3", "NA") +
      "</row></sheetData></worksheet>",
    "xl/comments1.xml":
      '<comments xmlns="' +
      ns +
      '"><authors><author>Private Author</author></authors><commentList><comment ref="C2" authorId="0"><text><t>AcmeOld confidential remark</t></text></comment></commentList></comments>',
    "docProps/core.xml":
      '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>AuthorSecret</dc:creator><cp:lastModifiedBy>AcmeOld editor</cp:lastModifiedBy></cp:coreProperties>',
    ...overrides,
  };
}
export const archive = (overrides = {}, options = { level: 6 }) =>
  zipSync(
    Object.fromEntries(
      Object.entries(parts(overrides)).map(([name, value]) => [
        name,
        strToU8(value),
      ]),
    ),
    options,
  );
export const mapping = {
  sheet: "Questions",
  questionColumn: "B",
  answerColumn: "C",
  firstRow: 2,
  lastRow: 6,
};
