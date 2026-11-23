# D-062: The deployed image is built from an allowlist bundle, on the deployer's machine, and serves without authentication

- **Status:** Proposed (Nov 23) by Track A. Tracks B and C review it in A11.2's pull request.
- **Date:** 2026-11-23
- **Decided by:** Track A

## Context
- **A11.2** (PLAN.md §12): "Dockerfile, `compose.yaml`, and Azure Container Apps (`infra/azure/`) serving precomputed results. *Done when* a stranger can open the URL and review a case." Acceptance criterion 9: "Someone outside the team reviews a case at the URL without help."
- **D-018:** Azure Container Apps on an Azure for Students subscription, any of the three. **D-059:** one logged run, read-only. **D-061:** the review log on an Azure Files share.
- **D-008:** the holdout files sit in each working tree, git-ignored, and are never read or written. A build that takes the repository as its context reads every file in it, and `az acr build` uploads them to Azure.
- **ACR Tasks** (`az acr build`, and `az containerapp up --source`, which uses them) don't run on free-credit subscriptions such as Azure for Students, according to Microsoft Q&A answers since 2024.
- **The contract** puts authentication out of scope (Appendix A §6).

## Decision
1. **The image is built from a bundle,** never from the repository. `policylens.api.deploy bundle` runs the service's own guards on the run (D-059), then copies only:
   - the tracked code, unchanged since the last commit;
   - the run's `config.json` and `decisions.jsonl`;
   - the case and tree files it recorded, checked against their SHA-256.

   It then loads the bundle as a run on its own. No other file can reach a build context, a registry or Azure.
2. **Docker builds the image on the deployer's machine** and pushes it to a Basic Azure Container Registry. The app pulls it with the registry's credentials, which the script reads from Azure and passes to the app without printing them.
3. **The app** runs one container (0.25 vCPU, 0.5 GiB) as a non-root user, behind external HTTPS on port 8000. It runs one replica at most (D-061), and scales to zero (`-MinReplicas 1` keeps one warm for a demo). It runs without `--live`, so it needs no model, no API key and no `.env`.
4. **The review log** lives on an Azure Files share (1 GiB quota), mounted at `/mnt/overrides` with uid 1000 as its owner. The mount is added through the app's YAML, as Microsoft's tutorial does.
5. **No authentication.** The data is synthetic, the log keeps no names, and the only write is an override, capped by size and by the log's limit (D-061).
6. **Any member can host** (D-018). `infra/azure/deploy.ps1` uses the signed-in `az` account, and takes the resource group, region and app name as parameters. Registry and storage names get a suffix from the subscription, so reruns reuse them. The pull request names the host by track.

## Alternatives considered
- **Build from the repository with a `.dockerignore`.** One missed pattern sends a holdout or `.env` file to Azure, and the file is read either way. An allowlist fails closed.
- **`az acr build` or `az containerapp up --source`** (a cloud build). These are the simplest paths, but ACR Tasks are paused on Azure for Students.
- **A managed identity for the image pull.** It needs a role assignment, which can propagate after the app's first pull fails. The registry's own credentials work on the first try, and only the deployer's subscription holds them.
- **GitHub Container Registry,** built by a workflow. The app would need a token for a private package, or the image would be public.
- **Authentication** (Container Apps' built-in sign-in). Out of scope by the contract, and a stranger couldn't then review a case "without help".

## Consequences
- **New:**
  - `policylens/api/deploy.py`: the bundle, and the share's mount for `az containerapp update --yaml`;
  - `infra/Dockerfile`, `infra/compose.yaml` and `infra/azure/deploy.ps1`;
  - `docs/specs/deploy.md`.
- **The service:** `--run` defaults to `$POLICYLENS_RUN`, and the review log gets Track C's #69 notes (D-061).
- **The deployer needs** Docker Desktop, the Azure CLI, `uv` and a clean checkout of main.
- **Cost:** about $5 a month for the registry and cents for the share. The app falls within Container Apps' free monthly grant while it scales to zero. Whoever hosts deletes the resource group by Dec 22 (E14.2, PLAN.md §12).
- **Fallback** (contract scope cut 3): `infra/compose.yaml` runs the same image on any machine with Docker.
