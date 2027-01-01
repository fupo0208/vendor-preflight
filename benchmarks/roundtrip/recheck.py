#!/usr/bin/env python3
"""A separate raw-ZIP/minidom check of the recorded feature counts and derivations."""
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile
from xml.dom import minidom

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'samples/cc0-synthetic-enterprise-questionnaire-before.xlsx'
MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
X14 = 'http://schemas.microsoft.com/office/spreadsheetml/2009/9/main'
XM = 'http://schemas.microsoft.com/office/excel/2006/main'


def check_zip(path):
    with ZipFile(path) as z:
        xml = [z.read(n) for n in z.namelist() if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', n)]
        docs = [minidom.parseString(x) for x in xml]
        protections = [e for d in docs for e in d.getElementsByTagNameNS(MAIN, 'sheetProtection')]
        standard = [e for d in docs for e in d.getElementsByTagNameNS(MAIN, 'dataValidation')]
        x14 = [e for d in docs for e in d.getElementsByTagNameNS(X14, 'dataValidation')]
        formulas = [e.firstChild.nodeValue for d in docs for e in d.getElementsByTagNameNS(MAIN, 'f') if e.firstChild and 'COUNTIF(' in e.firstChild.nodeValue]
        covered = set()
        for rule in standard:
            for area in rule.getAttribute('sqref').split():
                bounds = area.split(':')
                a = re.fullmatch(r'([A-Z]+)(\d+)', bounds[0])
                b = re.fullmatch(r'([A-Z]+)(\d+)', bounds[-1])
                assert a and b and a.group(1) == b.group(1)
                covered.update(a.group(1) + str(n) for n in range(int(a.group(2)), int(b.group(2)) + 1))
        return {'sha512ProtectionXmlCount': sum(e.getAttribute('algorithmName') == 'SHA-512' for e in protections),
                'standardRuleCount': len(standard), 'standardCoveredCells': sorted(covered), 'x14RuleCount': len(x14),
                'chartPartCount': sum(bool(re.fullmatch(r'xl/charts/[^/]+\.xml', n)) for n in z.namelist()),
                'countifFormulaCount': len(formulas), 'countifFormulas': formulas}


def part_differences(before, after):
    with ZipFile(before) as a, ZipFile(after) as b:
        assert set(a.namelist()) == set(b.namelist())
        return sorted(n for n in a.namelist() if a.read(n) != b.read(n))


report = json.loads((HERE / 'results/results.json').read_text())
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == report['sourceSha256']
fixtures = {'published-x14': SOURCE, 'metadata-compatible-x14': HERE / 'generated/metadata-compatible-x14.xlsx',
            'standard-control': HERE / 'generated/standard-validation-control.xlsx'}
derivatives = {
    'metadata-compatible-x14': part_differences(SOURCE, fixtures['metadata-compatible-x14']),
    'standard-control': part_differences(fixtures['metadata-compatible-x14'], fixtures['standard-control']),
}
assert derivatives == {'metadata-compatible-x14': ['docProps/core.xml'], 'standard-control': ['xl/worksheets/sheet2.xml']}
checks = []
for trial in report['trials']:
    output = HERE / 'generated' / (trial['fixture'] + '-' + trial['library'] + '.xlsx')
    if not trial['completed']:
        assert trial['failurePhase'] == 'readFile' and not output.exists()
        checks.append({'fixture': trial['fixture'], 'library': trial['library'], 'noOutput': True, 'recordedReadError': trial['error']})
        continue
    before, after = check_zip(fixtures[trial['fixture']]), check_zip(output)
    summary = trial['summary']
    for field, expected_field in [('sha512ProtectionXmlCount', 'sheetsWithSha512ProtectionXml'), ('standardRuleCount', 'standardDropdowns'),
                                  ('x14RuleCount', 'x14Dropdowns'), ('chartPartCount', 'chartParts'), ('countifFormulaCount', 'countifFormulas')]:
        assert before[field] == summary[expected_field + 'Before']
        assert after[field] == summary[expected_field + 'After']
    assert (before['countifFormulas'] == after['countifFormulas']) == summary['exactCountifFormulasPreserved']
    if before['standardCoveredCells']:
        assert (before['standardCoveredCells'] == after['standardCoveredCells']) == summary['standardDropdownSemanticsPreserved']
    checks.append({'fixture': trial['fixture'], 'library': trial['library'], 'before': before, 'after': after, 'recordedCountsMatchIndependentXml': True})
result = {'passed': True, 'method': 'Independent Python zipfile + minidom namespace counts and exact derivative ZIP-entry comparison; no JS library object models.',
          'sourceSha256': report['sourceSha256'], 'derivativeChangedParts': derivatives, 'checks': checks}
(HERE / 'results/independent-recheck.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'passed': True, 'trialCount': len(checks), 'derivativeChangedParts': derivatives}))
