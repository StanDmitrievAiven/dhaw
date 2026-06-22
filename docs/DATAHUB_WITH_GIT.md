# DataHub as Code — A practitioner's guide

How to manage **governance metadata** in Git and apply it to a [DataHub](https://datahubproject.io/) catalog. This document is product-agnostic: it applies to self-hosted DataHub, DataHub Cloud, and managed offerings such as Aiven for DataHub.

---

## 1. What “DataHub as code” means

DataHub stores metadata as **entities** (datasets, glossary terms, dashboards, …) and **aspects** (description, tags, lineage, ownership, …).

**As code** means:

1. Human-curated governance is **declared in files** (usually YAML) in a Git repository.
2. Changes go through **pull request review**, like application config.
3. A **repeatable apply step** (CLI, script, or CI job) pushes those declarations to DataHub’s Metadata Service (GMS) over the REST API.

It does **not** mean every byte of metadata in DataHub comes from Git. In a healthy setup, **connectors own technical truth**; **Git owns policy and language**.

```text
  Git (YAML / JSON)          CI or CLI              DataHub GMS
  ─────────────────  ──►  datahub ingest   ──►   catalog + UI
  glossary, tags,          custom script
  bindings, ownership

  dbt / warehouse / BI  ──►  ingestion recipes  ──►  schemas, lineage, tests
```

---

## 2. What belongs in Git vs what does not

| Put in Git | Keep on connectors / platform |
| --- | --- |
| Business glossary (terms, definitions, hierarchy) | Table and column **schemas** from the warehouse |
| Tag **definitions** and classification rules | **Lineage** from SQL, Spark, dbt, Airflow, etc. |
| Domains (logical groupings) | Profiling stats, usage metrics |
| Dataset and column **descriptions** you want reviewed | Assertion **run results** (definitions can be in dbt Git) |
| Glossary **links** on datasets and columns | BI object structure from Looker, Lightdash, etc. |
| Ownership **policy** (who owns which layer) | Real-time operational metadata |
| Doc links (runbooks, policies) | |

**Rule of thumb:** if two teams would argue about it in a meeting, it probably belongs in Git. If it is observed from a running system, let ingestion report it.

---

## 3. Core building blocks

DataHub gives you several **first-class mechanisms** that map cleanly to files in Git.

### 3.1 Business glossary (native YAML)

DataHub ships a [`datahub-business-glossary`](https://docs.datahub.com/docs/generated/ingestion/sources/business-glossary) ingestion source. You maintain a versioned YAML file and run:

```yaml
# recipe example (glossary-only)
source:
  type: datahub-business-glossary
  config:
    file: ./glossary/business_glossary.yml
    enable_auto_id: false   # use explicit ids in production

sink:
  type: datahub-rest
  config:
    server: "${DATAHUB_GMS_URL}"
    token: "${DATAHUB_TOKEN}"
```

```bash
datahub ingest -c recipes/glossary.yml
```

Official format and examples: [Managing Glossary with Git](https://docs.datahub.com/docs/glossary/business-glossary).

**Practice:** assign stable `id` values on terms (e.g. `Finance.Revenue`) so dataset bindings do not break when you rename display text.

### 3.2 Tags

Tags are informal labels (`urn:li:tag:PII`). Define them once (name, description, optional color), then attach to datasets, columns, charts, etc.

**Ways to apply from Git:**

- **Metadata Change Proposals (MCPs)** — emit `tagProperties` for the tag entity and `globalTags` on assets (REST API or [Python emitter](https://docs.datahub.com/docs/metadata-ingestion/as-a-library)).
- **Ingestion transformers** — e.g. `pattern_add_dataset_tags` on a warehouse recipe so tags are applied when tables are ingested ([dataset transformers](https://docs.datahub.com/docs/metadata-ingestion/docs/transformer/dataset_transformer)).

Medallion layers (Bronze / Silver / Gold) and sensitivity (PII / Internal) are typical tag taxonomies to keep in Git.

### 3.3 Domains

Domains group assets for data-mesh-style ownership. Define domain entities in Git, then set the `domains` aspect on datasets (and other entity types where supported).

Same apply options as tags: MCP/script or transformers such as `pattern_add_dataset_domains`.

### 3.4 Dataset and column documentation

User-facing descriptions and glossary term pills on columns usually go on **editable** aspects:

- `editableDatasetProperties` — dataset description  
- `editableSchemaMetadata` — per-column description and glossary term links  
- `glossaryTerms` — dataset-level term associations  

There is no single standard YAML schema in the open-source project for all of this; teams typically:

1. Maintain **binding files** (URN or name pattern → metadata), and  
2. A small **apply script** or **metadata file** ingest that UPSERTs MCPs.

Use **dataset URNs** in bindings. URN format:

```text
urn:li:dataset:(urn:li:dataPlatform:<platform>,<name>,<env>)
```

Example: `urn:li:dataset:(urn:li:dataPlatform:snowflake,my_db.my_schema.orders,PROD)`.

Discover URNs from the DataHub UI, CLI (`datahub get`), or your ingestion logs.

### 3.5 Ownership

Ownership is an aspect (`ownership`) with corp users and groups. Express rules in Git (regex on URN → owners) and apply via script or `pattern_add_dataset_ownership` transformers.

### 3.6 Institutional memory (links)

Link runbooks, ADRs, or policy pages with the `institutionalMemory` aspect. Each link entry needs a URL, description, and audit stamp — well suited to a small YAML list in Git.

### 3.7 Structured properties (optional)

For typed, searchable governance fields (enums, dates), DataHub supports [structured properties](https://docs.datahub.com/docs/generated/metamodel/entities/structuredproperty). Define properties in Git/API, assign values per entity. Availability and exact aspect shape depend on your DataHub version.

### 3.8 Assertions and dbt

**Assertion definitions** from dbt tests can live in your dbt repo; ingestion emits them when `test_definitions: 'YES'` in the dbt recipe. That is “as code” in the analytics repo, not necessarily the governance repo.

---

## 4. Recommended repository layout

Organize a dedicated **data-governance** (or `datahub-metadata`) repository separate from application code:

```text
datahub-governance/
  glossary/
    business_glossary.yml
  tags/
    taxonomy.yml
  domains/
    domains.yml
  bindings/
    datasets.yml          # descriptions, term links, by domain or system
    tag_rules.yml         # pattern → tags
  ownership/
    teams.yml
  docs/
    links.yml             # institutional memory
  recipes/
    glossary.yml          # datahub ingest recipes
  scripts/
    apply_governance.py   # optional: YAML → MCP emit
  .github/workflows/
    apply.yml
  config/
    environments.yml      # platform names, env-specific constants (no secrets)
```

Keep **secrets out of Git**. Store `DATAHUB_GMS_URL` and `DATAHUB_TOKEN` in CI secrets or a secret manager.

Technical ingestion recipes (Snowflake, dbt, etc.) can stay in a **data-platform** repo; only invoke governance apply from CI after merge, or on a schedule.

---

## 5. Prerequisites

| Requirement | Notes |
| --- | --- |
| DataHub GMS endpoint | API URL for metadata writes — often different from the browser UI hostname |
| Personal access token | Created under **Settings → Access Tokens**; needs ingest-related privileges |
| DataHub CLI | `pip install 'acryl-datahub[datahub-rest]'` plus `datahub-business-glossary` for glossary |
| Python 3.10+ | For custom apply scripts or SDK |
| Git + CI | GitHub Actions, GitLab CI, Azure Pipelines, etc. |

Test connectivity:

```bash
export DATAHUB_GMS_URL='https://<gms-host>'
export DATAHUB_TOKEN='<pat>'
datahub ingest -c recipes/glossary.yml --dry-run
```

---

## 6. End-to-end workflow

### 6.1 Author

A data steward or engineer edits YAML on a branch:

- New glossary term under the correct node  
- Tag definition + rule to tag all `*_raw` datasets as Bronze  
- Column description and link to term `Finance.Revenue`  

### 6.2 Review

Open a pull request. Reviewers check:

- Definitions are clear and non-duplicative  
- Term IDs are stable  
- URNs or patterns match real assets in DataHub  
- PII / compliance tags are correct  

Use **CODEOWNERS** so governance paths require steward approval.

### 6.3 Apply

On merge to the default branch (`main` / `master`), CI runs something like:

```yaml
# Conceptual CI job
steps:
  - run: pip install acryl-datahub[...]
  - run: datahub ingest -c recipes/glossary.yml
    env:
      DATAHUB_GMS_URL: ${{ secrets.DATAHUB_GMS_URL }}
      DATAHUB_TOKEN: ${{ secrets.DATAHUB_TOKEN }}
  - run: python scripts/apply_governance.py
    env:
      DATAHUB_GMS_URL: ${{ secrets.DATAHUB_GMS_URL }}
      DATAHUB_TOKEN: ${{ secrets.DATAHUB_TOKEN }}
```

Also support **manual workflow dispatch** so operators can re-apply after connector runs without a dummy commit.

### 6.4 Verify

In DataHub UI:

- **Govern → Glossary** for new/changed terms  
- **Govern → Tags / Domains** for taxonomy  
- Asset page → **Documentation**, **Schema**, **Tags**, **Links**  

Or automate checks: GraphQL query, CLI `datahub get --urn ... --aspect glossaryTerms`, or contract tests in CI.

---

## 7. Three patterns for “apply”

| Pattern | When to use | Trade-off |
| --- | --- | --- |
| **A. Official sources only** | Glossary-only or simple cases | Limited to what sources exist (glossary file) |
| **B. Ingestion transformers** | Tags/domains/owners tied to warehouse ingest | Lives in connector recipes; good for pattern-based rules |
| **C. MCP emit (script or file ingest)** | Full control over editable aspects | You maintain a script or JSON MCP bundle |

Most mature setups combine **A + B + C**: glossary via `datahub-business-glossary`, layer tags via transformers on dbt/warehouse recipes, descriptions and term bindings via MCP script from YAML.

[Metadata file source](https://docs.datahub.com/docs/generated/ingestion/sources/metadata-file) ingests pre-built MCP JSON — useful if apply runs in a network zone that cannot call GMS at build time (generate in CI job 1, ingest in job 2).

---

## 8. Glossary YAML (minimal example)

```yaml
version: "1"
source: DataHub
owners:
  users: []
  groups: []
nodes:
  - name: "Customer Data"
    id: "CustomerData"
    description: "Concepts about customers."
    terms:
      - name: "Customer"
        id: "CustomerData.Customer"
        description: "An individual or organization that purchases goods or services."
      - name: "Email Address"
        id: "CustomerData.Email"
        description: "RFC 5322 email. Classified as PII."
```

Recipe: `enable_auto_id: false` when using explicit `id` fields.

---

## 9. Bindings YAML (illustrative pattern)

There is no one official schema; teams define their own. A common pattern:

```yaml
# bindings/datasets.yml
datasets:
  - urn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,analytics.orders,PROD)"
    description: "One row per order. Source of truth for revenue reporting."
    terms: [CustomerData.Customer, Finance.Revenue]
    tags: [Gold, Finance, Internal]
    columns:
      order_id:
        description: "Surrogate primary key."
        terms: []
      customer_email:
        description: "Email at time of order."
        terms: [CustomerData.Email, Compliance.PII]
```

An apply script reads this file and emits MCPs for `editableDatasetProperties`, `glossaryTerms`, `editableSchemaMetadata`, and `globalTags`.

Alternatively, use **regex rules** instead of listing every URN:

```yaml
# bindings/tag_rules.yml
rules:
  - urn_pattern: ".*dataPlatform:snowflake,.*\\.raw_.*"
    tags: [Bronze, Internal]
  - urn_pattern: ".*dataPlatform:dbt,.*\\.gold_.*"
    tags: [Gold]
```

---

## 10. When connector ingestion overwrites your work

Warehouse and platform connectors often refresh **schema** aspects. Some deployments also touch **editable** documentation. After a full re-ingestion, glossary term links or descriptions may disappear.

**Mitigation:**

1. Treat governance apply as **idempotent** — safe to re-run (UPSERT semantics).  
2. Re-run CI on a schedule or after known connector jobs.  
3. Prefer **editable** aspects for human docs so UI edits are distinguishable from connector **schemaMetadata** where possible.  
4. Attach stable tags/terms via transformers on the same pipeline that ingests tables, if that fits your ops model.

---

## 11. Git vs UI

| Task | Prefer Git | Prefer UI |
| --- | --- | --- |
| New glossary term or definition | ✓ | Exploration |
| Org-wide tag taxonomy | ✓ | One-off tag |
| Bulk column documentation | ✓ | Single field fix |
| Domain / ownership policy | ✓ | Emergency change |
| Discover lineage and impact | | ✓ |
| Quick search while analyzing | | ✓ |

Policy: **Git is source of truth**; UI changes are backported or overwritten on next apply.

---

## 12. Security and operations

- **Never commit PATs** — CI secrets, vault, or federated CI auth (see [§12.1](#121-ci-authentication-pat-vs-github-oidc)) where supported.  
- **Rotate tokens** on the same schedule as other service accounts.  
- **Least privilege** — token only needs metadata edit scopes required for apply.  
- **Separate repos** — governance reviewers need not access production dbt project secrets.  
- **Audit** — Git history is the audit log for definition changes; DataHub audit log complements for who viewed or edited in UI.

For managed DataHub (e.g. on Aiven), use the console-documented **GMS** URL for API calls; the public **UI** URL is not a drop-in substitute for `DATAHUB_GMS_URL`.

### 12.1 CI authentication: PAT vs GitHub OIDC

Most teams start with a **personal access token (PAT)** or service token stored as a CI secret (`DATAHUB_TOKEN`). That matches the reference workflow in this repo and works with every DataHub deployment that accepts REST ingestion.

Enterprise customers often ask whether **GitHub Actions OIDC** can replace long-lived PATs and whether tokens can be scoped to a **specific repository** and **protected branches only**. The short answers:

| Question | Answer |
| --- | --- |
| Can we trust GitHub’s issuer via OIDC discovery? | **Yes** — standard OpenID Connect; issuer `https://token.actions.githubusercontent.com` publishes [discovery metadata](https://token.actions.githubusercontent.com/.well-known/openid-configuration) and JWKS for JWT signature verification. |
| Can we scope access by repo? | **Yes** — enforce policy on JWT claims such as `repository` and `repository_owner`. |
| Does the JWT include “this branch is protected”? | **No** — there is no `branch_protected` claim. Use an allowlisted `ref`, a [GitHub Environment](https://docs.github.com/en/actions/deployment/targeting-different-environments/using-environments-for-jobs) with protection rules, and/or a pinned `workflow_ref`. |

#### How GitHub OIDC fits governance apply

```text
  GitHub Actions job                Your trust layer                 DataHub GMS
  ─────────────────────   ──►   (validate JWT + policy)   ──►   ingest / MCP apply
        │                              │
        │  id-token: write             │  Optional: exchange JWT
        ▼                              │  for a short-lived GMS token
  JWT from token.actions.              │
  githubusercontent.com                │
```

1. Workflow requests an OIDC token (`permissions: id-token: write`).
2. GitHub issues a short-lived JWT (minutes) with claims about the run context.
3. Your platform validates the JWT (discovery + JWKS, `iss`, `aud`, expiry, signature).
4. You allow the job only if claims match policy, then call GMS (directly or via a token-exchange step).

DataHub **open-source GMS** today is typically integrated with **PAT or service tokens** in CI. OIDC is still valuable as the **GitHub-side** credential: you either configure federation when your operator supports it, or place a small **token-exchange / gateway** in front of GMS that mints a narrow DataHub token after JWT validation. Document which path your deployment supports before promising OIDC end-to-end.

#### Claims useful for policy (GitHub Actions)

| Claim | Example | Typical use |
| --- | --- | --- |
| `repository` | `my-org/datahub-as-code` | Allowlist governance repos only |
| `repository_owner` | `my-org` | Org-level trust boundary |
| `ref` | `refs/heads/main` | Only default / release branches |
| `ref_type` | `branch` | Reject tag-triggered workflows if undesired |
| `environment` | `datahub-governance-prod` | Strongest control when the job uses a protected Environment |
| `workflow_ref` | `my-org/datahub-as-code/.github/workflows/apply.yml@refs/heads/main` | Pin which workflow file may apply metadata |
| `sub` | `repo:my-org/datahub-as-code:ref:refs/heads/main` | Composite subject for ABAC-style rules |

Example policy (conceptual — implement in your gateway or IdP):

```text
ALLOW if:
  iss == https://token.actions.githubusercontent.com
  aud == <your-configured-audience>
  repository in ["my-org/datahub-as-code", "my-org/data-governance"]
  AND (
    ref == "refs/heads/main"
    OR environment == "datahub-governance-prod"
  )
```

#### Workflow sketch (OIDC-ready)

Keep PAT-based apply until GMS federation is confirmed; this shows the GitHub side only:

```yaml
permissions:
  id-token: write   # required for OIDC JWT

jobs:
  apply:
    runs-on: ubuntu-latest
    # Recommended: Environment with required reviewers + branch rules
    environment: datahub-governance-prod
    steps:
      - uses: actions/checkout@v4
      # Exchange or validate OIDC, then call GMS — pattern depends on your platform:
      # - run: datahub ingest ...   # with token from exchange step
      # - env: DATAHUB_TOKEN: ${{ steps.exchange.outputs.token }}
```

**Fork PRs:** workflows from forks do not receive the same trust context; restrict OIDC-backed apply to `push` on the default branch (and protected Environments), not unreviewed fork PRs.

#### OIDC discovery checklist (customer conversations)

Use this when answering “confirm token-scope feasibility”:

1. **Issuer** — `https://token.actions.githubusercontent.com` (Actions); validate `iss` on every token.
2. **Discovery / JWKS** — fetch `.well-known/openid-configuration`; cache JWKS; refresh on unknown `kid`.
3. **Audience (`aud`)** — must match the value configured in GitHub (`aud` in your federation or exchange step).
4. **Repo scope** — map `repository` / `repository_owner` to allowed repos for governance writes.
5. **Branch / protection** — map `ref`, `environment`, and `workflow_ref` to policy; do not rely on a non-existent “protected branch” claim.
6. **DataHub path** — confirm whether GMS accepts federated CI tokens natively or requires PAT + gateway until supported.
7. **Least privilege** — governance token should only allow metadata edit scopes needed for glossary/tags/bindings apply.
8. **Audit** — Git PR history plus DataHub audit log; OIDC `sub` / `repository` / `ref` in CI logs for traceability.

#### PAT vs OIDC (summary)

| | PAT in CI secret | GitHub OIDC |
| --- | --- | --- |
| Setup | Simple; works everywhere | Requires federation or token exchange |
| Lifetime | Long-lived until rotated | Minutes per job |
| Repo / branch scope | Manual secret access control | Enforced via JWT claims + Environment |
| Rotation | Regenerate PAT, update secret | No shared secret in GitHub for GMS |
| This repo today | [`.github/workflows/apply-governance.yml`](../.github/workflows/apply-governance.yml) | Documented pattern; adopt when your GMS operator supports it |

Further reading: [GitHub — OpenID Connect in Actions](https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/about-security-hardening-with-openid-connect), [GitHub — OIDC cloud deployment](https://docs.github.com/en/actions/deployment/security-hardening-your-deployments/configuring-openid-connect-in-cloud-providers).

---

## 13. Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| 401 / 403 on ingest | Bad or expired token | Regenerate PAT; update CI secret; if using OIDC, check `aud`, `iss`, and claim policy |
| OIDC job rejected | Wrong `aud`, repo not allowlisted, or ref not `main` | See [§12.1](#121-ci-authentication-pat-vs-github-oidc); align Environment / `ref` with policy |
| Glossary ingest validation error | Missing `owners:` or wrong YAML version | Compare to [official examples](https://docs.datahub.com/docs/generated/ingestion/sources/business-glossary) |
| Terms exist; bindings missing | Only glossary step ran | Run full apply pipeline |
| Nothing changes in UI | Wrong GMS URL | Confirm API host, not UI-only URL |
| Metadata vanished overnight | Connector re-ingestion | Re-run governance apply |
| URN not found | Asset never ingested | Run warehouse/dbt ingestion first |
| Duplicate or stale terms | Changed term `id` or path | Keep stable ids; avoid moving terms without migration plan |

---

## 14. Data contracts

For producer SLAs built from assertions (schema, freshness, data quality), see [Data Contracts with Git](DATA_CONTRACTS_WITH_GIT.md).

---

## 15. Further reading

- [Business Glossary — Managing with Git](https://docs.datahub.com/docs/glossary/business-glossary)  
- [Ingestion recipe overview](https://docs.datahub.com/docs/metadata-ingestion/recipe_overview)  
- [Dataset transformers](https://docs.datahub.com/docs/metadata-ingestion/docs/transformer/dataset_transformer)  
- [Python emitter / MCP](https://docs.datahub.com/docs/metadata-ingestion/as-a-library)  
- [Writing MCPs](https://github.com/datahub-project/datahub/blob/master/docs/advanced/writing-mcps.md)  
- [Metadata file source](https://docs.datahub.com/docs/generated/ingestion/sources/metadata-file)  
- [business-glossary-sync-action](https://github.com/acryldata/business-glossary-sync-action) — optional UI → Git sync for glossary  

---

## Appendix: Example implementation

The [datahub-as-code](https://github.com/StanDmitrievAiven/datahub-as-code) repository is a **reference implementation** of this guide for an Aiven webstore demo (PostgreSQL → Kafka → ClickHouse → dbt → Lightdash). It is not required reading to adopt DataHub as code in your own organization.

- Layout mirrors [section 4](#4-recommended-repository-layout)  
- CI applies glossary + a Python governance script on merge to `main`  
- Companion live-demo script: [`DEMO_TOUR.md`](DEMO_TOUR.md)  

Fork or copy patterns from that repo; replace URNs, glossary content, and `config/` with your own environment.
