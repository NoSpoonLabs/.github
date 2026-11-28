"""Keeps the shared files of every repository in the organisation equal to the copies in this repository.

Shared files: CODEOWNERS (from this repository's own `.github/CODEOWNERS`) and the three workflows that call the
reusable workflows of this repository (from `sync/workflows/`). Without `--apply` it only lists the repositories whose
files differ. With `--apply` it opens one pull request per such repository, from the branch `org-file-sync`; a
repository that already has an open pull request from that branch is left alone.

Needs `gh`, signed in with write access to the repositories and the `workflow` scope.

    python sync/sync.py                  # dry run: list what differs
    python sync/sync.py --apply          # open the pull requests
    python sync/sync.py --repo Konfetti  # only this repository (may repeat)
"""
import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

ORG = "NoSpoonLabs"
BRANCH = "org-file-sync"
TITLE = "Shared workflows and CODEOWNERS from .github"
ROOT = Path(__file__).resolve().parent.parent

# Source in this repository -> path in every other repository.
FILES = {
    ".github/CODEOWNERS": ".github/CODEOWNERS",
    "sync/workflows/add-to-project.yml": ".github/workflows/add-to-project.yml",
    "sync/workflows/secret-scan.yml": ".github/workflows/secret-scan.yml",
    "sync/workflows/playbook-status.yml": ".github/workflows/playbook-status.yml",
}

# Paths a repository keeps on its own. HomeAssistant-Water-Reminder runs its secret scan inline (it also scans
# pushes to main) under the check name its ruleset requires, so a second, shared scan would only duplicate it.
SKIP = {
    "HomeAssistant-Water-Reminder": {".github/workflows/secret-scan.yml"},
}

# Repositories the sync never touches: this one holds the reusable workflows at the same paths.
EXCLUDE = {".github"}


class GhError(Exception):
    pass


def gh(args, body=None):
    """Runs `gh api` and returns the parsed JSON; a body goes in as JSON on stdin."""
    cmd = ["gh", "api", "-H", "Accept: application/vnd.github+json", *args]
    if body is not None:
        cmd += ["--input", "-"]
    p = subprocess.run(cmd, input=None if body is None else json.dumps(body), capture_output=True, text=True,
                       encoding="utf-8")
    if p.returncode != 0:
        raise GhError((p.stdout.strip() or p.stderr.strip())[:300])
    return json.loads(p.stdout) if p.stdout.strip() else None


def local(path):
    """Content of a source file with LF line ends, as git stores it."""
    return (ROOT / path).read_bytes().replace(b"\r\n", b"\n")


def remote(repo, path, ref):
    """Content of a file on a branch of a repository, or None when it does not exist."""
    try:
        data = gh([f"repos/{ORG}/{repo}/contents/{path}?ref={ref}"])
    except GhError as e:
        if '"status":"404"' in str(e):
            return None
        raise
    return base64.b64decode(data["content"])


def differences(repo, ref):
    """Target paths whose content differs from the source, with the wanted content."""
    wanted = {}
    for source, target in FILES.items():
        if target in SKIP.get(repo, set()):
            continue
        content = local(source)
        if remote(repo, target, ref) != content:
            wanted[target] = content
    return wanted


def open_pr(repo, base, wanted):
    """Commits the wanted files on the sync branch (one commit) and opens the pull request; returns its URL."""
    head = gh([f"repos/{ORG}/{repo}/git/ref/heads/{base}"])["object"]["sha"]
    tree = gh([f"repos/{ORG}/{repo}/git/commits/{head}"])["tree"]["sha"]
    entries = [{"path": p, "mode": "100644", "type": "blob", "content": c.decode("utf-8")} for p, c in wanted.items()]
    new_tree = gh([f"repos/{ORG}/{repo}/git/trees", "-X", "POST"], {"base_tree": tree, "tree": entries})["sha"]
    commit = gh([f"repos/{ORG}/{repo}/git/commits", "-X", "POST"],
                {"message": TITLE, "tree": new_tree, "parents": [head]})["sha"]
    try:
        gh([f"repos/{ORG}/{repo}/git/refs", "-X", "POST"], {"ref": f"refs/heads/{BRANCH}", "sha": commit})
    except GhError:
        # A branch left from an earlier run without an open pull request: point it at the new commit.
        gh([f"repos/{ORG}/{repo}/git/refs/heads/{BRANCH}", "-X", "PATCH"], {"sha": commit, "force": True})
    changes = "\n".join(f"- `{p}`" for p in wanted)
    body = (f"## Changes\n- Files that `{ORG}/.github` keeps equal in every repository:\n"
            + "\n".join(f"  {line}" for line in changes.splitlines())
            + "\n\n## How to test\n- Open a pull request: the checks «Add to project», «Secret scan» and "
              "«Playbook status» run, and the review request goes to the code owner.\n\n"
              f"## Proof\n- [x] `python sync/sync.py --repo {repo}` in `{ORG}/.github` listed these files as "
              "different from the shared copies\n")
    pr = gh([f"repos/{ORG}/{repo}/pulls", "-X", "POST"], {"title": TITLE, "head": BRANCH, "base": base, "body": body})
    return pr["html_url"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="open the pull requests (default: dry run)")
    parser.add_argument("--repo", action="append", help="only this repository; may repeat")
    args = parser.parse_args()

    repos = gh([f"orgs/{ORG}/repos?per_page=100&type=all"])
    names = sorted(r["name"] for r in repos if not r["archived"] and r["name"] not in EXCLUDE)
    if args.repo:
        unknown = set(args.repo) - set(names)
        if unknown:
            sys.exit(f"unknown or excluded repository: {', '.join(sorted(unknown))}")
        names = [n for n in names if n in args.repo]

    by_name = {r["name"]: r for r in repos}
    failed = False
    for name in names:
        base = by_name[name]["default_branch"]
        try:
            open_prs = gh([f"repos/{ORG}/{name}/pulls?state=open&head={ORG}:{BRANCH}"])
            if open_prs:
                print(f"{name}: pull request already open: {open_prs[0]['html_url']}")
                continue
            wanted = differences(name, base)
            if not wanted:
                print(f"{name}: equal")
                continue
            print(f"{name}: differs: {', '.join(wanted)}")
            if args.apply:
                print(f"{name}: opened {open_pr(name, base, wanted)}")
        except GhError as e:
            failed = True
            print(f"{name}: FAIL: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
