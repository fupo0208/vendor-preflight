"""Synthetic/public-only offline regression tests. No network or source writes."""
import contextlib
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

from vendor_preflight import InspectionError, check_workbook, check_document, compare_msa_texts
from vendor_preflight.cli import main
from vendor_preflight.opc import Package, Budget, DEFAULT_LIMITS, parse_xml
from vendor_preflight.safeio import read_local_file, write_json_report

FIXTURES = Path(__file__).parent / 'fixtures'
S = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
P = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
NETWORK = []


def denied(*args, **kwargs):
    raise AssertionError('OFFLINE_TEST_NETWORK_DENIED')


def setUpModule():
    for name in ('connect', 'connect_ex'):
        p = patch.object(socket.socket, name, denied)
        p.start()
        NETWORK.append(p)
    for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
        p = patch.object(socket, name, denied)
        p.start()
        NETWORK.append(p)


def tearDownModule():
    for p in NETWORK:
        p.stop()


def zipped(parts, compression=zipfile.ZIP_DEFLATED, extras=()):
    out = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with zipfile.ZipFile(out, 'w', compression=compression) as z:
            for name, value in list(parts.items()) + list(extras):
                z.writestr(name, value)
    return out.getvalue()


def entries(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {name: z.read(name) for name in z.namelist()}


def package(parts, main, overrides=None, extra_rel=''):
    overrides = overrides or {}
    types = f'<Types xmlns="{CT}"><Default Extension="xml" ContentType="application/xml"/><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    types += ''.join(f'<Override PartName="/{name}" ContentType="{kind}"/>' for name, kind in overrides.items()) + '</Types>'
    result = dict(parts)
    result['[Content_Types].xml'] = types
    result['_rels/.rels'] = f'<Relationships xmlns="{P}"><Relationship Id="main" Type="{R}/officeDocument" Target="{main}"/>{extra_rel}</Relationships>'
    return result


def cell(ref, value='', style=None, formula=None):
    a = '' if style is None else f' s="{style}"'
    if formula is not None:
        return f'<c r="{ref}"{a}><f{formula[0]}>{formula[1]}</f><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"{a}><is><t>{value}</t></is></c>'


def workbook(rows=None, suffix='', styles=None, extra_sheet=None, names=''):
    rows = rows if rows is not None else '<row r="1">' + cell('A1', 'Question') + cell('B1', '') + '</row>'
    wb = f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="Questions" sheetId="1" r:id="r1"/>'
    if extra_sheet:
        wb += '<sheet name="Options" sheetId="2" r:id="r2"/>'
    wb += '</sheets>' + names + '</workbook>'
    rels = f'<Relationships xmlns="{P}"><Relationship Id="r1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/>'
    parts = {'xl/workbook.xml': wb, 'xl/worksheets/sheet1.xml': f'<worksheet xmlns="{S}"><sheetData>{rows}</sheetData>{suffix}</worksheet>'}
    if styles:
        rels += f'<Relationship Id="style" Type="{R}/styles" Target="styles.xml"/>'
        parts['xl/styles.xml'] = styles
    if extra_sheet:
        rels += f'<Relationship Id="r2" Type="{R}/worksheet" Target="worksheets/sheet2.xml"/>'
        parts['xl/worksheets/sheet2.xml'] = f'<worksheet xmlns="{S}"><sheetData>{extra_sheet}</sheetData></worksheet>'
    parts['xl/_rels/workbook.xml.rels'] = rels + '</Relationships>'
    return zipped(package(parts, 'xl/workbook.xml'))


def document(body='', extras=None, overrides=None):
    parts = {'word/document.xml': f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'}
    parts.update(extras or {})
    return zipped(package(parts, 'word/document.xml', overrides))


class FixtureTests(unittest.TestCase):
    def test_public_five_binary_samples_parse_and_unchanged(self):
        paths = sorted([*FIXTURES.glob('*.xlsx'), *FIXTURES.glob('*.docx')])
        self.assertEqual(len(paths), 5)
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        for p in paths:
            with self.subTest(p.name):
                result = (check_workbook if p.suffix == '.xlsx' else check_document)(p.read_bytes())
                self.assertIn(result['status'], ('REVIEW_REQUIRED', 'NO_LISTED_FINDINGS'))
                self.assertEqual(result['inputSha256'], before[p.name])
                self.assertEqual(result['schemaVersion'], 'python-1')
        self.assertEqual(before, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})

    def test_five_layer_exact_eleven_residues(self):
        data = (FIXTURES / 'synthetic-five-layer-residue.xlsx').read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), 'aef0c582b575cdb6d8b024b4c5ad0c05ebe4b80f34ea56b01e0f3a72b695ccdd')
        r = check_workbook(data, old_names=['Synthetic Former Client'])
        self.assertEqual(len(r['oldNameMatches']), 11)
        expected = {'worksheet-cell': 2, 'comment': 2, 'comment-author': 1, 'comment-person': 1, 'print-header-footer': 2, 'document-metadata': 2, 'custom-property': 1}
        self.assertEqual({kind: sum(x['kind'] == kind for x in r['oldNameMatches']) for kind in expected}, expected)
        self.assertEqual([s['visibility'] for s in r['worksheets']], ['visible', 'hidden', 'veryHidden'])
        raw = json.dumps(r)
        self.assertNotIn('Synthetic Former Client', raw)
        self.assertNotIn('HiddenArchive', raw)

    def test_public_x14_and_protection_redacted(self):
        r = check_workbook((FIXTURES / 'cc0-synthetic-enterprise-questionnaire-before.xlsx').read_bytes())
        rules = [rule for sheet in r['worksheets'] for rule in sheet['validations']]
        self.assertTrue(any(x['format'] == 'x14' and x['status'] == 'RESOLVED' for x in rules))
        self.assertTrue(r['worksheets'][0]['protection']['hasPasswordHash'])
        self.assertTrue(r['worksheets'][0]['protection']['hasSalt'])
        self.assertNotIn('saltValue', json.dumps(r))
        self.assertTrue(any(s['formulas'] for s in r['worksheets']))

    def test_cc0_docx_controlled(self):
        r = check_document((FIXTURES / 'cc0-synthetic-controlled-bilingual-report-before.docx').read_bytes())
        self.assertGreater(r['tableCount'], 0)
        self.assertTrue(r['documentProtections'])
        self.assertTrue(r['contentControls'])


class XlsxTests(unittest.TestCase):
    def codes(self, report):
        return {x['code'] for x in report['findings']}

    def test_clean_without_mapping_and_no_source_text(self):
        r = check_workbook(workbook())
        self.assertEqual(r['status'], 'NO_LISTED_FINDINGS')
        self.assertEqual(r['blankAnswerCoverage'], 'NOT_ASSESSED_NO_MAPPING')
        self.assertNotIn('Question"', json.dumps(r))

    def test_mapping_identifies_blank_and_locked(self):
        r = check_workbook(workbook(suffix='<sheetProtection sheet="1"/>'), mapping={'sheet': 'Questions', 'questionColumn': 'A', 'answerColumn': 'B', 'firstRow': 1, 'lastRow': 1})
        self.assertIn('BLANK_MAPPED_ANSWER', self.codes(r))
        self.assertIn('ANSWER_NOT_STRUCTURALLY_WRITABLE', self.codes(r))
        self.assertTrue(any(x.get('cell') == 'B1' for x in r['findings']))

    def test_mapping_invalid_limits(self):
        for mapping in ({'sheet': 'Missing'}, {'sheet': 'Questions', 'questionColumn': 'A', 'answerColumn': 'B', 'firstRow': 1, 'lastRow': 10001}, {'sheet': 'Questions', 'questionColumn': 'XFE', 'answerColumn': 'B'}):
            with self.subTest(mapping=mapping), self.assertRaises(InspectionError):
                check_workbook(workbook(), mapping=mapping)

    def test_style_inheritance_cell_row_column_and_default(self):
        styles = f'<styleSheet xmlns="{S}"><cellStyleXfs><xf><protection locked="0"/></xf></cellStyleXfs><cellXfs><xf><protection locked="1"/></xf><xf xfId="0"/><xf xfId="0" applyProtection="0"><protection locked="1"/></xf></cellXfs></styleSheet>'
        rows = '<row r="1">' + cell('A1', 'a', 1) + cell('B1', 'b') + cell('C1', 'c') + '</row><row r="2" customFormat="1" s="2">' + cell('B2', 'd') + '</row>'
        r = check_workbook(workbook(rows, '<cols><col min="2" max="2" style="1"/></cols><sheetProtection sheet="1"/>', styles))
        coords = {x['cell']: x for x in r['worksheets'][0]['coordinates']}
        self.assertEqual([coords[x]['styleSource'] for x in ('A1', 'B1', 'B2', 'C1')], ['cell', 'column', 'row', 'default'])
        self.assertEqual([coords[x]['locked'] for x in ('A1', 'B1', 'B2', 'C1')], [False, False, False, True])

    def test_unknown_style_fail_closed(self):
        r = check_workbook(workbook('<row r="1">' + cell('A1', 'a', 99) + '</row>', '<sheetProtection sheet="1"/>'))
        self.assertIn('UNCHECKED_STYLE', self.codes(r))
        self.assertFalse(r['worksheets'][0]['coordinates'][0]['structurallyWritable'])

    def test_unknown_sheet_protection(self):
        r = check_workbook(workbook(suffix='<sheetProtection sheet="maybe"/>'))
        self.assertIn('UNCHECKED_SHEET_PROTECTION', self.codes(r))

    def test_standard_literal_dropdown_exact_value(self):
        rule = '<dataValidations><dataValidation type="list" sqref="A1:A2"><formula1>"Yes,No"</formula1></dataValidation></dataValidations>'
        r = check_workbook(workbook('<row r="1">' + cell('A1', 'yes') + '</row>', rule))
        self.assertIn('INVALID_DROPDOWN_VALUE', self.codes(r))
        self.assertEqual(r['worksheets'][0]['validations'][0]['optionCount'], 2)
        self.assertNotIn('"Yes,No"', json.dumps(r))

    def test_cross_sheet_list(self):
        rule = '<dataValidations><dataValidation type="list" sqref="A1"><formula1>Options!$A$1:$A$2</formula1></dataValidation></dataValidations>'
        opts = '<row r="1">' + cell('A1', 'Yes') + '</row><row r="2">' + cell('A2', 'No') + '</row>'
        r = check_workbook(workbook('<row r="1">' + cell('A1', 'Yes') + '</row>', rule, extra_sheet=opts))
        self.assertEqual(r['worksheets'][0]['validations'][0]['status'], 'RESOLVED')
        self.assertNotIn('INVALID_DROPDOWN_VALUE', self.codes(r))

    def test_scoped_named_list_overrides_global(self):
        names = '<definedNames><definedName name="List">"Global"</definedName><definedName name="List" localSheetId="0">"Local"</definedName></definedNames>'
        rule = '<dataValidations><dataValidation type="list" sqref="A1"><formula1>List</formula1></dataValidation></dataValidations>'
        r = check_workbook(workbook('<row r="1">' + cell('A1', 'Local') + '</row>', rule, names=names))
        self.assertNotIn('INVALID_DROPDOWN_VALUE', self.codes(r))

    def test_x14_cross_sheet_list(self):
        rule = '<extLst><ext><x:dataValidations xmlns:x="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main" xmlns:xm="http://schemas.microsoft.com/office/excel/2006/main"><x:dataValidation type="list"><x:formula1><xm:f>Options!$A$1</xm:f></x:formula1><xm:sqref>A1</xm:sqref></x:dataValidation></x:dataValidations></ext></extLst>'
        r = check_workbook(workbook('<row r="1">' + cell('A1', 'Yes') + '</row>', rule, extra_sheet='<row r="1">' + cell('A1', 'Yes') + '</row>'))
        self.assertEqual(r['worksheets'][0]['validations'][0]['format'], 'x14')
        self.assertEqual(r['worksheets'][0]['validations'][0]['status'], 'RESOLVED')

    def test_dynamic_formula_is_unchecked(self):
        rule = '<dataValidations><dataValidation type="list" sqref="A1"><formula1>INDIRECT("Options!A1")</formula1></dataValidation></dataValidations>'
        self.assertIn('VALIDATION_UNCHECKED', self.codes(check_workbook(workbook(suffix=rule))))

    def test_cyclic_name_is_unchecked(self):
        names = '<definedNames><definedName name="A">B</definedName><definedName name="B">A</definedName></definedNames>'
        rule = '<dataValidations><dataValidation type="list" sqref="A1"><formula1>A</formula1></dataValidation></dataValidations>'
        self.assertIn('VALIDATION_UNCHECKED', self.codes(check_workbook(workbook(suffix=rule, names=names))))

    def test_formula_ranges_and_merge_nonanchor(self):
        rows = '<row r="1">' + cell('A1', '0', formula=(' t="array" ref="A1:A3"', 'COUNTIF(B1:B3,"Yes")')) + cell('B1', 'top') + cell('C1', '') + '</row><row r="2">' + cell('A2', '') + '</row>'
        r = check_workbook(workbook(rows, '<mergeCells><mergeCell ref="B1:C1"/></mergeCells>'))
        coords = {x['cell']: x['reason'] for x in r['worksheets'][0]['coordinates']}
        self.assertEqual(coords['A2'], 'FORMULA_OR_FORMULA_RANGE')
        self.assertEqual(coords['C1'], 'MERGED_NON_ANCHOR')
        self.assertEqual(coords['B1'], 'STRUCTURALLY_WRITABLE')

    def test_shared_formula_missing_master_unchecked(self):
        r = check_workbook(workbook('<row r="1">' + cell('A1', '0', formula=(' t="shared" si="9"', '')) + '</row>'))
        self.assertIn('UNCHECKED_SHARED_FORMULA_RANGE', self.codes(r))

    def test_hidden_row_column(self):
        r = check_workbook(workbook('<row r="1" hidden="1">' + cell('A1', 'a') + '</row>', '<cols><col min="2" max="3" hidden="1"/></cols>'))
        self.assertTrue({'HIDDEN_ROW', 'HIDDEN_COLUMN'} <= self.codes(r))

    def test_coordinate_omissions_explicit_and_still_checks(self):
        r = check_workbook(workbook('<row r="1">' + cell('A1', 'a') + cell('B1', 'b', 9) + '</row>', '<sheetProtection sheet="1"/>'), max_coordinates=1)
        self.assertEqual(r['worksheets'][0]['omittedCoordinateCount'], 1)
        self.assertIn('UNCHECKED_STYLE', self.codes(r))

    def test_duplicate_cell_rejected(self):
        with self.assertRaisesRegex(InspectionError, 'DUPLICATE_CELL'):
            check_workbook(workbook('<row r="1">' + cell('A1') + cell('A1') + '</row>'))

    def test_cells_and_work_budget(self):
        for limits in (replace(DEFAULT_LIMITS, cells=1), replace(DEFAULT_LIMITS, comparisons=1)):
            with self.subTest(limits=limits), self.assertRaises(InspectionError):
                check_workbook(workbook(), limits=limits)

    def test_eight_languages_literal_privacy(self):
        for phrase in ('cliente español', 'customer', '顧客', 'Kunde', 'clientèle', '고객', 'cliente', 'العميل'):
            with self.subTest(phrase=phrase):
                r = check_workbook(workbook('<row r="1">' + cell('A1', phrase) + '</row>'), old_names=[phrase])
                self.assertEqual(r['summary']['oldNameMatches'], 1)
                self.assertNotIn(phrase, json.dumps(r, ensure_ascii=False))

    def test_protection_hash_and_salt_not_echoed(self):
        r = check_workbook(workbook(suffix='<sheetProtection sheet="1" password="SECRET_HASH_MARKER" saltValue="SECRET_SALT_MARKER"/>'))
        self.assertNotIn('SECRET_', json.dumps(r))

    def test_protection_algorithm_arbitrary_text_not_echoed(self):
        r = check_workbook(workbook(suffix='<sheetProtection sheet="1" cryptAlgorithmClass="PrivateCustomerText" cryptAlgorithmType="PrivateCredentialText"/>'))
        p = r['worksheets'][0]['protection']
        self.assertEqual(p['cryptAlgorithmClass'], 'UNRECOGNIZED')
        self.assertEqual(p['cryptAlgorithmType'], 'UNRECOGNIZED')
        self.assertNotIn('Private', json.dumps(r))


class DocxTests(unittest.TestCase):
    def test_all_opc_revision_parts_including_nonstandard(self):
        extras = {f'word/{p}.xml': f'<w:{root} xmlns:w="{W}"><w:ins w:author="PrivateEditor"><w:r><w:t>PrivateText</w:t></w:r></w:ins></w:{root}>' for p, root in [('header1', 'hdr'), ('footer1', 'ftr'), ('footnotes', 'footnotes'), ('endnotes', 'endnotes'), ('glossary/document', 'glossaryDocument')]}
        extras['unusual/opaque.part'] = f'<root xmlns:w="{W}"><w:del><w:r><w:delText>PrivateText</w:delText></w:r></w:del></root>'
        r = check_document(document(extras=extras, overrides={'unusual/opaque.part': 'application/custom+xml'}))
        self.assertEqual(r['revisionCount'], 6)
        self.assertEqual(len({x['part'] for x in r['revisions']}), 6)
        self.assertNotIn('Private', json.dumps(r))
        self.assertNotIn('opaque.part', json.dumps(r))

    def test_tracking_disabled_still_reports_existing_revisions(self):
        settings = f'<w:settings xmlns:w="{W}"><w:trackRevisions w:val="0"/></w:settings>'
        r = check_document(document('<w:ins/>', {'word/settings.xml': settings}))
        self.assertEqual(r['revisionCount'], 1)
        self.assertFalse(r['trackingSettings'][0]['enabled'])

    def test_tracking_enabled_without_existing_markup(self):
        settings = f'<w:settings xmlns:w="{W}"><w:trackRevisions/></w:settings>'
        r = check_document(document(extras={'word/settings.xml': settings}))
        self.assertEqual(r['revisionCount'], 0)
        self.assertTrue(r['trackingSettings'][0]['enabled'])

    def test_property_and_move_and_range_revisions(self):
        r = check_document(document('<w:pPrChange/><w:moveFrom/><w:moveTo/><w:cellDel/><w:customXmlDelRangeStart/>'))
        self.assertEqual(r['revisionCount'], 5)

    def test_table_property_exception_revision_is_reported(self):
        r = check_document(document('<w:tbl><w:tr><w:tblPrEx><w:tblPrExChange><w:tblPrEx/></w:tblPrExChange></w:tblPrEx><w:tc><w:p/></w:tc></w:tr></w:tbl>'))
        self.assertEqual(r['revisionCount'], 1)
        self.assertEqual(r['revisions'][0]['kind'], 'tblPrExChange')
        self.assertEqual(sum(x['code'] == 'EXISTING_REVISION_MARKUP' for x in r['findings']), 1)

    def test_strict_word_namespace(self):
        data = document('<w:ins/>')
        parts = {n: v.replace(W.encode(), b'http://purl.oclc.org/ooxml/wordprocessingml/main') for n, v in entries(data).items()}
        self.assertEqual(check_document(zipped(parts))['revisionCount'], 1)

    def test_controls_permissions_protection_and_tables(self):
        body = '<w:tbl><w:tr><w:tc><w:sdt><w:sdtPr><w:lock w:val="contentLocked"/><w:dropDownList><w:listItem w:value="PrivateOption"/></w:dropDownList></w:sdtPr><w:sdtContent><w:p/></w:sdtContent></w:sdt></w:tc></w:tr></w:tbl><w:permStart w:ed="PrivateEditor"/><w:documentProtection w:enforcement="1" w:hash="SecretHash" w:salt="SecretSalt"/>'
        r = check_document(document(body))
        self.assertEqual(r['tables'][0]['cellCount'], 1)
        self.assertEqual(r['contentControls'][0]['optionCount'], 1)
        self.assertTrue(r['documentProtections'][0]['protection']['hasSalt'])
        self.assertNotIn('Private', json.dumps(r))
        self.assertNotIn('Secret', json.dumps(r))

    def test_old_name_locations_no_echo(self):
        r = check_document(document('<w:p><w:r><w:t>FormerCo</w:t></w:r></w:p>'), old_names=['FormerCo'])
        self.assertEqual(r['summary']['oldNameMatches'], 1)
        self.assertEqual(r['oldNameMatches'][0]['kind'], 'word-text')
        self.assertNotIn('FormerCo', json.dumps(r))

    def test_nonxml_and_custom_xml_not_claimed_checked(self):
        r = check_document(document(extras={'data/blob.bin': b'blob', 'customXml/data.xml': '<custom>Hello</custom>'}, overrides={'data/blob.bin': 'application/octet-stream'}))
        self.assertTrue({'NON_XML_PART_NOT_INTERPRETED', 'CUSTOM_XML_SEMANTICS_UNCHECKED'} <= {x['code'] for x in r['findings']})

    def test_malformed_header_cannot_hide(self):
        with self.assertRaisesRegex(InspectionError, 'XML_MALFORMED'):
            check_document(document(extras={'word/header1.xml': '<broken>'}))

    def test_wrong_main_type_fails(self):
        with self.assertRaises(InspectionError):
            check_document(workbook())

    def test_extension_markup_unchecked(self):
        r = check_document(document('<x:conflictIns xmlns:x="http://schemas.microsoft.com/office/word/2010/wordml"/>'))
        self.assertIn('WORD_EXTENSION_ELEMENTS_UNCHECKED', {f['code'] for f in r['findings']})


class MsaTests(unittest.TestCase):
    def text(self, time='90 days', trigger='after discovery', recipient='customer'):
        return f'Notify {recipient} within {time} {trigger} of a security incident.'

    def test_ninety_vs_thirty_visible_and_private(self):
        r = compare_msa_texts('\n' + self.text(), self.text('thirty days'))
        c = r['comparisons'][0]
        self.assertEqual(c['agreementLines'], [2])
        self.assertEqual(c['differences'][0]['agreement']['amount'], 90)
        self.assertEqual(c['differences'][0]['questionnaire']['amount'], 30)
        self.assertNotIn('Notify', json.dumps(r))
        self.assertEqual(r['differenceCount'], 1)

    def test_matched_extracts_only(self):
        r = compare_msa_texts(self.text('24 hours'), self.text('one day'))
        self.assertEqual(r['status'], 'NO_LISTED_FINDINGS')
        self.assertEqual(r['comparisons'][0]['status'], 'MATCHED_EXTRACTED_FIELDS')

    def test_spelled_hyphenated_number(self):
        r = compare_msa_texts(self.text('twenty-four hours'), self.text('twenty four hours'))
        self.assertEqual(r['status'], 'NO_LISTED_FINDINGS')

    def test_partial_duration_tokens_remain_unchecked(self):
        cases = [('1.5 days', '5 days'), ('twenty-five days', 'five days'), ('24–48 hours', '48 hours'), ('.5 days', '5 days'), ('1,005 days', '5 days'), ('1, 005 days', '5 days'), ('1 005 days', '5 days'), ('1\u202f005 days', '5 days'), ("1'005 days", '5 days'), ('1.000 days', '0 days'), ('-5 days', '5 days'), ('+5 days', '5 days'), ('24-48 hours', '48 hours'), ('24 - 48 hours', '48 hours'), ('24—48 hours', '48 hours'), ('24 to 48 hours', '48 hours'), ('24 through 48 hours', '48 hours'), ('between 24 and 48 hours', '48 hours'), ('24/48 hours', '48 hours'), ('twenty five days', 'five days'), ('twenty‑five days', 'five days'), ('one hundred five days', 'five days'), ('ninety-five days', 'five days'), ('one-hundred-five days', 'five days'), ('25-day', '25 days'), ('5 days-long', '5 days')]
        for unsupported, ordinary in cases:
            with self.subTest(duration=unsupported):
                r = compare_msa_texts(self.text(unsupported), self.text(ordinary))
                self.assertEqual(r['comparisons'][0]['status'], 'UNCHECKED')
                self.assertIn('timeframe', r['comparisons'][0]['uncheckedFields'])
                self.assertEqual(r['status'], 'REVIEW_REQUIRED')
                self.assertNotIn(unsupported, json.dumps(r))

    def test_complete_supported_duration_tokens_still_compare(self):
        for spelled, numeric in [('twenty-four hours', '24 hours'), ('twenty four hours', '24 hours'), ('forty-eight hours', '48 hours'), ('forty eight hours', '48 hours'), ('ninety (90) days', '90 days')]:
            with self.subTest(duration=spelled):
                r = compare_msa_texts(self.text(spelled), self.text(numeric))
                self.assertEqual(r['status'], 'NO_LISTED_FINDINGS')
        r = compare_msa_texts(self.text('90 days'), self.text('30 days'))
        self.assertEqual(r['differenceCount'], 1)

    def test_business_day_not_calendar(self):
        r = compare_msa_texts(self.text('5 business days'), self.text('5 calendar days'))
        self.assertEqual(r['differenceCount'], 1)
        self.assertIsNone(r['comparisons'][0]['agreementFields']['timeframe'][0]['calendarHours'])

    def test_numeric_parenthesis_mismatch_unchecked(self):
        r = compare_msa_texts(self.text('ninety (30) days'), self.text())
        self.assertIn('timeframe', r['comparisons'][0]['uncheckedFields'])

    def test_missing_fields_unchecked(self):
        r = compare_msa_texts('Security incident notification within 90 days.', 'Security incident notification within 90 days.')
        self.assertEqual(r['comparisons'][0]['status'], 'UNCHECKED')
        self.assertEqual(set(r['comparisons'][0]['uncheckedFields']), {'trigger', 'recipient'})

    def test_multiple_candidates_not_guessed(self):
        r = compare_msa_texts('\n'.join([self.text()] * 5), self.text())
        self.assertEqual(r['comparisons'][0]['candidateCount'], 5)
        self.assertEqual(r['comparisons'][0]['omittedCandidateCount'], 2)
        self.assertEqual(r['comparisons'][0]['status'], 'UNCHECKED')

    def test_mixed_topics_not_guessed(self):
        r = compare_msa_texts(self.text(), self.text() + ' Subprocessor notification?')
        self.assertEqual(r['comparisons'][0]['status'], 'UNCHECKED')

    def test_mixed_agreement_topics_not_guessed(self):
        r = compare_msa_texts(self.text() + ' Subprocessor notification.', self.text())
        self.assertEqual(r['comparisons'][0]['status'], 'UNCHECKED')

    def test_outside_english_notice_scope_is_warning(self):
        r = compare_msa_texts('', '你们会在多久后通知？')
        self.assertEqual(r['skippedQuestionLines'], [1])
        self.assertEqual(r['status'], 'REVIEW_REQUIRED')

    def test_recipients_and_triggers_compared(self):
        r = compare_msa_texts(self.text(), self.text(trigger='upon confirmation', recipient='regulator'))
        self.assertEqual({x['field'] for x in r['comparisons'][0]['differences']}, {'trigger', 'recipient'})

    def test_limits_input_line_count_and_questions(self):
        cases = [('a' * (2 * 1024 * 1024 + 1), ''), ('a' * 16001, ''), ('x\n' * 5001, ''), ('', (self.text() + '\n') * 501)]
        for a, q in cases:
            with self.subTest(length=len(a)+len(q)), self.assertRaises(InspectionError):
                compare_msa_texts(a, q)


class HostilePackageTests(unittest.TestCase):
    def test_unsafe_paths(self):
        for name in ('../escape.xml', '/escape.xml', 'C:/escape.xml', 'a\\b.xml', 'a/./b.xml', 'a//b.xml'):
            with self.subTest(name=name), self.assertRaises(InspectionError):
                Package(zipped(entries(workbook()), extras=[(name, '<a/>')]))

    def test_duplicate_entry(self):
        with self.assertRaisesRegex(InspectionError, 'DUPLICATE'):
            Package(zipped(entries(workbook()), extras=[('xl/workbook.xml', '<a/>')]))

    def test_symlink_entry(self):
        zi = zipfile.ZipInfo('linked.xml')
        zi.create_system = 3
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaisesRegex(InspectionError, 'SYMLINK'):
            Package(zipped(entries(workbook()), extras=[(zi, 'target')]))

    def mutate_header(self, where, value):
        data = bytearray(workbook())
        cd = data.find(b'PK\x01\x02')
        struct.pack_into('<H', data, where[0], value)
        struct.pack_into('<H', data, cd + where[1], value)
        return bytes(data)

    def test_encrypted(self):
        with self.assertRaisesRegex(InspectionError, 'ENCRYPTED'):
            Package(self.mutate_header((6, 8), 1))

    def test_unsupported_method(self):
        with self.assertRaisesRegex(InspectionError, 'METHOD'):
            Package(self.mutate_header((8, 10), 99))

    def test_zip64_extra(self):
        zi = zipfile.ZipInfo('added.xml')
        zi.extra = struct.pack('<HHQ', 1, 8, 0)
        with self.assertRaisesRegex(InspectionError, 'ZIP64'):
            Package(zipped(entries(workbook()), extras=[(zi, '<a/>')]))

    def test_local_central_size_mismatch(self):
        data = bytearray(workbook())
        struct.pack_into('<L', data, 18, 0)
        with self.assertRaisesRegex(InspectionError, 'HEADER_SIZE'):
            Package(bytes(data))

    def test_crc_mismatch(self):
        data = bytearray(workbook())
        ln, le = struct.unpack_from('<HH', data, 26)
        data[30 + ln + le] ^= 0xff
        with self.assertRaises(InspectionError):
            Package(bytes(data))

    def test_truncated_and_nonzip(self):
        for data in (b'', b'notzip', workbook()[:-1]):
            with self.subTest(length=len(data)), self.assertRaises(InspectionError):
                Package(data)

    def test_null_filename(self):
        data = bytearray(workbook())
        cd = data.find(b'PK\x01\x02')
        data[30] = data[cd + 46] = 0
        with self.assertRaisesRegex(InspectionError, 'PATH_UNSAFE'):
            Package(bytes(data))

    def test_entry_count_size_ratio_expansion_limits(self):
        for limits in (replace(DEFAULT_LIMITS, entries=1), replace(DEFAULT_LIMITS, compressed=1), replace(DEFAULT_LIMITS, entry=1), replace(DEFAULT_LIMITS, expanded=1), replace(DEFAULT_LIMITS, ratio=1)):
            with self.subTest(limits=limits), self.assertRaises(InspectionError):
                Package(workbook(), limits=limits)

    def test_xml_dtd_and_entity_and_encoding(self):
        for value in (b'<!DOCTYPE x><x/>', b'<!DOCTYPE x [<!ENTITY a "a">]><x>&a;</x>', '<x/>'.encode('utf-16'), b'<?xml version="1.0" encoding="iso-8859-1"?><x/>', b'<x>\xff</x>'):
            with self.subTest(value=value), self.assertRaises(InspectionError):
                parse_xml(value, Budget(DEFAULT_LIMITS))

    def test_xml_depth_node_text_limits(self):
        cases = [(b'<a><b><c/></b></a>', replace(DEFAULT_LIMITS, depth=2)), (b'<a><b/><c/></a>', replace(DEFAULT_LIMITS, nodes=2)), (b'<a long="abcdefgh"/>', replace(DEFAULT_LIMITS, text=5))]
        for value, limits in cases:
            with self.subTest(limits=limits), self.assertRaises(InspectionError):
                parse_xml(value, Budget(limits))

    def test_xml_malformed_and_trailing_junk(self):
        for value in (b'<a>', b'<a/><b/>', b'<a>&unknown;</a>', b''):
            with self.subTest(value=value), self.assertRaises(InspectionError):
                parse_xml(value, Budget(DEFAULT_LIMITS))

    def test_external_target_never_fetched_or_echoed(self):
        parts = entries(workbook())
        parts['_rels/.rels'] = parts['_rels/.rels'].replace(b'</Relationships>', f'<Relationship Id="ex" Type="{R}/hyperlink" Target="https://private-customer.invalid/path" TargetMode="External"/></Relationships>'.encode())
        r = check_workbook(zipped(parts))
        self.assertIn('EXTERNAL_RELATIONSHIP_NOT_FETCHED', {x['code'] for x in r['findings']})
        self.assertNotIn('private-customer', json.dumps(r))

    def test_relationship_escape_missing_and_foreign_namespace(self):
        for target in ('../../escape.xml', 'missing.xml', 'https://external.invalid'):
            parts = entries(workbook())
            parts['_rels/.rels'] = f'<Relationships xmlns="{P}"><Relationship Id="m" Type="{R}/officeDocument" Target="{target}"/></Relationships>'
            with self.subTest(target=target), self.assertRaises(InspectionError):
                Package(zipped(parts))
        parts['_rels/.rels'] = '<Relationships xmlns="' + P + '"><x:Relationship xmlns:x="foreign"/></Relationships>'
        with self.assertRaises(InspectionError):
            Package(zipped(parts))

    def test_content_type_xml_nonstandard_malformed_is_rejected(self):
        with self.assertRaisesRegex(InspectionError, 'XML_MALFORMED'):
            Package(document(extras={'data/piece.odd': '<broken>'}, overrides={'data/piece.odd': 'application/custom+xml'}))

    def test_macro_content_type_rejected(self):
        parts = entries(workbook())
        parts['[Content_Types].xml'] = parts['[Content_Types].xml'].replace(b'application/xml', b'application/vnd.ms-excel.sheet.macroEnabled.main+xml')
        with self.assertRaisesRegex(InspectionError, 'MACRO'):
            Package(zipped(parts))

    def test_foreign_content_type_element_rejected(self):
        parts = entries(workbook())
        parts['[Content_Types].xml'] = parts['[Content_Types].xml'].replace(b'<Default ', b'<Default xmlns="foreign" ', 1)
        with self.assertRaises(InspectionError):
            Package(zipped(parts))

    def test_ambiguous_attributes_rejected(self):
        parts = entries(workbook())
        parts['xl/workbook.xml'] = parts['xl/workbook.xml'].replace(b'r:id="r1"', b'r:id="r1" xmlns:x="foreign" x:id="other"')
        with self.assertRaisesRegex(InspectionError, 'AMBIGUOUS_ATTRIBUTE'):
            check_workbook(zipped(parts))


class LocalFilesAndCliTests(unittest.TestCase):
    def setUp(self):
        # Keep all generated data inside the authorized cleanroom.
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.root = Path(self.tmp.name)
        self.file = self.root / 'input.xlsx'
        self.file.write_bytes(workbook())

    def tearDown(self):
        self.tmp.cleanup()

    def runcli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_read_exact_input(self):
        self.assertEqual(read_local_file(self.file, allowed_roots=[self.root]), self.file.read_bytes())

    def test_requires_explicit_root(self):
        for roots in ([], ['relative']):
            with self.assertRaises(InspectionError):
                read_local_file(self.file, allowed_roots=roots)

    def test_file_symlink(self):
        link = self.root / 'link.xlsx'
        link.symlink_to(self.file)
        with self.assertRaisesRegex(InspectionError, 'SYMLINK'):
            read_local_file(link, allowed_roots=[self.root])

    def test_escape_and_symlink_escape(self):
        inner = self.root / 'inside'
        inner.mkdir()
        link = inner / 'out'
        link.symlink_to(self.root, target_is_directory=True)
        for path in (self.file, link / self.file.name):
            with self.subTest(path=path.name), self.assertRaises(InspectionError):
                read_local_file(path, allowed_roots=[inner])

    def test_secret_filename_and_directory(self):
        for name in ('.env', '.npmrc', 'credentials.txt', 'id_rsa.txt', 'demo.vpvault'):
            file = self.root / name
            file.write_bytes(b'synthetic')
            with self.subTest(name=name), self.assertRaises(InspectionError):
                read_local_file(file, allowed_roots=[self.root], extensions=('.txt',))
        secret_dir = self.root / '.ssh'
        secret_dir.mkdir()
        file = secret_dir / 'export.txt'
        file.write_bytes(b'synthetic')
        with self.assertRaises(InspectionError):
            read_local_file(file, allowed_roots=[self.root], extensions=('.txt',))

    def test_read_size_and_file_type(self):
        with self.assertRaises(InspectionError):
            read_local_file(self.file, allowed_roots=[self.root], max_bytes=1)
        with self.assertRaises(InspectionError):
            read_local_file(self.root, allowed_roots=[self.root])

    def test_output_new_private_json_and_no_overwrite(self):
        out = self.root / 'new.json'
        write_json_report(out, {'status': 'example'}, allowed_roots=[self.root])
        self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
        before = out.read_bytes()
        with self.assertRaisesRegex(InspectionError, 'ALREADY_EXISTS'):
            write_json_report(out, {'status': 'replace'}, allowed_roots=[self.root])
        self.assertEqual(out.read_bytes(), before)

    def test_output_symlink_and_escape_no_overwrite(self):
        target = self.root / 'target.json'
        target.write_text('keep')
        link = self.root / 'link.json'
        link.symlink_to(target)
        with self.assertRaises(InspectionError):
            write_json_report(link, {}, allowed_roots=[self.root])
        self.assertEqual(target.read_text(), 'keep')
        inner = self.root / 'inner'
        inner.mkdir()
        with self.assertRaises(InspectionError):
            write_json_report(self.root / 'escaped.json', {}, allowed_roots=[inner])

    def test_cli_success_warning_and_failure(self):
        code, out, err = self.runcli(str(self.file), '--json')
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(json.loads(out)['status'], 'NO_LISTED_FINDINGS')
        code, out, err = self.runcli(str(self.file), '--old-name', 'Question', '--json')
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)['summary']['oldNameMatches'], 2)
        code, out, err = self.runcli(str(self.root / 'PrivateClientMissing.xlsx'), '--json')
        self.assertEqual(code, 1)
        self.assertNotIn('PrivateClient', err)
        self.assertNotIn(str(self.root), err)

    def test_cli_output_source_unchanged(self):
        before = self.file.read_bytes()
        out = self.root / 'result.json'
        code, _, _ = self.runcli(str(self.file), '--output', str(out))
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(self.runcli(str(self.file), '--output', str(out))[0], 1)

    def test_cli_relative_paths(self):
        old = Path.cwd()
        os.chdir(self.root.parent)
        try:
            relative = str(self.file.relative_to(Path.cwd()))
            self.assertEqual(self.runcli(relative, '--json')[0], 0)
        finally:
            os.chdir(old)

    def test_cli_argument_error_no_raw_values(self):
        code, out, err = self.runcli(str(self.file), '--first-row', 'PrivatePhrase')
        self.assertEqual(code, 1)
        self.assertNotIn('PrivatePhrase', err)
        self.assertEqual(json.loads(err)['error'], 'CLI_ARGUMENTS_INVALID')

    def test_cli_docx_and_msa(self):
        doc = self.root / 'doc.docx'
        doc.write_bytes(document('<w:ins/>'))
        self.assertEqual(self.runcli(str(doc), '--json')[0], 2)
        a, q = self.root / 'agreement.txt', self.root / 'questions.txt'
        a.write_text('Notify customer within 90 days after discovery of a security incident.')
        q.write_text('Notify customer within 30 days after discovery of a security incident.')
        code, out, _ = self.runcli('compare-msa', str(a), str(q), '--json')
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)['differenceCount'], 1)

    def test_terminal_tables_are_readable_and_private(self):
        code, out, err = self.runcli(str(self.file), '--old-name', 'Question')
        self.assertEqual(code, 2)
        self.assertIn('Check', out)
        self.assertIn('Count', out)
        self.assertIn('OLD_NAME_MATCHES', out)
        self.assertNotIn(str(self.file), out)
        self.assertNotIn('Question', out)
        a, q = self.root / 'agreement.txt', self.root / 'questions.txt'
        a.write_text('Notify customer within 90 days after discovery of a security incident.')
        q.write_text('Notify customer within 30 days after discovery of a security incident.')
        code, out, err = self.runcli('compare-msa', str(a), str(q))
        self.assertEqual(code, 2)
        self.assertIn('Line', out)
        self.assertIn('timeframe', out)
        self.assertIn('WORDING_DIFFERENCE', out)
        self.assertNotIn('Notify customer', out)

    def test_network_denial_active(self):
        with self.assertRaisesRegex(AssertionError, 'NETWORK_DENIED'):
            socket.create_connection(('example.invalid', 443))


if __name__ == '__main__':
    unittest.main()
