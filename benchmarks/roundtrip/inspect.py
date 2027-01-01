#!/usr/bin/env python3
"""Standard-library-only OOXML verification, independent of both JS libraries."""
import hashlib
import json
import posixpath
import re
import sys
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET

MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
X14 = 'http://schemas.microsoft.com/office/spreadsheetml/2009/9/main'
XM = 'http://schemas.microsoft.com/office/excel/2006/main'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
RID = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS = {'s': MAIN, 'x14': X14, 'xm': XM}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validation_coverage(rules):
    # Compare logical cell coverage, not XML element count: writers can split C5:C14.
    def coordinate(value):
        match = re.fullmatch(r'\$?([A-Z]+)\$?(\d+)', value)
        assert match, value
        column = 0
        for ch in match.group(1):
            column = column * 26 + ord(ch) - 64
        return column, int(match.group(2))
    covered = {}
    for rule in rules:
        for area in (rule['sqref'] or '').split():
            bounds = area.split(':')
            first, last = coordinate(bounds[0]), coordinate(bounds[-1])
            assert 0 < (last[0] - first[0] + 1) * (last[1] - first[1] + 1) <= 10000
            for col in range(first[0], last[0] + 1):
                for row in range(first[1], last[1] + 1):
                    key = (col, row)
                    value = (rule['type'], rule['formula1'])
                    assert key not in covered or covered[key] == value, 'Conflicting validation rules'
                    covered[key] = value
    return sorted((col, row, *value) for (col, row), value in covered.items())


def sheets(z):
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    targets = {r.get('Id'): r.get('Target') for r in rels}
    root = ET.fromstring(z.read('xl/workbook.xml'))
    result = {}
    for sheet in root.findall('s:sheets/s:sheet', NS):
        target = targets[sheet.get('{%s}id' % RID)]
        part = target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/' + target)
        result[sheet.get('name')] = part
    return result


def inspect(filename):
    report = {'sha256': sha(Path(filename).read_bytes()), 'sheets': {}, 'chartParts': {}, 'drawingParts': {}}
    with ZipFile(filename) as z:
        report['partCount'] = len(z.namelist())
        for name in sorted(z.namelist()):
            if name.startswith('xl/charts/') and name.endswith('.xml'):
                report['chartParts'][name] = sha(z.read(name))
            if name.startswith('xl/drawings/') and name.endswith('.xml'):
                report['drawingParts'][name] = sha(z.read(name))
        for name, part in sheets(z).items():
            raw = z.read(part)
            root = ET.fromstring(raw)
            protection = root.find('s:sheetProtection', NS)
            attrs = dict(protection.attrib) if protection is not None else None
            # Keep exact hashes for comparison; omit synthetic password hashes/salts from report text.
            safe_attrs = {k: v for k, v in (attrs or {}).items() if k not in ('hashValue', 'saltValue', 'password')}
            fingerprint = sha(json.dumps(attrs, sort_keys=True).encode()) if attrs is not None else None
            sha512_record = {k: (attrs or {}).get(k) for k in ('algorithmName', 'hashValue', 'saltValue', 'spinCount')}
            sha512_fingerprint = sha(json.dumps(sha512_record, sort_keys=True).encode()) if (attrs or {}).get('algorithmName') == 'SHA-512' else None
            validations = {'standard': [], 'x14': []}
            for tag, xpath in [('standard', './/s:dataValidation'), ('x14', './/x14:dataValidation')]:
                for node in root.findall(xpath, NS):
                    sqref = node.get('sqref') if tag == 'standard' else node.findtext('xm:sqref', namespaces=NS)
                    formula = node.findtext('s:formula1', namespaces=NS) if tag == 'standard' else node.findtext('x14:formula1/xm:f', namespaces=NS)
                    validations[tag].append({'type': node.get('type'), 'sqref': sqref, 'formula1': formula})
            formulas = {cell.get('r'): cell.find('s:f', NS).text for cell in root.findall('.//s:c', NS) if cell.find('s:f', NS) is not None}
            countif = {cell: formula for cell, formula in formulas.items() if 'COUNTIF(' in (formula or '').upper()}
            report['sheets'][name] = {'part': part, 'partSha256': sha(raw), 'protection': safe_attrs if attrs is not None else None,
                'protectionFingerprint': fingerprint, 'sha512AttributeFingerprint': sha512_fingerprint, 'hasHashValue': bool((attrs or {}).get('hashValue')),
                'hasSaltValue': bool((attrs or {}).get('saltValue')), 'hasLegacyPassword': bool((attrs or {}).get('password')),
                'validations': validations, 'formulas': formulas, 'countif': countif,
                'drawingReferences': [d.get('{%s}id' % RID) for d in root.findall('s:drawing', NS)]}
    return report


def xml_evidence(before, after, old, new):
    lines = ['Actual raw worksheet XML excerpts; protection hash/salt values omitted. No external workbook data is used.']
    for label, filename, report in [('INPUT', before, old), ('OUTPUT', after, new)]:
        lines.append('\n' + label)
        with ZipFile(filename) as z:
            for name, sheet in report['sheets'].items():
                raw = z.read(sheet['part']).decode()
                lines.append(name + ' -> ' + sheet['part'])
                for feature, pattern in [
                    ('sheetProtection', r'<(?:\w+:)?sheetProtection\b[^>]*/?>'),
                    ('standard dataValidations', r'<dataValidations\b[^>]*>.*?</dataValidations>'),
                    ('x14 dataValidations', r'<x14:dataValidations\b[^>]*>.*?</x14:dataValidations>'),
                ]:
                    matches = re.findall(pattern, raw, flags=re.S)
                    if not matches:
                        lines.append('  ' + feature + ': ABSENT')
                    for match in matches:
                        safe = re.sub(r'\b(hashValue|saltValue|password)="[^"]*"', r'\1="[synthetic value omitted]"', match)
                        lines.append('  ' + feature + ': ' + re.sub(r'\s+', ' ', safe).strip())
                for cell, formula in sheet['countif'].items():
                    lines.append('  ' + cell + ' formula: ' + formula)
            lines.append('Chart parts: ' + json.dumps(report['chartParts'], sort_keys=True))
            lines.append('Drawing parts: ' + json.dumps(report['drawingParts'], sort_keys=True))
    return '\n'.join(lines) + '\n'


def compare(before, after):
    old, new = inspect(before), inspect(after)
    protected = [name for name, sheet in old['sheets'].items() if sheet['protection'] is not None]
    summary = {
        'sheetCountBefore': len(old['sheets']), 'sheetCountAfter': len(new['sheets']),
        'sheetsWithSha512ProtectionXmlBefore': sum(s['protection'] is not None and s['protection'].get('algorithmName') == 'SHA-512' for s in old['sheets'].values()),
        'sheetsWithSha512ProtectionXmlAfter': sum(s['protection'] is not None and s['protection'].get('algorithmName') == 'SHA-512' for s in new['sheets'].values()),
        'exactProtectionRecordsPreserved': sum(new['sheets'].get(name, {}).get('protectionFingerprint') == old['sheets'][name]['protectionFingerprint'] for name in protected),
        'exactSha512XmlAttributesPreserved': sum(new['sheets'].get(name, {}).get('sha512AttributeFingerprint') == old['sheets'][name]['sha512AttributeFingerprint'] for name in protected if old['sheets'][name]['sha512AttributeFingerprint']),
        'standardDropdownsBefore': sum(len(s['validations']['standard']) for s in old['sheets'].values()),
        'standardDropdownsAfter': sum(len(s['validations']['standard']) for s in new['sheets'].values()),
        'x14DropdownsBefore': sum(len(s['validations']['x14']) for s in old['sheets'].values()),
        'x14DropdownsAfter': sum(len(s['validations']['x14']) for s in new['sheets'].values()),
        'chartPartsBefore': len(old['chartParts']), 'chartPartsAfter': len(new['chartParts']),
        'countifFormulasBefore': sum(len(s['countif']) for s in old['sheets'].values()),
        'countifFormulasAfter': sum(len(s['countif']) for s in new['sheets'].values()),
        'exactCountifFormulasPreserved': all(new['sheets'].get(name, {}).get('countif') == s['countif'] for name, s in old['sheets'].items()),
        'standardDropdownSemanticsPreserved': (all(validation_coverage(new['sheets'].get(name, {}).get('validations', {}).get('standard', [])) == validation_coverage(s['validations']['standard']) for name, s in old['sheets'].items()) if any(s['validations']['standard'] for s in old['sheets'].values()) else None),
        'x14DropdownSemanticsPreserved': (all(validation_coverage(new['sheets'].get(name, {}).get('validations', {}).get('x14', [])) == validation_coverage(s['validations']['x14']) for name, s in old['sheets'].items()) if any(s['validations']['x14'] for s in old['sheets'].values()) else None),
    }
    return {'summary': summary, 'input': old, 'output': new, 'xmlEvidence': xml_evidence(before, after, old, new)}


def control(before, after):
    # The public sample only has x14 validation. Make a separate, clearly labelled
    # standard-list control. No change to the published sample or primary test.
    with ZipFile(before) as source:
        part = sheets(source)['Security_Controls']
        old = source.read(part).decode()
        assert '<dataValidations' not in old and old.count('<x14:dataValidations') == 1
        native = '<dataValidations count="1"><dataValidation type="list" allowBlank="1" showInputMessage="1" showErrorMessage="1" sqref="C5:C14"><formula1>"Yes,No,Not Applicable"</formula1></dataValidation></dataValidations>'
        edited, count = re.subn(r'<extLst>.*?</extLst>', native, old, flags=re.S)
        assert count == 1 and '<x14:dataValidations' not in edited
        ET.fromstring(edited)
        with ZipFile(after, 'w') as output:
            for info in source.infolist():
                output.writestr(info, edited.encode() if info.filename == part else source.read(info.filename))
    return {'name': Path(after).name, 'derivation': 'Only Security_Controls extLst is replaced by one native inline list validation on C5:C14; all other ZIP entries are preserved.',
            'originalSha256': sha(Path(before).read_bytes()), 'controlSha256': sha(Path(after).read_bytes()), 'changedPart': part}


def compatible(before, after):
    # Diagnostic derivative only: ExcelJS 4.4.0 rejects the original dc:rights core metadata node.
    # Keep the original public file intact; CC0 status remains documented in the workbook and README.
    part = 'docProps/core.xml'
    with ZipFile(before) as source:
        edited, count = re.subn(r'<dc:rights\b[^>]*>.*?</dc:rights>', '', source.read(part).decode(), flags=re.S)
        assert count == 1
        ET.fromstring(edited)
        with ZipFile(after, 'w') as output:
            for info in source.infolist():
                output.writestr(info, edited.encode() if info.filename == part else source.read(info.filename))
    return {'name': Path(after).name, 'derivation': 'Remove only dc:rights from docProps/core.xml to isolate the original ExcelJS readFile rejection. All other ZIP entry payloads are preserved. This is not the original public sample.',
            'originalSha256': sha(Path(before).read_bytes()), 'derivedSha256': sha(Path(after).read_bytes()), 'changedPart': part, 'license': 'CC0-1.0'}


if __name__ == '__main__':
    action, before, after = sys.argv[1:]
    operations = {'control': control, 'compatible': compatible, 'compare': compare}
    result = operations[action](before, after)
    print(json.dumps(result, ensure_ascii=False))
