"""Bounded in-memory OPC ZIP/XML reader. No extraction or external fetches."""
from dataclasses import dataclass
import hashlib
import io
import posixpath
import re
import stat
import struct
import xml.etree.ElementTree as ET
import zipfile
import zlib
from .errors import InspectionError, reject

@dataclass(frozen=True)
class Limits:
    compressed: int = 20 * 1024 * 1024
    expanded: int = 100 * 1024 * 1024
    entry: int = 20 * 1024 * 1024
    entries: int = 2500
    ratio: int = 250
    nodes: int = 500000
    depth: int = 64
    text: int = 40 * 1024 * 1024
    comparisons: int = 5000000
    cells: int = 250000
    sheets: int = 100

DEFAULT_LIMITS = Limits()
REL_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT_NS = 'http://schemas.openxmlformats.org/package/2006/content-types'


def local(tag):
    return tag.rsplit('}', 1)[-1]


def namespace(tag):
    return tag[1:].split('}', 1)[0] if tag.startswith('{') else ''


def attr(node, name, default=None):
    values = [v for k, v in node.attrib.items() if local(k) == name]
    if len(values) > 1:
        reject('XML_AMBIGUOUS_ATTRIBUTE_NAMESPACE')
    return values[0] if values else default


def children(node, name):
    return [n for n in node if local(n.tag) == name]


def descendants(node, name):
    return [n for n in node.iter() if local(n.tag) == name]


def one(node, name):
    return next((n for n in node if local(n.tag) == name), None)


def text(node):
    return ''.join(node.itertext()) if node is not None else ''


def bool_value(value, default=None):
    if value is None:
        return default
    if value in ('1', 'true', 'on'):
        return True
    if value in ('0', 'false', 'off'):
        return False
    return None


class Budget:
    def __init__(self, limits):
        self.limits, self.nodes, self.text, self.comparisons = limits, 0, 0, 0

    def work(self, n=1):
        self.comparisons += n
        if self.comparisons > self.limits.comparisons:
            reject('WORK_LIMIT_EXCEEDED')


def parse_xml(data, budget):
    if b'\x00' in data:
        reject('XML_ENCODING_UNSUPPORTED')
    try:
        source = data.decode('utf-8-sig')
    except UnicodeError:
        reject('XML_ENCODING_UNSUPPORTED')
    # Bound the entire decoded XML, including markup, before the tree is built.
    # This also covers tails split across incremental-parser feed boundaries.
    budget.text += len(source)
    if budget.text > budget.limits.text:
        reject('XML_TEXT_LIMIT_EXCEEDED')
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', source, re.I):
        reject('XML_DTD_ENTITY_FORBIDDEN')
    decl = re.match(r'\s*<\?xml\s+([^?]*)\?>', source, re.I)
    if decl:
        enc = re.search(r'encoding\s*=\s*[\'"]([^\'"]+)', decl[1], re.I)
        if enc and enc[1].lower() not in ('utf-8', 'utf8', 'us-ascii'):
            reject('XML_ENCODING_UNSUPPORTED')
    parser = ET.XMLPullParser(events=('start', 'end'))
    depth, root = 0, None
    try:
        for offset in range(0, len(source), 4096):
            parser.feed(source[offset:offset + 4096])
            for event, node in parser.read_events():
                if event == 'start':
                    if root is None:
                        root = node
                    depth += 1
                    budget.nodes += 1
                    if depth > budget.limits.depth or budget.nodes > budget.limits.nodes:
                        reject('XML_COMPLEXITY_LIMIT_EXCEEDED')
                else:
                    depth -= 1
                if budget.text > budget.limits.text:
                    reject('XML_TEXT_LIMIT_EXCEEDED')
        parser.close()
    except ET.ParseError:
        reject('XML_MALFORMED')
    if root is None or depth != 0:
        reject('XML_MALFORMED')
    return root


def _zip_name(name, directory=False):
    s = name[:-1] if directory and name.endswith('/') else name
    if not s or any(ord(c) < 32 or ord(c) == 127 for c in s) or '\\' in s or ':' in s or s.startswith('/') or any(x in ('', '.', '..') for x in s.split('/')):
        reject('ZIP_PATH_UNSAFE')
    return s


def _extra(data):
    at = 0
    while at < len(data):
        if at + 4 > len(data):
            reject('ZIP_EXTRA_MALFORMED')
        kind, length = struct.unpack_from('<HH', data, at)
        at += 4
        if at + length > len(data):
            reject('ZIP_EXTRA_MALFORMED')
        if kind == 1:
            reject('ZIP64_UNSUPPORTED')
        at += length


def _directory(data, limits):
    end = data.rfind(b'PK\x05\x06', max(0, len(data) - 65557))
    if end < 0 or end + 22 > len(data):
        reject('ZIP_DIRECTORY_INVALID')
    _, disk, cd_disk, n_disk, count, size, offset, comment = struct.unpack_from('<4s4H2LH', data, end)
    if end + 22 + comment != len(data) or disk or cd_disk or count != n_disk or count == 65535 or offset == 0xffffffff or size == 0xffffffff:
        reject('ZIP_SPLIT_OR_ZIP64_UNSUPPORTED')
    if count > limits.entries or offset + size != end:
        reject('ZIP_DIRECTORY_INVALID')
    cursor, spans = offset, []
    for _ in range(count):
        if cursor + 46 > end or data[cursor:cursor + 4] != b'PK\x01\x02':
            reject('ZIP_DIRECTORY_INVALID')
        flags, method = struct.unpack_from('<HH', data, cursor + 8)
        compressed, expanded = struct.unpack_from('<LL', data, cursor + 20)
        name_len, extra_len, comment_len, entry_disk = struct.unpack_from('<4H', data, cursor + 28)
        local_offset = struct.unpack_from('<L', data, cursor + 42)[0]
        if flags & (1 | 64 | 8192) or method not in (0, 8):
            reject('ZIP_ENCRYPTED_OR_METHOD_UNSUPPORTED')
        if entry_disk or 0xffffffff in (compressed, expanded, local_offset):
            reject('ZIP_SPLIT_OR_ZIP64_UNSUPPORTED')
        finish = cursor + 46 + name_len + extra_len + comment_len
        raw_name = data[cursor + 46:cursor + 46 + name_len]
        if b'\x00' in raw_name:
            reject('ZIP_PATH_UNSAFE')
        if finish > end or local_offset + 30 > offset or data[local_offset:local_offset + 4] != b'PK\x03\x04':
            reject('ZIP_LOCAL_HEADER_INVALID')
        lf, lm = struct.unpack_from('<HH', data, local_offset + 6)
        ln, le = struct.unpack_from('<HH', data, local_offset + 26)
        if lf != flags or lm != method or data[local_offset + 30:local_offset + 30 + ln] != data[cursor + 46:cursor + 46 + name_len]:
            reject('ZIP_HEADER_MISMATCH')
        data_start = local_offset + 30 + ln + le
        local_crc, local_compressed, local_expanded = struct.unpack_from('<LLL', data, local_offset + 14)
        central_crc = struct.unpack_from('<L', data, cursor + 16)[0]
        if not flags & 8 and (local_crc, local_compressed, local_expanded) != (central_crc, compressed, expanded):
            reject('ZIP_HEADER_SIZE_OR_CRC_MISMATCH')
        if data_start + compressed > offset:
            reject('ZIP_ENTRY_TRUNCATED')
        _extra(data[cursor + 46 + name_len:cursor + 46 + name_len + extra_len])
        _extra(data[local_offset + 30 + ln:data_start])
        spans.append((local_offset, data_start + compressed))
        cursor = finish
    if cursor != end or any(a[1] > b[0] for a, b in zip(sorted(spans), sorted(spans)[1:])):
        reject('ZIP_OVERLAPPING_ENTRIES')


class Package:
    def __init__(self, data, *, limits=DEFAULT_LIMITS):
        if not isinstance(data, bytes) or len(data) > limits.compressed:
            reject('ZIP_COMPRESSED_LIMIT_EXCEEDED')
        if not data.startswith(b'PK\x03\x04'):
            reject('ZIP_FORMAT_UNSUPPORTED')
        self.budget, self.parts, self.xml, self.types = Budget(limits), {}, {}, {}
        self.sha256 = hashlib.sha256(data).hexdigest()
        _directory(data, limits)
        total, names = 0, set()
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                for entry in archive.infolist():
                    name = _zip_name(entry.filename, entry.is_dir())
                    if name in names:
                        reject('ZIP_DUPLICATE_ENTRY')
                    names.add(name)
                    if stat.S_ISLNK(entry.external_attr >> 16):
                        reject('ZIP_SYMLINK_FORBIDDEN')
                    if entry.is_dir():
                        continue
                    if entry.file_size > limits.entry or entry.file_size > max(entry.compress_size, 1) * limits.ratio:
                        reject('ZIP_ENTRY_OR_RATIO_LIMIT_EXCEEDED')
                    total += entry.file_size
                    if total > limits.expanded:
                        reject('ZIP_EXPANDED_LIMIT_EXCEEDED')
                    with archive.open(entry) as stream:
                        payload = stream.read(min(limits.entry, entry.file_size) + 1)
                    if len(payload) != entry.file_size:
                        reject('ZIP_ENTRY_SIZE_MISMATCH')
                    self.parts[name] = payload
        except InspectionError:
            raise
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, zlib.error):
            reject('ZIP_MALFORMED')
        self._part_refs = {name: 'part' + str(i) for i, name in enumerate(sorted(self.parts), 1)}
        if '[Content_Types].xml' not in self.parts:
            reject('OPC_CONTENT_TYPES_MISSING')
        ct = parse_xml(self.parts['[Content_Types].xml'], self.budget)
        if ct.tag != '{' + CT_NS + '}Types':
            reject('OPC_CONTENT_TYPES_INVALID')
        self.xml['[Content_Types].xml'] = ct
        defaults, overrides = {}, {}
        for node in ct:
            if namespace(node.tag) != CT_NS or local(node.tag) not in ('Default', 'Override'):
                reject('OPC_CONTENT_TYPES_INVALID')
            kind = local(node.tag)
            if kind == 'Default':
                key, value = node.get('Extension', '').lower(), node.get('ContentType', '')
                if not key or key in defaults or not value:
                    reject('OPC_CONTENT_TYPES_INVALID')
                defaults[key] = value
            elif kind == 'Override':
                raw = node.get('PartName', '')
                if not raw.startswith('/'):
                    reject('OPC_CONTENT_TYPES_INVALID')
                key = _zip_name(raw[1:])
                if key in overrides or key not in self.parts:
                    reject('OPC_CONTENT_TYPES_INVALID')
                overrides[key] = node.get('ContentType', '')
                if not overrides[key]:
                    reject('OPC_CONTENT_TYPES_INVALID')
        for name, payload in self.parts.items():
            kind = overrides.get(name, defaults.get(name.rsplit('.', 1)[-1].lower(), ''))
            if name != '[Content_Types].xml' and not kind:
                reject('OPC_CONTENT_TYPE_MISSING')
            self.types[name] = kind
            if 'macroEnabled' in kind or re.search(r'vbaProject|vbaData|macrosheets/', name, re.I):
                reject('OPC_MACRO_UNSUPPORTED')
            if name not in self.xml and (name.lower().endswith(('.xml', '.rels')) or kind.lower().endswith(('+xml', '/xml'))):
                self.xml[name] = parse_xml(payload, self.budget)
        self.relations, self.external = {}, []
        for name, tree in self.xml.items():
            if not name.endswith('.rels'):
                continue
            if tree.tag != '{' + REL_NS + '}Relationships':
                reject('OPC_RELATIONSHIPS_INVALID')
            if name == '_rels/.rels':
                owner = ''
            elif '/_rels/' in name:
                folder, leaf = name.rsplit('/_rels/', 1)
                owner = folder + '/' + leaf[:-5]
            else:
                reject('OPC_RELATIONSHIPS_INVALID')
            seen = set()
            for node in tree:
                if node.tag != '{' + REL_NS + '}Relationship':
                    reject('OPC_RELATIONSHIPS_INVALID')
                rid, relation_type, target = node.get('Id'), node.get('Type', ''), node.get('Target', '')
                if not rid or rid in seen or not target or not relation_type:
                    reject('OPC_RELATIONSHIPS_INVALID')
                seen.add(rid)
                if node.get('TargetMode') == 'External':
                    self.external.append({'part': self.ref(name), 'relationshipIndex': len(seen), 'external': True})
                    continue
                if node.get('TargetMode') not in (None, 'Internal') or re.search(r'[\\%:#?\x00-\x1f]', target):
                    reject('OPC_RELATIONSHIP_TARGET_UNSUPPORTED')
                dest = posixpath.normpath(target.lstrip('/') if target.startswith('/') else posixpath.join(posixpath.dirname(owner), target))
                if dest.startswith('../') or dest in ('..', '.') or dest not in self.parts:
                    reject('OPC_RELATIONSHIP_TARGET_INVALID')
                self.relations.setdefault(owner, []).append((rid, relation_type, dest))
        main = [(t, dest) for _, t, dest in self.relations.get('', []) if t.endswith('/officeDocument')]
        if len(main) != 1:
            reject('OPC_MAIN_PART_MISSING_OR_AMBIGUOUS')
        self.main = main[0][1]
        self.expanded, self.compressed = total, len(data)

    def ref(self, name):
        return self._part_refs[name]

    def related(self, owner, suffix):
        return [dest for _, kind, dest in self.relations.get(owner, []) if kind.endswith('/' + suffix)]

    def require_xml(self, name):
        if name not in self.xml:
            reject('OPC_REQUIRED_XML_MISSING')
        return self.xml[name]
