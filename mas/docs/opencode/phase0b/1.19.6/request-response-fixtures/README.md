# OpenCode 1.19.6 request/response fixtures

`live-interface-summary.json` records sanitized operation status and behavior,
never request/response bodies, prompts, source files, unredacted headers, or
credentials. For 1.19.6-r1 the summary was derived from the retained candidate
runtime probe data (`candidate-triage.json`). Its SHA-256 is bound into
`live-certification-evidence.json` and checked before approval.
