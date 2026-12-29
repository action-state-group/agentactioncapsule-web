#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Local check run before every push: the commands the pull_request and main CI jobs run.
# Not run here: dco (commit sign-off) and the term scans (neutrality.yml, leak-lint.yml), which
# need the NEUTRALITY_TERMS and LEAK_LINT_TERMS secrets; the scanners' self-test and unit tests
# run (the unit tests need uv, which supplies pytest).
set -euo pipefail
cd "$(dirname "$0")/.."

# neutrality.yml
python3 .github/neutrality_scan.py --self-test
uv run --quiet --with 'pytest>=8,<10' python -m pytest -q .github/test_neutrality_scan.py .github/test_leak_lint.py
# schemas.yml
python3 tools/check_schemas.py --upstream
# verify-bundle.yml
node --test tests/*.test.mjs
tools/vendor_verifier.sh --check
# docs-site.yml
python3 tools/check_pages.py
(cd docs-site && npm ci --no-audit --no-fund && npm run build && node scripts/check-site.mjs)
python3 tools/check_redirects.py
# google-tag.yml (needs docker: the check reads the pages the image serves)
scripts/check-google-tag.sh
