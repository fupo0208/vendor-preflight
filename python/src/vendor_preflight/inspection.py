"""Privacy-preserving OOXML reports; original content is never returned."""
from datetime import datetime, timezone
import re
from .errors import reject
from .opc import attr, bool_value, descendants, local, text
from .safeio import serialize


def base_report(package, file_type):
    return {
        'tool': 'vendor-preflight', 'version': '1.0.0', 'schemaVersion': 'python-1',
        'mode': 'OFFLINE_READ_ONLY', 'fileType': file_type,
        'inputSha256': package.sha256,
        'checkedAt': datetime.now(timezone.utc).isoformat(),
        'status': 'NO_LISTED_FINDINGS', 'findings': [], 'oldNameMatches': [],
        'package': {'entryCount': len(package.parts), 'compressedBytes': package.compressed,
                    'expandedBytes': package.expanded, 'parsedXmlParts': len(package.xml)},
        'locators': {'part': 'partN: 1-based Unicode-codepoint sorted non-directory ZIP entry order',
                     'sheet': 'sheetN: 1-based workbook sheet order; supplied names are not echoed',
                     'elementIndex': '1-based index among matching elements in that XML part'},
        'privacy': 'No source text, filenames, search phrases, environment, password hashes or salts are returned.',
        'limitations': ['Presence and supported structure checks only; not a certification or redaction.',
                        'No Office rendering, formula recalculation, OCR, image or embedded-object interpretation.',
                        'External relationships are reported without fetching their targets.'],
    }


class Scanner:
    def __init__(self, package, report, old_names):
        if not isinstance(old_names, (list, tuple)) or len(old_names) > 20 or any(not isinstance(x, str) or not x.strip() or len(x) > 200 for x in old_names):
            reject('OLD_NAME_LIMIT_OR_TYPE_INVALID')
        self.package, self.report = package, report
        self.terms = [x.strip().casefold() for x in old_names]
        self.seen = set()
        report['oldNameCoverage'] = 'LITERAL_CASE_INSENSITIVE_SUPPLIED_PHRASES' if self.terms else 'NOT_ASSESSED_NO_PHRASES'

    def search(self, value, **where):
        self.package.budget.work(max(1, len(value)) * max(1, len(self.terms)))
        if self.terms and any(term in value.casefold() for term in self.terms):
            identity = tuple(sorted(where.items()))
            if identity not in self.seen:
                self.seen.add(identity)
                self.report['oldNameMatches'].append(where)


def common_metadata(package, report, scan):
    for name, tree in package.xml.items():
        kind = package.types.get(name, '').lower()
        part = package.ref(name)
        if name.startswith('docProps/') or 'properties' in kind:
            for tag in ('creator', 'lastModifiedBy', 'company', 'Company', 'Manager', 'manager'):
                for i, node in enumerate(descendants(tree, tag), 1):
                    if text(node).strip():
                        where = {'part': part, 'kind': 'document-metadata', 'field': tag, 'elementIndex': i}
                        report['findings'].append({'code': 'DOCUMENT_METADATA_PRESENT', **where})
                        scan.search(text(node), **where)
            for i, node in enumerate(descendants(tree, 'property'), 1):
                where = {'part': part, 'kind': 'custom-property', 'elementIndex': i}
                report['findings'].append({'code': 'CUSTOM_PROPERTY_PRESENT', **where})
                scan.search(node.get('name', '') + ' ' + text(node), **where)
        if 'comments' in name.lower() or 'comments+xml' in kind:
            for tag in ('comment', 'threadedComment'):
                for i, node in enumerate(descendants(tree, tag), 1):
                    ref = node.get('ref', '')
                    where = {'part': part, 'kind': 'comment', 'elementIndex': i,
                             'cell': ref.upper() if re.fullmatch(r'[A-Za-z]{1,3}[1-9][0-9]{0,6}', ref) else 'NOT_APPLICABLE'}
                    report['findings'].append({'code': 'COMMENT_PRESENT', **where})
                    scan.search(text(node), **where)
            for i, node in enumerate(descendants(tree, 'author'), 1):
                scan.search(text(node), part=part, kind='comment-author', elementIndex=i)
        if name.startswith('xl/persons/') or 'person+xml' in kind:
            for i, node in enumerate(descendants(tree, 'person'), 1):
                where = {'part': part, 'kind': 'comment-person', 'elementIndex': i}
                report['findings'].append({'code': 'COMMENT_PERSON_PRESENT', **where})
                scan.search(' '.join(node.attrib.values()), **where)
    report['findings'].extend({'code': 'EXTERNAL_RELATIONSHIP_NOT_FETCHED', **item} for item in package.external)
    for name in package.parts:
        if re.search(r'/(?:media|embeddings|charts|pivotCache)/', name):
            report['findings'].append({'code': 'UNSUPPORTED_CONTENT_NOT_INTERPRETED', 'part': package.ref(name)})


BOOL_PROTECTION = {'sheet', 'objects', 'scenarios', 'formatCells', 'formatColumns', 'formatRows', 'insertColumns', 'insertRows', 'insertHyperlinks', 'deleteColumns', 'deleteRows', 'selectLockedCells', 'sort', 'autoFilter', 'pivotTables', 'selectUnlockedCells', 'enforcement', 'formatting', 'recommended'}
SECRET_PROTECTION = {'password', 'hashValue', 'saltValue', 'hash', 'salt', 'cryptProvider', 'cryptProviderType'}


def protection(node):
    if node is None:
        return {'present': False}
    result = {'present': True, 'hasPasswordHash': False, 'hasSalt': False, 'flags': {}, 'unknownAttributeCount': 0}
    for key, value in node.attrib.items():
        k = local(key)
        if k in SECRET_PROTECTION:
            if k in ('salt', 'saltValue'):
                result['hasSalt'] = True
            elif k in ('password', 'hashValue', 'hash'):
                result['hasPasswordHash'] = True
        elif k in BOOL_PROTECTION:
            result['flags'][k] = bool_value(value)
        elif k == 'algorithmName':
            result[k] = value if value in ('SHA-1', 'SHA-256', 'SHA-384', 'SHA-512', 'MD5') else 'UNRECOGNIZED'
        elif k in ('spinCount', 'cryptSpinCount', 'cryptAlgorithmSid'):
            result[k] = int(value) if re.fullmatch(r'\d{1,9}', value) else None
        elif k == 'edit':
            result[k] = value if value in ('none', 'readOnly', 'comments', 'trackedChanges', 'forms') else 'UNRECOGNIZED'
        elif k in ('cryptAlgorithmClass', 'cryptAlgorithmType'):
            allowed = ('hash', 'custom') if k == 'cryptAlgorithmClass' else ('typeAny', 'custom')
            result[k] = value if value in allowed else 'UNRECOGNIZED'
        else:
            result['unknownAttributeCount'] += 1
    return result


def finish(report):
    if report['findings'] or report['oldNameMatches']:
        report['status'] = 'REVIEW_REQUIRED'
    report['summary'] = {'findings': len(report['findings']), 'oldNameMatches': len(report['oldNameMatches'])}
    serialize(report)
    return report
