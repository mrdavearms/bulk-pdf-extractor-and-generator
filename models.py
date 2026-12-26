#!/usr/bin/env python3
"""
Data models for Bulk PDF Generator v2.0
Defines data structures for templates, fields, and configurations.
"""

from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Tuple
import codecs
import json
import os
import tempfile


# ── Reading a saved file that may be damaged ────────────────────────────────
#
# settings.json and the template files sit in a teacher's Documents folder,
# often a synced one, for years. Two different things go wrong there and they
# must not be confused:
#
#   DAMAGED            the bytes are there but are not what the app wrote
#                      (empty, cut short, another encoding, wrong value types).
#   UNREADABLE NOW     the file could not be opened at all (OneDrive holding a
#                      lock, a permission error). The file itself may be fine.
#
# Nothing in this section returns or raises text taken from inside a file or
# from its path: the `detail` strings are written to app.log.

def _read_bytes(filepath: str) -> bytes:
    """The file's bytes. Raises OSError (FileNotFoundError when it is absent)."""
    try:
        with open(filepath, 'rb') as f:
            return f.read()
    except ValueError as e:
        # An embedded NUL in the path: no such file can be opened.
        raise OSError('unusable file path') from e


def _parse_json_bytes(raw: bytes):
    """Return (value, encoding) for JSON held in ``raw``.

    The app writes UTF-8. A file re-saved by another program can come back as
    UTF-8 with a byte-order mark, UTF-16 (Notepad's "Unicode") or cp1252, with
    every setting still in it, so those are tried in turn. Raises ValueError
    when no reading gives valid JSON.
    """
    attempts = []
    if raw.startswith(codecs.BOM_UTF8):
        attempts.append((raw[len(codecs.BOM_UTF8):], 'utf-8', 'utf-8-sig'))
    attempts.append((raw, 'utf-8', 'utf-8'))
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        attempts.append((raw, 'utf-16', 'utf-16'))
    elif b'\x00' in raw:
        attempts.append((raw, 'utf-16-le', 'utf-16'))
        attempts.append((raw, 'utf-16-be', 'utf-16'))
    attempts.append((raw, 'cp1252', 'cp1252'))
    for data, codec, label in attempts:
        try:
            return json.loads(data.decode(codec)), label
        except (ValueError, RecursionError):
            continue       # UnicodeDecodeError and JSONDecodeError are ValueErrors
    raise ValueError('not valid JSON')


def _write_new_file(path: str, raw: bytes) -> None:
    """Write ``raw`` to ``path``, failing if a file is already there."""
    with open(path, 'xb') as f:
        f.write(raw)


def _keep_bad_copy(filepath: str, raw: bytes) -> str:
    """Copy a damaged file's bytes beside it; return the copy's path or ''.

    The copy is ``<name>.bad``, then ``.bad.1``, ``.bad.2`` ... An older copy
    is never overwritten, and the same bytes are not copied twice (a damaged
    file is found again at every start until something is saved).
    """
    for n in range(100):
        candidate = filepath + '.bad' + (f'.{n}' if n else '')
        try:
            with open(candidate, 'rb') as f:
                if f.read() == raw:
                    return candidate
            continue                      # an older, different copy: keep it
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            continue
        try:
            _write_new_file(candidate, raw)
            return candidate
        except FileExistsError:
            continue
        except (OSError, ValueError):
            return ''
    return ''


def _is_str(value) -> bool:
    return isinstance(value, str)


def _is_bool(value) -> bool:
    return isinstance(value, bool)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_folder_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and '\x00' not in value


@dataclass
class PDFField:
    """Represents a single field (or grouped combed field) in a PDF form."""
    field_name: str          # Base name (e.g., "First_Name")
    field_type: str          # "Text", "Text-Combed", "Checkbox", "Signature"
    page: int                # 1-indexed page number
    length: Optional[int]    # For combed: character count, else None
    is_combed: bool          # True if field is combed
    combed_fields: List[str] # For combed: ["First_Name[0]", ...], else []
    rect: Tuple[float, float, float, float]  # (x0, y0, x1, y1) for visual preview
    current_value: str = ""  # Current value in PDF (usually blank)
    is_critical: bool = False  # Marked as critical field
    excel_column: Optional[str] = None  # Mapped Excel column name
    data_type: str = "text"  # "text", "number", or "date" (DD/MM/YYYY)
    on_states: List[str] = None   # Checkbox/radio "on" appearance states, e.g. ["Yes"]
    options: List[str] = None     # Choice (dropdown/listbox) valid option values

    def __post_init__(self):
        if self.on_states is None:
            self.on_states = []
        if self.options is None:
            self.options = []

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            'field_name': self.field_name,
            'field_type': self.field_type,
            'page': self.page,
            'length': self.length,
            'is_combed': self.is_combed,
            'combed_fields': self.combed_fields,
            'rect': list(self.rect),
            'current_value': self.current_value,
            'is_critical': self.is_critical,
            'excel_column': self.excel_column,
            'data_type': self.data_type,
            'on_states': self.on_states,
            'options': self.options,
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'PDFField':
        """Create from dictionary."""
        return cls(
            field_name=data['field_name'],
            field_type=data['field_type'],
            page=data['page'],
            length=data.get('length'),
            is_combed=data['is_combed'],
            combed_fields=data.get('combed_fields', []),
            rect=tuple(data['rect']),
            current_value=data.get('current_value', ''),
            is_critical=data.get('is_critical', False),
            excel_column=data.get('excel_column'),
            data_type=data.get('data_type', 'text'),
            on_states=data.get('on_states', []),
            options=data.get('options', []),
        )


@dataclass
class TemplateConfig:
    """Configuration for a PDF template."""
    template_name: str
    pdf_filename: str
    pdf_path: str
    created_date: str  # ISO format
    last_used: str     # ISO format
    total_fields: int
    field_types: Dict[str, int]  # {"text": 42, "text_combed": 3, ...}
    mapping_file: str  # Filename of .xlsx mapping file
    use_auto_matching: bool = True
    critical_fields: List[str] = None
    field_data_types: Dict[str, str] = None  # {field_name: "text"|"number"|"date"}
    field_type_overrides: Dict[str, dict] = None  # {field_name: {"field_type": "Text-Combed", "length": 10}}
    field_excel_columns: Dict[str, str] = None   # {field_name: excel_column_name}
    notes: str = ""
    version: str = "2.0"

    def __post_init__(self):
        if self.critical_fields is None:
            self.critical_fields = []
        if self.field_data_types is None:
            self.field_data_types = {}
        if self.field_type_overrides is None:
            self.field_type_overrides = {}
        if self.field_excel_columns is None:
            self.field_excel_columns = {}

    def to_json(self) -> str:
        """Serialize to JSON string."""
        data = asdict(self)
        return json.dumps(data, indent=2)

    @classmethod
    def from_dict(cls, data) -> 'TemplateConfig':
        """Build from parsed JSON. Raises TypeError naming the keys at fault.

        Extra keys are ignored, so a file saved by a newer version of the app
        still loads. A key with the wrong kind of value is refused, not
        guessed at: a template that half-loads would fill PDFs wrongly. The
        message holds key names only, never values.
        """
        if not isinstance(data, dict):
            raise TypeError('not a JSON object')
        import dataclasses
        valid_keys = {f.name for f in dataclasses.fields(cls)}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        problems = sorted(
            [f'{key} (missing)' for key in _TEMPLATE_REQUIRED if key not in filtered]
            + [key for key, value in filtered.items() if not _TEMPLATE_CHECKS[key](value)])
        if problems:
            raise TypeError('missing or invalid: ' + ', '.join(problems))
        return cls(**filtered)

    @classmethod
    def from_json(cls, json_str: str) -> 'TemplateConfig':
        """Deserialize from JSON string.

        Handles extra keys gracefully so that config files saved by a
        newer version of the app still load without error.
        """
        return cls.from_dict(json.loads(json_str))

    @classmethod
    def from_file(cls, filepath: str) -> 'TemplateConfig':
        """Load from JSON file. Raises TemplateLoadError (a ValueError) on bad data."""
        try:
            raw = _read_bytes(filepath)
        except FileNotFoundError as e:
            raise TemplateLoadError(
                f"Cannot read template file: {filepath}", kind='missing',
                detail='template file not found',
                user_message="That template file is no longer there. It may have "
                             "been moved, renamed or deleted.") from e
        except OSError as e:
            raise TemplateLoadError(
                f"Cannot read template file: {filepath}", kind='unreadable',
                detail=f'template file could not be opened ({type(e).__name__})',
                user_message="That template file could not be opened just now. If it "
                             "is in a synced folder, wait for it to finish syncing "
                             "and try again.") from e
        try:
            data, _encoding = _parse_json_bytes(raw)
        except ValueError as e:
            raise TemplateLoadError(
                f"Template file is not valid JSON: {filepath}", kind='damaged',
                detail='template file is not valid JSON',
                user_message="That file is not a template this app can read. It may "
                             "be damaged or cut short. Analyse the PDF again and "
                             "save a new template.") from e
        try:
            return cls.from_dict(data)
        except (TypeError, KeyError, ValueError) as e:
            raise TemplateLoadError(
                f"Template file has missing or invalid fields: {filepath}", kind='damaged',
                detail='template ' + (str(e) if isinstance(e, TypeError) else 'has invalid fields'),
                user_message="That template file is incomplete or has been changed "
                             "by hand. Analyse the PDF again and save a new "
                             "template.") from e

    def pdf_exists(self) -> bool:
        """True when the PDF is still where this template says it is."""
        try:
            return bool(self.pdf_path) and os.path.isfile(self.pdf_path)
        except (OSError, ValueError, TypeError):
            return False

    def find_pdf(self, look_in=()) -> str:
        """Where the PDF is now: ``pdf_path`` if it is there, else a file with
        the saved file name in one of the ``look_in`` folders, else ''.

        Only the file name is used for the search, never a folder part, so a
        hand-edited template cannot point the app outside those folders.
        """
        if self.pdf_exists():
            return self.pdf_path
        name = str(self.pdf_filename or '').replace('\\', '/').rsplit('/', 1)[-1]
        if not name or name in ('.', '..') or '\x00' in name:
            return ''
        for folder in look_in:
            try:
                candidate = os.path.join(folder, name)
                if os.path.isfile(candidate):
                    return candidate
            except (OSError, ValueError, TypeError):
                continue
        return ''

    @classmethod
    def load(cls, filepath: str, look_in=()) -> 'TemplateLoadOutcome':
        """Load a template without raising, and say what was found.

        status is 'ok', 'pdf_moved' (the template is fine but its PDF is not at
        the saved path), 'missing', 'damaged' or 'unreadable'. For 'pdf_moved'
        the template is still returned, and ``pdf_path`` holds the PDF's new
        place if a file of the same name sits beside the template or in one of
        the ``look_in`` folders. The saved file is never changed.
        """
        try:
            template = cls.from_file(filepath)
        except TemplateLoadError as e:
            return TemplateLoadOutcome(None, e.kind, e.detail, e.user_message)
        try:
            beside = [os.path.dirname(os.path.abspath(filepath))]
        except (OSError, ValueError, TypeError):
            beside = []
        found = template.find_pdf(beside + list(look_in))
        if template.pdf_exists():
            return TemplateLoadOutcome(template, 'ok', '', '', found)
        return TemplateLoadOutcome(
            template, 'pdf_moved',
            'template loaded; its PDF is not at the saved path'
            + (' (found by name elsewhere)' if found else ''),
            "This template's PDF has moved or been renamed. Choose the PDF "
            "again to keep using the template.",
            found)

    def save_to_file(self, filepath: str):
        """Save to JSON file atomically to prevent corruption on crash."""
        dir_name = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(dir_name, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', dir=dir_name,
                                         suffix='.tmp', delete=False,
                                         encoding='utf-8') as tmp:
            tmp.write(self.to_json())
            tmp_path = tmp.name
        try:
            os.replace(tmp_path, filepath)
        except OSError:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise



class TemplateLoadError(ValueError):
    """A template file could not be loaded.

    ``str(error)`` keeps the wording older callers match on and includes the
    file's path, so it must not be logged. ``kind`` is 'missing', 'unreadable'
    or 'damaged'. ``user_message`` is plain words for the screen with no path;
    ``detail`` is safe for app.log (key names only, never values or paths).
    """

    def __init__(self, message: str, kind: str = 'damaged', detail: str = '',
                 user_message: str = ''):
        super().__init__(message)
        self.kind = kind
        self.detail = detail
        self.user_message = user_message


@dataclass
class TemplateLoadOutcome:
    """What TemplateConfig.load found."""
    template: Optional[TemplateConfig]
    status: str          # 'ok' | 'pdf_moved' | 'missing' | 'damaged' | 'unreadable'
    detail: str = ''     # safe for app.log
    message: str = ''    # plain words for the teacher, no path
    pdf_path: str = ''   # where the PDF is now, '' if it was not found


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _is_str_dict(value) -> bool:
    return isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items())


def _is_dict_of_dicts(value) -> bool:
    return isinstance(value, dict) and all(isinstance(v, dict) for v in value.values())


def _or_none(check):
    return lambda value: value is None or check(value)


# What each saved template key must hold. None is allowed where the class
# turns it into an empty collection (older files hold null there).
_TEMPLATE_CHECKS = {
    'template_name': _is_str,
    'pdf_filename': _is_str,
    'pdf_path': _is_str,
    'created_date': _is_str,
    'last_used': _is_str,
    'total_fields': _is_int,
    'field_types': lambda value: isinstance(value, dict),
    'mapping_file': _is_str,
    'use_auto_matching': _is_bool,
    'critical_fields': _or_none(_is_str_list),
    'field_data_types': _or_none(_is_str_dict),
    'field_type_overrides': _or_none(_is_dict_of_dicts),
    'field_excel_columns': _or_none(_is_str_dict),
    'notes': _is_str,
    'version': _is_str,
}
_TEMPLATE_REQUIRED = ('template_name', 'pdf_filename', 'pdf_path', 'created_date',
                      'last_used', 'total_fields', 'field_types', 'mapping_file')


@dataclass
class AppSettings:
    """Application settings."""
    templates_directory: str
    combed_field_padding: bool = False
    combed_field_align: str = "left"  # "left" or "right"
    school_name: str = ""
    school_year: str = ""
    last_update_check: str = ""  # ISO date (YYYY-MM-DD) of last auto update check
    # Added after v2.19. Each has a default, so older files load, and each is
    # written only once it differs from that default (see to_json).
    update_check_enabled: bool = True   # False: no automatic daily update check
    last_pdf_path: str = ""             # last form, spreadsheet and output folder used
    last_data_path: str = ""
    last_output_dir: str = ""
    school_prompt_shown: bool = False   # the first-run school prompt has been shown
    filename_pattern: str = ""          # the teacher's own PDF file names; "" is the standard names

    @property
    def school_configured(self) -> bool:
        """True if school name has been set by the user."""
        return bool(self.school_name.strip())

    @property
    def save_blocked(self) -> bool:
        """True when these settings must not be written to disk this session.

        Set by load() when the settings file exists but could not be opened
        (for example a synced folder holding a lock): what is in memory is
        only defaults, and saving would replace the teacher's real file.
        save_to_file() refuses while this is True.
        """
        return bool(getattr(self, '_save_blocked', False))

    def use_templates_directory_for_session(self, directory: str) -> None:
        """Work from ``directory`` now, but keep the saved folder on disk.

        For a saved templates folder that cannot be used today (a network
        drive that is off, a path from the teacher's other computer). The app
        reads ``templates_directory`` as usual and gets ``directory``; a later
        save still writes the folder the teacher chose, unless they pick a
        different one in the meantime.
        """
        self._session_templates = (self.templates_directory, directory)
        self.templates_directory = directory

    def to_json(self) -> str:
        """Serialize to JSON string.

        Fields added after v2.19 are left out while they hold their default,
        so a file is exactly what v2.19 wrote until a newer setting is used.
        """
        data = asdict(self)
        for name, (_check, default) in _SETTINGS_ADDED.items():
            if data[name] == default:
                del data[name]
        session = getattr(self, '_session_templates', None)
        if session and data['templates_directory'] == session[1]:
            data['templates_directory'] = session[0]
        return json.dumps(data, indent=2)

    @classmethod
    def _from_dict_keeping_valid(cls, data) -> Tuple['AppSettings', List[str]]:
        """(settings, dropped): every valid field kept, the rest defaulted.

        ``dropped`` lists the names of known fields whose value was missing
        (templates_directory only) or of the wrong kind. Unknown keys are
        ignored and are not listed: a newer version's file must load here.
        Raises TypeError if ``data`` is not a JSON object.
        """
        if not isinstance(data, dict):
            raise TypeError('settings are not a JSON object')
        kept, dropped = {}, []
        for name, (check, _default) in _SETTINGS_CHECKS.items():
            if name not in data:
                continue
            if check(data[name]):
                kept[name] = data[name]
            else:
                dropped.append(name)
        if 'templates_directory' not in kept:
            if 'templates_directory' not in dropped:
                dropped.append('templates_directory')
            kept['templates_directory'] = cls.get_defaults().templates_directory
        return cls(**kept), sorted(dropped)

    @classmethod
    def from_json(cls, json_str: str) -> 'AppSettings':
        """Deserialize from JSON string.

        Handles missing keys gracefully so that older settings files
        (saved before new fields were added) still load without error.
        An optional field holding the wrong kind of value (null, a number
        where text belongs) takes its default. Raises TypeError when the text
        is not a JSON object or has no usable templates_directory.
        """
        data = json.loads(json_str)
        settings, dropped = cls._from_dict_keeping_valid(data)
        if 'templates_directory' in dropped:
            raise TypeError('settings have no usable templates_directory')
        return settings

    @classmethod
    def from_file(cls, filepath: str) -> 'AppSettings':
        """Load from JSON file; defaults if it is missing or unusable.

        Kept for existing callers. It changes nothing on disk and cannot say
        why defaults came back; the app's start-up uses load() instead.
        """
        try:
            data, _encoding = _parse_json_bytes(_read_bytes(filepath))
            settings, dropped = cls._from_dict_keeping_valid(data)
        except (OSError, ValueError, TypeError, KeyError):
            return cls.get_defaults()
        if 'templates_directory' in dropped:
            return cls.get_defaults()
        return settings

    @classmethod
    def load(cls, filepath: str) -> 'LoadOutcome':
        """Load settings for start-up. Never raises, never loses a good file.

        status 'ok'         the file loaded as written.
        status 'missing'    no file yet (first run): defaults.
        status 'repaired'   the file is damaged. Every valid field is kept and
                            the rest take their defaults; the original bytes
                            are copied to ``<file>.bad`` first (``bad_copy``).
                            The damaged file itself is left in place.
        status 'unreadable' the file exists but could not be opened right now.
                            Defaults for this session; nothing is copied,
                            renamed or written, and the returned settings
                            refuse to save (``may_save`` is False).
        """
        try:
            raw = _read_bytes(filepath)
        except FileNotFoundError:
            return LoadOutcome(cls.get_defaults(), 'missing')
        except OSError as e:
            settings = cls.get_defaults()
            settings._save_blocked = True
            return LoadOutcome(
                settings, 'unreadable',
                f'settings file could not be opened ({type(e).__name__}); '
                'using defaults and not saving this session')

        dropped: List[str] = []
        try:
            data, encoding = _parse_json_bytes(raw)
            settings, dropped = cls._from_dict_keeping_valid(data)
        except (ValueError, TypeError) as e:
            settings = cls.get_defaults()
            reason = ('settings file is empty' if not raw.strip()
                      else 'settings file is not a JSON object' if isinstance(e, TypeError)
                      else 'settings file is not valid JSON')
        else:
            if not dropped and encoding in ('utf-8', 'utf-8-sig'):
                return LoadOutcome(settings, 'ok')
            parts = []
            if encoding not in ('utf-8', 'utf-8-sig'):
                parts.append(f'settings file was saved as {encoding}')
            if dropped:
                parts.append('unusable values dropped: ' + ', '.join(dropped))
            reason = '; '.join(parts)

        bad_copy = _keep_bad_copy(filepath, raw)
        if bad_copy:
            reason += '; original kept as ' + os.path.basename(bad_copy)
        else:
            # No safe copy, so nothing may save over the only one there is.
            settings._save_blocked = True
            reason += '; a copy could not be kept, so settings are not saved this session'
        return LoadOutcome(settings, 'repaired', reason, bad_copy, dropped)

    def save_to_file(self, filepath: str) -> bool:
        """Save to JSON file atomically to prevent corruption on crash.

        Returns True when the file was written, False when saving is blocked
        for this session (see save_blocked): nothing is written then.
        """
        if self.save_blocked:
            return False
        dir_name = os.path.dirname(os.path.abspath(filepath))
        os.makedirs(dir_name, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', dir=dir_name,
                                         suffix='.tmp', delete=False,
                                         encoding='utf-8') as tmp:
            tmp.write(self.to_json())
            tmp_path = tmp.name
        try:
            os.replace(tmp_path, filepath)
        except OSError:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
        return True

    @classmethod
    def get_defaults(cls) -> 'AppSettings':
        """Get default settings."""
        import os
        default_dir = os.path.expanduser("~/Documents/BulkPDFGenerator/templates")
        return cls(templates_directory=default_dir)


@dataclass
class LoadOutcome:
    """What AppSettings.load found."""
    settings: AppSettings
    status: str               # 'ok' | 'missing' | 'repaired' | 'unreadable'
    detail: str = ''          # safe for app.log: field names only, no values or paths
    bad_copy: str = ''        # full path of the .bad copy, '' if none was made
    dropped: List[str] = None  # names of the fields that took their defaults

    def __post_init__(self):
        if self.dropped is None:
            self.dropped = []

    @property
    def may_save(self) -> bool:
        """False when settings must not be written this session."""
        return not self.settings.save_blocked


# Fields added after v2.19: name -> (check, default). to_json leaves each out
# while it holds its default.
_SETTINGS_ADDED = {
    'update_check_enabled': (_is_bool, True),
    'last_pdf_path': (_is_str, ''),
    'last_data_path': (_is_str, ''),
    'last_output_dir': (_is_str, ''),
    'school_prompt_shown': (_is_bool, False),
    'filename_pattern': (_is_str, ''),
}
# Every saved settings key: name -> (check, default). The default is unused
# for the v2.19 keys (the dataclass supplies it); it is there for one shape.
_SETTINGS_CHECKS = {
    'templates_directory': (_is_folder_text, None),
    'combed_field_padding': (_is_bool, False),
    'combed_field_align': (lambda value: value in ('left', 'right'), 'left'),
    'school_name': (_is_str, ''),
    'school_year': (_is_str, ''),
    'last_update_check': (_is_str, ''),
    **_SETTINGS_ADDED,
}
