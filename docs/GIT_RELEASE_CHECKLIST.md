# First private GitHub release

Keep the repository private initially. Before committing, copy only `.env.example` templates, run all release checks, inspect `.gitignore`, review the secret scan results, and verify that no runtime volumes, dumps, generated artifacts, logs, certificates, or editor files are staged.

Run these commands manually from the repository root; do not skip the staged diff review:

```bash
git init
git branch -M main
git add .
git status
git diff --cached
git commit -m "Prepare IncidentLoom portfolio release"
git remote add origin git@github.com:YOUR_ACCOUNT/incidentloom.git
git push -u origin main
```

Create the GitHub repository as **private** before adding the remote. Enable secret scanning if available. Search the staged tree for provider keys, passwords, database URLs, signing/reset secrets, email credentials, private URLs, dumps, and generated data without printing suspected values into shared logs. Make the repository public only after deployment verification and a final independent secret/security review.
