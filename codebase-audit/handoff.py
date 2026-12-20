"""Explicit transfer of receipted audit outputs between runs in one documentation root."""

from contextlib import contextmanager
import errno
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess
import tempfile
from urllib.parse import quote, unquote


ENTRIES = {"Dashboard.md", "Findings.md", "Report.md"}
MARKDOWN = {".md", ".mdx", ".markdown"}
RUN_ID = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*\Z")


def digest(data):
    return sha256(data).hexdigest()


def regular_path(root, relative):
    """Resolve an owned path lexically; never follow an aliased output or ancestor."""
    path = PurePosixPath(relative)
    if (not relative or path.as_posix() != relative or path.is_absolute() or
            PureWindowsPath(relative).drive or "\\" in relative or
            any(part.casefold() in {".", "..", ".git"} for part in path.parts) or relative == "." or root.is_symlink()):
        raise ValueError(f"unsafe audit path: {relative}")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"symlink in audit path: {current}")
    return current


def read_json(path):
    if path.is_symlink():
        raise ValueError(f"unexpected symlink: {path}")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=True, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def control_file(store, state, suffix):
    root = state["AuditSnapshot"]["docs_root"]
    if root not in {"doc", "docs"} or state["AuditSnapshot"]["audit_output_root"] != f"{root}/audit":
        raise ValueError("invalid audit documentation root")
    return store.path.parent.parent / f".outputs-{root}.{suffix}"


def output_lock(store, state):
    return file_lock(control_file(store, state, "lock"))


def state_lock(store):
    # Lock a stable sibling, since atomic publication replaces state.json itself.
    return file_lock(store.path.parent / ".state.lock")


def registry_lock(store):
    directory = store.path.parent.parent
    directory.mkdir(parents=True, exist_ok=True)
    return file_lock(directory / ".runs.lock")


def check_run_reservation(store, run, docs):
    for name in ("doc", "docs"):
        owner = read_json(store.path.parent.parent / f".outputs-{name}.json")
        if owner.get("pending") == run:
            raise ValueError(f"finish the pending {name}/audit handoff before initializing {run}")
        if owner.get("owner") == run and name != docs:
            raise ValueError(f"run {run} is reserved for {name}/audit")


@contextmanager
def file_lock(path):
    """Portable, process-scoped lock. The kernel releases it when the holder exits."""
    if path.is_symlink():
        raise ValueError("invalid audit lock")
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0, os.SEEK_END)
            if not lock.tell():
                lock.write(b"\0")
                lock.flush()
            lock.seek(0)
        try:
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno != (errno.EACCES if os.name == "nt" else errno.EWOULDBLOCK):
                raise
            raise BlockingIOError(errno.EAGAIN, "audit lock busy, retry after the current operation", path) from error
        yield


def render_basis(store, state):
    owner = read_json(control_file(store, state, "json"))
    if (store.path.parent / "handoff.json").exists():
        raise ValueError("this run has begun archival; resume its handoff instead of rendering")
    if owner.get("pending"):
        raise ValueError(f"resume the pending handoff to {owner['pending']} before rendering")
    if owner and owner["owner"] != state["RunId"]:
        raise ValueError(f"audit root belongs to {owner['owner']}; use its explicit handoff")
    return owner


# Preserve Markdown spelling outside the destination. Recognize inline destinations,
# reference definitions, and quoted HTML href/src. Skip examples in fenced code.
# An escape consumes both characters. Excluding backslashes from ordinary text
# keeps a failed label match from repeatedly reinterpreting escaped characters.
LABEL_CHAR = r"(?:\\.|[^\]\\\n])"
LINK_START = re.compile(
    rf"!?\[{LABEL_CHAR}*\]\(\s*|^ {{0,3}}\[{LABEL_CHAR}+\]:[ \t]*"
    r"""|\b(?:href|src)\s*=\s*(?P<html>["'])""",
    re.I,
)


def markdown_links(line):
    position = 0
    while match := LINK_START.search(line, position):
        start = match.end()
        if line[:match.start()].count("`") % 2:
            position = start
            continue
        closer = match["html"]
        if not closer and line[start:start + 1] == "<":
            start += 1
            closer = ">"
        end = start
        depth = 0
        while end < len(line):
            char = line[end]
            if char == "\\" and end + 1 < len(line):
                end += 2
                continue
            if closer:
                if char == closer:
                    break
            elif char.isspace() or (char == ")" and depth == 0):
                break
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            end += 1
        if end > start and (not closer or end < len(line)):
            yield start, end
        position = max(end, start + 1)


def rewrite_links(data, change):
    lines = data.decode("utf-8").splitlines(keepends=True)
    fence = None
    for n, line in enumerate(lines):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1][0] == fence[0] and len(marker[1]) >= len(fence):
                fence = None
            continue
        if not fence:
            for start, end in reversed(list(markdown_links(line))):
                replacement = change(line[start:end], n + 1)
                if replacement is not None:
                    line = line[:start] + replacement + line[end:]
            lines[n] = line
    return "".join(lines).encode("utf-8")


def link_target(repo, source, href):
    raw, *tail = re.split(r"(?=[?#])", href, maxsplit=1)
    if not raw or re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:|//", raw):
        return None, ""
    path = unquote(re.sub(r"\\([() ])", r"\1", raw))
    target = repo / path.lstrip("/") if path.startswith("/") else source.parent / path
    return Path(os.path.normpath(target)), "".join(tail)


def owned_names(state):
    tasks = set(state["Tasks"])
    if not all(RUN_ID.fullmatch(t) for t in tasks):
        raise ValueError("invalid Task ID in audit state")
    return ENTRIES | {f"{directory}/{task}.md" for task in tasks for directory in ("tasks", "results")}


def archive_contents(repo, audit_root, archive, original, extra):
    """Rebase outside links; copy only selected or linked evidence inside this audit root."""
    sources = dict(original)
    pending = list(original)
    for name in extra:
        path = regular_path(audit_root, name)
        if path.relative_to(audit_root).parts[0] == "archive" or not path.is_file():
            raise ValueError(f"invalid evidence attachment: {name}")
        if name not in sources:
            sources[name] = path.read_bytes()
            pending.append(name)
    archived = {}
    while pending:
        name = pending.pop()
        source = regular_path(audit_root, name)

        def relocate(href, line):
            target, tail = link_target(repo, source, href)
            if target is None:
                return None
            if not target.is_relative_to(repo) or any(p.casefold() == ".git" for p in target.relative_to(repo).parts):
                raise ValueError(f"local link outside repository: {name}:{line}")
            if target == audit_root:
                target = archive
            elif target.is_relative_to(audit_root):
                relative = target.relative_to(audit_root).as_posix()
                regular_path(audit_root, relative)
                if relative in {"tasks", "results"} and any(p.startswith(relative + "/") for p in original):
                    return quote(os.path.relpath(archive / relative, (archive / name).parent).replace(os.sep, "/"),
                                 safe="/._~-") + tail
                if not target.is_relative_to(audit_root / "archive") and (relative in sources or target.is_file()):
                    if relative not in sources:
                        sources[relative] = target.read_bytes()
                        pending.append(relative)
                    moved_target, _ = link_target(repo, archive / name, href)
                    if moved_target != archive / relative:
                        return quote(os.path.relpath(archive / relative, (archive / name).parent).replace(os.sep, "/"),
                                     safe="/._~-") + tail
                    return None
            if target != archive and not target.exists():
                raise ValueError(f"missing link target in {name}:{line}: {href}")
            relative = os.path.relpath(target, (archive / name).parent).replace(os.sep, "/")
            return quote(relative, safe="/._~-") + tail

        archived[name] = rewrite_links(sources[name], relocate) if source.suffix.lower() in MARKDOWN else sources[name]
    return sources, archived


def structured_attachments(state):
    prefix = state["AuditSnapshot"]["audit_output_root"] + "/"
    attachments = set()
    for finding in state["Findings"].values():
        for record in (finding, finding.get("resolution", {})):
            for item in record.get("evidence_paths_lines", []):
                if isinstance(item, str):
                    candidates = [item.strip().rsplit(":", 1)[0]]
                elif isinstance(item, dict):
                    candidates = [item.get("path"), item.get("artifact")]
                else:
                    candidates = []
                for candidate in candidates:
                    if isinstance(candidate, str):
                        candidate = Path(candidate).as_posix()
                    if isinstance(candidate, str) and candidate.startswith(prefix):
                        name = candidate[len(prefix):]
                        if not name.startswith("archive/"):
                            attachments.add(name)
    return attachments


def inbound_links(repo, audit_root, archived, owned):
    """Search project Markdown, including historical and specialist docs, without editing any source."""
    raw = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard",
                                   "-z", "--", "."], cwd=repo)
    locations = {repo / name for raw_name in raw.split(b"\0")
                 if (name := Path(os.fsdecode(raw_name))).suffix.lower() in MARKDOWN}
    references = []
    generated = {audit_root / p for p in owned}
    for source in sorted(locations):
        if source in generated or source.is_relative_to(archived) or not source.is_file():
            continue
        if source.is_symlink() or not source.resolve().is_relative_to(repo):
            continue

        def check(href, line):
            target, tail = link_target(repo, source, href)
            if target is None or not target.is_relative_to(audit_root):
                return
            name = target.relative_to(audit_root).as_posix()
            directory = name in {"tasks", "results"} and any(p.startswith(name + "/") for p in owned)
            if directory or (name in owned and (name not in ENTRIES or tail)):
                destination = os.path.relpath(archived / name, source.parent).replace(os.sep, "/")
                references.append({"source": source.relative_to(repo).as_posix(), "line": line,
                                   "link": href, "archived_link": quote(destination, safe="/._~-") + tail})
        rewrite_links(source.read_bytes(), check)
    return references


def handoff(store, successor, evidence, apply):
    if not apply:
        return transfer(store, store.load(), successor, evidence, False)
    # Keep the same lock order as initialization and rendering.
    with registry_lock(store), state_lock(store):
        state = store.load()
        with output_lock(store, state):
            return transfer(store, state, successor, evidence, True)


def clear_originals(backup_root, hashes):
    for name, expected in hashes.items():
        backup = regular_path(backup_root, name)
        if backup.is_file() and digest(backup.read_bytes()) == expected:
            backup.unlink()


def require_same_volume(source, private_root):
    if source.stat().st_dev != private_root.stat().st_dev:
        raise ValueError("atomic handoff requires generated outputs and Git private storage on the same volume")


def transfer(store, state, successor, evidence, apply):
    run = state["RunId"]
    if (not RUN_ID.fullmatch(run) or not RUN_ID.fullmatch(successor)
            or run.casefold() == successor.casefold() or PureWindowsPath(run).is_reserved()
            or PureWindowsPath(successor).is_reserved() or run.endswith(".") or successor.endswith(".")):
        raise ValueError("handoff requires two distinct path-safe run IDs")
    if state["Status"] != "COMPLETED" or state.get("CompletedSnapshot") != state["AuditSnapshot"]["snapshot_fingerprint"]:
        raise ValueError("handoff requires a completed source run")
    if (Path(state["AuditSnapshot"]["repo_root"]).resolve() != store.repo or
            store.path.parent.name != run):
        raise ValueError("audit run does not belong to this worktree or private state path")

    owner_file = control_file(store, state, "json")
    journal_file = store.path.parent / "handoff.json"
    backup_root = store.path.parent / "handoff-originals"
    journal = read_json(journal_file)
    docs = state["AuditSnapshot"]["docs_root"]
    audit_root = regular_path(store.repo, f"{docs}/audit")
    archive_name = f"archive/{run}"
    archive = regular_path(audit_root, archive_name)
    owner = read_json(owner_file)
    if journal:
        if journal["successor"] != successor:
            raise ValueError(f"source already handed off to {journal['successor']}")
        if journal["done"]:
            verify_archive(archive, journal["archive_files"])
            if owner.get("pending") == successor and owner.get("owner") == run:
                if not apply:
                    return {"status": "pending", "from": run, "to": successor, "archive": archive_name}
                for name, expected in journal["owner_record"]["pointers"].items():
                    if digest(regular_path(audit_root, name).read_bytes()) != expected:
                        raise ValueError(f"handoff entry edited: {name}")
                write_json(owner_file, journal["owner_record"])
            if apply:
                clear_originals(backup_root, read_json(store.path.parent / "rendered.json")["files"])
            return {"status": "completed", "from": run, "to": successor, "archive": archive_name}
        if evidence and set(evidence) != set(journal["evidence"]):
            raise ValueError("retry must keep the same evidence paths")
        evidence = journal["evidence"]

    if owner and owner["owner"] != run and not (journal and owner["owner"] == successor):
        raise ValueError(f"another run owns this audit root: {owner['owner']}")
    if owner.get("pending") and owner["pending"] != successor:
        raise ValueError(f"source already reserved for {owner['pending']}")
    for name in {"doc", "docs"} - {docs}:
        other = read_json(store.path.parent.parent / f".outputs-{name}.json")
        if successor in {other.get("owner"), other.get("pending")}:
            raise ValueError(f"successor is already reserved for {name}/audit")
    next_dir = store.path.parent.parent / successor
    if not journal and (next_dir.exists() or next_dir.is_symlink()):
        raise ValueError("use an unused successor ID; initialize it after handoff")
    receipt = read_json(store.path.parent / "rendered.json")
    if (receipt.get("revision") != state["Revision"] or receipt.get("snapshot") != state["CompletedSnapshot"] or
            set(receipt.get("files", {})) != owned_names(state)):
        raise ValueError("source needs a final render receipt matching the completed revision")

    original = {}
    if backup_root.is_symlink():
        raise ValueError("invalid handoff backup directory")
    for name, expected in receipt["files"].items():
        live = regular_path(audit_root, name)
        backup = regular_path(backup_root, name)
        source = backup if journal and backup.is_file() else live
        if not source.is_file():
            raise ValueError(f"source output is missing: {name}")
        require_same_volume(source, store.path.parent)
        original[name] = source.read_bytes()
        if digest(original[name]) != expected:
            raise ValueError(f"source output is edited: {name}")

    attachments = sorted(set(evidence) | structured_attachments(state))
    sources, archived = archive_contents(store.repo, audit_root, archive, original, attachments)
    if attachments:
        label = "Archived evidence" if state.get("Document", {}).get("output_language") == "en" else "归档证据"
        links = "".join(f"- [{name}](<{quote(name, safe='/._~-')}>)\n" for name in attachments)
        archived["Report.md"] += f"\n## {label}\n\n{links}".encode("utf-8")
    file_hashes = {name: digest(data) for name, data in archived.items()}
    if archive.exists():
        if not journal:
            raise ValueError(f"archive destination already exists: {archive_name}")
        verify_archive(archive, file_hashes)
    inbound = inbound_links(store.repo, audit_root, archive, original)
    result = {"status": "blocked" if inbound else "ready", "from": run, "to": successor,
              "archive": archive_name, "files": sorted(original), "evidence": sorted(sources.keys() - original.keys()),
              "inbound_references": inbound}
    if not apply or inbound:
        return result

    if not journal:
        journal = {"successor": successor, "done": False, "evidence": list(evidence),
                   "archive_files": file_hashes}
        write_json(owner_file, {**owner, "owner": run, "pending": successor})
        write_json(journal_file, journal)
    elif journal["archive_files"] != file_hashes:
        raise ValueError("archive evidence changed during handoff; preserve it and reconcile before retry")

    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        with tempfile.TemporaryDirectory(dir=archive.parent) as temporary:
            staged = Path(temporary) / "snapshot"
            for name, data in archived.items():
                target = regular_path(staged, name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            staged.rename(archive)
    verify_archive(archive, file_hashes)
    for name in sources.keys() - original.keys():
        if regular_path(audit_root, name).read_bytes() != sources[name]:
            raise ValueError(f"evidence edited during archival: {name}")

    redirects = {}
    # Keep a byte-exact private rollback copy, including any late user edit. The
    # capture uses rename and can only retire files already checked by this run.
    for name in sorted(original, key=lambda n: (n not in ENTRIES, n)):
        live = regular_path(audit_root, name)
        backup = regular_path(backup_root, name)
        if not backup.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            live.rename(backup)
            if digest(backup.read_bytes()) != receipt["files"][name]:
                if not live.exists():
                    os.link(backup, live)
                raise ValueError(f"concurrent edit preserved at {backup}: {name}")
        if name in ENTRIES:
            pointer = f"[{run}]({archive_name}/{name})\n".encode("utf-8")
            if not live.exists():
                with tempfile.NamedTemporaryFile(prefix=".audit-pointer-", dir=live.parent, delete=False) as stream:
                    tmp = Path(stream.name)
                    try:
                        stream.write(pointer)
                        stream.flush()
                        os.fsync(stream.fileno())
                    except BaseException:
                        tmp.unlink(missing_ok=True)
                        raise
                try:
                    os.link(tmp, live)  # Publish a complete pointer without replacing a concurrent user's file.
                finally:
                    tmp.unlink(missing_ok=True)
            if live.read_bytes() != pointer:
                raise ValueError(f"handoff entry edited: {name}")
            redirects[name] = digest(pointer)
        elif live.exists():
            raise ValueError(f"retired output was recreated; preserve it before continuing: {name}")

    reserved = dict(owner.get("finding_ids", {}))
    for fid in state["Findings"]:
        reserved.setdefault(fid, run)
    owner_record = {"owner": successor, "previous": run, "archive": archive_name,
                    "pointers": redirects, "finding_ids": reserved}
    write_json(journal_file, {**journal, "done": True, "owner_record": owner_record})
    write_json(owner_file, owner_record)
    clear_originals(backup_root, receipt["files"])
    return {**result, "status": "completed"}


def verify_archive(archive, hashes):
    actual = set()
    for parent, dirs, files in os.walk(archive):
        if any((Path(parent) / d).is_symlink() for d in dirs):
            raise ValueError(f"unexpected symlink in archive: {archive}")
        for f in files:
            name = (Path(parent) / f).relative_to(archive).as_posix()
            path = regular_path(archive, name)
            if name not in hashes or not path.is_file() or digest(path.read_bytes()) != hashes[name]:
                raise ValueError(f"archive collision or contents changed: {name}")
            actual.add(name)
    if actual != set(hashes):
        raise ValueError(f"incomplete archive: {archive}")
