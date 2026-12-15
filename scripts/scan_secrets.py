"""Scan visible worktree files and every reachable Git blob. Print paths only."""
import re
import subprocess
import sys
from pathlib import Path

PATTERN = re.compile(
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|AIza[A-Za-z0-9_-]{35}|"
    rb"GOCSPX-[A-Za-z0-9_-]{20,}|(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]{30,}|"
    rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}|\bEAA[A-Za-z0-9]{35,}|1//[A-Za-z0-9_-]{22,}|"
    rb"ya29\.[A-Za-z0-9_-]{24,}|\bsk-(?:proj-)?[A-Za-z0-9_-]{25,}|"
    rb"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{15,}"
)
ASSIGNMENT = re.compile(
    rb"(?:\b(?:client_secret|access_token|refresh_token|app_secret|webhook_secret|api_key|"
    rb"owner_token|verify_token|db_password)[\"']?\s*[:=]\s*[\"']|"
    rb"(?:postgres(?:ql)?(?:\+[a-z0-9]+)?|mysql|redis)://[^\s:/]+:)"
    rb"([A-Za-z0-9_./+%=-]{12,})", re.I,
)
DUMMY = (b"dummy", b"audit-", b"test-", b"fixture", b"placeholder", b"example")


def git(*args):
    return subprocess.check_output(["git", *args])


def suspicious(data):
    return PATTERN.search(data) or any(
        not any(marker in value.lower() for marker in DUMMY)
        and re.search(rb"[0-9]", value) and len(set(value)) >= 10
        for value in ASSIGNMENT.findall(data)
    )


def main():
    count = 0
    findings = set()
    for name in set(git("ls-files", "-c", "-o", "--exclude-standard", "-z").split(b"\0")) - {b""}:
        path = Path(name.decode())
        if path.is_file() and not path.is_symlink():
            count += 1
            if suspicious(path.read_bytes()):
                findings.add(str(path))
    checked = set()
    for entry in git("ls-files", "--stage", "-z").split(b"\0"):
        if entry:
            meta, name = entry.split(b"\t", 1)
            _, oid, _ = meta.split()
            if oid not in checked and suspicious(git("cat-file", "blob", oid.decode())):
                findings.add(name.decode())
            checked.add(oid)
    for commit in git("rev-list", "--all").splitlines():
        for entry in git("ls-tree", "-rz", commit.decode()).split(b"\0"):
            if not entry:
                continue
            meta, name = entry.split(b"\t", 1)
            _, kind, oid = meta.split()
            if kind == b"blob" and oid not in checked:
                checked.add(oid)
                if suspicious(git("cat-file", "blob", oid.decode())):
                    findings.add(name.decode())
    for name in sorted(findings):
        print(name)
    print(f"Scanned {count} worktree paths and {len(checked)} index and history blobs.")
    return bool(findings)


if __name__ == "__main__":
    sys.exit(main())
