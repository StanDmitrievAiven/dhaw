# Data Contracts in DataHub — via code and Git

How to define **DataHub data contracts** as version-controlled metadata and apply them to a catalog. This guide covers DataHub’s native `DataContract` entity (not the separate [Data Contract Specification](https://datacontract-spec.com/) / ODCS format, though you can store that spec in `rawContract` if you want).

Applies to self-hosted DataHub, DataHub Cloud, and managed deployments such as Aiven for DataHub.

---

## 1. What a DataHub data contract is

A **Data Contract** (`urn:li:dataContract:…`) is a formal agreement between a data **producer** and **consumers** about a physical dataset. In DataHub it is implemented as metadata: a contract entity that bundles **assertions** the producer stands behind.

| Contract section | Typical guarantee |
| --- | --- |
| **Schema** | Structure matches expectations (controlled schema change) |
| **Freshness** | Data is recent enough (SLA / staleness) |
| **Data quality** | Table- and column-level rules (nulls, uniqueness, ranges, custom logic) |

Design constraints (from the [Data Contract entity model](https://docs.datahub.com/docs/generated/metamodel/entities/datacontract)):

- **Producer-oriented** — one contract per physical dataset, owned by the producer.
- **Assertion-backed** — the contract references `Assertion` entities by URN; it does not replace them.
- **Declarative, not self-enforcing** — DataHub records the agreement and aggregates status; blocking bad data in pipelines still requires CI, orchestration, or platform-specific evaluation features.

```text
  Git: dbt tests / GE / custom checks  →  ingest  →  Assertion (+ runs) in DataHub
  Git: contracts/*.yml                 →  apply   →  DataContract (bundles assertion URNs)
```

---

## 2. Should data contracts live in Git?

**Yes**, for anything you want reviewed, versioned, and applied repeatably.

| Artifact | Typical Git location | Becomes in DataHub |
| --- | --- | --- |
| Test / check **definitions** | dbt `schema.yml`, Great Expectations suites, custom YAML | `Assertion` entities (via ingestion or API) |
| Test **run results** | `run_results.json`, GE checkpoints, orchestrator output | `assertionRunEvent` aspects |
| **Contract manifest** | `contracts/<dataset>.yml` in a governance repo | `DataContract` + `dataContractProperties` |
| Optional full spec copy | Same file or ODCS YAML | `rawContract` field on the contract |

**Split repos** is common:

- **Analytics repo** — dbt project + tests (defines and runs checks).
- **Governance repo** — glossary, tags, and **contract manifests** (selects which assertions are part of the published SLA).

CI order: ingest assertions first, then apply contracts.

---

## 3. Prerequisites

1. **Dataset exists** in DataHub (warehouse/dbt ingestion has run).
2. **Assertions exist** for that dataset — create them before the contract (see [Assertions tutorial](https://docs.datahub.com/docs/api/tutorials/assertions.md)).
3. **GMS URL + PAT** with permission to edit data contracts and related entities.
4. **Stable assertion identifiers** — contract YAML should reference IDs that do not change every ingest.

### dbt path (common)

With `test_definitions: 'YES'` and `test_results: 'YES'` in a dbt ingestion recipe, generic dbt tests become `Assertion` definitions and runs in DataHub. Your contract YAML then lists which of those assertions are “in contract” for consumers.

---

## 4. How to create contracts via code

### 4.1 Python SDK (recommended for Core / self-hosted)

Emit Metadata Change Proposals (MCPs) for `dataContractProperties`, `dataContractStatus`, and `status`. Official example: [datacontract_create_basic.py](https://github.com/datahub-project/datahub/blob/master/metadata-ingestion/examples/library/datacontract_create_basic.py).

```python
import os
from datahub.emitter.mce_builder import make_assertion_urn, make_dataset_urn
from datahub.emitter.mcp import MetadataChangeProposalWrapper
from datahub.emitter.rest_emitter import DatahubRestEmitter
from datahub.metadata.schema_classes import (
    DataContractPropertiesClass,
    DataContractStateClass,
    DataContractStatusClass,
    DataQualityContractClass,
    FreshnessContractClass,
    SchemaContractClass,
    StatusClass,
)

dataset_urn = make_dataset_urn(platform="snowflake", name="analytics.orders", env="PROD")
contract_urn = "urn:li:dataContract:analytics-orders-contract"

properties = DataContractPropertiesClass(
    entity=dataset_urn,
    schema=[SchemaContractClass(assertion=make_assertion_urn("orders-schema-v1"))],
    freshness=[FreshnessContractClass(assertion=make_assertion_urn("orders-freshness-sla"))],
    dataQuality=[
        DataQualityContractClass(assertion=make_assertion_urn("orders-order-id-not-null")),
        DataQualityContractClass(assertion=make_assertion_urn("orders-order-id-unique")),
    ],
    # Optional: store the Git YAML spec on the contract for traceability
    rawContract=open("../contracts/analytics_orders.yml", encoding="utf-8").read(),
)

emitter = DatahubRestEmitter(
    gms_server=os.environ["DATAHUB_GMS_URL"],
    token=os.environ["DATAHUB_TOKEN"],
)

for mcp in MetadataChangeProposalWrapper.construct_many(
    entityUrn=contract_urn,
    aspects=[
        properties,
        StatusClass(removed=False),
        DataContractStatusClass(state=DataContractStateClass.ACTIVE),
    ],
):
    emitter.emit(mcp)
```

**Contract states:** `ACTIVE` (enforced / monitored) or `PENDING` (documented but not yet enforced).

### 4.2 GraphQL `upsertDataContract`

Use when CI already talks to DataHub via GraphQL. Pass the dataset `entityUrn` and assertion URNs per category.

```graphql
mutation upsertDataContract {
  upsertDataContract(
    input: {
      entityUrn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,analytics.orders,PROD)"
      schema: [{ assertionUrn: "urn:li:assertion:orders-schema-v1" }]
      freshness: [{ assertionUrn: "urn:li:assertion:orders-freshness-sla" }]
      dataQuality: [
        { assertionUrn: "urn:li:assertion:orders-order-id-not-null" }
        { assertionUrn: "urn:li:assertion:orders-order-id-unique" }
      ]
    }
  ) {
    urn
  }
}
```

The [Data Contracts API tutorial](https://docs.datahub.com/docs/api/tutorials/data-contracts.md) also covers querying contract pass/fail status on datasets. Some evaluation features (e.g. native monitors, on-demand `refresh`) are **DataHub Cloud–oriented**; self-hosted setups often rely on **external run results** (dbt, GE) already ingested as `assertionRunEvent`.

### 4.3 `datahub datacontract` CLI — deprecated

`datahub datacontract upsert -f contract.yml` exists but is **deprecated** in current `acryl-datahub` releases. Do not start new implementations on it; use the SDK or GraphQL.

---

## 5. Suggested Git layout

```text
datahub-governance/
  contracts/
    analytics_orders.yml      # manifest: dataset + assertion ids + state
  scripts/
    apply_contracts.py        # reads YAML → SDK emit
  .github/workflows/
    apply-contracts.yml

analytics-dbt/                # separate repo
  models/
  models/schema.yml           # tests → assertions when dbt recipe ingests
```

### Example contract manifest

Your apply script defines the schema; this is a typical shape:

```yaml
# contracts/analytics_orders.yml
contract_id: analytics-orders-contract
dataset:
  platform: snowflake
  name: analytics.orders
  env: PROD
state: ACTIVE
description: >
  Producer SLA for the orders fact table consumed by finance dashboards.
assertions:
  schema:
    - orders-schema-v1
  freshness:
    - orders-freshness-sla
  data_quality:
    - orders-order-id-not-null
    - orders-order-id-unique
    - orders-total-non-negative
```

`apply_contracts.py` maps each short id to `urn:li:assertion:<id>` and upserts `urn:li:dataContract:<contract_id>`.

---

## 6. End-to-end workflow

```text
┌─────────────────┐     PR merge      ┌──────────────────┐
│  dbt schema.yml │ ────────────────► │  dbt build +     │
│  (tests)        │                   │  datahub ingest  │
└─────────────────┘                   └────────┬─────────┘
                                               ▼
                                      Assertions + runs in DataHub
┌─────────────────┐     PR merge      ┌──────────────────┐
│  contracts/*.yml│ ────────────────► │  apply_contracts │
└─────────────────┘                   └────────┬─────────┘
                                               ▼
                                      DataContract in DataHub
```

1. **Author** tests in dbt (or another tool) on a branch; merge → assertions appear in DataHub.
2. **Author** contract manifest listing which assertion IDs are part of the SLA; merge → contract entity links them.
3. **Verify** in UI: dataset page → contract section; assertion run history for pass/fail.
4. **Optional CI gate** — fail the pipeline if latest `assertionRunEvent` for in-contract assertions is FAIL (query via GraphQL/CLI, outside DataHub’s built-in enforcement).

---

## 7. Discovering assertion URNs

Before writing contract YAML, resolve URNs:

- DataHub UI — assertion pages linked from the dataset.
- CLI — `datahub get --urn 'urn:li:dataset:…' --aspect assertions` (if exposed on your version).
- Convention — `make_assertion_urn("stable-id")` → `urn:li:assertion:stable-id` when you control assertion creation.

Prefer **stable custom IDs** over auto-generated UUIDs so contract files do not churn.

---

## 8. Git vs UI

| Prefer Git | Prefer UI |
| --- | --- |
| Which assertions are in the official contract | Exploring assertion failures |
| Contract lifecycle `PENDING` → `ACTIVE` | One-off Cloud-native monitor setup |
| PR review of SLA changes | Emergency assertion edits |
| Re-apply after environment refresh | Initial prototyping |

Treat Git as **source of truth** for the contract manifest; backport UI experiments into YAML.

---

## 9. Relationship to other “as code” metadata

| Feature | What it governs | Relation to contracts |
| --- | --- | --- |
| [Glossary / tags / docs](DATAHUB_WITH_GIT.md) | Language, classification, descriptions | Complementary — contracts do not replace glossary |
| dbt tests | Quality check definitions + runs | **Upstream** — feeds assertions contracts reference |
| Structured properties | Typed metadata fields | Optional on contract entities too |

---

## 10. Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| Contract exists but always “unknown” status | No assertion runs ingested | Run dbt build + ingest `run_results` |
| Upsert fails | Assertion URN missing | Create/assert ingestion first; fix id in YAML |
| Contract not on dataset | Wrong `entity` URN in properties | Match exact dataset URN from DataHub |
| dbt tests not linkable | `test_definitions` off in recipe | Enable in dbt ingestion recipe |
| CLI `datacontract upsert` warns deprecated | Old code path | Migrate to SDK / GraphQL |
| Cloud vs OSS feature gap | Native evaluation only in Cloud | Use dbt/GE runs for status on OSS |

---

## 11. Further reading

- [Data Contract entity](https://docs.datahub.com/docs/generated/metamodel/entities/datacontract)
- [Data Contracts API tutorial](https://docs.datahub.com/docs/api/tutorials/data-contracts.md)
- [Assertions API tutorial](https://docs.datahub.com/docs/api/tutorials/assertions.md)
- [Python emitter / MCP](https://docs.datahub.com/docs/metadata-ingestion/as-a-library)
- [DataHub with Git (governance)](DATAHUB_WITH_GIT.md)

---

## Appendix: Reference implementation

The [datahub-as-code](https://github.com/StanDmitrievAiven/datahub-as-code) demo pairs with a dbt project that ingests tests as assertions; adding a `contracts/` folder and `apply_contracts.py` there would be the natural next step. See the summit demo’s dbt ingestion docs in the [Data Innovation Summit](https://github.com/StanDmitrievAiven/DataInnovationSummitDemo) repository.
