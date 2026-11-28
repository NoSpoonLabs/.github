"""Keeps the shared files of every repository in the organisation equal to the copies in this repository.

Shared files: the three workflows that call the reusable workflows of this repository (from `sync/workflows/`).
Removed files: paths no repository may hold (`REMOVE`). Without `--apply` it only lists the repositories that differ.
With `--apply` it opens one pull request per such repository, from the branch `org-file-sync`; while that pull request
is open, it compares the branch instead and adds a commit there, so other commits on the branch stay.

Needs `gh`, signed in with write access to the repositories and the `workflow` scope.

    python sync/sync.py                  # dry run: list what differs
    python sync/sync.py --apply          # open or update the pull requests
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
TITLE = "Shared files from .github"
ROOT = Path(__file__).resolve().parent.parent

# Source in this repository -> path in every other repository.
FILES = {
    "sync/workflows/add-to-project.yml": ".github/workflows/add-to-project.yml",
    "sync/workflows/secret-scan.yml": ".github/workflows/secret-scan.yml",
    "sync/workflows/playbook-status.yml": ".github/workflows/playbook-status.yml",
}

# Paths no repository holds. CODEOWNERS requests a review, and with it sends an email, for every pull request.
REMOVE = {".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"}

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
    """Target paths that differ: path -> wanted content, or None for a path to remove."""
    wanted = {}
    for source, target in FILES.items():
        if target in SKIP.get(repo, set()):
            continue
        content = local(source)
        if remote(repo, target, ref) != content:
            wanted[target] = content
    for target in sorted(REMOVE):
        if remote(repo, target, ref) is not None:
            wanted[target] = None
    return wanted


def describe(wanted):
    return ", ".join(f"remove {p}" if c is None else p for p, c in wanted.items())


def body_for(repo, wanted):
    lines = [f"  - Removes `{p}`" if c is None else f"  - Adds or updates `{p}`" for p, c in wanted.items()]
    return ("## Changes\n- Files that `" + ORG + "/.github` keeps equal in every repository:\n" + "\n".join(lines)
            + "\n\n## How to test\n- Open a pull request: the checks «Add to project», «Secret scan» and "
              "«Playbook status» run.\n\n"
              f"## Proof\n- [x] `python sync/sync.py --repo {repo}` in `{ORG}/.github` listed these files as "
              "different from the shared state\n")


def commit_on(repo, ref, wanted):
    """One commit on top of the branch `ref` with the wanted changes; returns its sha."""
    head = gh([f"repos/{ORG}/{repo}/git/ref/heads/{ref}"])["object"]["sha"]
    tree = gh([f"repos/{ORG}/{repo}/git/commits/{head}"])["tree"]["sha"]
    entries = [{"path": p, "mode": "100644", "type": "blob",
                **({"sha": None} if c is None else {"content": c.decode("utf-8")})} for p, c in wanted.items()]
    new_tree = gh([f"repos/{ORG}/{repo}/git/trees", "-X", "POST"], {"base_tree": tree, "tree": entries})["sha"]
    return gh([f"repos/{ORG}/{repo}/git/commits", "-X", "POST"],
              {"message": TITLE, "tree": new_tree, "parents": [head]})["sha"]


def point_branch(repo, sha):
    """Points the sync branch at the commit, creating the branch when it does not exist."""
    try:
        gh([f"repos/{ORG}/{repo}/git/refs", "-X", "POST"], {"ref": f"refs/heads/{BRANCH}", "sha": sha})
    except GhError:
        # A branch left from an earlier sync whose pull request is closed: start it anew from the commit.
        gh([f"repos/{ORG}/{repo}/git/refs/heads/{BRANCH}", "-X", "PATCH"], {"sha": sha, "force": True})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="open or update the pull requests (default: dry run)")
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
            ref = BRANCH if open_prs else base
            wanted = differences(name, ref)
            if not wanted:
                note = f" (pull request open: {open_prs[0]['html_url']})" if open_prs else ""
                print(f"{name}: equal{note}")
                continue
            print(f"{name}: differs on {ref}: {describe(wanted)}")
            if not args.apply:
                continue
            sha = commit_on(name, ref, wanted)
            if open_prs:
                gh([f"repos/{ORG}/{name}/git/refs/heads/{BRANCH}", "-X", "PATCH"], {"sha": sha, "force": False})
                print(f"{name}: updated {open_prs[0]['html_url']} (check its description)")
            else:
                point_branch(name, sha)
                pr = gh([f"repos/{ORG}/{name}/pulls", "-X", "POST"],
                        {"title": TITLE, "body": body_for(name, wanted), "head": BRANCH, "base": base})
                print(f"{name}: opened {pr['html_url']}")
        except GhError as e:
            failed = True
            print(f"{name}: FAIL: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
