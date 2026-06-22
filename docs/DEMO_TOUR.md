# DataHub-as-code demo tour (~5 minutes)

Use this script with prospects on the live Aiven for DataHub instance plus this GitHub repo.

## 1. Glossary in git (90s)

1. Open **Govern → Glossary** → expand **Webstore** → **Sales & Marketing**.
2. Open [glossary/webstore.yml](../glossary/webstore.yml) on GitHub — point at YAML definitions vs UI.
3. Optional live edit: change a term description on a branch → PR → merge → **Actions** tab → refresh term in UI.

**Message:** Business language is reviewed like application code.

## 2. Tags & medallion (60s)

1. Open **Govern → Tags** — show Bronze, Silver, Gold, PII.
2. Open [tags/taxonomy.yml](../tags/taxonomy.yml) — definitions and colors in git.
3. Search a dataset (e.g. `orders_enriched`) — show tag pills on the entity.

**Message:** Classification taxonomy is declared once, applied everywhere via CI.

## 3. Domains (45s)

1. **Govern → Domains** — Webstore vs Marketing.
2. Open `orders_with_campaign` — show both domain tags / domain assignment.
3. [domains/domains.yml](../domains/domains.yml) in git.

**Message:** Data mesh boundaries without a separate spreadsheet.

## 4. Dataset documentation (90s)

1. Open **ClickHouse** `default.orders_enriched` (or dbt sibling).
2. **Documentation** tab — description from [bindings/dbt_models.yml](../bindings/dbt_models.yml).
3. **Schema** tab — column descriptions + glossary term pills (e.g. `customer_email` → Email, PII).
4. **Links** — institutional memory from [docs/links.yml](links.yml).

**Message:** Docs and term bindings are not typed in the UI once — they ship from git.

## 5. Ownership & doc links (45s)

1. Gold model → **Owners** (from [ownership/team.yml](../ownership/team.yml)).
2. **Links** tab on `orders_enriched` — runbooks from [docs/links.yml](links.yml).

**Message:** Context and accountability ship from git, not ad-hoc UI edits.

Optional: [structured_properties/classification.yml](../structured_properties/classification.yml) demonstrates typed fields when your DataHub version supports them (may be skipped on older builds).

## 6. What stays connector-driven (30s)

Show **Lineage** on the same dataset — from dbt + Aiven wizard, not hand-edited in git.

**Message:** Git owns *policy and language*; connectors own *observed technical truth*.

## After wizard re-ingestion

Re-run CI or local apply — idempotent repair of editable aspects.
