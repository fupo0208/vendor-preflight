"""Read-only Word OPC inspection including revision markup in all XML parts."""
from collections import Counter
from .errors import reject
from .opc import Package, DEFAULT_LIMITS, attr, bool_value, local, namespace, text
from .inspection import base_report, Scanner, common_metadata, protection, finish

WORD = {'http://schemas.openxmlformats.org/wordprocessingml/2006/main', 'http://purl.oclc.org/ooxml/wordprocessingml/main'}
REVISIONS = {'ins', 'del', 'moveFrom', 'moveTo', 'cellIns', 'cellDel', 'cellMerge', 'numberingChange', 'tblGridChange', 'tblPrExChange'}
RANGES = {'moveFromRangeStart', 'moveFromRangeEnd', 'moveToRangeStart', 'moveToRangeEnd', 'customXmlInsRangeStart', 'customXmlInsRangeEnd', 'customXmlDelRangeStart', 'customXmlDelRangeEnd', 'customXmlMoveFromRangeStart', 'customXmlMoveFromRangeEnd', 'customXmlMoveToRangeStart', 'customXmlMoveToRangeEnd'}
KNOWN_ROOTS = {'document', 'hdr', 'ftr', 'footnotes', 'endnotes', 'comments', 'settings', 'styles', 'fonts', 'numbering', 'webSettings', 'glossaryDocument', 'fontTable'}


def check_document(data, *, old_names=(), limits=DEFAULT_LIMITS):
    package = Package(data, limits=limits)
    main = package.require_xml(package.main)
    if local(main.tag) != 'document' or namespace(main.tag) not in WORD:
        reject('DOCX_MAIN_PART_INVALID')
    report = base_report(package, 'docx')
    report['coverage'] = ['Every OPC XML part is parsed, including content-type-declared XML at nonstandard paths', 'Existing revisions, tracking settings, protection, permissions and content controls are separate observations', 'Table/element indexes and counts only; no text, editor identity, tags or control option text']
    scan = Scanner(package, report, old_names)
    report['wordParts'], report['revisions'], report['trackingSettings'] = [], [], []
    report['documentProtections'], report['contentControls'], report['tables'] = [], [], []
    for name, root in package.xml.items():
        part = package.ref(name)
        counts = Counter()
        word_nodes = [node for node in root.iter() if namespace(node.tag) in WORD]
        if word_nodes:
            report['wordParts'].append({'part': part, 'rootType': local(root.tag) if namespace(root.tag) in WORD and local(root.tag) in KNOWN_ROOTS else 'OTHER_XML_WITH_WORD_ELEMENTS', 'wordElementCount': len(word_nodes)})
            foreign = sum(namespace(node.tag) not in WORD for node in root.iter())
            if foreign:
                report['findings'].append({'code': 'WORD_EXTENSION_ELEMENTS_UNCHECKED', 'part': part, 'elementCount': foreign})
        for node in root.iter():
            package.budget.work()
            tag, ns = local(node.tag), namespace(node.tag)
            counts[(ns, tag)] += 1
            index = counts[(ns, tag)]
            if ns not in WORD:
                continue
            where = {'part': part, 'elementIndex': index}
            if tag in REVISIONS or tag in RANGES or tag.endswith('PrChange'):
                # Only fixed OOXML names are surfaced, never user-defined tag names.
                kind = tag if tag in REVISIONS or tag in RANGES else 'PROPERTY_CHANGE'
                item = {'kind': kind, **where}
                report['revisions'].append(item)
                report['findings'].append({'code': 'EXISTING_REVISION_MARKUP', **item})
            if tag == 'trackRevisions':
                enabled = bool_value(attr(node, 'val'), True)
                report['trackingSettings'].append({'enabled': enabled, **where})
                if enabled is True or enabled is None:
                    report['findings'].append({'code': 'REVISION_TRACKING_ENABLED' if enabled else 'REVISION_TRACKING_UNCHECKED', **where})
            elif tag == 'documentProtection':
                item = {'protection': protection(node), **where}
                report['documentProtections'].append(item)
                report['findings'].append({'code': 'DOCUMENT_PROTECTION_PRESENT', **where})
            elif tag in ('permStart', 'permEnd'):
                report['findings'].append({'code': 'EDIT_PERMISSION_MARKER', 'kind': tag, **where})
            elif tag == 'sdt':
                props = next((n for n in node if namespace(n.tag) in WORD and local(n.tag) == 'sdtPr'), None)
                lock, choice, options = None, None, 0
                if props is not None:
                    for child in props:
                        if namespace(child.tag) not in WORD:
                            continue
                        if local(child.tag) == 'lock':
                            value = attr(child, 'val')
                            lock = value if value in ('sdtLocked', 'contentLocked', 'unlocked', 'sdtContentLocked') else 'UNCHECKED'
                        if local(child.tag) in ('dropDownList', 'comboBox'):
                            choice = local(child.tag)
                            options += sum(namespace(n.tag) in WORD and local(n.tag) == 'listItem' for n in child)
                item = {'lock': lock, 'choiceType': choice, 'optionCount': options, **where}
                report['contentControls'].append(item)
                report['findings'].append({'code': 'CONTENT_CONTROL_PRESENT', **item})
            elif tag == 'tbl':
                rows = [n for n in node if namespace(n.tag) in WORD and local(n.tag) == 'tr']
                cells = [n for row in rows for n in row if namespace(n.tag) in WORD and local(n.tag) == 'tc']
                report['tables'].append({'part': part, 'tableIndex': index, 'rowCount': len(rows), 'cellCount': len(cells), 'contentControlCount': sum(namespace(n.tag) in WORD and local(n.tag) == 'sdt' for n in node.iter())})
            elif tag in ('altChunk', 'object', 'pict', 'drawing'):
                report['findings'].append({'code': 'WORD_EMBEDDED_OR_DRAWING_NOT_INTERPRETED', 'kind': tag, **where})
            if tag in ('t', 'delText', 'instrText'):
                scan.search(text(node), kind='word-text', textKind=tag, **where)
            for key in ('author', 'initials', 'tag', 'alias'):
                value = attr(node, key)
                if value:
                    scan.search(value, kind='word-identity-attribute', attribute=key, **where)
            if tag in ('tag', 'alias') and attr(node, 'val'):
                scan.search(attr(node, 'val'), kind='word-control-attribute', **where)
        # Unknown/custom XML is searched literally but never assumed interpreted.
        known = name == '[Content_Types].xml' or name.endswith('.rels') or name.startswith('docProps/') or namespace(root.tag) in WORD or 'drawingml' in namespace(root.tag)
        if not known:
            report['findings'].append({'code': 'CUSTOM_XML_SEMANTICS_UNCHECKED', 'part': part})
            for i, node in enumerate(root.iter(), 1):
                scan.search((node.text or '') + ' ' + ' '.join(node.attrib.values()), kind='custom-xml-literal', part=part, elementIndex=i)
    common_metadata(package, report, scan)
    for name in package.parts:
        if name not in package.xml:
            report['findings'].append({'code': 'NON_XML_PART_NOT_INTERPRETED', 'part': package.ref(name)})
    report['revisionCount'] = len(report['revisions'])
    report['trackingCoverage'] = 'OBSERVED_SETTINGS_ONLY' if report['trackingSettings'] else 'NO_TRACKING_SETTING_OBSERVED'
    report['tableCount'] = len(report['tables'])
    return finish(report)
