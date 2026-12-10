# Neth procurement signal classifier

This service runs Kev‑0.8B against public grid-procurement evidence. It classifies each submitted source as cost pressure, a supply constraint, or other. Each result carries the source identifier, a reproducible evidence hash, the checkpoint revision, the three model scores and a human-review flag. The scores describe the classification of the submitted excerpt. Procurement staff make purchasing decisions.

## Run in a sandbox

The Docker build uses the repository as its context. It installs the pinned CPU runtime and includes the Kev adapter and its Qwen base weights. The build needs network access to the listed dependency registries and model repositories. The running classifier loads the weights offline. Configure private ingress only.

For Apple silicon, use the prebuilt Azure image. [English](https://github.com/20261209-hack-BE-BRU-BRU-Grid-Infra/project-knowledge-graph/blob/main/delivery/kev-local/kev-local-en.md) · [Español](https://github.com/20261209-hack-BE-BRU-BRU-Grid-Infra/project-knowledge-graph/blob/main/delivery/kev-local/kev-local-es.md).

```sh
docker build -t neth-kev:dev .
docker run --rm --env-file .env.example -p 127.0.0.1:8080:8080 neth-kev:dev
```

The CPU runtime pins PyTorch 2.13.0. This project exercises the pinned Kev inference modules and checkpoint on that version during every image build. The upstream Kev development environment specifies PyTorch below 2.9.

The service listens on `HOST` and `PORT` and exposes `GET /health/live` while its model loads. Wait for `GET /health` to return HTTP 200 before sending work. `docker-compose.yml` is for local development inside an adequately provisioned sandbox. Production uses Azure Container Apps. For a project clone, enable its secret-scanning hook with `git config core.hooksPath .githooks` and install Gitleaks.

## Classify evidence

Send one to six distinct public sources with an HTTPS citation and a publication date. Use the actual publication date. A monitored metric's observation period belongs in the excerpt.

```sh
curl --fail-with-body http://127.0.0.1:8080/v1/decisions \
  -H 'Content-Type: application/json' \
  -d '{"version":1,"evidence":[{"id":"training-example","title":"Illustrative transformer bulletin","text":"This synthetic exercise reports longer transformer delivery times.","url":"https://example.org/training","published_at":"2026-01-05"}]}'
```

The service returns 422 for invalid evidence, 429 while another batch occupies the model and 503 when it cannot obtain a complete model result. Cite the public record alongside each classification. Source fingerprints cover all five fields using UTF-8 JSON, sorted keys, literal Unicode and compact separators.

## Verify

The sandbox image build runs the unit tests and a real CPU inference against the pinned weights. The tests use synthetic bulletins. For a running deployment, send a bounded request and inspect the returned source id, model revision and three-label distribution.
