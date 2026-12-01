# Agent notes

## Before every push

Run `scripts/check.sh` (about a minute on an Apple-silicon Mac, most of it the docs build). It runs what CI runs on pull requests and main, except the DCO sign-off check and the two term scans (neutrality and leak-lint), which need the `NEUTRALITY_TERMS` and `LEAK_LINT_TERMS` secrets (the neutrality scanner's self-test runs).
