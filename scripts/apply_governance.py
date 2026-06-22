#!/usr/bin/env python3
"""
Apply governance metadata from YAML to DataHub (tags, domains, ownership,
dataset/column docs, glossary bindings, doc links, structured properties).

Run after glossary ingest. Idempotent UPSERTs — safe after Aiven wizard re-ingestion.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from governance_client import GovernanceClient, ROOT, load_yaml

client = GovernanceClient()


def apply_tags() -> None:
    print("\n=== Tag entities ===")
    data = load_yaml(ROOT / "tags" / "taxonomy.yml")
    for tag_id, spec in data["tags"].items():
        urn = client.tag_urn(tag_id)
        props = {
            "name": spec["name"],
            "description": spec["description"],
        }
        if spec.get("color"):
            props["colorHex"] = spec["color"]
        client.ingest("tag", urn, "tagProperties", props)
        print(f"  {urn}")


def apply_domains() -> None:
    print("\n=== Domains ===")
    data = load_yaml(ROOT / "domains" / "domains.yml")
    for domain_id, spec in data["domains"].items():
        urn = client.domain_urn(spec.get("id", domain_id))
        client.ingest(
            "domain",
            urn,
            "domainProperties",
            {"name": spec["name"], "description": spec["description"]},
        )
        print(f"  {urn}")


def apply_ownership() -> None:
    print("\n=== Ownership (pattern rules) ===")
    data = load_yaml(ROOT / "ownership" / "team.yml")
    otype = data.get("ownership_type", "PRODUCER")
    for rule in data.get("rules", []):
        pattern = re.compile(rule["urn_pattern"])
        owners = [
            {
                "owner": f"urn:li:{o['type']}:{o['id']}",
                "type": otype,
            }
            for o in rule["owners"]
        ]
        # Target gold datasets we know about
        urns = [
            client.dbt_model_urn(m)
            for m in (
                "customers_clean",
                "products_catalog",
                "orders_enriched",
                "orders_with_campaign",
            )
        ] + [
            client.ch_view_urn(m)
            for m in (
                "customers_clean",
                "products_catalog",
                "orders_enriched",
                "orders_with_campaign",
            )
        ]
        for urn in urns:
            if pattern.search(urn):
                client.ingest(
                    "dataset",
                    urn,
                    "ownership",
                    {"owners": owners, "lastModified": client.audit()},
                )
                print(f"  {urn}")


def apply_domain_on_dataset(urn: str, domain_ids: list[str]) -> None:
    if not domain_ids:
        return
    client.ingest(
        "dataset",
        urn,
        "domains",
        {
            "domains": [client.domain_urn(d) for d in domain_ids],
            "auditStamp": client.audit(),
        },
    )


def apply_dataset_bindings(urn: str, description: str, terms: list, domains: list | None = None) -> None:
    client.ingest("dataset", urn, "editableDatasetProperties", {"description": description})
    if terms:
        client.ingest(
            "dataset",
            urn,
            "glossaryTerms",
            {
                "terms": [{"urn": client.term_urn(t)} for t in terms],
                "auditStamp": client.audit(),
            },
        )
    if domains:
        apply_domain_on_dataset(urn, domains)


def apply_column_bindings(urn: str, columns: dict, extra: dict | None = None) -> None:
    fields = []
    for col, spec in columns.items():
        fields.append(
            client.field_info(col, spec["description"], spec.get("terms") or [])
        )
    if extra:
        for col, spec in extra.items():
            fields.append(
                client.field_info(col, spec["description"], spec.get("terms") or [])
            )
    client.ingest(
        "dataset",
        urn,
        "editableSchemaMetadata",
        {
            "editableSchemaFieldInfo": fields,
            "created": client.audit(),
            "lastModified": client.audit(),
        },
    )


def apply_global_tags(entity_type: str, urn: str, tag_ids: list[str]) -> None:
    client.ingest(
        entity_type,
        urn,
        "globalTags",
        {
            "tags": [{"tag": client.tag_urn(t)} for t in tag_ids],
            "auditStamp": client.audit(),
        },
    )


def apply_webstore_bindings() -> None:
    print("\n=== Webstore dataset + column bindings ===")
    data = load_yaml(ROOT / "bindings" / "webstore.yml")
    debezium = data.get("debezium_columns", {})
    for table, ds in data["datasets"].items():
        cols = data["columns"][table]
        for urn in client.webstore_dataset_urns(table):
            apply_dataset_bindings(urn, ds["description"], ds.get("terms") or [])
            is_pg = "dataPlatform:postgres" in urn
            apply_column_bindings(
                urn,
                cols,
                None if is_pg else debezium,
            )
            print(f"  {urn}")


def apply_marketing_bindings() -> None:
    print("\n=== Marketing campaigns bindings ===")
    data = load_yaml(ROOT / "bindings" / "marketing.yml")
    pg = client.demo["postgres"]
    ch = client.demo["clickhouse"]
    urns = [
        f"urn:li:dataset:(urn:li:dataPlatform:postgres,{pg['database']}.marketing.campaigns,PROD)",
        f"urn:li:dataset:(urn:li:dataPlatform:clickhouse,{ch['federated_marketing_db']}.campaigns,PROD)",
    ]
    domains = data.get("domains", [])
    for urn in urns:
        apply_dataset_bindings(
            urn,
            data["dataset"]["description"],
            data["dataset"].get("terms") or [],
            domains,
        )
        apply_column_bindings(urn, data["columns"])
        print(f"  {urn}")


def apply_dbt_bindings() -> None:
    print("\n=== dbt gold model bindings ===")
    data = load_yaml(ROOT / "bindings" / "dbt_models.yml")
    for model, spec in data["models"].items():
        for urn in (client.dbt_model_urn(model), client.ch_view_urn(model)):
            apply_dataset_bindings(
                urn,
                spec["description"],
                spec.get("terms") or [],
                spec.get("domains"),
            )
            apply_column_bindings(urn, spec["columns"])
            print(f"  {urn}")
    print("\n=== dbt source tag + domain hints ===")
    for src in data.get("dbt_sources", []):
        urn = (
            f"urn:li:dataset:(urn:li:dataPlatform:dbt,"
            f"{client.demo['dbt_project']}.{src['source']}.{src['table']},PROD)"
        )
        apply_global_tags("dataset", urn, src["tags"])
        if src.get("domain"):
            apply_domain_on_dataset(urn, [src["domain"]])
        print(f"  {urn}")


def apply_tag_rules() -> None:
    print("\n=== Tag rules (medallion + domain + sensitivity) ===")
    rules = load_yaml(ROOT / "bindings" / "tag_rules.yml")
    pii_tables = set(client.demo.get("pii_assets", []))

    for table in client.demo["webstore_tables"]:
        sens = client.sensitivity(table)
        mapping = [
            ("postgres", client.webstore_dataset_urns(table)[0]),
            ("kafka", client.webstore_dataset_urns(table)[1]),
            ("clickhouse_kafka", client.webstore_dataset_urns(table)[2]),
            ("clickhouse_mv", client.webstore_dataset_urns(table)[3]),
            ("clickhouse_storage", client.webstore_dataset_urns(table)[4]),
        ]
        for key, urn in mapping:
            r = rules["webstore_tables"][key]
            tags = [r["layer"], r["domain"], sens]
            apply_global_tags("dataset", urn, tags)
            apply_domain_on_dataset(urn, [r["domain"]])
            print(f"  {urn}  {' '.join(tags)}")

    m = rules["marketing"]
    pg = client.demo["postgres"]
    ch = client.demo["clickhouse"]
    pairs = [
        (
            f"urn:li:dataset:(urn:li:dataPlatform:postgres,{pg['database']}.marketing.campaigns,PROD)",
            m["postgres"],
        ),
        (
            f"urn:li:dataset:(urn:li:dataPlatform:clickhouse,{ch['federated_marketing_db']}.campaigns,PROD)",
            m["clickhouse_federated"],
        ),
    ]
    for urn, spec in pairs:
        apply_global_tags("dataset", urn, spec["tags"])
        if spec.get("domain"):
            apply_domain_on_dataset(urn, [spec["domain"]])
        print(f"  {urn}")

    data = load_yaml(ROOT / "bindings" / "dbt_models.yml")
    for model, spec in data["models"].items():
        sens = client.sensitivity(model)
        tags = ["Gold"]
        for d in spec.get("domains", ["Webstore"]):
            if d not in tags:
                tags.append(d)
        tags.append(sens)
        for urn in (client.dbt_model_urn(model), client.ch_view_urn(model)):
            apply_global_tags("dataset", urn, tags)
            if spec.get("domains"):
                apply_domain_on_dataset(urn, spec["domains"])
            print(f"  {urn}")


def apply_lightdash_tags() -> None:
    print("\n=== Lightdash chart + dashboard tags ===")
    rules = load_yaml(ROOT / "bindings" / "tag_rules.yml")["lightdash"]
    charts = client.search_urns("chart", rules["platform"])
    dashboards = client.search_urns("dashboard", rules["platform"])
    print(f"  discovered {len(charts)} charts, {len(dashboards)} dashboards")
    extra_key = next(iter(rules.get("extra_domain_if_urn_contains", {})), "campaign")
    extra_domain = rules["extra_domain_if_urn_contains"].get(extra_key, "Marketing")

    for urn in charts + dashboards:
        tags = list(rules["base_tags"])
        if extra_key in urn.lower():
            if extra_domain not in tags:
                tags.insert(2, extra_domain)
        entity = "chart" if urn.startswith("urn:li:chart:") else "dashboard"
        apply_global_tags(entity, urn, tags)
        print(f"  {urn}")


def apply_doc_links() -> None:
    print("\n=== Institutional memory (doc links) ===")
    data = load_yaml(ROOT / "docs" / "links.yml")
    for item in data.get("links", []):
        entries = [
            {
                "url": e["url"],
                "description": e["label"],
                "createStamp": client.audit(),
            }
            for e in item["entries"]
        ]
        client.ingest(
            "dataset",
            item["urn"],
            "institutionalMemory",
            {
                "elements": entries,
                "created": client.audit(),
                "lastModified": client.audit(),
            },
        )
        print(f"  {item['urn']}")


def apply_structured_properties() -> None:
    print("\n=== Structured properties (optional) ===")
    data = load_yaml(ROOT / "structured_properties" / "classification.yml")
    for prop in data.get("properties", []):
        urn = f"urn:li:structuredProperty:{prop['qualified_name']}"
        try:
            client.ingest(
                "structuredProperty",
                urn,
                "propertyDefinition",
                {
                    "qualifiedName": prop["qualified_name"],
                    "displayName": prop["display_name"],
                    "description": prop["description"],
                    "type": {
                        "type": prop["value_type"],
                    },
                    "entityTypes": prop["entity_types"],
                    "cardinality": prop.get("cardinality", "SINGLE"),
                    "allowedValues": [
                        {"value": v["value"], "description": v.get("description", "")}
                        for v in prop.get("allowed_values", [])
                    ],
                },
            )
            print(f"  defined {urn}")
        except Exception as e:
            print(f"  ! skip property definition {urn}: {e}", file=sys.stderr)

    for row in data.get("assignments", []):
        try:
            client.ingest(
                "dataset",
                row["urn"],
                "structuredProperties",
                {
                    "properties": [
                        {
                            "propertyUrn": f"urn:li:structuredProperty:demo.data_classification",
                            "values": row["values"],
                        }
                    ]
                },
            )
            print(f"  assigned {row['urn']} -> {row['values']}")
        except Exception as e:
            print(f"  ! skip assignment {row['urn']}: {e}", file=sys.stderr)


def main() -> None:
    apply_tags()
    apply_domains()
    apply_webstore_bindings()
    apply_marketing_bindings()
    apply_dbt_bindings()
    apply_tag_rules()
    try:
        apply_ownership()
    except Exception as e:
        print(f"  ! ownership skipped: {e}", file=sys.stderr)
    apply_lightdash_tags()
    try:
        apply_doc_links()
    except Exception as e:
        print(f"  ! doc links skipped: {e}", file=sys.stderr)
    apply_structured_properties()
    print("\nDone. Open DataHub:")
    print("  Govern -> Glossary | Domains | Tags")
    print("  Dataset -> Documentation | Schema | Properties | Links")


if __name__ == "__main__":
    main()
