# infra (A11.2, Track A)

- `Dockerfile`: the review service's image. It is built from the bundle (`uv run python -m policylens.api.deploy bundle`), never from the repository.
- `compose.yaml`: the same image on this machine, with the review log in a Docker volume.
- `azure/deploy.ps1`: the deploy on Azure Container Apps, under the subscription you're signed in to.

How to deploy, what the bundle holds, the checks, the cost and the teardown are in `docs/specs/deploy.md` (D-062).
