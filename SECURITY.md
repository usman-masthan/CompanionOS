# Security

Keep credentials and private workspace data out of this public repository. Use a private local environment file for configuration. Use only synthetic fixtures in tests and audit evidence.

Enable the local check with `git config core.hooksPath .githooks`. Run `python3 scripts/scan_secrets.py` before pushing. The scanner checks reachable Git blobs and eligible workspace files and reports paths only. Pattern checks have limits. Review changes for private information as well.

Report a suspected vulnerability privately through GitHub's private vulnerability reporting when enabled, or contact the repository owner privately. Share the affected version and impact with synthetic details. If a credential was exposed, revoke and rotate it.
