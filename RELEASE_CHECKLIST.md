# Release checklist

- [ ] Review existing ignore rules before replacing or merging the supplied file.
- [ ] Verify Git root is the project folder.
- [ ] Review `git status --short --untracked-files=all` and `git add --dry-run .` before staging.
- [ ] Confirm no secrets, private scripts, production data, personal contact information, backup files or unlicensed assets will be published. Inspect source and test fixtures too.
- [ ] Verify clean backend install using requirements.txt and `npm ci` in a separate clean checkout; run health and provider tests.
- [ ] Verify PDF exports, approval gates, cancellation and persistence with a disposable project.
- [ ] Choose license and repository visibility. Use a private repository initially if uncertain.
- [ ] Stage reviewed files, inspect `git diff --cached --stat` and `git diff --cached` locally, then commit.
- [ ] Create an empty GitHub repository, add its actual remote URL, push main, then tag v1.0.0 after verification.

Do not publish this checklist's completion claims until checks have actually passed. Do not upload real API keys or production data. No public deployment is included.
