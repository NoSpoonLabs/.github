# .github

Shared files of the organisation's repositories: the issue and pull request templates, CODEOWNERS and reusable
workflows.

## Reusable workflows

In `.github/workflows/`, each also runs on this repository's own pull requests:

- `add-to-project.yml`: adds a new pull request to the organisation's project (needs the secret `PROJECT_TOKEN`).
- `secret-scan.yml`: gitleaks and a check for absolute local paths on the commits of a pull request.
- `playbook-status.yml`: fails while a ready pull request holds a Playbook status file.

## Files kept equal in every repository

`sync/sync.py` compares every other repository of the organisation with the shared copies here and opens one pull
request per repository that differs: `.github/CODEOWNERS` of this repository and the three workflows in
`sync/workflows/`, which call the reusable workflows above. `SKIP` in the script names the paths a repository keeps
on its own.

```
python sync/sync.py           # dry run: list what differs
python sync/sync.py --apply   # open the pull requests
```

A new repository gets the files with the next run; change a shared file here first, then run the script.
