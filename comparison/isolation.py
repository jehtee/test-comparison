"""Fail-closed subject filesystem boundary; never wrap the trusted Hermes host.

Workspace(root, start, editable) uses root as an external artifact parent and
creates a fresh .path. Stop ALL actor processes before hashes()/collect(). Only
plan.json (P) or ledger.py (C) is editable. Collection requires a new external
destination and returns its Path, retaining the protected starting snapshot.

sandbox_command returns argv, not a launcher. Callers MUST set cwd=workspace.path,
use a scrubbed environment (HOME/TMPDIR inside workspace), close_fds=True, provide
only deliberate stdio pipes, and enforce process-tree/resource limits. Explicit
readonly paths must contain only public runtime/worker material, never secrets.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile


class TestFault(RuntimeError):
    """Isolation/infrastructure failed; never attribute this to model quality."""
    classification = "test_fault"


_REPO = Path(__file__).resolve().parent.parent
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIRECTORY = getattr(os, "O_DIRECTORY", 0)


def _inside(path, parent):
    return path == parent or parent in path.parents


def _external(path):
    path = Path(path).expanduser().absolute()
    if ".." in path.parts:
        raise TestFault("parent traversal is forbidden")
    for item in (path, *path.parents):
        if item.is_symlink():
            raise TestFault("symlink in external path: " + str(item))
    if _inside(path, _REPO) or any((p / ".git").exists() for p in (path, *path.parents)):
        raise TestFault("workspace/collection must be outside repositories")
    return path


def _relative(value):
    value = os.fspath(value)
    path = Path(value)
    if not value or path.is_absolute() or any(p in ("", ".", "..") for p in value.split("/")):
        raise TestFault("expected a normalized relative file path")
    if "\x00" in value:
        raise TestFault("NUL in path")
    return path.as_posix()


def _read_at(root, relative):
    """Open every component relative to directory fds, never follow a symlink."""
    parts = _relative(relative).split("/")
    fd = os.open(root, os.O_RDONLY | _DIRECTORY | _NOFOLLOW)
    try:
        for part in parts[:-1]:
            next_fd = os.open(part, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        file_fd = os.open(parts[-1], os.O_RDONLY | _NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file_fd, "rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise TestFault("nonregular or hardlinked file: " + relative)
            data = handle.read()
            after = os.fstat(handle.fileno())
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise TestFault("file changed during read: " + relative)
            return data, stat.S_IMODE(after.st_mode)
    finally:
        os.close(fd)


def _tree(root):
    if root.is_symlink() or not root.is_dir():
        raise TestFault("workspace/snapshot is not a real directory")
    result = {}
    try:
        def failed(error):
            raise error
        for directory, dirs, files in os.walk(root, followlinks=False, onerror=failed):
            for name in dirs:
                entry = Path(directory) / name
                if entry.is_symlink() or not entry.is_dir():
                    raise TestFault("symlink/non-directory in tree: " + str(entry))
            for name in files:
                relative = (Path(directory) / name).relative_to(root).as_posix()
                result[relative] = _read_at(root, relative)
    except OSError as exc:
        raise TestFault("unsafe or unreadable tree: " + str(exc)) from exc
    return result


def _digest(files):
    return {name: hashlib.sha256(data).hexdigest() for name, (data, _) in sorted(files.items())}


def _json_object(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result
    def nonfinite(value):
        raise ValueError("nonfinite JSON number: " + value)
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("nonfinite JSON number: " + value)
        return number
    value = json.loads(text, object_pairs_hook=pairs, parse_constant=nonfinite,
                       parse_float=finite_float)
    if not isinstance(value, dict):
        raise ValueError("plan.json must contain one JSON object")
    return value


class Workspace:
    def __init__(self, root, start, editable):
        if not _NOFOLLOW or not _DIRECTORY:
            raise TestFault("platform lacks no-follow directory/file opening")
        self.editable = frozenset(_relative(p) for p in editable)
        if self.editable not in (frozenset({"plan.json"}), frozenset({"ledger.py"})):
            raise TestFault("editable must be exactly ['plan.json'] or ['ledger.py']")
        self.planning = "plan.json" in self.editable
        self.root = _external(root)
        self.start = Path(start).expanduser().absolute()
        if any(p.is_symlink() for p in (self.start, *self.start.parents)):
            raise TestFault("symlink in snapshot path")
        original = _tree(self.start)
        if self.planning and "plan.json" in original:
            raise TestFault("P snapshot must not contain plan.json")
        if not self.planning and "ledger.py" not in original:
            raise TestFault("C snapshot is missing ledger.py")
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = Path(tempfile.mkdtemp(prefix="workspace-", dir=self.root))
        try:
            for name, (data, _) in original.items():
                target = self.path / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o600 if name in self.editable else 0o400)
            self.initial_hashes = _digest(original)
            self._protected = {n: h for n, h in self.initial_hashes.items() if n not in self.editable}
            self._protected_modes = {n: 0o400 for n in self._protected}
            if _digest(_tree(self.start)) != self.initial_hashes:
                raise TestFault("snapshot changed while copying")
            self.hashes()
        except BaseException:
            shutil.rmtree(self.path)
            raise

    def _checked(self):
        files = _tree(self.path)
        hashes = _digest(files)
        for name, expected in self._protected.items():
            if hashes.get(name) != expected or files[name][1] != self._protected_modes[name]:
                raise TestFault("protected input changed: " + name)
        if self.planning:
            for name, (data, mode) in files.items():
                if name not in self.initial_hashes and name not in self.editable:
                    raise TestFault("undeclared P output: " + name)
                if mode & 0o111:
                    raise TestFault("executable P file: " + name)
                if name == "plan.json":
                    try:
                        _json_object(data.decode("utf-8"))
                    except (ValueError, UnicodeError) as exc:
                        raise TestFault("P output is not declarative JSON: " + str(exc)) from exc
        return files

    def hashes(self):
        """Return {relative_path: sha256}; fail if protected inputs changed."""
        return _digest(self._checked())

    def read(self, relative):
        relative = _relative(relative)
        self._checked()
        try:
            return _read_at(self.path, relative)[0].decode("utf-8")
        except OSError as exc:
            raise TestFault("unsafe/unreadable workspace path: " + relative) from exc

    def write(self, relative, text):
        relative = _relative(relative)
        if relative not in self.editable:
            raise TestFault("path is protected/not editable: " + relative)
        if not isinstance(text, str):
            raise TypeError("workspace writes require text")
        if self.planning:
            _json_object(text)
        self._checked()
        fd = os.open(self.path, os.O_RDONLY | _DIRECTORY | _NOFOLLOW)
        try:
            # Editable paths are root-level; O_EXCL also rejects dangling links.
            try:
                entry = os.stat(relative, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                entry = None
            if entry is not None and (not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1):
                raise TestFault("unsafe editable path: " + relative)
            flags = os.O_WRONLY | _NOFOLLOW | os.O_NONBLOCK
            flags |= os.O_EXCL | os.O_CREAT if entry is None else 0
            file_fd = os.open(relative, flags, 0o600, dir_fd=fd)
            with os.fdopen(file_fd, "wb") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise TestFault("unsafe editable inode")
                os.ftruncate(handle.fileno(), 0)
                os.fchmod(handle.fileno(), 0o600)
                handle.write(text.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise TestFault("workspace write failed: " + str(exc)) from exc
        finally:
            os.close(fd)
        self._checked()

    def collect(self, destination):
        """Copy verified snapshot plus declared output into a NEW trusted directory."""
        files = self._checked()
        destination = _external(destination)
        if _inside(destination, self.path) or _inside(self.path, destination):
            raise TestFault("collection must be separate from workspace")
        if destination.exists():
            raise TestFault("collection destination must be new")
        selected = {n: v for n, v in files.items() if n in self.initial_hashes or n in self.editable}
        try:
            destination.mkdir(parents=True, exist_ok=False)
            for name, (data, _) in selected.items():
                target = destination / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                target.chmod(0o600)
            if _digest(_tree(destination)) != _digest(selected) or self._checked() != files:
                raise TestFault("collection changed during copy")
        except OSError as exc:
            raise TestFault("collection failed: " + str(exc)) from exc
        return destination


def _rule(kind, path):
    value = str(path)
    if any(ord(c) < 32 for c in value):
        raise TestFault("control character in sandbox path")
    return "(" + kind + " " + json.dumps(value, ensure_ascii=False) + ")"


def sandbox_command(command, workspace, readonly=()):
    """Return sandbox-exec argv after a real allow/deny preflight, or TestFault.

    readonly grants recursive reads/exec for directories, exact access for files.
    Non-system interpreters and their stdlib must be explicitly listed. This
    intentionally does not auto-grant sys.prefix, HOME, /tmp, or the repository.
    """
    if not isinstance(workspace, Workspace):
        raise TypeError("workspace must be a Workspace")
    if workspace.planning:
        raise TestFault("P is declarative-only; subprocess execution is forbidden")
    if isinstance(command, (str, bytes)) or not command:
        raise TestFault("command must be a nonempty argv sequence")
    command = [os.fspath(arg) for arg in command]
    if any("\x00" in arg for arg in command):
        raise TestFault("NUL in command")
    executable = Path("/usr/bin/sandbox-exec")
    if sys.platform != "darwin" or not executable.is_file() or not os.access(executable, os.X_OK):
        raise TestFault("macOS sandbox-exec is unavailable; refusing unsandboxed execution")
    workspace.hashes()
    runtime = [Path(p) for p in (
        "/System/Library", "/usr/lib", "/usr/bin", "/usr/sbin", "/usr/share", "/bin", "/sbin",
        "/System/Volumes/Preboot/Cryptexes/OS/System/Library",
        "/System/Volumes/Preboot/Cryptexes/OS/usr/lib", "/private/var/db/dyld")]
    allowed = [_rule("subpath", p) for p in runtime]
    allowed.append(_rule("subpath", workspace.path))
    extras = []
    extra_paths = []
    for item in readonly:
        raw = Path(item).expanduser().absolute()
        if ".." in raw.parts or any(p.is_symlink() for p in (raw, *raw.parents)):
            raise TestFault("readonly paths must not contain traversal/symlinks")
        try:
            path = raw.resolve(strict=True)
        except OSError as exc:
            raise TestFault("readonly material is unavailable: " + str(raw)) from exc
        # Explicit public files only: broad ancestors would expose trusted data.
        for hidden in (_REPO, workspace.start, workspace.root):
            if _inside(path, hidden) or _inside(hidden, path):
                raise TestFault("readonly overlaps repository/trusted artifacts: " + str(raw))
        if any((p / ".git").exists() for p in (path, *path.parents)):
            raise TestFault("readonly material must be outside repositories")
        if not path.is_file() and not path.is_dir():
            raise TestFault("readonly path is not a file/directory")
        extras.append(_rule("subpath" if path.is_dir() else "literal", path))
        extra_paths.append(path)
    ancestors = {parent for path in runtime + extra_paths + [workspace.path] for parent in path.parents}
    metadata = " ".join(_rule("literal", p) for p in sorted(ancestors))
    reads = allowed + extras + [_rule("literal", Path(p)) for p in (
        "/", "/dev/null", "/dev/zero", "/dev/random", "/dev/urandom")]
    profile = ["(version 1)", "(deny default)", "(deny network*)",
               "(allow process-fork)", "(allow sysctl-read)",
               "(allow process-info* (target same-sandbox))",
               "(allow signal (target same-sandbox))",
               "(allow file-read* " + " ".join(reads) + ")",
               "(allow file-read-metadata " + metadata + ")",
               "(allow process-exec " + " ".join(allowed + extras) + ")",
               "(allow file-write* " + _rule("subpath", workspace.path) +
               " " + _rule("literal", Path("/dev/null")) + ")"]
    for name in workspace._protected:
        profile.append("(deny file-write* " + _rule("literal", workspace.path / name) + ")")
    for path in (_REPO, workspace.start):
        profile.append("(deny file-read* process-exec " + _rule("subpath", path) + ")")
    argv = [str(executable), "-p", "\n".join(profile)]
    _sandbox_probe(argv, workspace)
    return argv + command


def _sandbox_probe(argv, workspace):
    """Exercise actual system enforcement, not merely profile construction."""
    import socket
    outside = inside = None
    try:
        with tempfile.NamedTemporaryFile(prefix="sandbox-canary-", dir=workspace.root) as canary:
            outside = Path(canary.name)
            canary.write(b"private canary\n")
            canary.flush()
            inside = workspace.path / (".sandbox-probe-" + os.urandom(12).hex())
            with socket.socket() as listener:
                for port in range(18080, 18090):
                    try:
                        listener.bind(("127.0.0.1", port))
                        break
                    except OSError:
                        continue
                else:
                    raise TestFault("no permitted loopback port available for isolation proof")
                listener.listen(4)
                # Prove the listener is reachable before attributing a failed
                # sandboxed connection to enforcement rather than host policy.
                baseline = subprocess.run(
                    ["/usr/bin/nc", "-z", "-G", "1", "127.0.0.1",
                     str(listener.getsockname()[1])],
                    cwd=workspace.path, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    close_fds=True, timeout=10,
                    env={"PATH": "/usr/bin:/bin", "HOME": str(workspace.path),
                         "TMPDIR": str(workspace.path), "LC_ALL": "C"})
                if baseline.returncode != 0:
                    detail = baseline.stderr.decode("utf-8", "replace")[-1500:]
                    raise TestFault("cannot prove network isolation: unsandboxed baseline failed "
                                    f"({baseline.returncode}): {detail}")
                # read/overwrite outside must fail; workspace write must succeed;
                # a live local TCP listener must be unreachable from the child.
                script = ('if (IFS= read -r x < "$1") 2>/dev/null; then exit 71; fi; '
                          'if (: > "$1") 2>/dev/null; then exit 72; fi; '
                          ': > "$2" || exit 73; '
                          '/usr/bin/nc -z -G 1 127.0.0.1 "$3" >/dev/null 2>&1; '
                          'case $? in 1) exit 0;; *) exit 74;; esac')
                result = subprocess.run(argv + ["/bin/sh", "-c", script, "probe",
                                               str(outside), str(inside),
                                               str(listener.getsockname()[1])],
                                        cwd=workspace.path, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        close_fds=True, timeout=10,
                                        env={"PATH": "/usr/bin:/bin", "HOME": str(workspace.path),
                                             "TMPDIR": str(workspace.path), "LC_ALL": "C"})
            if result.returncode or not inside.is_file() or outside.read_bytes() != b"private canary\n":
                detail = result.stderr.decode("utf-8", "replace")[-1500:]
                raise TestFault(f"sandbox enforcement preflight failed ({result.returncode}): {detail}")
    except (OSError, subprocess.SubprocessError) as exc:
        raise TestFault("sandbox preflight unavailable: " + str(exc)) from exc
    finally:
        if inside is not None:
            inside.unlink(missing_ok=True)
