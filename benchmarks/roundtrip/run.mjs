// Run from any directory. Installation is separate; this script makes no network calls.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';

const here = path.dirname(fileURLToPath(import.meta.url));
const requireDev = createRequire(path.join(here, 'dev/package.json'));
const XLSX = requireDev('xlsx');
const ExcelJS = requireDev('exceljs');
const source = path.resolve(process.argv[2] || path.join(here, '../samples/cc0-synthetic-enterprise-questionnaire-before.xlsx'));
const generated = path.join(here, 'generated');
const results = path.join(here, 'results');
fs.mkdirSync(generated, {recursive: true});
fs.mkdirSync(results, {recursive: true});
const python = process.env.PYTHON || 'python3';
const callPython = (...args) => {
  const r = spawnSync(python, [path.join(here, 'inspect.py'), ...args], {encoding: 'utf8'});
  if (r.status !== 0) throw new Error(r.stderr || r.stdout || 'Python inspection failed');
  return JSON.parse(r.stdout);
};
const control = path.join(generated, 'standard-validation-control.xlsx');
const compatible = path.join(generated, 'metadata-compatible-x14.xlsx');
const compatibilityReceipt = callPython('compatible', source, compatible);
const controlReceipt = callPython('control', compatible, control);
const versions = {
  node: process.versions.node,
  sheetjs: XLSX.version,
  exceljs: JSON.parse(fs.readFileSync(path.join(here, 'dev/node_modules/exceljs/package.json'), 'utf8')).version,
};
if (versions.sheetjs !== '0.20.3' || versions.exceljs !== '4.4.0') throw new Error('Use the exact locked dependency versions');
const trials = [];
for (const [fixture, input] of [['published-x14', source], ['metadata-compatible-x14', compatible], ['standard-control', control]]) {
  for (const library of ['sheetjs', 'exceljs']) {
    const output = path.join(generated, `${fixture}-${library}.xlsx`);
    let phase = 'readFile';
    try {
      // Official basic read/write APIs, default options, and no cell edits.
      if (library === 'sheetjs') {
        const workbook = XLSX.readFile(input);
        phase = 'writeFile';
        XLSX.writeFile(workbook, output);
      } else {
        const workbook = new ExcelJS.Workbook();
        await workbook.xlsx.readFile(input);
        phase = 'writeFile';
        await workbook.xlsx.writeFile(output);
      }
      phase = 'independentXmlInspection';
      const comparison = callPython('compare', input, output);
      const {xmlEvidence, ...data} = comparison;
      const xmlEvidenceFile = `${fixture}-${library}.xml-diff.txt`;
      trials.push({fixture, library, version: versions[library], completed: true, xmlEvidenceFile, ...data});
      fs.writeFileSync(path.join(results, xmlEvidenceFile), xmlEvidence);
    } catch (error) {
      const safeError = String(error.message).replaceAll(source, path.basename(source)).replaceAll(here, 'benchmarks/roundtrip');
      trials.push({fixture, library, version: versions[library], completed: false, failurePhase: phase, error: safeError});
      if (phase === 'independentXmlInspection') throw error;
    }
  }
}
const report = {
  checkedUtc: new Date().toISOString(),
  sourceFile: path.basename(source),
  sourceSha256: createHash('sha256').update(fs.readFileSync(source)).digest('hex'),
  sourceLicense: 'CC0-1.0',
  versions,
  method: 'Default readFile -> writeFile, no edits; independent Python zipfile + ElementTree comparison of actual OOXML.',
  compatibilityReceipt,
  controlReceipt,
  trials,
};
fs.writeFileSync(path.join(results, 'results.json'), JSON.stringify(report, null, 2) + '\n');
console.log(JSON.stringify({sourceSha256: report.sourceSha256, versions, trials: trials.map(({fixture, library, completed, summary, error}) => ({fixture, library, completed, summary, error}))}, null, 2));
// A library read/write rejection is an experimental result, not a harness failure.
// An independent XML-inspection failure throws above and never reports a completed trial.
