# AIAT Next Deployment Prep — supervised pack (no live changes yet)

Status: preparation only. This pack authorizes no build, restart, or live
checkout change by itself; the deployment window is a separate supervised
step. All inventories below were re-verified from the repo at prep time
(commands given so the window operator can repeat them).

## 1. Target commit and tree state

- **Target (deploy exactly this SHA):**
  `e01df24e61f5c8ed0681119c724b1246151832ad`
  ("Docs: record 2026-12-11/12 development wave …"), branch
  `agent/fix-review-p1` on `origin`.
- **Code baseline:** `96ef34e9` ("Fix: restore standalone output in dashboard
  next.config"). Verified: `96ef34e9` is an ancestor of `e01df24e`.
- **Live deploy checkout note (surprise, benign):** at prep time
  `/home/maaro/aiat-deploy` was at `46d47501` ("Docs: record supervised local
  deployment 74c978f7->96ef34e9"), i.e. one **docs-only** commit ahead of
  `96ef34e9` (`git diff --name-only 96ef34e9..46d47501` =
  `mas/docs/AIAT_CURRENT_RELEASE_LEDGER.md` only), and `46d47501` is an
  ancestor of the target. Running images therefore correspond to `96ef34e9`
  code; the live DB is at alembic `0049_worker_evidence_idempotency`
  (see §2). Rollback in §6 targets `46d47501` (functionally `96ef34e9`).
- **Frozen tree requirement:** the dev repo worktree
  (`/mnt/c/projects/aiat`) carries other programs' **uncommitted** changes.
  Deployment must therefore use a frozen committed tree, never a dirty
  worktree copy. In the deploy checkout, fetch and check out the exact SHA:

  ```sh
  cd /home/maaro/aiat-deploy
  git fetch origin agent/fix-review-p1
  git checkout e01df24e61f5c8ed0681119c724b1246151832ad
  git rev-parse HEAD   # must print e01df24e61f5c8ed0681119c724b1246151832ad
  ```

  No clean-worktree requirement applies to the dev repo; it applies to the
  deploy checkout at build time (build context = `mas/` of that checkout).
- **Range summary** `96ef34e9..e01df24e`: 38 files, +9316/−55. Top dirs:
  `mas/packages/mas-core` (11 files incl. tests), `mas/scripts/tests` (5),
  `mas/infra/compose` (3), `mas/apps/orchestrator-api` (3),
  `mas/schemas/http` (2 new), `scripts`, workflows, docs.
- **Noise already resolved:** `mas/packages/mas-core/mas_core/memory/storage.py`
  worktree bytes are byte-identical to `HEAD` bytes
  (`git show HEAD:…/storage.py | cmp - …/storage.py` → identical). Its diff
  in range is a real content change, not line-ending noise. No action.

## 2. Migration verification

Re-verified at prep:

```sh
git diff --name-only 96ef34e9..e01df24e -- mas/migrations/
# → (empty output)  — no migration added, removed, or edited in range
```

- Alembic head at target is unchanged:
  `mas/migrations/versions/0049_worker_evidence_idempotency.py`
  (`revision = "0049_worker_evidence_idempotency"`,
  `down_revision = "0048_worker_run_retry_lineage"`); it is the last
  `00NN_*.py` in `mas/migrations/versions/`.
- Therefore the live DB (already at `0049` from the previous supervised
  deployment to `96ef34e9`) needs **no migration step** in this window.
- During the window, confirm read-only before recreating anything:

  ```sh
  # launch from the deploy dir, aiat-wsl engine, mail-local profile (see §7 prelude)
  docker compose -f mas/infra/compose/docker-compose.yml --profile mail-local \
    exec -T postgres psql -U mas_user -d mas -tAc \
    "SELECT version_num FROM alembic_version;"
  # expected: 0049_worker_evidence_idempotency
  ```

  If it prints anything else, stop — the pack's "no migration" premise is
  false for the actual live DB.

## 3. Affected services / images

Rule used: a service image must be rebuilt iff its Dockerfile `COPY`s a path
changed in range. Changed runtime code paths in range are
`mas/packages/mas-core/mas_core/**` (6 files: `memory/storage.py`,
new `observability/otel_export.py`, `worker_registry/letta_adapter.py`,
`worker_registry/microsoft_agent_framework_adapter.py`, `workflow/__init__.py`,
`workflow/controller.py`) and `mas/apps/orchestrator-api/orchestrator_api/main.py`.
Everything else changed is tests, scripts (host-side checkers, not copied into
images except the pre-existing `check_runtime_adapter_conformance.py` copy,
unchanged), schemas/docs/CI.

| Compose service | Image (compose `image:` var) | Dockerfile COPYs changed path? | Action |
|---|---|---|---|
| `orchestrator-api` | `AIAT_ORCHESTRATOR_IMAGE_REF` | Yes — `packages/mas-core/` **and** `apps/orchestrator-api/` (`infra/docker/Dockerfile.orchestrator-api`) | **Rebuild + recreate** |
| `tool-service` | `AIAT_TOOL_SERVICE_IMAGE_REF` | Yes — `COPY packages/mas-core/ /tmp/mas-core/` (`Dockerfile.tool-service`) | **Rebuild + recreate** |
| `message-router` | `AIAT_MESSAGE_ROUTER_IMAGE_REF` | Yes — `COPY packages/mas-core/` (`Dockerfile.message-router`) | **Rebuild + recreate** |
| `team-*` (11 runners via `x-team-defaults`) | `AIAT_TEAM_RUNNER_IMAGE_REF` | Yes — `COPY packages/mas-core/` (`Dockerfile.team-runner`, anchor in `docker-compose.yml:56-59`) | **Rebuild once, recreate runners** |
| `identity-service` | `mas/identity-service:local` (stalwart overlay only) | Yes — `COPY packages/mas-core/` (`Dockerfile.identity-service`) | Rebuild **only if** the stalwart-local overlay is in scope; it is not a service in the main `docker-compose.yml` / `mail-local` stack, so no action for this window |
| `opencode-runtime` | `AIAT_OPENCODE_RUNTIME_IMAGE_REF` | No — `Dockerfile.opencode` copies only `infra/docker/opencode-entrypoint.sh` | No rebuild |
| `pm-gateway` | `AIAT_PM_GATEWAY_IMAGE_REF` | No — copies only `apps/pm-gateway/` (`Dockerfile.pm-gateway`), unchanged | No rebuild |
| `dashboard` | `AIAT_DASHBOARD_IMAGE_REF` | No — copies `apps/mas-dashboard/`, `teams/` (`Dockerfile.dashboard`); verified: `git diff --name-only 96ef34e9..e01df24e -- mas/apps/mas-dashboard/ mas/infra/docker/Dockerfile.dashboard` is **empty** | **No rebuild, no recreate required** (recreate procedure in §7 applies only if touched for another reason) |
| `redis-acl-init` | `AIAT_REDIS_ACL_INIT_IMAGE_REF` | No — copies only `redis-acl-init.sh` (`mas/infra/compose/Dockerfile.redis-acl-init`), unchanged | No rebuild; release-hold stub still applies (§7) |
| all others (`postgres`, `redis`, `pgbouncer`, `minio`, `litellm`, `omniroute`, `cloudflared`, init one-offs) | pinned upstream images | No build sections / unchanged | No action |

Note on `tool-service`/`message-router`: even if the changed `mas_core`
modules are only imported by some consumers at runtime, their Dockerfiles
`pip install` the whole `packages/mas-core/` tree, so the baked package would
be stale without a rebuild. Rebuild all four `mas-core` consumers above.

## 4. Config diffs in range — no functional runtime change

Verified via `git diff 96ef34e9..e01df24e -- mas/infra/compose/ .github/workflows/`:

- `mas/infra/compose/docker-compose.yml`: **+3 comment lines only** (above
  `container_name: mas-dashboard`, explaining serialized recreates). No
  service, port, env, volume, or network change.
- `mas/infra/compose/.env.example`: **new, documentation only** (dashboard
  port reference; the variable is commented out). Not read by compose.
- `mas/infra/compose/README.compose-runbook.md`: **new runbook doc**
  (dashboard recreate, `compose run` one-offs/migrations, restore drill,
  dashboard image contract). No runtime effect.
- `.github/workflows/aiat-ci.yml`: CI-only — `check_api_contract.py` →
  `check_api_contract_drift.py --json`, plus `check_adapter_factory_removal.py`
  and new script tests (`test_dashboard_image_contract.py`,
  `test_check_backup_restore_drill.py`, `test_check_adapter_factory_removal.py`,
  `test_check_certification_eval.py`). No deployment-runtime effect.
- `mas/.gitignore`: un-ignores the compose `.env.example` template. No
  runtime effect.

**Explicit statement: there is NO functional config change in range.**
The live `.env`, `docker-compose.yml` semantics, ports, and secrets handling
are untouched by this deployment; do not edit the live `.env` for this window
(the `AIAT_DEV_DASHBOARD_PORT=14000` prelude in §7 is a shell interpolation
value for the WSL deployment, already the standing practice, not a new config
change being introduced by this range).

## 5. Fresh backup procedure (current 0049 DB)

Take a **new** backup in the window — the existing
`/home/maaro/aiat-deploy-backups/20261211-201111/` backup is the previous
deployment's (`STATE.md`: alembic `0048`, projects=21, dump 44,943,417 bytes,
DB 323MB; its rollback tags `mas/<svc>:rollback-pre71b8458b` predate the
`96ef34e9` images and must not be relied on for rollback to the current
live code — see §6).

```sh
# 0. Sizing check: previous dump was ~45MB for a 323MB DB; require ample headroom
df -h /home/maaro/aiat-deploy-backups
BACKUP_DIR=/home/maaro/aiat-deploy-backups/$(date +%Y%m%d-%H%M%S)
mkdir -p "$BACKUP_DIR" && chmod 700 "$BACKUP_DIR"

# 1. Capture pre-deploy state (mirror the 20261211-201111/STATE.md pattern)
git -C /home/maaro/aiat-deploy rev-parse HEAD > "$BACKUP_DIR/deploy-head.txt"
git -C /home/maaro/aiat-deploy status --porcelain > "$BACKUP_DIR/git-status.txt" || true
cp /home/maaro/aiat-deploy/mas/infra/compose/docker-compose.yml "$BACKUP_DIR/"
cp /home/maaro/aiat-deploy/.env "$BACKUP_DIR/env.backup" && chmod 600 "$BACKUP_DIR/env.backup"

# 2. Quiesce writes briefly is NOT required for pg_dump consistency (single
#    transaction snapshot), but record the counts it saw:
docker compose -f /home/maaro/aiat-deploy/mas/infra/compose/docker-compose.yml \
  --profile mail-local exec -T postgres \
  psql -U mas_user -d mas -tAc \
  "SELECT version_num FROM alembic_version; SELECT count(*) FROM projects;"
# expected: 0049_worker_evidence_idempotency / projects count = N (record N)

# 3. Custom-format dump (same format check_backup_restore_drill.py restores)
docker compose -f /home/maaro/aiat-deploy/mas/infra/compose/docker-compose.yml \
  --profile mail-local exec -T postgres \
  pg_dump -U mas_user -d mas -Fc > "$BACKUP_DIR/mas-predeploy.dump"

# 4. Verify the dump before touching anything else
pg_restore --list "$BACKUP_DIR/mas-predeploy.dump" > /dev/null && echo "pg_restore --list OK"
ls -l "$BACKUP_DIR/mas-predeploy.dump"   # expect tens of MB; empty/small = FAIL, stop
```

Then run the restore drill against the **new** dump (disposable Postgres, no
host ports/volumes, never the live DB — `mas/scripts/check_backup_restore_drill.py`,
documented in `mas/infra/compose/README.compose-runbook.md` §"Backup restore
drill"), overriding its stale defaults (which point at the 0048 backup):

```sh
python3 /home/maaro/aiat-deploy/mas/scripts/check_backup_restore_drill.py --json \
  --dump "$BACKUP_DIR/mas-predeploy.dump" \
  --expect-alembic 0049_worker_evidence_idempotency \
  --expect-projects <N from step 2>
# expect: restore drill OK (exit 0)
```

Write a `STATE.md` into `$BACKUP_DIR` recording: deploy HEAD before, alembic,
projects count, dump size/TOC check, drill result, and the rollback image tags
from §6 step 1. A green drill proves restorability; it does not by itself
authorize restoring over the live DB.

## 6. Rollback procedure

Rollback targets the currently-live code: checkout `46d47501` (docs-only
delta over `96ef34e9`; functionally the `96ef34e9` deployment), images as
tagged in §5/§7 step 1.

1. **Tag current live images before rebuilding** (these are the rollback
   images; the older `rollback-pre71b8458b` tags in
   `/home/maaro/aiat-deploy-backups/20261211-201111/` are from the previous
   cycle and correspond to pre-`71b8458b` code — do not use them here):

   ```sh
   for s in orchestrator-api tool-service message-router team-runner dashboard opencode-runtime; do
     docker tag mas/$s:dev mas/$s:rollback-pre-e01df24e || true
   done
   docker images 'mas/*'   # confirm every rollback tag exists before proceeding
   ```

   (Adjust source names to the exact refs in the live `.env`
   `AIAT_*_IMAGE_REF` values if they differ from `mas/<svc>:dev`; record the
   resolved names in `$BACKUP_DIR/STATE.md`.)

2. **Code back:** in `/home/maaro/aiat-deploy`:
   `git checkout 46d47501` (== `96ef34e9` code + ledger doc).
3. **Images back:** retag `mas/<svc>:rollback-pre-e01df24e` → the `:dev` ref
   each service's `AIAT_*_IMAGE_REF` points at, then recreate those services
   (§7 sequence, dashboard serialized if touched).
4. **Database:** **no downgrade needed** — this range contains no migration
   (§2), so the DB schema at `0049` serves both old and new code. Do not run
   `alembic downgrade` for this rollback.
5. Verify per §8 (login 200 at 14000, health, counts unchanged).

Generic note for future windows: if a later deployment *does* add migrations,
rollback across them needs either an explicit `alembic downgrade <rev>` via
the runbook's one-off path (`docker compose exec orchestrator-api python -m
alembic downgrade <rev>` against the running container — see
`README.compose-runbook.md` §"One-off commands", respecting the
`redis-acl-init` hold and static IPs), or the destructive
`pg_restore` drop/create from the backup's `STATE.md`. Decide that in that
window's pack; it does not apply here.

## 7. Build commands and recreate sequence

Build **cert-style distinct tags first** (verification), promote to `:dev`
only at the window. Build context is `mas/` in the deploy checkout at the
exact target SHA (§1). Never build from the dirty dev worktree.

```sh
cd /home/maaro/aiat-deploy   # verify: git rev-parse HEAD == e01df24e61f5…
CERT=e01df24e61f5
cd mas
docker build -f infra/docker/Dockerfile.orchestrator-api -t mas/orchestrator-api:cert-$CERT .
docker build -f infra/docker/Dockerfile.tool-service     -t mas/tool-service:cert-$CERT .
docker build -f infra/docker/Dockerfile.message-router   -t mas/message-router:cert-$CERT .
docker build -f infra/docker/Dockerfile.team-runner      -t mas/team-runner:cert-$CERT .
# identity-service (stalwart overlay only, §3): only if that overlay is in scope
# docker build -f infra/docker/Dockerfile.identity-service -t mas/identity-service:cert-$CERT .
cd ..
```

Smoke the cert images off-line if desired (e.g. check the baked `mas_core`
contains `observability/otel_export.py`); full verification is §8 post-deploy.

**Window sequence** (aiat-wsl engine; verify daemon first; launch compose
from the deploy dir; always `--profile mail-local`):

```sh
cd /home/maaro/aiat-deploy/mas/infra/compose
# Prelude: throwaway interpolation-only secret for redis-acl-init + WSL dashboard port.
# REDIS_INIT_PASSWORD here is a throwaway interpolation value, never a real secret;
# the release-hold stub does not consume it to change behavior.
export REDIS_INIT_PASSWORD=throwaway-interpolation-only
export AIAT_DEV_DASHBOARD_PORT=14000

# 1. Fresh backup first (§5) and rollback tags (§6 step 1) — do not skip.
# 2. Promote cert images to the live :dev refs (confirm exact refs from .env):
for s in orchestrator-api tool-service message-router team-runner; do
  docker tag mas/$s:cert-$CERT mas/$s:dev
done
# 3. Recreate rebuilt services (serialized; one compose invocation at a time):
docker compose -f docker-compose.yml --profile mail-local \
  up -d --force-recreate orchestrator-api tool-service message-router
docker compose -f docker-compose.yml --profile mail-local \
  up -d --force-recreate team-exec-ceo team-exec-coo team-office-cfo team-office-cio \
    team-office-chrm team-office-cso team-office-cto team-dept-production \
    team-dept-system team-dept-qa team-dept-devops
```

- **`redis-acl-init` expectation:** the service is a governed fail-closed
  stub (`exit 78`, "under release hold" — `redis-acl-init.sh`,
  `README.compose-runbook.md`). If a recreate surfaces it, exit 78 is the
  expected, pre-existing state: record it, do not remove the stub or the ACL
  guards, and do not use `run --no-deps` tricks outside the runbook's
  documented one-off path.
- **Dashboard (only if touched):** fixed `container_name: mas-dashboard` —
  recreates must be serialized (parallel recreates race on the name; a stale
  container may need `docker rm -f mas-dashboard` after confirming it is the
  disposable dashboard). Per `README.compose-runbook.md` §"Dashboard
  recreate", then verify login at §8. In this range the dashboard image is
  unchanged (§3), so no dashboard recreate is required.
- **Expected interruption:** seconds, and only for the recreated services
  (dashboard unaffected unless touched). No DB migration pause.

## 8. Post-deploy verification checklist

```sh
cd /home/maaro/aiat-deploy/mas/infra/compose   # with §7 prelude exported
docker compose -f docker-compose.yml --profile mail-local ps
#   expect: rebuilt services healthy/running, no restart loops

curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:14000/login
#   expect: 200

docker compose -f docker-compose.yml --profile mail-local exec -T orchestrator-api \
  python -c "import urllib.request,sys; print(urllib.request.urlopen('http://localhost:8000/health',timeout=10).status)"
#   expect: 200
docker compose -f docker-compose.yml --profile mail-local exec -T orchestrator-api \
  python -c "import urllib.request; d=urllib.request.urlopen('http://localhost:8000/openapi.json',timeout=10).read(); print(len(d))"
#   expect: >0 bytes, no error (docs/schema surface served)

docker compose -f docker-compose.yml --profile mail-local exec -T postgres \
  psql -U mas_user -d mas -tAc "SELECT version_num FROM alembic_version; SELECT count(*) FROM projects;"
#   expect: 0049_worker_evidence_idempotency / projects = N (same N as §5 backup)

docker compose -f docker-compose.yml --profile mail-local logs --since 10m \
  orchestrator-api tool-service message-router 2>&1 | grep -iE 'traceback|fatal|panic' || echo "log scan clean"
```

Also confirm one team runner is healthy (`logs team-exec-ceo`) since the
team-runner image changed. Record all outputs in the new backup dir's
`STATE.md` (post-deploy section) before declaring the window done.

## 9. New checks to run pre/post

Both are new in this range and are the regression guards for the two
surfaces this wave touched (API contract drift umbrella; dashboard image
standalone-output contract):

```sh
# Drift umbrella (replaces check_api_contract.py in CI, .github/workflows/aiat-ci.yml)
python3 mas/scripts/check_api_contract_drift.py --json

# Dashboard image contract (next.config output:"standalone" + Dockerfile COPY)
python3 -m pytest mas/scripts/tests/test_dashboard_image_contract.py -q
```

Run both **pre-deploy** (from the target tree in the deploy checkout) and
again **post-deploy**; expect exit 0 / all passing both times. The dashboard
test is static (source + Dockerfile), so a pass post-deploy confirms the
deployed tree still carries the contract even though the dashboard image
itself is not rebuilt. For completeness, the backup restore drill in §5 is
the third new-check gate for this window.
