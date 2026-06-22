# dhaw — DataHub as Code (governance test repo)

Governance YAML source of truth for the **governance proposals** feature demo.
Layout matches [datahub-as-code](https://github.com/StanDmitrievAiven/datahub-as-code).

**Upstream DataHub:** v1.6.0  
**Remote:** `git@github.com:StanDmitrievAiven/dhaw.git`

## Layout

Same as datahub-as-code: `glossary/`, `bindings/`, `tags/`, `domains/`, `scripts/apply_governance.py`, etc.

Additional:

| Path | Purpose |
|------|---------|
| [`config/governance-bridge.yml`](config/governance-bridge.yml) | Git bridge config (approval mode, path mapping) |
| [`.github/workflows/apply-governance.yml`](.github/workflows/apply-governance.yml) | Apply on merge to `main` |

## Local apply

```bash
export DATAHUB_GMS_URL=http://localhost:8080
export DATAHUB_TOKEN=<pat>
pip install -r requirements.txt
datahub ingest -c recipes/webstore_glossary.yml
cd scripts && python apply_governance.py
```

Or from datahub-as-code:

```bash
./governance-proposals/scripts/apply-dhaw-baseline.sh
```

## Git mode (I3+)

When `GOVERNANCE_GIT_MODE=true`, DataHub proposals create PRs against this repo.
Merge to `main` triggers CI apply — catalog updates in DataHub.

## Secrets (GitHub Actions)

- `DATAHUB_GMS_URL`
- `DATAHUB_TOKEN`
