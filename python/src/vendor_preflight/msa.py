"""Conservative English notice-field comparison derived from public MIT rules."""
import json
import re
import unicodedata
from .errors import reject

TOPICS = [('incident', r'\b(?:breach|security incident|security event)\b'), ('subprocessor', r'\bsub[- ]?processors?\b'), ('audit', r'\b(?:on[- ]?site|inspection|audit notice|right to audit)\b')]
NUMBERS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'twelve': 12, 'fourteen': 14, 'fifteen': 15, 'twenty-four': 24, 'thirty': 30, 'forty-eight': 48, 'seventy-two': 72, 'ninety': 90}
NUMBER = r'\d{1,8}|' + '|'.join(n.replace('-', '[- ]') for n in NUMBERS)
TIME = re.compile(r'\b(' + NUMBER + r')(?:\s*\((\d{1,8})\))?\s+(?:(business|calendar)\s+)?(hours?|days?|weeks?)\b', re.I)
AMOUNT_PREFIX_WORDS = set('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion and or to through between'.split())
TRIGGER = re.compile(r'\b(?:confirmed (?:security )?(?:incident|breach)|suspected (?:security )?(?:event|incident|breach)|upon (?:confirmation|discovery)|after (?:confirmation|discovery)|becoming aware|before (?:adding|appointing|engaging)|prior (?:written )?(?:notice|approval)|unannounced)\b', re.I)
RECIPIENT = re.compile(r"\b(?:designated security contact|primary account administrator|all (?:customer )?end[- ]users|regulators?|supervisory authorit(?:y|ies)|affected individuals|customer(?:'s)? (?:security|legal) (?:contact|team)|customer)\b", re.I)


def paragraphs(value):
    if not isinstance(value, str) or len(value.encode('utf-8')) > 2 * 1024 * 1024:
        reject('MSA_TEXT_LIMIT_EXCEEDED_OR_INVALID')
    rows = [(i, row.strip()) for i, row in enumerate(value.replace('\r\n', '\n').replace('\r', '\n').split('\n'), 1) if row.strip()]
    if len(rows) > 5000:
        reject('MSA_PARAGRAPH_LIMIT_EXCEEDED')
    if any(len(row) > 16000 for _, row in rows):
        reject('MSA_LINE_LIMIT_EXCEEDED_UNSUPPORTED')
    return rows


def time_value(match):
    raw = match[1].lower().replace(' ', '-')
    amount = int(raw) if raw.isdigit() else NUMBERS.get(raw)
    if amount is None or (match[2] is not None and int(match[2]) != amount):
        return {'status': 'UNCHECKED_NUMBER_MISMATCH'}
    unit, basis = match[4].lower().rstrip('s'), (match[3] or 'calendar').lower()
    return {'amount': amount, 'unit': unit, 'basis': basis, 'calendarHours': None if basis == 'business' else amount * {'hour': 1, 'day': 24, 'week': 168}[unit]}


def complete_duration_token(value, match):
    """Reject suffix matches inside an unsupported amount or range; no NLP guesses."""
    def joined(character):
        return character.isalnum() or character == '_' or character in ".,+-/:'’−" or unicodedata.category(character) == 'Pd'
    if match.start() and joined(value[match.start() - 1]):
        return False
    prefix = value[:match.start()].rstrip()
    previous = prefix.split()[-1].casefold() if prefix else ''
    # Whitespace does not split a range or a grouped / multiword amount into
    # independent durations (e.g. 24 - 48, 1 005, one hundred five).
    if previous in AMOUNT_PREFIX_WORDS or any(c.isdigit() for c in previous):
        return False
    if previous and (previous[-1] in '+-/−' or unicodedata.category(previous[-1]) == 'Pd'):
        return False
    if match.end() < len(value):
        after = value[match.end()]
        if after.isalnum() or after in '_/−' or unicodedata.category(after) == 'Pd':
            return False
    return True


def fields(value):
    times, triggers, recipients = [], [], []
    for m in TIME.finditer(value):
        item = time_value(m) if complete_duration_token(value, m) else {'status': 'UNCHECKED_DURATION_TOKEN'}
        if item not in times:
            times.append(item)
        if len(times) >= 4:
            break
    for regex, target in ((TRIGGER, triggers), (RECIPIENT, recipients)):
        for m in regex.finditer(value):
            item = re.sub(r'\s+', ' ', m[0].lower())
            if item not in target:
                target.append(item)
            if len(target) >= 4:
                break
    return {'timeframe': times, 'trigger': triggers, 'recipient': recipients}


def compare_msa_texts(agreement_text, questionnaire_text):
    agreement, questions = paragraphs(agreement_text), paragraphs(questionnaire_text)
    by_topic = {kind: [(i, t) for i, t in agreement if re.search(pattern, t, re.I)] for kind, pattern in TOPICS}
    comparisons, skipped = [], []
    output_bytes = 4096
    for line, question in questions:
        topics = [kind for kind, pattern in TOPICS if re.search(pattern, question, re.I)]
        if not topics or not re.search(r'\b(?:notice|notify|notification|inform|within|hours?|days?|weeks?|approval)\b', question, re.I):
            skipped.append(line)
            continue
        if len(comparisons) >= 500:
            reject('MSA_QUESTION_LIMIT_EXCEEDED_UNSUPPORTED')
        candidates = sorted({i: t for kind in topics for i, t in by_topic[kind]}.items())
        item = {'questionLine': line, 'topics': topics, 'candidateCount': len(candidates), 'agreementLines': [i for i, _ in candidates[:3]], 'omittedCandidateCount': max(0, len(candidates) - 3), 'differences': [], 'uncheckedFields': []}
        candidate_topics = [kind for kind, pattern in TOPICS if candidates and re.search(pattern, candidates[0][1], re.I)]
        if len(topics) != 1 or len(candidates) != 1 or len(candidate_topics) != 1:
            item.update(status='UNCHECKED', reason='NO_MATCHING_AGREEMENT_PARAGRAPH' if not candidates else 'MULTIPLE_TOPICS_OR_PARAGRAPHS')
        else:
            ask, governing = fields(question), fields(candidates[0][1])
            item.update(questionnaireFields=ask, agreementFields=governing)
            for key in ('timeframe', 'trigger', 'recipient'):
                if len(ask[key]) != 1 or len(governing[key]) != 1:
                    item['uncheckedFields'].append(key)
                    continue
                left, right = ask[key][0], governing[key][0]
                if key == 'timeframe':
                    if 'status' in left or 'status' in right:
                        item['uncheckedFields'].append(key)
                        continue
                    equivalent = left['calendarHours'] == right['calendarHours'] if left['basis'] == right['basis'] == 'calendar' else left == right
                else:
                    equivalent = left == right
                if not equivalent:
                    item['differences'].append({'field': key, 'questionnaire': left, 'agreement': right})
            item['status'] = 'WORDING_DIFFERENCE' if item['differences'] else 'UNCHECKED' if item['uncheckedFields'] else 'MATCHED_EXTRACTED_FIELDS'
            if item['uncheckedFields']:
                item['reason'] = 'ABSENT_AMBIGUOUS_OR_UNSUPPORTED_FIELDS'
        output_bytes += len(json.dumps(item).encode('utf-8'))
        if output_bytes > 128 * 1024:
            reject('MSA_OUTPUT_LIMIT_EXCEEDED_UNSUPPORTED')
        comparisons.append(item)
    warnings = [x for x in comparisons if x['status'] != 'MATCHED_EXTRACTED_FIELDS' or x['uncheckedFields']]
    result = {'tool': 'vendor-preflight', 'version': '1.0.0', 'schemaVersion': 'python-1', 'mode': 'OFFLINE_READ_ONLY', 'comparisonType': 'SUPPLIED_TEXT_NOTIFICATION_WORDING_ONLY', 'status': 'REVIEW_REQUIRED' if warnings or skipped or not comparisons else 'NO_LISTED_FINDINGS', 'comparedQuestionCount': len(comparisons), 'differenceCount': sum(bool(x['differences']) for x in comparisons), 'uncheckedCount': sum(x['status'] == 'UNCHECKED' or bool(x['uncheckedFields']) for x in comparisons), 'skippedQuestionLines': skipped, 'skippedReason': 'OUTSIDE_SUPPORTED_ENGLISH_NOTICE_TOPICS' if skipped else None, 'comparisons': comparisons, 'limitations': ['English explicit notice wording only; no legal, evidence, compliance or enforceability verdict.', 'Business days are not converted into calendar hours; missing or ambiguous fields remain unchecked.', 'No legal cross-reference interpretation, excerpts, source filenames or customer text are returned.', 'Only bounded numeric time fields and whitelisted notice triggers/recipients are returned; Python schema differs from npm.']}
    if len(json.dumps(result).encode('utf-8')) > 128 * 1024:
        reject('MSA_OUTPUT_LIMIT_EXCEEDED_UNSUPPORTED')
    return result
