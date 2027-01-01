"""Explicit local-file boundaries adapted from the public MIT Node inspector."""
import json
import os
from pathlib import Path
import re
import stat
from .errors import InspectionError, reject

MAX_FILE = 20 * 1024 * 1024
SECRET_DIRS = {'.ssh', '.aws', '.gnupg', '.git', '.kube', '.azure', '.docker', '.vpvault'}
SECRET_NAME = re.compile(r'^(?:\.env(?:\..*)?|\.npmrc|\.netrc|credentials(?:\.(?:json|txt))?|secrets?(?:\.(?:json|txt))?|id_(?:rsa|dsa|ecdsa|ed25519).*|.*\.(?:pem|key|p12|pfx|vpvault))$', re.I)
CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')


def safe_text(value):
    return CONTROL.sub('', str(value)).strip()


def _secrets(p):
    if any(x.lower() in SECRET_DIRS for x in p.parts) or SECRET_NAME.fullmatch(p.name):
        reject('LOCAL_SECRET_PATH_FORBIDDEN')


def _inside(root, p):
    return p != root and root in p.parents


def _roots(allowed_roots):
    if not allowed_roots or any(not Path(x).is_absolute() for x in allowed_roots):
        reject('EXPLICIT_ABSOLUTE_ALLOWED_ROOT_REQUIRED')
    roots = []
    for item in allowed_roots:
        lexical = Path(os.path.abspath(item))
        _secrets(lexical)
        real = lexical.resolve(strict=True)
        _secrets(real)
        if not real.is_dir():
            reject('LOCAL_ROOT_NOT_DIRECTORY')
        roots.append((lexical, real))
    return roots


def _open_beneath(root, real, flags, mode=0o600):
    """Walk an authorized canonical root with no-follow directory descriptors."""
    if not hasattr(os, 'O_NOFOLLOW') or os.open not in os.supports_dir_fd:
        reject('SECURE_DIRECTORY_DESCRIPTORS_UNSUPPORTED')
    expected = root.stat()
    dfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        opened = os.fstat(dfd)
        if (expected.st_dev, expected.st_ino) != (opened.st_dev, opened.st_ino):
            reject('LOCAL_ROOT_CHANGED_DURING_OPEN')
        pieces = real.relative_to(root).parts
        for component in pieces[:-1]:
            next_fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dfd)
            os.close(dfd)
            dfd = next_fd
        return os.open(pieces[-1], flags | os.O_NOFOLLOW, mode, dir_fd=dfd)
    finally:
        os.close(dfd)


def read_local_file(requested, *, allowed_roots, extensions=('.xlsx', '.docx', '.txt'), max_bytes=MAX_FILE):
    """Read only an explicitly authorized file; return bytes, never a path."""
    if not isinstance(requested, (str, os.PathLike)) or not str(requested).strip() or '\0' in str(requested):
        reject('LOCAL_PATH_INVALID')
    if not extensions or any(x not in ('.xlsx', '.docx', '.txt') for x in extensions):
        reject('LOCAL_EXTENSION_POLICY_INVALID')
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_FILE:
        reject('LOCAL_READ_LIMIT_INVALID')
    try:
        roots = _roots(allowed_roots)
        p = Path(os.path.abspath(roots[0][0] / requested))
        _secrets(p)
        if not any(_inside(a, p) or _inside(b, p) for a, b in roots):
            reject('LOCAL_PATH_OUTSIDE_ALLOWED_ROOT')
        if p.suffix.lower() not in extensions:
            reject('LOCAL_FILE_EXTENSION_UNSUPPORTED')
        link = p.lstat()
        if stat.S_ISLNK(link.st_mode):
            reject('LOCAL_FILE_SYMLINK_FORBIDDEN')
        if not stat.S_ISREG(link.st_mode):
            reject('LOCAL_PATH_NOT_REGULAR_FILE')
        real = p.resolve(strict=True)
        _secrets(real)
        if not any(_inside(b, real) for _, b in roots):
            reject('LOCAL_SYMLINK_OUTSIDE_ALLOWED_ROOT')
        before = real.stat()
        if before.st_size > max_bytes:
            reject('LOCAL_FILE_TOO_LARGE')
        root = next(b for _, b in roots if _inside(b, real))
        fd = _open_beneath(root, real, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
        try:
            opened = os.fstat(fd)
            if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                reject('LOCAL_FILE_CHANGED_DURING_OPEN')
            if opened.st_size > max_bytes or p.resolve(strict=True) != real:
                reject('LOCAL_PATH_CHANGED_DURING_OPEN')
            chunks, total = [], 0
            while total <= max_bytes:
                chunk = os.read(fd, min(65536, max_bytes + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            after = os.fstat(fd)
            if total > max_bytes:
                reject('LOCAL_FILE_GREW_BEYOND_LIMIT')
            if (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns):
                reject('LOCAL_FILE_CHANGED_DURING_READ')
            return b''.join(chunks)
        finally:
            os.close(fd)
    except InspectionError:
        raise
    except (OSError, ValueError, TypeError, NotImplementedError, AttributeError):
        reject('LOCAL_FILE_UNAVAILABLE')


def serialize(report):
    data = json.dumps(report, ensure_ascii=True, indent=2, allow_nan=False) + '\n'
    if len(data.encode('utf-8')) > 4 * 1024 * 1024:
        reject('REPORT_SIZE_LIMIT_EXCEEDED')
    return data


def write_json_report(requested, report, *, allowed_roots):
    """Exclusive creation only; no overwrite, append, directory creation or source edits."""
    data = serialize(report).encode('utf-8')
    try:
        roots = _roots(allowed_roots)
        p = Path(os.path.abspath(roots[0][0] / requested))
        _secrets(p)
        if p.suffix.lower() != '.json':
            reject('REPORT_MUST_BE_NEW_JSON')
        if not any(_inside(a, p) or _inside(b, p) for a, b in roots):
            reject('REPORT_OUTSIDE_ALLOWED_ROOT')
        parent = p.parent.resolve(strict=True)
        _secrets(parent)
        if not any(parent == b or _inside(b, parent) for _, b in roots):
            reject('REPORT_SYMLINK_OUTSIDE_ALLOWED_ROOT')
        root = next(b for _, b in roots if parent == b or _inside(b, parent))
        # Walk the actual authorized root so intermediate symlink races fail closed.
        fd = _open_beneath(root, parent / p.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        try:
            os.fchmod(fd, 0o600)
            offset = 0
            while offset < len(data):
                written = os.write(fd, data[offset:])
                if not written:
                    reject('REPORT_WRITE_INCOMPLETE')
                offset += written
            os.fsync(fd)
        finally:
            os.close(fd)
    except InspectionError:
        raise
    except FileExistsError:
        reject('REPORT_ALREADY_EXISTS')
    except (OSError, ValueError, TypeError, NotImplementedError, AttributeError):
        reject('REPORT_CREATE_FAILED')
