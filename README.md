# .github

Shared files of the organisation's repositories: the issue and pull request templates and reusable workflows.

## Reusable workflows

In `.github/workflows/`, each also runs on this repository's own pull requests; secret scan and Playbook status also
run by hand (`workflow_dispatch`, the secret scan then covers the full history):

- `add-to-project.yml`: adds a new pull request to the organisation's project (needs the secret `PROJECT_TOKEN`).
- `secret-scan.yml`: gitleaks and a check for absolute local paths on the commits of a pull request.
- `playbook-status.yml`: fails while a ready pull request holds a Playbook status file.

## Files kept equal in every repository

`sync/sync.py` compares every other repository of the organisation with the shared copies here and opens one pull
request per repository that differs: the three workflows in `sync/workflows/`, which call the reusable workflows
above. `REMOVE` in the script names the paths no repository holds (CODEOWNERS: no review request and email for every
pull request), `SKIP` the paths a repository keeps on its own. While a pull request of the sync is open, the next run
adds a commit to its branch; other commits there stay.

```
python sync/sync.py           # dry run: list what differs
python sync/sync.py --apply   # open or update the pull requests
```

A new repository gets the files with the next run; change a shared file here first, then run the script.
