import os
import re
import shutil
import stat
import sys
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import userdirs
from .models import Issue, Severity

_BOM = b"\xef\xbb\xbf"
# Sums to 1.0 s: D-05 asks for a retry window of about one second
_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.3, 0.35)


@dataclass(frozen=True)
class SourceText:
    text: str  # BOM removed, newlines untranslated
    bom: bool
    eol: str
    mixed_eol: bool
    issues: tuple[Issue, ...] = ()


def decode_source(data: bytes, name: str) -> SourceText | Issue:
    """Decode bytes as strict UTF-8, remembering the BOM and dominant line ending."""
    bom = data.startswith(_BOM)
    if bom:
        data = data[len(_BOM):]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        return Issue(
            Severity.ERROR,
            "fs.bad_encoding",
            f"Could not read {name}: not valid UTF-8 (byte {e.start})",
        )

    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    # Ties and files without line endings default to LF, KiCad's native output
    eol = "\r\n" if crlf > lf else "\n"
    mixed = (crlf > 0 and lf > 0) or cr > 0
    issues = ()
    if mixed:
        kinds = [
            label for label, count in (("CRLF", crlf), ("LF", lf), ("CR", cr)) if count
        ]
        if kinds == ["CR"]:
            detail = "has bare CR line endings"
        else:
            listed = kinds[0] if len(kinds) == 1 else ", ".join(kinds[:-1]) + " and " + kinds[-1]
            detail = f"has mixed line endings ({listed})"
        issues = (Issue(
            Severity.WARNING,
            "fs.mixed_eol",
            f"{name} {detail}; they are kept as they are",
        ),)
    return SourceText(text, bom, eol, mixed, issues)


def read_source(path: Path) -> SourceText | Issue:
    """Read a KiCad file as bytes and decode it."""
    try:
        data = path.read_bytes()
    except OSError as e:
        return Issue(
            Severity.ERROR,
            "fs.read_failed",
            f"Could not read {path.name}: {e.strerror or e}",
        )
    return decode_source(data, path.name)


def encode_source(text: str, bom: bool) -> bytes:
    """Encode text as UTF-8, restoring the BOM when the source had one."""
    data = text.encode("utf-8")
    return _BOM + data if bom else data


def atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    retry_delays: tuple[float, ...] = _RETRY_DELAYS,
    sleep: Callable[[float], None] = time.sleep,
) -> Issue | None:
    """Replace path with data via a same-directory temp file; return an Issue on failure."""
    # A folder can never be replaced by a file; say so before any temp file or retry
    if path.is_dir():
        return Issue(
            Severity.ERROR,
            "fs.not_a_file",
            f"Could not write {path.name}: it is a folder, not a file",
        )
    # A read-only target never becomes writable by waiting, so fail before any retry
    if path.exists() and not os.access(path, os.W_OK):
        return Issue(
            Severity.ERROR,
            "fs.read_only",
            f"Could not write {path.name}: file is read-only",
        )
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    created = False
    try:
        # Exclusive create; not an auto-deleting temp file, which cannot be renamed over a target on Windows
        with open(tmp, "xb") as f:
            created = True
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        # A PermissionError here is a lock held by another process (antivirus, KiCad); retry briefly
        for delay in retry_delays:
            try:
                os.replace(tmp, path)
                return None
            except PermissionError:
                sleep(delay)
        try:
            os.replace(tmp, path)
            return None
        except PermissionError:
            # The target may have turned read-only while we waited; that is not a lock
            if path.exists() and not os.access(path, os.W_OK):
                return Issue(
                    Severity.ERROR,
                    "fs.read_only",
                    f"Could not write {path.name}: file is read-only",
                )
            return Issue(
                Severity.ERROR,
                "fs.locked",
                f"Could not write {path.name}: file is in use",
            )
    except OSError as e:
        return Issue(
            Severity.ERROR,
            "fs.write_failed",
            f"Could not write {path.name}: {e.strerror or e}",
        )
    finally:
        if created:
            try:
                tmp.unlink()
            except OSError:
                pass  # already replaced, or unremovable


def atomic_write_text(
    path: Path,
    text: str,
    *,
    bom: bool = False,
    retry_delays: tuple[float, ...] = _RETRY_DELAYS,
    sleep: Callable[[float], None] = time.sleep,
) -> Issue | None:
    """Encode text with encode_source and write it atomically."""
    try:
        data = encode_source(text, bom)
    except UnicodeEncodeError as e:
        return Issue(
            Severity.ERROR,
            "fs.bad_encoding",
            f"Could not write {path.name}: text is not encodable as UTF-8 ({e.reason})",
        )
    return atomic_write_bytes(path, data, retry_delays=retry_delays, sleep=sleep)


def backup_file(
    path: Path, backup_dir: Path, *, number: int | None = None
) -> Path | Issue:
    """Copy path to backup_dir as <name>_backup_<N>, the scheme the Restore dialog lists.

    N is the highest existing number plus one, or starts at number when given
    (so two tables can share one backup number); a taken name moves on to the next.
    """
    pattern = re.compile(re.escape(path.name) + r"_backup_(\d+)$")
    try:
        backup_dir.mkdir(parents=True, exist_ok=True)
        if number is None:
            max_num = 0
            for name in os.listdir(backup_dir):
                m = pattern.match(name)
                if m:
                    max_num = max(max_num, int(m.group(1)))
            number = max_num + 1
        with open(path, "rb") as src:
            while True:
                # Exclusive create so a concurrent backup never overwrites another one
                try:
                    dst_file = open(backup_dir / f"{path.name}_backup_{number}", "xb")
                except FileExistsError:
                    number += 1
                    continue
                break
            backup_path = backup_dir / f"{path.name}_backup_{number}"
            try:
                with dst_file:
                    shutil.copyfileobj(src, dst_file)
            except OSError:
                # Never leave a truncated backup that the Restore dialog would offer
                backup_path.unlink(missing_ok=True)
                raise
        # The bytes are already complete; metadata is best-effort so a backup is never reported failed
        try:
            shutil.copystat(path, backup_path)
        except OSError:
            pass
        # copystat copies the read-only flag; keep backups deletable on Windows
        try:
            os.chmod(backup_path, stat.S_IREAD | stat.S_IWRITE)
        except OSError:
            pass
        return backup_path
    except OSError as e:
        return Issue(
            Severity.ERROR,
            "fs.backup_failed",
            f"Could not back up {path.name}: {e.strerror or e}",
        )


def prune_backups(backup_dir: Path, name: str, keep: int) -> list[Issue]:
    """Delete all but the newest `keep` numbered backups of name; failures only warn."""
    pattern = re.compile(re.escape(name) + r"_backup_(\d+)$")
    try:
        numbered = [
            (int(m.group(1)), backup_dir / entry)
            for entry in os.listdir(backup_dir)
            if (m := pattern.match(entry))
        ]
    except OSError:
        return []
    numbered.sort(key=lambda item: item[0], reverse=True)
    issues = []
    for _, path in numbered[keep:]:
        try:
            try:
                path.unlink()
            except PermissionError:
                # A read-only old backup (Windows) cannot be deleted until the bit is cleared
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
                path.unlink()
        except OSError as e:
            issues.append(Issue(
                Severity.WARNING,
                "config.prune_failed",
                f"Could not remove old backup {path.name}: {e.strerror or e}",
            ))
    return issues


def default_backup_dir(
    *,
    platform: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> Path:
    """Per-user backup folder outside the repo; never created here and never imports Qt.

    While the scratch switch is set (D-35) it is the scratch folder's backups, whatever the platform.
    """
    scratch = userdirs.backup_base()
    if scratch is not None:
        return scratch
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    if platform == "win32":
        base = Path(environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "KiCadExtLibManager" / "backups"


def normalize_eol(text: str, eol: str) -> str:
    """Convert every line ending in text to eol (the target file's dominant style)."""
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", eol)


def _clear_read_only(func, path, _exc):
    """rmtree error handler: clear the read-only bit (git objects) and try the same call once more."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _is_link(path: Path) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


def remove_tree(
    folder: Path,
    *,
    inside: Path,
    retry_delays: tuple[float, ...] = _RETRY_DELAYS,
    sleep: Callable[[float], None] = time.sleep,
) -> Issue | None:
    """Delete folder and everything in it, but only when it lies below inside; an Issue on any refusal or failure.

    folder must resolve to a place strictly inside inside (not inside itself). A link or junction is never
    deleted or followed. Read-only files (git objects on Windows) are made writable, and a PermissionError
    (another program holds a file) is retried after each of retry_delays. A missing folder is success.
    """
    folder = Path(folder)
    if _is_link(folder):
        return Issue(
            Severity.ERROR,
            "fs.remove_link",
            f"Could not delete {folder.name}: it is a shortcut to another folder, so it was left alone.",
        )
    try:
        resolved, boundary = folder.resolve(), Path(inside).resolve()
    except (OSError, RuntimeError) as e:
        return Issue(Severity.ERROR, "fs.remove_failed", f"Could not delete {folder.name}: {getattr(e, 'strerror', None) or e}")
    if boundary not in resolved.parents:
        return Issue(
            Severity.ERROR,
            "fs.remove_outside",
            f"Could not delete {folder.name}: it is not inside {Path(inside).name}, so it was left alone.",
        )
    last: OSError | None = None
    for delay in (*retry_delays, None):
        if not folder.exists() and not _is_link(folder):
            return None
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(folder, onexc=_clear_read_only)
            else:
                shutil.rmtree(folder, onerror=_clear_read_only)
            return None
        except FileNotFoundError:
            return None
        except OSError as e:
            last = e
            if delay is not None:
                sleep(delay)
    reason = (last and last.strerror) or last
    return Issue(Severity.ERROR, "fs.remove_failed", f"Could not delete {folder.name}: {reason}")
