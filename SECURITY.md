# Security

Run on loopback only. The local application is not designed as a publicly accessible multi-user service. Do not expose Uvicorn or the Vite server to the internet. Before any hosted deployment add authentication, authorization, upload validation review, rate limiting, secret management and tenant isolation.

Keep `.env.local`, database, documents, generated images, logs, backup source and real production information out of Git. Never put keys in frontend variables or screenshots. Rotate any key that was exposed, even if later deleted. Review provider privacy policies before submitting confidential scripts. Provider quotas are not a spending guarantee.

Dependency checks: `npm audit`, `python -m pip check`, `python -m pip_audit` (install auditing tool separately). Zero reported findings does not establish absence of vulnerabilities.

Report security issues privately to the repository owner; do not include keys or personal production data in public issues. No dedicated reporting address has been designated.
