# The deployment (A11.2, Track A)

**Status (Nov 28):** live at https://policylens.icyriver-f9328f3b.northcentralus.azurecontainerapps.io since Nov 23, on Track C's Azure for Students subscription (D-018: any member's can host), in `northcentralus`. It serves main's image; Track C redeploys after a merge that changes the service.

**Since Dec 4 (A13.1)** the default run is C11.1's advisory arm on the same 40 cases, `2026-11-25-stage2-ablation-validation-silver-advisory`: D-064 switched auto-approval off, so the URL shows what read 2 reports. It went live at Track C's redeploy on Dec 4 (image `f5f3bc7a78c4`). `/health` shows the advisory run, 40 cases, `"stage2_mode": "advisory"` and `"live": false`.

The service (`docs/specs/api.md`) and its review report (`docs/specs/review-report.md`) run on Azure Container Apps. They serve one logged run read-only: 40 silver validation cases, which nobody gold-labels. Until Dec 4 that was the gated `-d059` run. They run without `--live`, so there are no local models, no API key and no `.env` (D-018, D-059). The choices are recorded in D-062.

## Before you start (the deployer)

- **Windows,** with Windows PowerShell 5.1 or PowerShell 7.
- **Docker Desktop, running.** The image is built on your machine, because ACR Tasks (`az acr build`) don't run on Azure for Students.
- **The Azure CLI:** `winget install Microsoft.AzureCLI`, then `az login`. If you have more than one subscription, run `az account set --subscription <id>` to pick the one to bill.
- **`uv` and `git`,** and a clean checkout of main (`git switch main`, then `git pull`). The bundle refuses code that isn't committed.

## Deploying

From the repository's root:

```powershell
powershell -ExecutionPolicy Bypass -File infra\azure\deploy.ps1 -ResourceGroup policylens-rg -Location northcentralus -AppName policylens
```

| Parameter | Default | What it is |
|---|---|---|
| `-ResourceGroup` | `policylens-rg` | Every resource goes in it, so deleting it removes them all |
| `-Location` | `northcentralus` | The region, where the resource group already is. It must be one your subscription allows (below) |
| `-AppName` | `policylens` | The container app; the environment is `<AppName>-env` |
| `-Run` | `evals/results/2026-11-25-stage2-ablation-validation-silver-advisory` | The logged run to serve |
| `-MinReplicas` | `0` | `1` keeps a replica warm (for a presentation); `0` scales to zero |

The first run takes about 10 minutes. It's safe to run again: what exists is kept, and the app gets the new image. Run it again after a merge that changes the service.

**What it does:**
0. Checks the tools and shows the subscription it will bill.
1. Bundles the run (below).
2. Registers the resource providers.
3. Creates the resource group.
4. Creates a Basic container registry, builds the image with Docker and pushes it.
5. Creates a storage account and a 1 GiB Azure Files share for the review log.
6. Creates the Container Apps environment in workload-profiles mode (no Log Analytics), waits until it's provisioned, and adds the share to it. It stops on an environment in any other mode, such as Express (below).
7. Creates the app (external HTTPS, port 8000, 0.25 vCPU, 0.5 GiB, max replicas 1), and mounts the share at `/mnt/overrides`.
8. Checks `/health` and that the review log is on the share, then prints the URL.

**If step 3 fails with `RequestDisallowedByAzure`,** your subscription can't deploy to that region. Azure for Students allows a few regions per subscription: the portal lists them under Policy, Assignments, "Allowed resource deployment regions". Rerun with `-Location` set to one of them. Track C's subscription allowed `northcentralus`, `germanywestcentral`, `norwayeast`, `spaincentral` and `denmarkeast` on Nov 23, and blocked `eastus`; each subscription has its own list.

**Step 6 and Express mode.** New Container Apps environments can default to Express mode, which can't mount an Azure Files share or use workload profiles (Microsoft's Container Apps express overview). Track C met this on Nov 23. They deleted the Express environment and recreated it with an `az rest` PUT that sets `environmentMode` to `WorkloadProfiles`. The CLI can't do either step: `az containerapp env create` has no way to ask for the mode, and `env show` doesn't return it, because `environmentMode` is new in API version `2026-03-02-preview` (#75). So step 6 works as Track C did:
- if the environment doesn't exist, it creates it with a REST PUT at that API version (`environmentMode: WorkloadProfiles`, one Consumption profile, no log destination);
- it polls a REST GET until the environment is provisioned;
- it reads `properties.environmentMode` with a REST GET, and stops unless it's `WorkloadProfiles`. The error says to delete the app and the environment and rerun.

If the mount in step 7 still fails as unsupported, do the same.

**For a presentation,** rerun with `-MinReplicas 1` an hour before, so the first visitor doesn't wait for a cold start (10 to 20 seconds). Rerun with `-MinReplicas 0` after.

**Its logs:** `az containerapp logs show --name policylens --resource-group policylens-rg --type console` (or `--type system` for image pulls and mounts).

## The bundle (D-062)

The image is never built from the repository. `policylens.api.deploy bundle` stages an allowlist in `.cache/deploy/bundle/` (git-ignored), and the build gets that folder and nothing else:

- **the code:** the tracked files under `pyproject.toml`, `uv.lock`, `README.md`, `policylens/`, `web/templates/`, `web/static/` and `infra/Dockerfile`, refused if any differs from the last commit;
- **the run:** its `config.json` and `decisions.jsonl` (not its metrics or trace);
- **the run's inputs that the service opens:** its case file (`data/cases/dev/validation.jsonl`) and its tree file (`data/criteria/criteria_tree.v1.json`).

Every guard of the service runs first (D-059): no holdout read, path or case, the recorded files by SHA-256, one decision per case, and the tree. The bundle then loads as a run on its own. `BUNDLE.json` lists each file with its SHA-256, the commit and the run.

**Never bundled:** the holdout, the gold labels (the run records `data/gold/silver_dev.jsonl` but the service never opens it), the manifests, `.env`, `.cache/`, and anything else in the working tree.

```bash
uv run python -m policylens.api.deploy bundle  # the default run
```

## The image (`infra/Dockerfile`)

- Python 3.12.10 (the runs' Python) and uv 0.13.6 (which wrote the lock).
- **The locked dependencies,** without the dev group and with the `serve` extra only. No torch.
- **Not root:** it runs as uid 1000.
- **`$POLICYLENS_RUN`** names the run, and `--run` defaults to it. **`$POLICYLENS_OVERRIDE_LOG`** is `/mnt/overrides/<run>.jsonl`.
- It runs `python -m policylens.api.app --host 0.0.0.0 --port 8000`.

## The review log on Azure (D-061)

- **The share** is mounted at `/mnt/overrides`, with uid 1000 as its owner. The log survives restarts, new images and scale-to-zero.
- **One replica at most.** The log's lock covers one process, so a second replica could interleave its lines.
- **At start-up,** the service checks that it can append to the log, and reports any lines it can't read. It won't start on a log it can't write.
- **The cap:** 2 MB, about 1,400 overrides. Past it, an override is refused (507), and the logged ones stay.
- **Reading it:** `/log` on the site, `/overrides` as JSON, or the share in the portal (storage account `policylens<suffix>`, file share `overrides`).

## Checks after a deploy

1. `/health` shows the run `stage2-ablation-validation-silver-advisory`, 40 cases, and `"live": false`. The script checks this. It also shows `"stage2_mode": "advisory"`.
2. `/` lists the 40 cases under the note "Decision support only: not approved automatically", none approved. Open one, log an override with a reason, and see it under its rule and on `/log` (acceptance criterion 7).
3. The share holds `2026-11-25-stage2-ablation-validation-silver-advisory.jsonl`, a new log for the new run. The `-d059` run's log stays on the share as it was. The script checks this.
4. Someone outside the team reviews a case at the URL without help (acceptance criterion 9, at the showcase).

## Running it without Azure

- **Without Docker:** `uv run --extra serve python -m policylens.api.app --run evals/results/2026-11-25-stage2-ablation-validation-silver-advisory`, then open http://127.0.0.1:8000/.
- **With Docker** (also the contract's fallback, scope cut 3): bundle, then `docker compose -f infra/compose.yaml up --build`. The log is kept in a Docker volume.

## Cost and teardown

- **The registry** (Basic) costs about $5 a month. **The share and the storage account** cost a few cents.
- **The app** falls within Container Apps' free monthly grant while it scales to zero. A warm replica (`-MinReplicas 1`) for a day uses about a tenth of the grant.
- **D-018:** set a $20 budget alert on the subscription (Cost Management in the portal).
- **Teardown:** `az group delete --name policylens-rg --yes`. Whoever hosts runs it by Dec 22 (E14.2).

## Security

- **No authentication:** it is out of scope (Appendix A §6). The data is synthetic, and the log keeps no names.
- **One write:** an override, capped at 16 KB a request and 2 MB in all (D-061).
- **No secret in the image.** The registry's credentials stay in the host's subscription: the script passes them from Azure to the app, and never prints or writes them. The share's key goes to the environment the same way.
- **HTTPS only** (Container Apps' ingress), and the container runs as a non-root user.

## Tests

`tests/api/test_deploy.py`:
- **The bundle:**
  - it holds the code, the run and its inputs only, with each file's SHA-256, and it serves on its own;
  - it refuses what the service refuses, writing nothing;
  - code is never data, a run or a secret;
  - it replaces only an earlier bundle;
  - the code is the tracked files as last committed;
  - the served run bundles with no data but its own.
- **The mount:** the share is mounted with one replica at most, and the secrets are kept.
- **The image, the compose file and the script agree with the module:**
  - the same run and log path, and uid 1000;
  - max replicas 1 on create and on update;
  - the environment made and checked through the REST API in workload-profiles mode, never with `env create` or `env show`;
  - no `--live`, ACR Tasks or `.env`.

`tests/api/test_app.py` has the log's guards: Track C's notes on #69, listed in D-061.

**Nov 23, without Docker:** the bundle was staged, a fresh environment built from its lock with the `serve` extra only, and the service run from the bundle. All 40 case pages rendered. A form override was logged and shown, and the decision didn't change. Oversized bodies got 413, both by Content-Length and when chunked. The image itself is first built on the deployer's machine.

## Not here

- **Live decisions.** The cloud runs no local models (D-018).
- **A custom domain.** The URL is the one Container Apps assigns.
