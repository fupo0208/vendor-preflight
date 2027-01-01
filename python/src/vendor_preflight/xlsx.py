"""XLSX diagnostics derived from the public MIT checker, with x14 inspection."""
import re
from .errors import reject
from .opc import Package, DEFAULT_LIMITS, attr, bool_value, children, descendants, local, namespace, one, text
from .inspection import base_report, Scanner, common_metadata, protection, finish

SS = {'http://schemas.openxmlformats.org/spreadsheetml/2006/main', 'http://purl.oclc.org/ooxml/spreadsheetml/main'}
X14 = 'http://schemas.microsoft.com/office/spreadsheetml/2009/9/main'


def column_number(value):
    if not isinstance(value, str) or not re.fullmatch('[A-Za-z]{1,3}', value):
        return 0
    n = 0
    for c in value.upper():
        n = n * 26 + ord(c) - 64
    return n if n <= 16384 else 0


def coordinate(value):
    m = re.fullmatch(r'\$?([A-Za-z]{1,3})\$?([1-9]\d{0,6})', value or '')
    if not m:
        return None
    col, row = column_number(m[1]), int(m[2])
    return (col, row) if col and row <= 1048576 else None


def column(n):
    out = ''
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def region(value):
    bits = value.split(':')
    if len(bits) not in (1, 2):
        return None
    a, b = coordinate(bits[0]), coordinate(bits[-1])
    return (a, b) if a and b and a[0] <= b[0] and a[1] <= b[1] else None


def contains(bounds, at):
    return bounds[0][0] <= at[0] <= bounds[1][0] and bounds[0][1] <= at[1] <= bounds[1][1]


def _index(value):
    return int(value) if isinstance(value, str) and re.fullmatch(r'\d{1,8}', value) else None


def styles(tree):
    if tree is None:
        return [(True, 'DEFAULT_LOCKED')]
    if local(tree.tag) != 'styleSheet' or namespace(tree.tag) not in SS or any(namespace(n.tag) not in SS for n in tree.iter() if local(n.tag) in ('cellStyleXfs', 'cellXfs', 'xf', 'protection')):
        reject('XLSX_STYLES_UNSUPPORTED')
    bases_node, formats_node = one(tree, 'cellStyleXfs'), one(tree, 'cellXfs')
    bases = list(bases_node) if bases_node is not None else []
    formats = list(formats_node) if formats_node is not None else []
    if not formats:
        return [(True, 'DEFAULT_LOCKED')]
    result = []
    for node in formats:
        base_id = _index(node.get('xfId'))
        if node.get('xfId') is not None and (base_id is None or base_id >= len(bases)):
            result.append((None, 'UNCHECKED_BASE_STYLE'))
            continue
        base_protection = one(bases[base_id], 'protection') if base_id is not None else None
        inherited = bool_value(base_protection.get('locked'), True) if base_protection is not None else True
        own = one(node, 'protection')
        applies = bool_value(node.get('applyProtection'), True)
        if applies is None:
            result.append((None, 'UNCHECKED_APPLY_PROTECTION'))
        elif not applies or own is None:
            result.append((inherited, 'INHERITED' if inherited is not None else 'UNCHECKED_BASE_PROTECTION'))
        else:
            locked = bool_value(own.get('locked'), inherited)
            result.append((locked, 'EXPLICIT' if locked is not None else 'UNCHECKED_PROTECTION'))
    return result


def check_workbook(data, *, mapping=None, old_names=(), max_coordinates=2000, limits=DEFAULT_LIMITS):
    if type(max_coordinates) is not int or not 1 <= max_coordinates <= 10000:
        reject('COORDINATE_LIMIT_INVALID')
    package = Package(data, limits=limits)
    wb = package.require_xml(package.main)
    if local(wb.tag) != 'workbook' or namespace(wb.tag) not in SS:
        reject('XLSX_MAIN_PART_INVALID')
    if any(namespace(n.tag) not in SS for n in wb.iter() if local(n.tag) in ('sheet', 'definedName')):
        reject('XLSX_WORKBOOK_STRUCTURE_UNSUPPORTED')
    report = base_report(package, 'xlsx')
    scan = Scanner(package, report, old_names)
    report['blankAnswerCoverage'] = 'EXPLICIT_MAPPING_ONLY' if mapping else 'NOT_ASSESSED_NO_MAPPING'
    report['coverage'] = ['Protection markers and styles; no password verification', 'Standard/x14 literal, simple cross-sheet and scoped named lists', 'Formula/shared-array ranges and merged-cell positions, not formula evaluation', 'Five residue groups: cells/sheet names; comments/authors; print headers/footers; core/app/custom metadata; person records']
    relations = {rid: dest for rid, kind, dest in package.relations.get(package.main, []) if kind.endswith('/worksheet')}
    shared_paths = package.related(package.main, 'sharedStrings')
    style_paths = package.related(package.main, 'styles')
    if len(shared_paths) > 1 or len(style_paths) > 1:
        reject('XLSX_AMBIGUOUS_SHARED_PARTS')
    shared = [''.join(text(t) for t in descendants(n, 't')) for n in descendants(package.require_xml(shared_paths[0]), 'si')] if shared_paths else []
    fmts = styles(package.require_xml(style_paths[0]) if style_paths else None)
    names = [(n.get('name', '').casefold(), n.get('localSheetId'), text(n)) for n in descendants(wb, 'definedName')]
    sheets = []
    cell_count = 0
    for i, node in enumerate(descendants(wb, 'sheet')):
        part_name = relations.get(attr(node, 'id'))
        if not part_name:
            reject('XLSX_WORKSHEET_RELATIONSHIP_MISSING')
        tree = package.require_xml(part_name)
        if local(tree.tag) != 'worksheet' or namespace(tree.tag) not in SS:
            reject('XLSX_WORKSHEET_INVALID')
        for n in tree.iter():
            if local(n.tag) in {'c', 'row', 'col', 'f', 'mergeCell', 'sheetProtection'} and namespace(n.tag) not in SS and not (local(n.tag) == 'f' and namespace(n.tag) == 'http://schemas.microsoft.com/office/excel/2006/main'):
                reject('XLSX_FOREIGN_STRUCTURAL_TAG_UNSUPPORTED')
        s = {'id': 'sheet' + str(i + 1), 'index': i, 'name': node.get('name', ''), 'part': package.ref(part_name), 'tree': tree,
             'cells': {}, 'rowStyles': {}, 'columnStyles': [], 'formulaRanges': [], 'merged': [], 'unchecked': [], 'rules': []}
        if not s['name'] or any(x['name'].casefold() == s['name'].casefold() for x in sheets):
            reject('XLSX_SHEET_NAMES_INVALID')
        state = node.get('state', 'visible')
        if state not in ('visible', 'hidden', 'veryHidden'):
            reject('XLSX_SHEET_STATE_INVALID')
        s['state'] = state
        if state != 'visible':
            report['findings'].append({'code': 'HIDDEN_SHEET', 'sheet': s['id'], 'state': state})
        scan.search(s['name'], sheet=s['id'], part=s['part'], kind='worksheet-name')
        for row in descendants(tree, 'row'):
            r = _index(row.get('r'))
            if not r or r > 1048576:
                reject('XLSX_ROW_INVALID')
            if bool_value(row.get('hidden'), False) is None:
                s['unchecked'].append('UNCHECKED_ROW_VISIBILITY')
            if bool_value(row.get('hidden'), False):
                report['findings'].append({'code': 'HIDDEN_ROW', 'sheet': s['id'], 'row': r})
            custom = bool_value(row.get('customFormat'), False)
            if custom is None:
                s['unchecked'].append('UNCHECKED_ROW_STYLE')
            elif custom and row.get('s') is not None:
                s['rowStyles'][r] = _index(row.get('s'))
        for n in descendants(tree, 'col'):
            low, high = _index(n.get('min')), _index(n.get('max'))
            if not low or not high or not low <= high <= 16384:
                reject('XLSX_COLUMN_RANGE_INVALID')
            if bool_value(n.get('hidden'), False) is None:
                s['unchecked'].append('UNCHECKED_COLUMN_VISIBILITY')
            if bool_value(n.get('hidden'), False):
                report['findings'].append({'code': 'HIDDEN_COLUMN', 'sheet': s['id'], 'range': column(low) + ':' + column(high)})
            if n.get('style') is not None:
                s['columnStyles'].append((low, high, _index(n.get('style'))))
        for n in descendants(tree, 'c'):
            at = coordinate(n.get('r'))
            if not at:
                reject('XLSX_CELL_ADDRESS_INVALID')
            ref = column(at[0]) + str(at[1])
            if ref in s['cells']:
                reject('XLSX_DUPLICATE_CELL')
            cell_count += 1
            if cell_count > limits.cells:
                reject('XLSX_CELL_LIMIT_EXCEEDED')
            value = text(one(n, 'v'))
            if n.get('t') == 'inlineStr':
                value = ''.join(text(t) for t in descendants(n, 't'))
            elif n.get('t') == 's':
                sid = _index(value)
                if sid is None or sid >= len(shared):
                    reject('XLSX_SHARED_STRING_INVALID')
                value = shared[sid]
            formula = one(n, 'f')
            if formula is not None and formula.get('ref'):
                bounds = region(formula.get('ref'))
                if bounds:
                    s['formulaRanges'].append((formula.get('ref').upper(), bounds))
                else:
                    s['unchecked'].append('UNCHECKED_FORMULA_RANGE')
            s['cells'][ref] = {'at': at, 'value': value, 'formula': formula, 'explicitStyle': _index(n.get('s')) if n.get('s') is not None else 'absent'}
            scan.search(value, sheet=s['id'], part=s['part'], kind='worksheet-cell', cell=ref)
            if formula is not None:
                scan.search(text(formula), sheet=s['id'], part=s['part'], kind='formula-text', cell=ref)
        shared_masters = {c['formula'].get('si') for c in s['cells'].values() if c['formula'] is not None and c['formula'].get('t') == 'shared' and c['formula'].get('ref')}
        if any(c['formula'] is not None and c['formula'].get('t') == 'shared' and c['formula'].get('si') not in shared_masters for c in s['cells'].values()):
            s['unchecked'].append('UNCHECKED_SHARED_FORMULA_RANGE')
        for n in descendants(tree, 'mergeCell'):
            bounds = region(n.get('ref', ''))
            if bounds:
                s['merged'].append((n.get('ref').upper(), bounds))
            else:
                s['unchecked'].append('UNCHECKED_MERGED_RANGE')
        sp = next(iter(descendants(tree, 'sheetProtection')), None)
        s['protection'] = protection(sp)
        s['active'] = bool_value(sp.get('sheet'), False) if sp is not None else False
        for name in ('oddHeader', 'oddFooter', 'evenHeader', 'evenFooter', 'firstHeader', 'firstFooter'):
            for n in descendants(tree, name):
                report['findings'].append({'code': 'PRINT_HEADER_FOOTER_PRESENT', 'sheet': s['id'], 'field': name})
                scan.search(text(n), sheet=s['id'], part=s['part'], kind='print-header-footer', field=name)
        for n in descendants(tree, 'dataValidation'):
            kind = 'x14' if namespace(n.tag) == X14 else 'standard' if namespace(n.tag) in SS else 'unsupported'
            refs = n.get('sqref') or text(next(iter(descendants(n, 'sqref')), None))
            ranges = [region(x) for x in refs.split()]
            formula_node = one(n, 'formula1')
            formula = text(formula_node)
            s['rules'].append({'kind': kind, 'type': n.get('type'), 'ranges': ranges,
                               'refs': refs if ranges and all(ranges) else None, 'formula': formula})
            if len(s['rules']) > 10000:
                reject('XLSX_VALIDATION_LIMIT_EXCEEDED')
        sheets.append(s)
    if not sheets or len(sheets) > limits.sheets:
        reject('XLSX_SHEET_LIMIT_EXCEEDED')

    def options_for(sheet, raw, visited=None):
        visited = set() if visited is None else visited
        if len(visited) > 30:
            return None
        f = raw.strip().removeprefix('=')
        if f.startswith('"') and f.endswith('"'):
            opts = f[1:-1].replace('""', '"').split(',')
            return opts if len(opts) <= 1000 else None
        candidates = [n for n in names if n[0] == f.casefold() and n[1] == str(sheet['index'])]
        candidates = candidates or [n for n in names if n[0] == f.casefold() and n[1] is None]
        if len(candidates) > 1:
            return None
        if candidates:
            key = (sheet['index'], f.casefold())
            if key in visited:
                return None
            return options_for(sheet, candidates[0][2], visited | {key})
        target, ref = sheet, f
        m = re.fullmatch(r"(?:'((?:[^']|'')+)'|([^!]+))!(.+)", f)
        if m:
            target_name = (m[1].replace("''", "'") if m[1] is not None else m[2]).casefold()
            target = next((s for s in sheets if s['name'].casefold() == target_name), None)
            ref = m[3]
            if not target:
                return None
            if any(n[0] == ref.casefold() for n in names):
                return options_for(target, ref, visited)
        bounds = region(ref)
        if not bounds or (bounds[1][0] - bounds[0][0] + 1) * (bounds[1][1] - bounds[0][1] + 1) > 1000:
            return None
        values = []
        for row in range(bounds[0][1], bounds[1][1] + 1):
            for col in range(bounds[0][0], bounds[1][0] + 1):
                package.budget.work()
                c = target['cells'].get(column(col) + str(row))
                if c and c['formula'] is not None:
                    return None
                values.append(c['value'] if c else '')
        return values

    def access(s, ref):
        at, c = coordinate(ref), s['cells'].get(ref)
        idx, source = c['explicitStyle'] if c else 'absent', 'cell'
        if idx == 'absent':
            if at[1] in s['rowStyles']:
                idx, source = s['rowStyles'][at[1]], 'row'
            else:
                package.budget.work(len(s['columnStyles']))
                choices = {idx for a, b, idx in s['columnStyles'] if a <= at[0] <= b}
                idx, source = (next(iter(choices)) if len(choices) == 1 else None if choices else 0), 'column' if choices else 'default'
        locked, state = fmts[idx] if type(idx) is int and idx < len(fmts) else (None, 'UNCHECKED_STYLE')
        package.budget.work(len(s['formulaRanges']) + len(s['merged']))
        in_formula = any(contains(b, at) for _, b in s['formulaRanges'])
        non_anchor = any(contains(b, at) and b[0] != at for _, b in s['merged'])
        reason = ('FORMULA_OR_FORMULA_RANGE' if (c and c['formula'] is not None) or in_formula else
                  'MERGED_NON_ANCHOR' if non_anchor else 'UNCHECKED_STRUCTURE' if s['unchecked'] else
                  'UNCHECKED_SHEET_PROTECTION' if s['active'] is None else
                  'UNCHECKED_STYLE' if s['active'] and locked is None else
                  'LOCKED_CELL' if s['active'] and locked else 'STRUCTURALLY_WRITABLE')
        return {'cell': ref, 'styleSource': source, 'locked': locked, 'styleStatus': state,
                'structurallyWritable': reason == 'STRUCTURALLY_WRITABLE', 'reason': reason}

    mapped_sheet, start, stop, qcol, acol = None, None, None, None, None
    if mapping:
        mapped_sheet = next((s for s in sheets if s['name'] == mapping.get('sheet')), None)
        qcol, acol = column_number(mapping.get('questionColumn')), column_number(mapping.get('answerColumn'))
        start = mapping.get('firstRow', 2)
        stop = mapping.get('lastRow', max((c['at'][1] for c in mapped_sheet['cells'].values()), default=2) if mapped_sheet else 2)
        if not mapped_sheet or not qcol or not acol or type(start) is not int or type(stop) is not int or not 1 <= start <= stop <= 1048576 or stop - start + 1 > 10000:
            reject('XLSX_MAPPING_INVALID_OR_TOO_LARGE')
    report['worksheets'] = []
    for s in sheets:
        result = {'sheet': s['id'], 'part': s['part'], 'visibility': s['state'], 'protection': s['protection'],
                  'protectionActive': s['active'], 'cellCount': len(s['cells']), 'formulas': [],
                  'formulaRanges': [r for r, _ in s['formulaRanges']], 'mergedRanges': [r for r, _ in s['merged']],
                  'validations': [], 'uncheckedReasons': sorted(set(s['unchecked']))}
        for ref, c in s['cells'].items():
            if c['formula'] is not None:
                typ = c['formula'].get('t', 'normal')
                result['formulas'].append({'cell': ref, 'type': typ if typ in ('normal', 'shared', 'array', 'dataTable') else 'UNRECOGNIZED'})
        for i, rule in enumerate(s['rules'], 1):
            options = options_for(s, rule['formula']) if rule['type'] == 'list' and rule['kind'] != 'unsupported' and rule['ranges'] and all(rule['ranges']) else None
            item = {'ruleIndex': i, 'format': rule['kind'], 'range': rule['refs'],
                    'status': 'RESOLVED' if options is not None else 'UNCHECKED',
                    'optionCount': len(options) if options is not None else None,
                    'reason': None if options is not None else 'UNSUPPORTED_FORMULA_TYPE_OR_RANGE'}
            result['validations'].append(item)
            if options is None:
                report['findings'].append({'code': 'VALIDATION_UNCHECKED', 'sheet': s['id'], 'ruleIndex': i})
            else:
                for ref, c in s['cells'].items():
                    package.budget.work(len(rule['ranges']))
                    if c['formula'] is None and c['value'] and any(contains(b, c['at']) for b in rule['ranges']) and c['value'] not in options:
                        report['findings'].append({'code': 'INVALID_DROPDOWN_VALUE', 'sheet': s['id'], 'cell': ref, 'ruleIndex': i})
        refs = set(s['cells'])
        if s is mapped_sheet:
            for row in range(start, stop + 1):
                qref, aref = column(qcol) + str(row), column(acol) + str(row)
                q = s['cells'].get(qref)
                if not q or not q['value'].strip():
                    continue
                refs.add(aref)
                answer = s['cells'].get(aref)
                if not answer or (not answer['value'].strip() and answer['formula'] is None):
                    report['findings'].append({'code': 'BLANK_MAPPED_ANSWER', 'sheet': s['id'], 'cell': aref, 'questionCell': qref})
                a = access(s, aref)
                if not a['structurallyWritable']:
                    report['findings'].append({'code': 'ANSWER_NOT_STRUCTURALLY_WRITABLE', 'sheet': s['id'], **a})
        for why in result['uncheckedReasons']:
            report['findings'].append({'code': why, 'sheet': s['id']})
        listed = sorted(refs, key=lambda r: (coordinate(r)[1], coordinate(r)[0]))
        result['coordinates'] = []
        for i, ref in enumerate(listed):
            c = access(s, ref)
            if i < max_coordinates:
                result['coordinates'].append(c)
            if c['reason'].startswith('UNCHECKED'):
                report['findings'].append({'code': c['reason'], 'sheet': s['id'], 'cell': c['cell']})
        result['omittedCoordinateCount'] = max(0, len(listed) - max_coordinates)
        result['coordinateCoverage'] = 'OBSERVED_AND_MAPPED_ONLY' if not result['omittedCoordinateCount'] else 'PARTIAL_OBSERVED_AND_MAPPED'
        report['worksheets'].append(result)
    common_metadata(package, report, scan)
    for name in package.parts:
        if name not in package.xml:
            report['findings'].append({'code': 'NON_XML_PART_NOT_INTERPRETED', 'part': package.ref(name)})
    return finish(report)
