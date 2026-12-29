# OpenCode 1.19.6 permission defaults — evidence pack (G7 r1 follow-up)

Source of upstream schema: live `GET /doc` from candidate under runsc,
479667 bytes, sha256 eebb56042880e07c354e0ad0a31f70aab45f4663417b
(retained as `openapi-1.19.6.json` in this directory), 162 paths, 472 schemas.

## Upstream default posture (1.19.6 schema)

- `PermissionAction` enum: `allow | deny | ask`.
- `PermissionConfig` (via `Config.permission`): per-tool rules for
  `read, edit, glob, grep, list, bash, task, external_directory, todowrite,
  question, ...` each `PermissionRuleConfig` = action or per-pattern object
  (`PermissionObjectConfig`: pattern → action).
- `PermissionRuleset` = ordered rules `{permission, pattern, action}`;
  OpenCode resolves the **last matching rule** (AIAT comment, below).
- Enforcement events: `permission.asked` / `permission.replied`
  (+ v2 `permission.v2.asked|replied`); replies enum `once | always | reject`.
  A tool call whose action is `ask` surfaces as `permission.asked` and blocks
  pending reply; `deny` blocks outright; only `allow` (or an approved reply)
  executes natively.

## AIAT override posture (deny-by-default + bridge-only)

`mas_core/worker_registry/runtime_adapters.py` session-create payload
(lines 2345-2358):

```python
# OpenCode's native filesystem/shell/web tools are not an AIAT
# tool bridge.  Start every session deny-by-default; a certified
# run-scoped MCP bridge may be added by the immutable runtime
# config and will still surface permission requests to AIAT.
# OpenCode resolves the last matching permission rule.  Native
# tools remain denied while the single run-scoped MCP facade is
# explicitly allowed.
"permission": [
    {"permission": "*", "pattern": "*", "action": "deny"},
    {"permission": f"{bridge_name}_aiat_tool", "pattern": "*", "action": "allow"},
],
```

Consequences:

1. Every native tool (`bash`, `edit`, `read`, ...) matches wildcard `deny`
   first and no later allow exists for it → natively denied regardless of
   model/tool-call content.
2. The **only** allow is the run-scoped MCP bridge facade
   (`<bridge>_aiat_tool`); bridge invocations still surface
   `permission.asked` → mapped to AIAT `WorkerToolRequest`
   (`approval_required=True`, adapter line ~2652) → AIAT grant check in
   tool-service before execution. Native exposure therefore requires an
   AIAT-side allow; the model cannot self-grant.
3. Probe corroboration (candidate, 2026-12-29): `GET /config` shows
   `plugin=[]`, no permission grants in generated runtime config;
   prompt_async fixture turn produced no native tool execution and no
   `permission.asked` (text-only fixture model).

## Disposition

Closes the "deny-by-default not directly exercised" residual from the
initial probe by code+schema evidence. Remaining operator acceptance:
none specific to permission posture (see candidate-certification.json).
