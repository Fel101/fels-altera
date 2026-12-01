"""Read and write the text transcript of a SillyTavern solo chat."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from io import StringIO

MAX_BYTES = 8 * 1024 * 1024
MAX_MESSAGES = 10_000
_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_MESSAGE_FIELDS = {'name', 'is_user', 'is_system', 'send_date', 'mes', 'swipes', 'swipe_id', 'swipe_info', 'extra'}


class ChatFileError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@dataclass
class Transcript:
    user_name: str
    character_name: str
    messages: list[tuple[str, str, str]]
    warnings: list[str]


def _label(value):
    if isinstance(value, str):
        value = _CONTROL.sub('', value).strip()[:120]
        if value.casefold() != 'unused':
            return value.encode('utf-8', 'replace').decode('utf-8')
    return ''


def timestamp(value):
    """Normalize ISO date-times and Unix milliseconds to UTC."""
    try:
        if type(value) is int:
            date = datetime.fromtimestamp(value / 1000, tz=UTC)
        elif isinstance(value, str) and len(value) >= 16:
            date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        else:
            return ''
        return (date.replace(tzinfo=date.tzinfo or UTC).astimezone(UTC)
                .isoformat().replace('+00:00', 'Z'))
    except (ValueError, OverflowError, OSError):
        return ''


def _object(line, number):
    def invalid_constant(_value):
        raise ValueError

    try:
        data = json.loads(line, parse_constant=invalid_constant)
    except (ValueError, RecursionError):
        raise ChatFileError(f'Line {number} is not valid JSON.') from None
    if not isinstance(data, dict):
        raise ChatFileError(f'Line {number} must contain one JSON object.')
    return data


def parse(data):
    if len(data) > MAX_BYTES:
        raise ChatFileError('Chat files can be up to 8 MiB.', 413)
    try:
        lines = StringIO(data.decode('utf-8-sig'))
    except UnicodeDecodeError:
        raise ChatFileError('Choose a JSONL file saved as UTF-8.') from None
    header = _object(lines.readline(), 1)
    if ('is_user' in header or 'mes' in header
            or not {'user_name', 'character_name', 'chat_metadata'}.intersection(header)):
        raise ChatFileError('Choose a SillyTavern solo chat export with a chat header.')
    metadata = header.get('chat_metadata')
    if header.get('group_id') or (isinstance(metadata, dict) and metadata.get('group_id')):
        raise ChatFileError('Group chats are outside the supported solo chat format.')
    warnings = []
    if metadata or set(header) - {'user_name', 'character_name', 'chat_metadata'}:
        warnings.append('Chat settings and other header metadata are skipped.')
    speakers = {'user': {}, 'assistant': {}}
    messages = []
    skipped = alternatives = message_metadata = unknown_dates = display_overrides = 0
    for number, line in enumerate(lines, 2):
        if not line.strip():
            continue
        row = _object(line, number)
        if row.get('is_system') is True:
            skipped += 1
            continue
        is_user = row.get('is_user')
        if type(is_user) is not bool or type(row.get('is_system', False)) is not bool:
            raise ChatFileError(f'Line {number} has an invalid speaker role.')
        role = 'user' if is_user else 'assistant'
        if not is_user and row.get('original_avatar'):
            raise ChatFileError(f'Line {number} identifies a group chat participant. Choose a solo chat.')
        extra = row.get('extra')
        text = row.get('mes')
        displayed = extra.get('display_text') if isinstance(extra, dict) else None
        if isinstance(displayed, str) and displayed.strip() and displayed != text:
            display_overrides += 1
            text = displayed
        if text in ('', None) and isinstance(extra, dict) and any(
            extra.get(field) for field in ('media', 'image', 'file', 'tool_invocations')
        ):
            skipped += 1
            continue
        if not isinstance(text, str) or not text.strip() or _CONTROL.search(text):
            raise ChatFileError(f'Line {number} has missing or invalid message text.')
        try:
            text.encode('utf-8')
        except UnicodeError:
            raise ChatFileError(f'Line {number} contains invalid Unicode text.') from None
        name = _label(row.get('name'))
        if name:
            speakers[role].setdefault(name.casefold(), name)
        if len(speakers['assistant']) > 1:
            raise ChatFileError(f'Line {number} introduces a second character. Choose a solo chat.')
        swipes = row.get('swipes')
        if isinstance(swipes, list) and len(swipes) > 1:
            alternatives += len(swipes) - 1
        other_metadata = set(extra) - {'display_text'} if isinstance(extra, dict) else extra
        if other_metadata or set(row) - _MESSAGE_FIELDS:
            message_metadata += 1
        stamp = timestamp(row.get('send_date'))
        unknown_dates += bool(row.get('send_date')) and not stamp
        messages.append((role, text, stamp))
        if len(messages) > MAX_MESSAGES:
            raise ChatFileError('A chat can contain up to 10,000 text messages.', 413)
    if not messages:
        raise ChatFileError('This file contains no solo chat text messages.')
    if skipped:
        warnings.append(f'Skipped records without ordinary chat text: {skipped}.')
    if alternatives:
        warnings.append(f'Alternate replies skipped: {alternatives}. The displayed reply is imported.')
    if message_metadata:
        warnings.append(f'Message attachments and other metadata are skipped for {message_metadata} messages.')
    if display_overrides:
        warnings.append(f'Text shown in SillyTavern is used in place of hidden message text: {display_overrides}.')
    if unknown_dates:
        warnings.append(f'Unrecognized timestamps will be blank: {unknown_dates}.')
    if len(speakers['user']) > 1:
        warnings.append('The user changed names during this chat. The first name is used for export.')
    user_name = next(iter(speakers['user'].values()), _label(header.get('user_name')))
    character_name = next(iter(speakers['assistant'].values()), _label(header.get('character_name')))
    return Transcript(user_name, character_name, messages, warnings)


def export(messages, user_name, character_name):
    header = {'user_name': user_name, 'character_name': character_name, 'chat_metadata': {}}
    lines = [json.dumps(header, ensure_ascii=False)]
    for role, text, stamp in messages:
        is_user = role == 'user'
        lines.append(json.dumps({
            'name': user_name if is_user else character_name, 'is_user': is_user,
            'is_system': False, 'send_date': timestamp(stamp) or None, 'mes': text,
        }, ensure_ascii=False))
    result = ('\n'.join(lines) + '\n').encode('utf-8')
    if len(result) > MAX_BYTES:
        raise ChatFileError('This chat is too large for JSONL export. Try the Markdown export.', 413)
    return result
