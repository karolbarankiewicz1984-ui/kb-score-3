"""Read-only, fail-closed T16.4 process and retained-projection receipt."""

import argparse
import codecs
from collections import Counter
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


ROLES = ("P0", "R13")
LEAGUES = ("BEL", "ESP", "FRA", "GER", "ITA", "NED", "POL", "TUR")
NAMESPACES = ("mnt", "pid", "user", "net", "ipc", "uts", "cgroup", "time")
BOUNDARY_CAPS = {"DAC_OVERRIDE": 1, "DAC_READ_SEARCH": 2, "SETGID": 6, "SETUID": 7,
                 "NET_ADMIN": 12, "SYS_PTRACE": 19, "SYS_ADMIN": 21}
ENTRYPOINTS = {
    "kb3_p2_native_owner_cycle.py": "P0",
    "kb3_r13_shadow_cycle.py": "R13",
    "kb3_r13_shadow_cycle_userland.sh": "R13",
    "kb3_r13_backfill_once.py": "R13",
    "kb3_r13_backfill_userland.sh": "R13",
}
EXPECTED_MATCHES = {
    "DOCUMENTED_KICKOFF_CHANGE": 19, "DOCUMENTED_POSTPONEMENT": 8,
    "INSUFFICIENT_EVIDENCE": 11, "SOURCE_CONFLICT": 3,
}
EXPECTED_OCCURRENCES = {
    "DOCUMENTED_KICKOFF_CHANGE": 69, "DOCUMENTED_POSTPONEMENT": 19,
    "INSUFFICIENT_EVIDENCE": 48, "SOURCE_CONFLICT": 12,
}
ERRORS = (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError, AttributeError, RuntimeError)
HEX_SHA = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?")
READ_FLAGS = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
PROJECTION_LIMIT = 128 * 1024 * 1024
PROJECTION_CHUNK = 64 * 1024
PROJECTION_VALUE_LIMIT = 256 * 1024
JSON_SPACE = re.compile(r"[ \t\r\n]*")
UNRESOLVED = {"SOURCE_CONFLICT", "INSUFFICIENT_EVIDENCE"}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode()


def digest(body):
    return hashlib.sha256(canonical(body)).hexdigest()


def check_private_file(info):
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("FILE_TYPE")
    if info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
        raise ValueError("FILE_OWNER")


def read_bounded(path, limit, *, owner_only=False):
    with os.fdopen(os.open(path, READ_FLAGS), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("FILE_TYPE")
        if owner_only:
            check_private_file(info)
        raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("FILE_LIMIT")
        if owner_only and file_stamp(info) != file_stamp(os.fstat(stream.fileno())):
            raise ValueError("FILE_CHANGED")
        return raw


def file_stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def fields(path, *, limit=65536):
    return dict(line.split(b":", 1) for line in read_bounded(path, limit).splitlines() if b":" in line)


def proc_identity(path):
    # The comm field can itself contain a closing parenthesis.
    data = read_bounded(path / "stat", 8192)
    tail = data.rsplit(b")", 1)[1].split()
    if tail[0] in (b"Z", b"X"):
        raise ValueError("PROCESS_EXITED")
    return int(tail[1]), int(tail[19])


def script_invocation(argv):
    if not argv:
        return None, []
    first = Path(argv[0]).name
    if first in ENTRYPOINTS:
        return argv[0], argv[1:]
    if not re.fullmatch(r"(?:python(?:[0-9.]+)?|bash|dash|sh)", first):
        return None, []
    for index, value in enumerate(argv[1:], 1):
        if value == "--":
            return (argv[index + 1], argv[index + 2:]) if index + 1 < len(argv) else (None, [])
        if value == "-m" and first.startswith("python") and index + 1 < len(argv):
            module = argv[index + 1].removeprefix("scripts.") + ".py"
            if argv[index + 1].startswith("scripts.") and module in ENTRYPOINTS:
                return "scripts/" + module, argv[index + 2:]
            return None, []
        if not value.startswith("-"):
            return value, argv[index + 1:]
        if not re.fullmatch(r"-(?:[BIuEsSP]+|e|eu)", value):
            return None, []  # Shell command strings, modules and other wrappers stay opaque.
    return None, []


def lexical_path(raw, cwd):
    return Path(os.path.normpath(raw if raw.startswith("/") else cwd / raw))


def option(args, name):
    choices = [value.split("=", 1)[1] if "=" in value else args[i + 1]
               for i, value in enumerate(args)
               if value.startswith(name + "=") or (value == name and i + 1 < len(args))]
    return choices[0] if len(choices) == 1 and choices[0] else None


def identify(path, config):
    data = read_bounded(path / "cmdline", 128 * 1024)
    if not data:
        return None, None, set()
    argv = [os.fsdecode(token) for token in data.rstrip(b"\0").split(b"\0")]
    script, args = script_invocation(argv)
    if not script:
        return None, None, set()
    role = ENTRYPOINTS.get(Path(script).name)
    config_arg = option(args, "--config")
    cwd = Path(os.readlink(path / "cwd")) if role or config_arg else Path("/")
    entry = lexical_path(script, cwd) if role or config_arg else None
    if role is None and config_arg and lexical_path(config_arg, cwd) == config:
        # Owner-config binding finds local launcher names without publishing them.
        role = "P0"
    inputs = {name for name in ("config", "inputs", "state", "preflight", "reuse",
                                "a7-cohort", "a7-receipt", "received", "archive")
              if option(args, "--" + name)}
    inputs.update(name for name in ("refresh-existing", "publish-next") if "--" + name in args)
    return role, entry if role else None, inputs if role else set()


def discover(proc, config, selected):
    nodes = {}
    unknown = 0
    for path in proc.iterdir():
        if not path.name.isascii() or not path.name.isdecimal():
            continue
        try:
            identity = proc_identity(path)
            role, script, inputs = identify(path, config)
            if identity != proc_identity(path):
                raise ValueError("PID_CHANGED")
        except ERRORS:
            unknown += 1
            continue
        nodes[int(path.name)] = (identity, role, script, inputs)
    seeds = {role: {pid for pid, row in nodes.items() if row[1] == role} | selected[role]
             for role in ROLES}
    children = {}
    for pid, row in nodes.items():
        children.setdefault(row[0][0], set()).add(pid)
    tree = {}
    for role, roots in seeds.items():
        tree[role] = set(roots)
        pending = list(roots)
        while pending:
            for child in children.get(pending.pop(), set()) - tree[role]:
                tree[role].add(child)
                pending.append(child)
    return nodes, seeds, tree, unknown


def category(name):
    parts = Path(name.removesuffix(" (deleted)")).parts
    lowered = tuple(p.lower() for p in parts)
    last = lowered[-1] if lowered else ""
    if any("holdout" in p or "fit100" in p or p == "eng"
           or re.search(r"eng[-_ ]?test", p) for p in lowered):
        return "PROTECTED_PATH_METADATA"
    if last.endswith(("-wal", "-shm", "-journal")):
        return "DATABASE_SIDECAR"
    if last.endswith((".sqlite", ".sqlite3", ".db")):
        return "DATABASE"
    if any(p == ".git" for p in lowered):
        return "GIT"
    if last.endswith((".bak", ".backup")) or any("backup" in p or "snapshot" in p for p in lowered):
        return "BACKUP"
    if any("cache" in p for p in lowered):
        return "CACHE"
    if any("settled" in p or "settlement" in p for p in lowered):
        return "SETTLEMENT"
    if any("frozen" in p or "freeze" in p for p in lowered):
        return "FREEZE"
    if any("history" in p or "predecessor" in p for p in lowered):
        return "HISTORY"
    if any("export" in p for p in lowered):
        return "EXPORT"
    if any("artifact" in p or "archive" in p for p in lowered) or last.endswith((".zip", ".gpg")):
        return "ARCHIVE"
    return "OTHER_PATH"


def fd_snapshot(path):
    counts, raw = Counter(), {}
    for entry in (path / "fd").iterdir():
        try:
            target = os.readlink(entry)
            flags = int(fields(path / "fdinfo" / entry.name)[b"flags"], 8)
        except ERRORS:
            counts["UNOBSERVED"] += 1
            continue
        raw[entry.name] = (target, flags)
        access = {os.O_RDONLY: "READ", os.O_WRONLY: "WRITE", os.O_RDWR: "READ_WRITE"}.get(
            flags & os.O_ACCMODE, "UNKNOWN")
        if flags & getattr(os, "O_PATH", 0):
            access = "PATH_HANDLE"
        if target.startswith("socket:["):
            kind = "SOCKET"
        elif not target.startswith("/"):
            kind = "IPC_OR_ANON"
        else:
            kind = category(target)
        counts[f"{kind}.{access}"] += 1
        if target.endswith(" (deleted)"):
            counts["DELETED_BACKING"] += 1
    return counts, raw


def socket_counts(path, raw_fds):
    held = {target.removeprefix("socket:[").removesuffix("]")
            for target, _ in raw_fds.values() if target.startswith("socket:[")}
    if not held:
        return Counter()
    found = {}
    counts = Counter()
    for table, index in (("unix", 6), ("tcp", 9), ("tcp6", 9), ("udp", 9), ("udp6", 9)):
        try:
            rows = read_bounded(path / "net" / table, 4 * 1024 * 1024).splitlines()[1:]
            for row in rows:
                columns = row.split()
                inode = columns[index].decode("ascii")
                if inode in held:
                    found[inode] = "UNIX" if table == "unix" else "INET"
        except ERRORS:
            counts["TABLE_UNOBSERVED"] += 1
    counts.update(found.values())
    counts["TRANSPORT_UNRESOLVED"] += len(held - found.keys())
    return counts


def lsm_state(path):
    try:
        label = read_bounded(path / "attr" / "current", 4096).strip().lower()
        if label == b"unconfined" or b":unconfined_" in label:
            return "UNCONFINED_CONTEXT_OBSERVED"
        if label:
            return "CONTEXT_OBSERVED_POLICY_UNVERIFIED"
    except OSError:
        pass
    return "CONTEXT_UNOBSERVED"


def namespaces(path):
    result = {}
    for name in NAMESPACES:
        try:
            result[name] = os.readlink(path / "ns" / name)
        except OSError:
            pass
    return result


def mount_counts(path):
    counts = Counter()
    for line in read_bounded(path / "mountinfo", 4 * 1024 * 1024).splitlines():
        fixed, tail = line.split(b" - ", 1)
        mount, fs = fixed.split(), tail.split()
        counts["READ_ONLY" if b"ro" in mount[5].split(b",") or b"ro" in fs[2].split(b",")
               else "READ_WRITE"] += 1
        kind = category(os.fsdecode(mount[3]))
        if kind != "OTHER_PATH":
            counts[kind] += 1
    return counts


def source_pins(path, entry, mnt_comparable):
    if entry is None or not mnt_comparable or not entry.is_absolute():
        return {}
    # Only hash a recognized checked-out script through the process root.
    if entry.name not in ENTRYPOINTS or entry.parent.name != "scripts":
        return {}
    checkout = path / "root" / entry.parent.parent.relative_to("/")
    executable = path / "root" / entry.relative_to("/")
    try:
        if not (checkout / ".git").exists():
            return {}
        raw = read_bounded(executable, 2 * 1024 * 1024)
        head = subprocess.run(
            ["/usr/bin/git", "-C", str(checkout), "rev-parse", "--verify", "HEAD"],
            env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
                 "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0",
                 "GIT_OPTIONAL_LOCKS": "0"},
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=3, check=True,
        ).stdout.decode("ascii").strip()
        if HEX_SHA.fullmatch(head):
            return {"checkout_head": head, "entrypoint_on_disk_sha256": hashlib.sha256(raw).hexdigest()}
    except (*ERRORS, subprocess.SubprocessError):
        pass
    return {}


def security(path):
    selected = fields(path / "status")
    uid, gid = (tuple(map(int, selected[key].split())) for key in (b"Uid", b"Gid"))
    groups = tuple(map(int, selected[b"Groups"].split()))
    privileges = {name.decode(): int(selected[name], 16)
                  for name in (b"CapEff", b"CapPrm", b"CapInh", b"CapBnd", b"CapAmb")}
    controls = {name.decode(): int(selected[name]) for name in (b"NoNewPrivs", b"Seccomp")}
    if len(uid) != 4 or len(gid) != 4 or controls["Seccomp"] not in (0, 1, 2):
        raise ValueError("PROCESS_SECURITY_FORMAT")
    return uid, gid, groups, privileges, controls


def observation(path, identity, entry, observer_ns):
    if proc_identity(path) != identity:
        raise ValueError("PID_CHANGED")
    cred = security(path)
    ns = namespaces(path)
    mounts = mount_counts(path)
    fds, raw_fds = fd_snapshot(path)
    comparable = bool(ns.get("mnt") and ns.get("mnt") == observer_ns.get("mnt")
                      and ns.get("user") and ns.get("user") == observer_ns.get("user"))
    pins = source_pins(path, entry, comparable)
    lsm = lsm_state(path)
    sockets = socket_counts(path, raw_fds)
    current_fds, current_raw = fd_snapshot(path)
    if (proc_identity(path) != identity or security(path) != cred or namespaces(path) != ns
            or mount_counts(path) != mounts or current_fds != fds or current_raw != raw_fds):
        raise ValueError("PROCESS_CHANGED")
    return cred, ns, mounts, fds, pins, lsm, sockets


def scheduler_count(proc, pid, nodes):
    seen = set()
    while pid in nodes and pid not in seen:
        seen.add(pid)
        identity = nodes[pid][0]
        if identity[0] < 1:
            break
        pid = identity[0]
        path = proc / str(pid)
        try:
            if pid in nodes and proc_identity(path) == nodes[pid][0]:
                if read_bounded(path / "comm", 256).strip() in (b"cron", b"crond", b"systemd"):
                    return True
        except ERRORS:
            break
    return False


def acl_presence(fd, name):
    try:
        # Extended ACL metadata is checked for presence only; entries stay local.
        os.getxattr(Path("/proc/self/fd") / str(fd) / name, "system.posix_acl_access",
                    follow_symlinks=False)
        return "EXTENDED_ACL_PRESENT"
    except OSError as exc:
        if exc.errno == errno.ENODATA:
            return "NO_EXTENDED_POSIX_ACL_REPORTED"
        return "POSIX_ACL_UNOBSERVED"


def inventory(root, *, max_entries=12000, max_depth=7):
    counts = Counter()

    def walk(fd, depth, ancestors):
        with os.scandir(fd) as entries:
            for entry in entries:
                counts["ENTRIES"] += 1
                if counts["ENTRIES"] > max_entries:
                    return False
                relative = ancestors / entry.name
                kind = category(str(relative))
                if kind == "PROTECTED_PATH_METADATA":
                    counts["PROTECTED_PATH_SKIPPED"] += 1
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                    if stat.S_ISLNK(info.st_mode):
                        counts["SYMLINK_UNASSESSED"] += 1
                    elif stat.S_ISDIR(info.st_mode):
                        counts[acl_presence(fd, entry.name)] += 1
                        if depth == max_depth or info.st_dev != os.fstat(fd).st_dev:
                            counts["DIRECTORY_UNASSESSED"] += 1
                            continue
                        directory = os.open(entry.name, READ_FLAGS | os.O_DIRECTORY, dir_fd=fd)
                        try:
                            if not walk(directory, depth + 1, relative):
                                return False
                        finally:
                            os.close(directory)
                    elif stat.S_ISREG(info.st_mode):
                        counts[acl_presence(fd, entry.name)] += 1
                        counts[kind] += 1
                        if info.st_nlink > 1:
                            counts["FILES_WITH_ADDITIONAL_LINKS"] += 1
                except OSError:
                    counts["METADATA_UNOBSERVED"] += 1
        return True

    if category(str(root)) == "PROTECTED_PATH_METADATA":
        return {"status": "UNOBSERVED", "counts": {}}
    try:
        if root.resolve(strict=True) != root:
            raise ValueError("INVENTORY_ALIAS")
        fd = os.open(root, READ_FLAGS | os.O_DIRECTORY)
        try:
            bounded = walk(fd, 0, Path())
        finally:
            os.close(fd)
    except ERRORS:
        return {"status": "UNOBSERVED", "counts": counts}
    incomplete = any(counts[key] for key in ("SYMLINK_UNASSESSED", "DIRECTORY_UNASSESSED",
                                            "METADATA_UNOBSERVED", "PROTECTED_PATH_SKIPPED",
                                            "POSIX_ACL_UNOBSERVED"))
    return {"status": "PARTIAL" if incomplete or not bounded else "SCOPED_METADATA", "counts": counts}


def p0_state(config, kb3):
    try:
        if config.resolve(strict=True) != config:
            return None
        # The state field is used only to select the metadata subtree.
        body = json.loads(read_bounded(config, 1024 * 1024, owner_only=True))
        state = Path(body["state"]).expanduser()
        if state not in (kb3, config.parent) and state.is_absolute() and state.is_relative_to(kb3):
            if state.resolve(strict=True) == state and state.is_dir():
                return state
    except ERRORS:
        pass
    return None


def live_report(proc, kb3, selected):
    private = kb3 / "private"
    config = private / "A89_P0_CONFIG.json"
    try:
        nodes, seeds, tree, unseen = discover(proc, config, selected)
    except OSError:
        return {"status": "PROC_UNAVAILABLE", "roles": {}}
    inspector = namespaces(proc / "self")
    role_report = {}
    role_namespaces = {}
    for role in ROLES:
        counters, fd_counts, mounts, caps, sources, transports = (Counter() for _ in range(6))
        namespace_values = {name: set() for name in NAMESPACES}
        pins = set()
        effective_ids = {"uid": set(), "gid": set(), "group_sets": set()}
        for pid in sorted(tree[role]):
            if pid not in nodes:
                counters["UNOBSERVED"] += 1
                continue
            identity, declared, entry, inputs = nodes[pid]
            path = proc / str(pid)
            try:
                cred, ns, mount_rows, fds, source, lsm, sockets = observation(path, identity, entry, inspector)
                if identify(path, config) != (declared, entry, inputs) or proc_identity(path) != identity:
                    raise ValueError("EXEC_CHANGED")
            except ERRORS:
                counters["UNSTABLE_OR_UNOBSERVED"] += 1
                continue
            counters["OBSERVED"] += 1
            counters["ENTRYPOINT_OR_CONFIG_BOUND"] += declared == role
            counters["OPERATOR_SELECTED_UNBOUND"] += pid in selected[role] and declared != role
            counters["SCHEDULER_ANCESTOR_OBSERVED"] += scheduler_count(proc, pid, nodes)
            uid, gid, groups, capabilities, controls = cred
            same_user_ns = bool(ns.get("user") and ns.get("user") == inspector.get("user"))
            counters["EUID_EQUALS_OBSERVER"] += same_user_ns and uid[1] == os.geteuid()
            counters["EGID_EQUALS_OBSERVER"] += same_user_ns and gid[1] == os.getegid()
            counters["FSUID_EQUALS_EUID"] += uid[3] == uid[1]
            counters["FSGID_EQUALS_EGID"] += gid[3] == gid[1]
            counters["SUPPLEMENTARY_GROUP_MEMBERSHIPS"] += len(groups)
            counters["NO_NEW_PRIVS"] += controls["NoNewPrivs"] == 1
            counters["SECCOMP_FILTER"] += controls["Seccomp"] == 2
            caps.update({name: bits.bit_count() for name, bits in capabilities.items()})
            for name, bit in BOUNDARY_CAPS.items():
                caps[f"effective_{name}"] += bool(capabilities["CapEff"] & (1 << bit))
            if "user" in ns:
                effective_ids["uid"].add((ns["user"], uid[1]))
                effective_ids["gid"].add((ns["user"], gid[1]))
                effective_ids["group_sets"].add((ns["user"], groups))
            counters[lsm] += 1
            transports.update(sockets)
            for name, value in ns.items():
                namespace_values[name].add(value)
            mounts.update(mount_rows)
            fd_counts.update(fds)
            sources.update(inputs)
            if source:
                pins.add((source["checkout_head"], source["entrypoint_on_disk_sha256"]))
        state = p0_state(config, kb3) if role == "P0" else private / "r13-shadow-v1"
        direct_fds = sum(count for key, count in fd_counts.items() if key.split(".")[0] in {
            "DATABASE", "DATABASE_SIDECAR", "CACHE", "SETTLEMENT", "FREEZE", "HISTORY",
            "EXPORT", "GIT", "BACKUP", "ARCHIVE", "PROTECTED_PATH_METADATA"})
        role_namespaces[role] = namespace_values
        role_report[role] = {
            "status": "OBSERVED_INCOMPLETE" if counters["OBSERVED"] else "NO_STABLE_PROCESS_OBSERVED",
            "matched_roots": len(seeds[role]), "processes": counters,
            "capabilities": caps,
            "distinct_effective_identities": {name: len(values) for name, values in effective_ids.items()},
            "namespaces": {name: {"distinct": len(values),
                                  "observer_namespace_seen": bool(inspector.get(name) in values)}
                           for name, values in namespace_values.items()},
            "mounts": mounts, "descriptors": fd_counts, "socket_transports": transports,
            "source_options_present": sources,
            "source_pins": [{"checkout_head": head, "entrypoint_on_disk_sha256": sha}
                            for head, sha in sorted(pins)],
            "state_inventory": inventory(state) if state else {"status": "UNOBSERVED", "counts": {}},
            "broker_boundary": ("DIRECT_DATA_PATH_DESCRIPTOR_OBSERVED" if direct_fds
                                else "EXCLUSIVE_BROKER_ACCESS_UNPROVEN"),
            "credential_scope": "UNVERIFIED",
            "effective_acl_lsm_and_scheduler_policy": "UNVERIFIED",
        }
        if role == "R13":
            role_report[role]["matched_cycle_launcher_roots"] = sum(
                nodes[pid][2].name == "kb3_r13_shadow_cycle_userland.sh"
                for pid in seeds[role] & nodes.keys()
                if nodes[pid][1] == "R13" and nodes[pid][2] is not None
            )
    return {"status": "OBSERVATION_ONLY", "roles": role_report, "unobserved_proc_entries": unseen,
            "role_tree_overlap": len(tree["P0"] & tree["R13"]),
            "shared_namespaces_between_roles": {
                name: len(role_namespaces["P0"][name] & role_namespaces["R13"][name])
                for name in NAMESPACES
            },
            "shared_source_cache_inventory": inventory(private / "source-cache"),
            "blockers": ["COMPLETE_EFFECTIVE_ACCESS_GRAPH_UNVERIFIED",
                         "LIVE_BROKER_AND_PROVIDER_SCOPES_UNVERIFIED",
                         "DEPLOYED_ISOLATION_AND_EQUIVALENT_SYNTHETIC_RECEIPTS_UNVERIFIED",
                         "PINNED_ROSTER_AND_COMPLETE_PIT_UNVERIFIED"]}


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("PROJECTION_DUPLICATE_FIELD")
    return fields


class ProjectionReader:
    """Hash the writer's sorted JSON body one bounded value at a time."""

    def __init__(self, stream):
        self.stream = stream
        self.decoder = json.JSONDecoder(object_pairs_hook=unique_fields)
        self.utf8 = codecs.getincrementaldecoder("utf-8")()
        self.buffer = ""
        self.offset = 0
        self.size = 0
        self.eof = False
        self.sha256 = hashlib.sha256()

    def fill(self):
        raw = self.stream.read(min(PROJECTION_CHUNK, PROJECTION_LIMIT - self.size + 1))
        self.size += len(raw)
        if self.size > PROJECTION_LIMIT:
            raise ValueError("FILE_LIMIT")
        self.eof = not raw
        self.buffer = self.buffer[self.offset:] + self.utf8.decode(raw, final=self.eof)
        self.offset = 0

    def peek(self):
        while True:
            self.offset = JSON_SPACE.match(self.buffer, self.offset).end()
            if self.offset < len(self.buffer):
                return self.buffer[self.offset]
            if self.eof:
                return None
            self.fill()

    def take(self, char):
        if self.peek() != char:
            raise ValueError("PROJECTION_JSON")
        self.offset += 1

    def value(self):
        if self.peek() is None:
            raise ValueError("PROJECTION_JSON")
        while True:
            try:
                value, end = self.decoder.raw_decode(self.buffer, self.offset)
            except json.JSONDecodeError:
                end = self.offset
            if (self.offset < end < len(self.buffer)
                    and self.buffer[end] in " \t\r\n,:]}"):
                if end - self.offset > PROJECTION_VALUE_LIMIT:
                    raise ValueError("PROJECTION_VALUE_LIMIT")
                self.offset = end
                return value
            if len(self.buffer) - self.offset >= PROJECTION_VALUE_LIMIT or self.eof:
                raise ValueError("PROJECTION_JSON_OR_VALUE_LIMIT")
            self.fill()

    def items(self, left, right):
        self.take(left)
        if self.peek() != right:
            yield
            while self.peek() == ",":
                self.take(",")
                yield
        self.take(right)

    def array(self, read_item=None):
        self.sha256.update(b"[")
        for index, _ in enumerate(self.items("[", "]")):
            if index:
                self.sha256.update(b",")
            if read_item is None:
                value = self.value()
                self.sha256.update(canonical(value))
                yield value
            else:
                yield read_item()
        self.sha256.update(b"]")

    def object(self, keep, arrays):
        result = {}
        self.sha256.update(b"{")
        previous = None
        for _ in self.items("{", "}"):
            key = self.value()
            self.take(":")
            # The retained writer sorts every object. Check the streamed keys before
            # hashing them in that order. Smaller values use the canonical encoder.
            if not isinstance(key, str) or (previous is not None and key <= previous):
                raise ValueError("PROJECTION_FIELD_ORDER")
            if previous is not None:
                self.sha256.update(b",")
            self.sha256.update(canonical(key) + b":")
            previous = key
            if key in arrays:
                result[key] = arrays[key](result)
            else:
                value = self.value()
                self.sha256.update(canonical(value))
                if key in keep:
                    result[key] = value
        self.sha256.update(b"}")
        return result


def discard(rows):
    for _ in rows:
        pass


def projection_cases(reader, *, detailed=False):
    def evidence(case):
        rows = reader.array()
        if case["chronology"]["status"] in UNRESOLVED:
            detail = EspEvidence() if detailed else None
            gaps = fixture_list_gaps(rows, case["clocks"], detail=detail)
            return gaps, detail
        discard(rows)

    def read_case():
        return reader.object({"league", "native_id", "chronology", "occurrences", "clocks"},
                             {"evidence": evidence})

    matches, occurrences, leagues, roles = (Counter() for _ in range(4))
    unresolved = {}
    cases_by_status = {status: [] for status in ("SOURCE_CONFLICT", "INSUFFICIENT_EVIDENCE")}
    seen = set()
    expected_cases = sum(EXPECTED_MATCHES.values())
    for case in reader.array(read_case):
        league = case["league"]
        native_id = case["native_id"]
        identity = league, native_id
        decision = case["chronology"]["status"]
        rows = case["occurrences"]
        if (not isinstance(native_id, str) or not 1 <= len(native_id) <= 256
                or identity in seen or len(seen) >= expected_cases
                or not isinstance(rows, list) or not rows
                or not case["clocks"]["R13_EXPORT"] or league not in {"ESP", "GER"}
                or decision not in EXPECTED_MATCHES or len(rows) > EXPECTED_OCCURRENCES[decision]):
            raise ValueError("PROJECTION_CASE")
        for row in rows:
            role = row["role"]
            if role not in {"HISTORY_FEATURE", "SETTLED"}:
                raise ValueError("PROJECTION_RECEIPT_SCOPE")
            roles[role] += 1
        seen.add(identity)
        matches[decision] += 1
        occurrences[decision] += len(rows)
        leagues[league] += len(rows)
        if decision in UNRESOLVED:
            if league != "ESP" or case["chronology"]["revised_utc"] is not None:
                raise ValueError("PROJECTION_UNRESOLVED_SCOPE")
            row = unresolved.setdefault(decision, {"matches": 0, "occurrences": 0,
                                                   "evidence_per_case": Counter()})
            row["matches"] += 1
            row["occurrences"] += len(rows)
            gaps, detail = case["evidence"]
            row["evidence_per_case"].update(gaps)
            if detail is not None:
                cases = cases_by_status[decision]
                cases.append(detail.report(case, gaps, len(cases) + 1))
    if (matches != EXPECTED_MATCHES or occurrences != EXPECTED_OCCURRENCES
            or leagues != {"ESP": 138, "GER": 10}
            or Counter(league for league, _ in seen) != {"ESP": 36, "GER": 5}
            or roles != {"HISTORY_FEATURE": 126, "SETTLED": 22}):
        raise ValueError("PROJECTION_RECEIPT_SCOPE")
    result = {"esp_unresolved": unresolved}
    if detailed:
        result["esp_case_details"] = [
            {"decision": decision, "cases": cases} for decision, cases in cases_by_status.items()
        ]
    return result


def read_projection(stream, *, detailed=False):
    reader = ProjectionReader(stream)
    envelope = {}
    for _ in reader.items("{", "}"):
        key = reader.value()
        reader.take(":")
        if key in envelope or key not in {"body", "sha256"}:
            raise ValueError("PROJECTION_ENVELOPE")
        if key == "body":
            envelope[key] = reader.object(
                {"schema", "cache_before_utc", "export_sha256"},
                {"cases": lambda _: projection_cases(reader, detailed=detailed),
                 "index_receipts": lambda _: discard(reader.array()),
                 "schedules": lambda _: discard(reader.array())},
            )
        else:
            envelope[key] = reader.value()
    pin = reader.sha256.hexdigest()
    body = envelope["body"]
    if pin != envelope["sha256"]:
        raise ValueError("PROJECTION_SHA256_MISMATCH")
    if (reader.peek() is not None or body["schema"] != "KB3_T16_4_R13_KICKOFF_ID_ONLY_V1"
            or body["cache_before_utc"] != "2026-12-28T23:00:00Z"
            or not re.fullmatch(r"[a-f0-9]{64}", body["export_sha256"])):
        raise ValueError("PROJECTION_BINDING")
    return pin, body["export_sha256"], body["cases"]


def projection_report(kb3, *, detailed=False):
    root = kb3 / "t16-4-r13-kickoff-research"
    name = "retained-20261228-id-only-v1.json"
    disposition = "QUARANTINE_RETAINED"
    observed_bytes = None
    try:
        info = root.lstat()
        if (root.resolve(strict=True) != root or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise ValueError("PROJECTION_DIRECTORY")
        directory = os.open(root, READ_FLAGS | os.O_DIRECTORY)
        try:
            if file_stamp(os.fstat(directory)) != file_stamp(info):
                raise ValueError("PROJECTION_DIRECTORY_CHANGED")
            with os.fdopen(os.open(name, READ_FLAGS, dir_fd=directory), "rb") as stream:
                original = os.fstat(stream.fileno())
                check_private_file(original)
                observed_bytes = original.st_size
                if observed_bytes > PROJECTION_LIMIT:
                    raise ValueError("FILE_LIMIT")
                pin, export, evidence = (read_projection(stream, detailed=True) if detailed
                                         else read_projection(stream))
                try:
                    named = os.stat(name, dir_fd=directory, follow_symlinks=False)
                    current_root = root.lstat()
                except FileNotFoundError:
                    raise ValueError("FILE_CHANGED") from None
                if (file_stamp(original) != file_stamp(os.fstat(stream.fileno()))
                        or file_stamp(original) != file_stamp(named)
                        or file_stamp(info) != file_stamp(current_root)):
                    raise ValueError("FILE_CHANGED")
        finally:
            os.close(directory)
        return {"status": "LOCAL_PROJECTION_PIN_AND_RECEIPT_SCOPE_MATCH", "projection_sha256": pin,
                "bound_export_sha256": export, "projection_bytes": observed_bytes,
                "disposition": disposition, **evidence}
    except FileNotFoundError:
        return {"status": "LOCAL_PROJECTION_UNAVAILABLE", "disposition": disposition}
    except ERRORS as exc:
        reason = exc.args[0] if isinstance(exc, ValueError) and len(exc.args) == 1 else None
        if reason not in ("FILE_LIMIT", "FILE_CHANGED", "PROJECTION_SHA256_MISMATCH",
                          "PROJECTION_BINDING", "PROJECTION_RECEIPT_SCOPE", "ESP_DETAIL_WINDOW_LIMIT"):
            reason = "PROJECTION_READ_OR_VALIDATION"
        return {"status": "LOCAL_PROJECTION_UNVERIFIED", "reason": reason,
                "projection_bytes": observed_bytes, "disposition": disposition}


def utc(raw):
    value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if value.tzinfo is None or value.utcoffset().total_seconds() != 0:
        raise ValueError("PROJECTION_CLOCK")
    return value


SOURCE_CLOCKS = {"R13_EXPORT", "M0_720", "STEP17_XG", "A7", "R13_249", "STEP17_R13_CACHE", "T04"}
RAW_KICKOFF = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:[.,][0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?"
)


def retained_offset(raw, kickoff):
    """Replay only the timestamp preserved in the receipt's fixture payload."""
    if not isinstance(raw, str) or not RAW_KICKOFF.fullmatch(raw):
        return "RAW_TIMESTAMP_UNAVAILABLE_OR_UNSUPPORTED", None, None
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        offset = stamp.utcoffset()
        if offset is None:
            return "RAW_WITHOUT_OFFSET", raw, None
        minutes = int(offset.total_seconds() // 60)
        status = "RETAINED_OFFSET_MATCH" if stamp == kickoff else "RETAINED_OFFSET_MISMATCH"
        return status, raw, minutes
    except (ValueError, OverflowError):
        return "RAW_TIMESTAMP_UNAVAILABLE_OR_UNSUPPORTED", None, None


class EspEvidence:
    """Group retained list rows by source and clock. Keep each group's first and last receipt."""

    def __init__(self):
        self.windows = {}
        self.other = {}
        self.other_unknown = 0

    def other_receipt(self, row):
        kind = row["kind"]
        if kind == "CATALOG_CLOCK":
            source = row["source"] if row["source"] in SOURCE_CLOCKS else "OTHER_CATALOG"
            observed, host = utc(row["observed_utc"]).isoformat(), ""
        elif kind == "STATS":
            source = "STEP17_R13_CACHE"
            observed, host = (utc(row[key]).isoformat() for key in ("observed_utc", "host_utc"))
        elif kind in {"A7", "R13"}:
            source = "A7" if kind == "A7" else "R13_249"
            observed, host = (utc(row[key]).isoformat()
                              for key in ("observed_at_utc", "host_created_at_utc"))
        else:
            self.other_unknown += 1
            return
        kickoff = utc(row["kickoff_utc"]).isoformat()
        self.record(self.other, (kind, source, kickoff), (observed, host))

    def fixture_list(self, row, observed, host, kickoff):
        resource = row["resource"]
        if resource not in {"pitchapi:step17xg:fixtures:ESP:2025/2026",
                            "pitchapi:step17xg:fixtures:ESP:2026/2027"}:
            resource = "OTHER_RESOURCE"
        status = row["status"]
        if status not in {"scheduled", "finished", "postponed", "delayed"}:
            status = "OTHER_STATUS"
        timing = "OTHER_TIMING"
        if host < observed:
            timing = "OBSERVED_AFTER_HOST"
        elif status == "scheduled" and host < kickoff:
            timing = "TIMED_PRE_KICKOFF"
        elif status == "finished" and kickoff <= observed:
            timing = "TIMED_FINISHED"
        check, raw, offset = retained_offset(row.get("raw"), kickoff)
        key = (resource, kickoff, status, timing, raw or "", check, offset)
        payload = row.get("payload_sha256")
        zip_pin = row.get("zip_sha256")
        pins = tuple(pin if isinstance(pin, str) and re.fullmatch(r"[a-f0-9]{64}", pin) else ""
                     for pin in (payload, zip_pin))
        self.record(self.windows, key, (observed, host, *pins))

    @staticmethod
    def record(windows, key, sample):
        if key not in windows:
            if len(windows) >= 512:
                raise ValueError("ESP_DETAIL_WINDOW_LIMIT")
            windows[key] = (1, sample, sample)
        else:
            count, first, last = windows[key]
            windows[key] = (count + 1, min(first, sample), max(last, sample))

    @staticmethod
    def sample(values):
        observed, host, payload, archive = values
        return {"observed_utc": observed.isoformat(), "host_utc": host.isoformat(),
                "payload_sha256": payload or None, "zip_sha256": archive or None}

    def report(self, case, gaps, number):
        sources = {}
        for source, terms in case["clocks"].items():
            label = source if source in SOURCE_CLOCKS else "OTHER_CATALOG"
            sources.setdefault(label, set()).update(utc(term).isoformat() for term in terms)
        groups = []
        for key, (count, first, last) in sorted(self.windows.items(), key=lambda item: item[1][1]):
            resource, kickoff, status, timing, raw, check, offset = key
            groups.append({"resource": resource, "kickoff_utc": kickoff.isoformat(),
                           "list_status": status, "timing": timing, "rows": count,
                           "retained_raw": raw or None, "offset_minutes": offset, "offset_replay": check,
                           "first": self.sample(first), "last": self.sample(last)})
        other = [
            {"kind": kind, "source": source, "kickoff_utc": kickoff, "rows": count,
             "first_observed_utc": first[0], "first_host_utc": first[1] or None,
             "last_observed_utc": last[0], "last_host_utc": last[1] or None}
            for (kind, source, kickoff), (count, first, last) in sorted(
                self.other.items(), key=lambda item: item[1][1])
        ]
        return {"case": number, "gaps": sorted(name for name, value in gaps.items() if value),
                "occurrences_by_role": Counter(row["role"] for row in case["occurrences"]),
                "candidate_clocks_by_source": {source: sorted(terms) for source, terms in sources.items()},
                "fixture_list_windows": groups, "other_receipt_windows": other,
                "unknown_receipt_rows": self.other_unknown,
                "original_zone_and_parser_lineage": "NOT_PROVEN_BY_RETAINED_PROJECTION",
                "dependent_occurrence_recheck": "BLOCKED_KICKOFF_UNRESOLVED",
                "disposition": "QUARANTINE_RETAINED"}


def fixture_list_gaps(rows, clocks, *, detail=None):
    scheduled, finished = {}, {}
    distinct_terms = set()
    for row in rows:
        if row["kind"] != "FIXTURE_LIST":
            if detail is not None:
                detail.other_receipt(row)
            continue
        observed, host, kickoff = (utc(row[key]) for key in ("observed_utc", "host_utc", "kickoff_utc"))
        resource = row["resource"]
        if not isinstance(resource, str) or len(resource) > 256:
            raise ValueError("PROJECTION_FIXTURE_RESOURCE")
        if detail is not None:
            detail.fixture_list(row, observed, host, kickoff)
        distinct_terms.add((resource, kickoff))
        if len(distinct_terms) > 256:
            raise ValueError("PROJECTION_FIXTURE_TERMS_LIMIT")
        if observed <= host < kickoff and row["status"] == "scheduled":
            scheduled.setdefault(resource, set()).add(kickoff)
        if kickoff <= observed <= host and row["status"] == "finished":
            finished.setdefault(resource, set()).add(kickoff)
    terms = sorted({utc(clock) for times in clocks.values() for clock in times})
    return Counter({
        "NO_PRE_KICKOFF_LIST": int(not scheduled),
        "NO_SAME_SOURCE_TWO_SCHEDULE_TERMS": int(not any(len(terms) > 1 for terms in scheduled.values())),
        "NO_TIMED_FINISHED_LIST": int(not finished),
        "CONFLICTING_FINISHED_TERMS": int(len(set().union(*finished.values())) > 1),
        "NO_FINISHED_TERM_WITH_SAME_SOURCE_PRE_KICKOFF_LIST": int(
            not any(terms & scheduled.get(source, set()) for source, terms in finished.items())),
        "TWO_CANDIDATES_ONE_OR_TWO_HOURS_APART": int(
            len(terms) == 2 and (terms[1] - terms[0]).total_seconds() in {3600, 7200}),
        "NO_ORIGINAL_ZONE_AND_PARSER_LINEAGE_RECHECKED": 1,
    })


def offline(event, args):
    if event.startswith("socket.") or event in {"os.exec", "os.posix_spawn", "ctypes.dlopen"}:
        raise PermissionError("T16_NETWORK_OR_EXEC_DENIED")
    if event == "subprocess.Popen":
        executable, argv, cwd, _ = args
        if (executable != "/usr/bin/git" or len(argv) != 6 or argv[1] != "-C"
                or argv[3:] != ["rev-parse", "--verify", "HEAD"] or cwd is not None):
            raise PermissionError("T16_SUBPROCESS_DENIED")
    if event == "open":
        _, _, flags = args
        if flags is not None and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            raise PermissionError("T16_WRITE_DENIED")


class RedactedParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "T16_INPUT_INVALID\n")


def main(argv=None):
    parser = RedactedParser(description=__doc__)
    parser.add_argument("--code-ref", required=True)
    parser.add_argument("--p0-pid", action="append", type=int, default=[])
    parser.add_argument("--r13-pid", action="append", type=int, default=[])
    parser.add_argument("--esp-details", action="store_true")
    args = parser.parse_args(argv)
    if not HEX_SHA.fullmatch(args.code_ref) or any(pid <= 0 for pid in args.p0_pid + args.r13_pid):
        print("T16_INPUT_INVALID")
        return 2
    selected = {"P0": set(args.p0_pid), "R13": set(args.r13_pid)}
    sys.addaudithook(offline)
    kb3 = Path.home() / "KB3"
    started = datetime.now(timezone.utc).isoformat()
    try:
        live = live_report(Path("/proc"), kb3, selected)
    except ERRORS:
        live = {"status": "LIVE_OBSERVATION_UNAVAILABLE"}
    projection = projection_report(kb3, detailed=args.esp_details)
    snapshot = {
        "schema": "KB3_T16_4_P0_R13_LIVE_ACCESS_V1",
        "observed_from_utc": started, "observed_to_utc": datetime.now(timezone.utc).isoformat(),
        "runner_ref": args.code_ref, "live": live, "retained_projection": projection,
        "league_status": dict.fromkeys(LEAGUES, "BLOCKED"),
        "reservation_activation": False, "admission_proof": False,
    }
    print(json.dumps(snapshot | {"snapshot_sha256": digest(snapshot)}, sort_keys=True))
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
