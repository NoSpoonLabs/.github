# .github

Shared files of the organisation's repositories: the issue and pull request templates and the reusable workflow.

## Reusable workflow

`.github/workflows/pr-checks.yml` holds every check of a pull request in one job, because GitHub bills each job as at
least one full minute. It also runs on this repository's own pull requests and by hand (`workflow_dispatch`, the secret
scan then covers the full history):

- Secret scan: gitleaks and a check for absolute local paths on the commits of a pull request.
- Playbook status: fails while the pull request holds a Playbook status file.

A draft pull request starts no job; the checks run once it is ready for review. A new check becomes a step of this job,
not a workflow of its own.

The open pull requests of all repositories: the search
[`is:pr is:open org:NoSpoonLabs`](https://github.com/pulls?q=is%3Apr+is%3Aopen+org%3ANoSpoonLabs), no workflow adds
them to a project.

## Files kept equal in every repository

`sync/sync.py` compares every other repository of the organisation with the shared copies here and opens one pull
request per repository that differs: the workflow in `sync/workflows/`, which calls the reusable workflow above.
`REMOVE` in the script names the paths no repository holds (CODEOWNERS: no review request and email for every
pull request; the three former callers). While a pull request of the sync is open, the next run adds a commit to its
branch; other commits there stay.

```
python sync/sync.py           # dry run: list what differs
python sync/sync.py --apply   # open or update the pull requests
```

A new repository gets the files with the next run; change a shared file here first, then run the script.
