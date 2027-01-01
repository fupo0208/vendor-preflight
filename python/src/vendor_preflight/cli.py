"""Content-free CLI errors and exclusive private report creation."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from . import __version__, check_workbook, check_document, compare_msa_texts
from .errors import InspectionError, reject
from .safeio import read_local_file, serialize, write_json_report


class Parser(argparse.ArgumentParser):
    def error(self, message):
        reject('CLI_ARGUMENTS_INVALID')

    def exit(self, status=0, message=None):
        if status:
            reject('CLI_ARGUMENTS_INVALID')
        raise SystemExit(0)


def parser(msa=False):
    p = Parser(prog='vendor-preflight compare-msa' if msa else 'vendor-preflight', description='Offline read-only diagnostics. Source text and filenames are omitted. No upload or model calls.')
    if msa:
        p.add_argument('agreement')
        p.add_argument('questions')
    else:
        p.add_argument('file', metavar='FILE.xlsx|FILE.docx')
        p.add_argument('--old-name', action='append', default=[], metavar='PHRASE')
        p.add_argument('--sheet')
        p.add_argument('--question-col')
        p.add_argument('--answer-col')
        p.add_argument('--first-row', type=int)
        p.add_argument('--last-row', type=int)
    p.add_argument('--json', action='store_true', help='Print structured python-1 JSON')
    p.add_argument('--output', metavar='NEW.json', help='Exclusively create a new 0600 JSON; never overwrite')
    p.add_argument('--version', action='version', version='vendor-preflight ' + __version__)
    return p


def _read(path, extensions, max_bytes=20 * 1024 * 1024):
    # The explicit CLI pathname authorizes that containing directory for this read only.
    root = Path(path).absolute().parent
    return read_local_file(str(Path(path).absolute()), allowed_roots=[str(root)], extensions=extensions, max_bytes=max_bytes)


def _terminal_table(headers, rows):
    values = [[str(value) for value in row] for row in [headers, *rows]]
    widths = [max(len(row[i]) for row in values) for i in range(len(headers))]
    for i, row in enumerate(values):
        sys.stdout.write('  '.join(value.ljust(width) for value, width in zip(row, widths)).rstrip() + '\n')
        if i == 0:
            sys.stdout.write('  '.join('-' * width for width in widths) + '\n')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        msa = bool(argv and argv[0] == 'compare-msa')
        args = parser(msa).parse_args(argv[1:] if msa else argv)
        if msa:
            try:
                agreement = _read(args.agreement, ('.txt',), 2 * 1024 * 1024).decode('utf-8-sig')
                questions = _read(args.questions, ('.txt',), 2 * 1024 * 1024).decode('utf-8-sig')
            except UnicodeError:
                reject('TEXT_UTF8_REQUIRED')
            result = compare_msa_texts(agreement, questions)
        else:
            has_mapping = any(v is not None for v in (args.sheet, args.question_col, args.answer_col, args.first_row, args.last_row))
            mapping = None
            if has_mapping:
                if not all((args.sheet, args.question_col, args.answer_col)):
                    reject('XLSX_MAPPING_ARGUMENTS_INCOMPLETE')
                mapping = {'sheet': args.sheet, 'questionColumn': args.question_col, 'answerColumn': args.answer_col}
                if args.first_row is not None:
                    mapping['firstRow'] = args.first_row
                if args.last_row is not None:
                    mapping['lastRow'] = args.last_row
            data = _read(args.file, ('.xlsx', '.docx'))
            if Path(args.file).suffix.lower() == '.xlsx':
                result = check_workbook(data, mapping=mapping, old_names=args.old_name)
            else:
                if has_mapping:
                    reject('DOCX_MAPPING_NOT_SUPPORTED')
                result = check_document(data, old_names=args.old_name)
        if args.output:
            write_json_report(str(Path(args.output).absolute()), result, allowed_roots=[str(Path(args.output).absolute().parent)])
        if args.json:
            sys.stdout.write(serialize(result))
        else:
            sys.stdout.write('VendorPreflight ' + __version__ + ' | OFFLINE_READ_ONLY | ' + result['status'] + '\n')
            if msa:
                sys.stdout.write('Compared questions: %s; differences: %s; unchecked: %s; outside scope: %s\n' % (result['comparedQuestionCount'], result['differenceCount'], result['uncheckedCount'], len(result['skippedQuestionLines'])))
                rows = [(c['questionLine'], ','.join(d['field'] for d in c['differences']) or '-', ','.join(c['uncheckedFields']) or '-', c['status']) for c in result['comparisons']]
                rows += [(line, '-', 'outside_scope', 'UNCHECKED') for line in result['skippedQuestionLines']]
                _terminal_table(('Line', 'Difference', 'Unchecked', 'Status'), rows)
            else:
                counts = Counter(item['code'] for item in result['findings'])
                rows = [('LISTED_FINDINGS', result['summary']['findings'], 'REVIEW' if counts else 'NONE_LISTED'), ('OLD_NAME_MATCHES', result['summary']['oldNameMatches'], 'REVIEW' if result['oldNameMatches'] else 'NONE_LISTED' if result['oldNameCoverage'].startswith('LITERAL') else 'NOT_ASSESSED')]
                rows += [(code, count, 'REVIEW') for code, count in sorted(counts.items())]
                _terminal_table(('Check', 'Count', 'Status'), rows)
            sys.stdout.write('Use --json for locations, structured differences and coverage limits. No source file was changed.\n')
        return 0 if result['status'] == 'NO_LISTED_FINDINGS' else 2
    except InspectionError as exc:
        sys.stderr.write(json.dumps({'status': 'FAILED', 'error': str(exc)}) + '\n')
        return 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, OverflowError, RecursionError, NotImplementedError):
        sys.stderr.write('{"status":"FAILED","error":"INPUT_OR_PLATFORM_UNSUPPORTED"}\n')
        return 1
