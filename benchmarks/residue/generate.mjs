// SPDX-License-Identifier: MIT
// Copyright (c) 2027 VendorPreflight contributors
// Creates only this directory's synthetic CC0 fixture and evidence files.
// The public CLI is executed read-only; no production writer or model is used.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { zipSync, unzipSync, strToU8, strFromU8 } from '../../third-party/fflate/index.mjs';
import { DOMParser } from '../../third-party/xmldom/lib/index.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');
const former = 'Synthetic Former Client';
const ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const office = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const rels = 'http://schemas.openxmlformats.org/package/2006/relationships';
const threaded = 'http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments';
const personId = '{A1111111-1111-4111-8111-111111111111}';
const xml = (body) => '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + body;
const escape = (value) => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;');
const cell = (ref, value) => `<c r="${ref}" t="inlineStr"><is><t>${escape(value)}</t></is></c>`;
const relationship = (id, type, target) => `<Relationship Id="${id}" Type="${type}" Target="${target}"/>`;
const sheet = (content) => xml(`<worksheet xmlns="${ns}" xmlns:r="${office}">${content}</worksheet>`);
const parts = {
  '[Content_Types].xml': xml('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="vml" ContentType="application/vnd.openxmlformats-officedocument.vmlDrawing"/>' +
    [
      ['/xl/workbook.xml', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml'],
      ['/xl/styles.xml', 'application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml'],
      ...[1, 2, 3].map((i) => [`/xl/worksheets/sheet${i}.xml`, 'application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml']),
      ['/xl/comments1.xml', 'application/vnd.openxmlformats-officedocument.spreadsheetml.comments+xml'],
      ['/xl/threadedComments/threadedComment1.xml', 'application/vnd.ms-excel.threadedcomments+xml'],
      ['/xl/persons/person.xml', 'application/vnd.ms-excel.person+xml'],
      ['/docProps/core.xml', 'application/vnd.openxmlformats-package.core-properties+xml'],
      ['/docProps/app.xml', 'application/vnd.openxmlformats-officedocument.extended-properties+xml'],
      ['/docProps/custom.xml', 'application/vnd.openxmlformats-officedocument.custom-properties+xml'],
    ].map(([part, type]) => `<Override PartName="${part}" ContentType="${type}"/>`).join('') + '</Types>'),
  '_rels/.rels': xml(`<Relationships xmlns="${rels}">` +
    relationship('rId1', `${office}/officeDocument`, 'xl/workbook.xml') +
    relationship('rId2', 'http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties', 'docProps/core.xml') +
    relationship('rId3', `${office}/extended-properties`, 'docProps/app.xml') +
    relationship('rId4', `${office}/custom-properties`, 'docProps/custom.xml') + '</Relationships>'),
  'docProps/core.xml': xml('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' +
    '<dc:title>SYNTHETIC five-layer residue fixture</dc:title>' +
    `<dc:creator>${former}</dc:creator><cp:lastModifiedBy>${former}</cp:lastModifiedBy>` +
    '<dc:description>Original synthetic fixture; CC0-1.0. Contains no real customer data.</dc:description>' +
    '<dcterms:created xsi:type="dcterms:W3CDTF">2027-01-01T00:00:00Z</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">2027-01-01T00:00:00Z</dcterms:modified></cp:coreProperties>'),
  'docProps/app.xml': xml('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>Synthetic OOXML Fixture</Application><Company>Synthetic Fixture Author</Company></Properties>'),
  'docProps/custom.xml': xml('<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">' +
    `<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="2" name="PreviousCustomer"><vt:lpwstr>${former}</vt:lpwstr></property></Properties>`),
  'xl/workbook.xml': xml(`<workbook xmlns="${ns}" xmlns:r="${office}"><bookViews><workbookView activeTab="0"/></bookViews><sheets>` +
    '<sheet name="Questions" sheetId="1" r:id="rId1"/><sheet name="HiddenArchive" sheetId="2" state="hidden" r:id="rId2"/><sheet name="VeryHiddenArchive" sheetId="3" state="veryHidden" r:id="rId3"/></sheets></workbook>'),
  'xl/_rels/workbook.xml.rels': xml(`<Relationships xmlns="${rels}">` +
    [1, 2, 3].map((i) => relationship(`rId${i}`, `${office}/worksheet`, `worksheets/sheet${i}.xml`)).join('') +
    relationship('rId4', `${office}/styles`, 'styles.xml') +
    relationship('rId5', 'http://schemas.microsoft.com/office/2017/10/relationships/person', 'persons/person.xml') + '</Relationships>'),
  'xl/styles.xml': xml(`<styleSheet xmlns="${ns}"><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`),
  'xl/worksheets/sheet1.xml': sheet('<dimension ref="A1:C4"/><sheetViews><sheetView workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols><col min="1" max="1" width="16" customWidth="1"/><col min="2" max="2" width="65" customWidth="1"/><col min="3" max="3" width="16" customWidth="1"/></cols><sheetData>' +
    `<row r="1">${cell('A1', 'SYNTHETIC / CC0')}${cell('B1', 'Question')}${cell('C1', 'Answer')}</row>` +
    `<row r="2">${cell('A2', 'DEMO-01')}${cell('B2', 'Is multi-factor authentication enabled?')}${cell('C2', 'Yes')}</row>` +
    `<row r="3">${cell('A3', 'DEMO-02')}${cell('B3', 'Are backups tested?')}${cell('C3', 'Yes')}</row>` +
    `<row r="4">${cell('B4', 'Demonstration data only; answers are not security claims.')}</row></sheetData>` +
    '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>' +
    `<headerFooter><oddHeader>&amp;L${former} - internal draft</oddHeader><oddFooter>&amp;RPrepared for ${former}</oddFooter></headerFooter><legacyDrawing r:id="rIdVml"/>`),
  'xl/worksheets/sheet2.xml': sheet(`<dimension ref="A1:A1"/><sheetData><row r="1">${cell('A1', former)}</row></sheetData>`),
  'xl/worksheets/sheet3.xml': sheet(`<dimension ref="A1:A1"/><sheetData><row r="1">${cell('A1', former)}</row></sheetData>`),
  'xl/worksheets/_rels/sheet1.xml.rels': xml(`<Relationships xmlns="${rels}">` +
    relationship('rIdComments', `${office}/comments`, '../comments1.xml') +
    relationship('rIdVml', `${office}/vmlDrawing`, '../drawings/commentsDrawing1.vml') +
    relationship('rIdThreaded', 'http://schemas.microsoft.com/office/2017/10/relationships/threadedComment', '../threadedComments/threadedComment1.xml') + '</Relationships>'),
  'xl/comments1.xml': xml(`<comments xmlns="${ns}"><authors><author>${former}</author></authors><commentList><comment ref="C2" authorId="0"><text><t>Prior reviewer: ${former}</t></text></comment></commentList></comments>`),
  'xl/drawings/commentsDrawing1.vml': '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel"><o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="1"/></o:shapelayout><v:shapetype id="_x0000_t202" coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe"><v:stroke joinstyle="miter"/><v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype><v:shape id="_x0000_s1025" type="#_x0000_t202" style="position:absolute;margin-left:120pt;margin-top:20pt;width:160pt;height:60pt;z-index:1;visibility:hidden" fillcolor="#ffffe1" o:insetmode="auto"><v:fill color2="#ffffe1"/><v:shadow on="t" color="black" obscured="t"/><v:path o:connecttype="none"/><v:textbox style="mso-direction-alt:auto"><div style="text-align:left"/></v:textbox><x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/><x:Anchor>2, 15, 1, 2, 5, 31, 5, 1</x:Anchor><x:AutoFill>False</x:AutoFill><x:Row>1</x:Row><x:Column>2</x:Column></x:ClientData></v:shape></xml>',
  'xl/threadedComments/threadedComment1.xml': xml(`<ThreadedComments xmlns="${threaded}"><threadedComment ref="C3" dT="2027-01-01T00:00:00Z" personId="${personId}" id="{B2222222-2222-4222-8222-222222222222}"><text>Old account context: ${former}</text></threadedComment></ThreadedComments>`),
  'xl/persons/person.xml': xml(`<personList xmlns="${threaded}"><person displayName="${former}" id="${personId}" userId="synthetic-reviewer@example.invalid" providerId="None"/></personList>`),
};

const bytes = zipSync(Object.fromEntries(Object.entries(parts).map(([name, value]) => [name, strToU8(value)])), {
  level: 6,
  // ZIP stores local calendar fields: this fixed constructor is portable across time zones.
  mtime: new Date(2027, 0, 1, 0, 0, 0),
});
const file = path.join(here, 'synthetic-five-layer-residue.xlsx');
fs.writeFileSync(file, bytes);
const hash = (data) => createHash('sha256').update(data).digest('hex');
const beforeHash = hash(bytes);
const cliArgs = ['vendor-preflight/bin/vendor-preflight.mjs', 'benchmarks/residue/synthetic-five-layer-residue.xlsx', '--old-name', former, '--sheet', 'Questions', '--question-col', 'B', '--answer-col', 'C', '--first-row', '2', '--last-row', '3', '--json'];
const run = spawnSync(process.execPath, cliArgs, { cwd: root, encoding: 'utf8', maxBuffer: 2 * 1024 * 1024 });
if (run.error) throw run.error;
assert.equal(run.status, 2, `Expected warning exit 2; actual ${run.status}: ${run.stderr}`);
const report = JSON.parse(run.stdout);
assert.equal(report.mode, 'OFFLINE_READ_ONLY');
assert.equal(hash(fs.readFileSync(file)), beforeHash, 'The CLI must not change the XLSX bytes');
fs.writeFileSync(path.join(here, 'cli-report.json'), run.stdout);

// Independent ZIP + DOM checks: the proof below does not call checkWorkbook.
const unpacked = unzipSync(fs.readFileSync(file));
const docs = new Map();
for (const [name, data] of Object.entries(unpacked)) {
  const source = strFromU8(data);
  const doc = new DOMParser({ onError: (level, message) => { throw Error(`${name}: ${level}: ${message}`); } }).parseFromString(source, 'application/xml');
  docs.set(name, doc);
}
const nodes = (part, localName) => [...docs.get(part).getElementsByTagNameNS('*', localName)];
const hasText = (part, localName) => nodes(part, localName).some((node) => node.textContent.includes(former));
assert.deepEqual(nodes('xl/workbook.xml', 'sheet').map((node) => [node.getAttribute('name'), node.getAttribute('state') || 'visible']), [['Questions', 'visible'], ['HiddenArchive', 'hidden'], ['VeryHiddenArchive', 'veryHidden']]);
const layers = [
  { layer: '1. Hidden / veryHidden worksheet cells', xmlParts: ['xl/workbook.xml', 'xl/worksheets/sheet2.xml', 'xl/worksheets/sheet3.xml'], xmlConfirmed: hasText('xl/worksheets/sheet2.xml', 't') && hasText('xl/worksheets/sheet3.xml', 't'), expectedLocations: ['HiddenArchive!A1', 'VeryHiddenArchive!A1'] },
  { layer: '2. Classic / threaded comments, authors and persons', xmlParts: ['xl/comments1.xml', 'xl/threadedComments/threadedComment1.xml', 'xl/persons/person.xml'], xmlConfirmed: hasText('xl/comments1.xml', 't') && hasText('xl/comments1.xml', 'author') && hasText('xl/threadedComments/threadedComment1.xml', 'text') && nodes('xl/persons/person.xml', 'person')[0].getAttribute('displayName') === former, expectedLocations: ['xl/comments1.xml!C2', 'xl/comments1.xml [comment author]', 'xl/threadedComments/threadedComment1.xml!C3', 'xl/persons/person.xml [comment person]'] },
  { layer: '3. Print headers / footers', xmlParts: ['xl/worksheets/sheet1.xml'], xmlConfirmed: hasText('xl/worksheets/sheet1.xml', 'oddHeader') && hasText('xl/worksheets/sheet1.xml', 'oddFooter'), expectedLocations: ['Questions![oddHeader]', 'Questions![oddFooter]'] },
  { layer: '4. Core document metadata', xmlParts: ['docProps/core.xml'], xmlConfirmed: hasText('docProps/core.xml', 'creator') && hasText('docProps/core.xml', 'lastModifiedBy'), expectedLocations: ['docProps/core.xml [creator]', 'docProps/core.xml [lastModifiedBy]'] },
  { layer: '5. Custom document properties', xmlParts: ['docProps/custom.xml'], xmlConfirmed: hasText('docProps/custom.xml', 'lpwstr'), expectedLocations: ['docProps/custom.xml [custom-property]'] },
];
for (const layer of layers) {
  assert(layer.xmlConfirmed, `${layer.layer}: expected source text missing`);
  for (const location of layer.expectedLocations) assert(report.findings.oldNameMatches.includes(location), `${layer.layer}: CLI did not detect ${location}`);
  layer.cliMatchedLocations = layer.expectedLocations;
  layer.passed = true;
}
const expected = layers.flatMap((layer) => layer.expectedLocations).sort();
assert.deepEqual([...report.findings.oldNameMatches].sort(), expected);
const evidence = {
  fixtureLicense: 'CC0-1.0', generatorLicense: 'MIT', syntheticOnly: true,
  generatedBy: 'node benchmarks/residue/generate.mjs', cliCommand: ['node', ...cliArgs],
  cliExitCode: run.status, cliCheckedAt: report.checkedAt,
  xlsxSha256BeforeCli: beforeHash, xlsxSha256AfterCli: hash(fs.readFileSync(file)),
  xlsxByteLength: bytes.length, zipParts: Object.keys(unpacked).length,
  allXmlPartsParsed: docs.size, fixtureInputUnchanged: true,
  demonstratedLayers: layers.length, oldNameMatchedLocations: report.findings.oldNameMatches.length,
  layers,
  limits: ['Literal supplied-name matching; not automatic redaction.', 'No image OCR, embedded-object scanning, PDF/DOCX scanning or Office rendering validation.', 'Core metadata matching is limited to fields supported by the public checker; this fixture tests creator and lastModifiedBy.'],
};
fs.writeFileSync(path.join(here, 'verification.json'), JSON.stringify(evidence, null, 2) + '\n');
fs.writeFileSync(path.join(here, 'SHA256SUMS'), `${beforeHash}  synthetic-five-layer-residue.xlsx\n`);
console.log(JSON.stringify({ fixture: path.basename(file), layers: layers.length, matchedLocations: expected.length, cliExitCode: run.status, inputUnchanged: true, sha256: beforeHash }, null, 2));
