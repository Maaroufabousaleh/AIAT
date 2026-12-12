# Compose runbook — dashboard, one-offs, and restore drill

Operational notes for `docker-compose.yml` in this directory. These
procedures deliberately do **not** weaken any control: the
`redis-acl-init` release-hold stub, the Redis ACL guards, authenticated /
deny-by-default service settings, and the static-IP isolation on the
sandbox gateway network all stay as they are.

## Dashboard port (4000 default vs 14000 deployed)

`docker-compose.yml` publishes `"${AIAT_DEV_DASHBOARD_PORT:-4000}:3000"`.
Unset, the dashboard is on host port **4000**. The WSL `aiat-wsl`
deployment serves operators on **14000** (`127.0.0.1:14000`), so that
deployment sets `AIAT_DEV_DASHBOARD_PORT=14000` in the repo-root `.env`
(the file the compose `env_file` entries point at, `../../../.env`) or in
the shell environment. See `.env.example` in this directory. Changing the
value silently changes where the dashboard appears — always set it
explicitly and recreate (below), never edit the compose default ad hoc.

## Dashboard recreate (`container_name: mas-dashboard`)

The dashboard pins `container_name: mas-dashboard`, so only one container
with that name may exist. Parallel recreates (two shells, or two compose
projects) race: the second create fails with a name conflict instead of
restarting anything.

Procedure — serialize, and clear a stale/orphaned container first:

```sh
cd mas/infra/compose   # or use -f from anywhere; run one recreate at a time
docker compose -f docker-compose.yml --profile mail-local stop dashboard
docker compose -f docker-compose.yml --profile mail-local up -d --force-recreate dashboard
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:${AIAT_DEV_DASHBOARD_PORT:-4000}/login   # expect 200
```

If `up` still reports a name conflict, a container named `mas-dashboard`
from another compose project (or a crashed recreate) is holding the name.
Confirm it is the dashboard and disposable (`docker ps -a --filter name=mas-dashboard`,
`docker inspect mas-dashboard`), then remove just it and retry the `up`:

```sh
docker rm -f mas-dashboard
docker compose -f docker-compose.yml --profile mail-local up -d --force-recreate dashboard
```

Do not run two compose projects against the same `container_name`
services (dashboard and the `mas-team-*` runners) concurrently.

## One-off commands (`compose run`) and migrations

Two compose features block naive `docker compose run <service>`:

1. **`redis-acl-init` release hold.** The service's entrypoint is a
   governed fail-closed stub (`exit 78`, "under release hold"). Services
   that `depends_on: redis-acl-init: condition: service_completed_successfully`
   (message-router, tool-service, …) therefore cannot start through the
   normal dependency path while the hold is in place. Do not remove the
   stub or the ACL guards to work around it. For a legitimate one-off
   (e.g. an Alembic migration or a diagnostic command), skip compose
   service dependencies explicitly and make sure the backing services
   you actually need are already up:

   Preferred path — run the migration in the already-running container
   (this also avoids the static-IP conflict in point 2 below, since the
   one container owning the IP is the one executing the command):

   ```sh
   docker compose -f docker-compose.yml --profile mail-local up -d orchestrator-api
   docker compose -f docker-compose.yml --profile mail-local exec orchestrator-api \
       python -m alembic upgrade head
   ```

   `run --no-deps` against `orchestrator-api` is **not** equivalent: it
   is only valid when `orchestrator-api` is stopped (so its static IP is
   free — see point 2), and starting it the normal way may itself be
   blocked by the `redis-acl-init` hold via its transitive
   `message-router` dependency. Only in that stopped case may you use:

   ```sh
   docker compose -f docker-compose.yml --profile mail-local up -d postgres redis pgbouncer
   docker compose -f docker-compose.yml --profile mail-local stop orchestrator-api  # free the static IP first
   docker compose -f docker-compose.yml --profile mail-local run --no-deps --rm orchestrator-api \
       python -m alembic upgrade head
   ```

2. **Static IPs.** `tool-service`, `litellm`, `opencode-runtime`, and
   `orchestrator-api` pin `ipv4_address` on the sandbox gateway network.
   `compose run` would create a *second* container claiming the same IP
   and fails. Prefer `docker compose exec <service> <cmd>` against the
   running container for diagnostics. Use `run --no-deps` only for
   services without a static IP (and still expect the dependency note
   above). Never "fix" this by deleting the static IPs — they are the
   isolation boundary for the gateway network. Stopping the owning
   service to reuse its IP is disruptive and needs the same care as any
   production restart.

## Backup restore drill

`mas/scripts/check_backup_restore_drill.py` restores a pg_dump
custom-format backup into a **disposable** Postgres container — no host
ports published, no named volumes, never the live database — then checks
`alembic_version` and the `projects` count and always removes the
container (success and every failure path):

```sh
python3 mas/scripts/check_backup_restore_drill.py --json
# 2026-12-11 pre-deploy backup defaults:
#   dump: /home/maaro/aiat-deploy-backups/20261211-201111/mas-predeploy.dump
#   expect alembic 0048_worker_run_retry_lineage, projects=21 (see that
#   directory's STATE.md). Override with --dump/--expect-alembic/--expect-projects.
```

Run it before relying on a backup for rollback, and after any change to
backup tooling. A green drill proves the dump restores; it does not by
itself authorize restoring over a live database — that remains the
destructive `pg_restore` drop/create procedure in the backup's
`STATE.md`.

## Dashboard image contract (standalone output)

`infra/docker/Dockerfile.dashboard` copies `/app/.next/standalone` from
its builder stage, which Next only emits when `next.config.mjs` sets
`output: "standalone"` (lost once on 2026-12-11, breaking the build).
Guard regression:

```sh
python3 -m pytest mas/scripts/tests/test_dashboard_image_contract.py -q
```

The test fails if the config drops `output: "standalone"` or if the
Dockerfile's standalone COPY disappears.
