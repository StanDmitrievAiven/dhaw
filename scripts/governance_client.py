"""Minimal DataHub GMS client for governance-as-code apply scripts."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def gms_url() -> str:
    url = (
        os.environ.get("DATAHUB_GMS_URL")
        or os.environ.get("DH_GMS")
        or ""
    ).rstrip("/")
    if not url:
        raise SystemExit("Set DATAHUB_GMS_URL or DH_GMS")
    return url


def token() -> str:
    t = os.environ.get("DATAHUB_TOKEN") or os.environ.get("DH_TOKEN")
    if not t:
        raise SystemExit("Set DATAHUB_TOKEN or DH_TOKEN")
    return t


class GovernanceClient:
    def __init__(self) -> None:
        self.gms = gms_url()
        self.token = token()
        self.now_ms = int(time.time() * 1000)
        self.actor = "urn:li:corpuser:datahub"
        self.demo = load_yaml(ROOT / "config" / "demo.yml")

    def audit(self) -> dict:
        return {"time": self.now_ms, "actor": self.actor}

    def post(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(
            f"{self.gms}{path}",
            method="POST",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "X-RestLi-Protocol-Version": "2.0.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            print(f"  ! POST {path} -> {e.code}\n      {e.read().decode()[:400]}")
            raise

    def ingest(self, entity_type: str, urn: str, aspect: str, value: dict) -> None:
        self.post(
            "/aspects?action=ingestProposal",
            {
                "proposal": {
                    "entityType": entity_type,
                    "entityUrn": urn,
                    "aspectName": aspect,
                    "changeType": "UPSERT",
                    "aspect": {
                        "value": json.dumps(value),
                        "contentType": "application/json",
                    },
                }
            },
        )

    @staticmethod
    def term_urn(term_id: str) -> str:
        return f"urn:li:glossaryTerm:{term_id}"

    @staticmethod
    def tag_urn(tag_id: str) -> str:
        return f"urn:li:tag:{tag_id}"

    @staticmethod
    def domain_urn(domain_id: str) -> str:
        return f"urn:li:domain:{domain_id}"

    def field_info(self, field_path: str, description: str, term_ids: list) -> dict:
        info: dict[str, Any] = {"fieldPath": field_path, "description": description}
        if term_ids:
            info["glossaryTerms"] = {
                "terms": [{"urn": self.term_urn(t)} for t in term_ids],
                "auditStamp": self.audit(),
            }
        return info

    def webstore_dataset_urns(self, table: str) -> list[str]:
        c = self.demo["clickhouse"]
        k = self.demo["kafka"]
        pg = self.demo["postgres"]
        return [
            f"urn:li:dataset:(urn:li:dataPlatform:postgres,{pg['database']}.{pg['webstore_schema']}.{table},PROD)",
            f"urn:li:dataset:(urn:li:dataPlatform:kafka,{k['topic_prefix']}.{table},PROD)",
            f"urn:li:dataset:(urn:li:dataPlatform:clickhouse,{c['kafka_service']}.{table},PROD)",
            f"urn:li:dataset:(urn:li:dataPlatform:clickhouse,{c['storage_schema']}.{table}_mv,PROD)",
            f"urn:li:dataset:(urn:li:dataPlatform:clickhouse,{c['storage_schema']}.{table},PROD)",
        ]

    def dbt_model_urn(self, model: str) -> str:
        return f"urn:li:dataset:(urn:li:dataPlatform:dbt,{self.demo['dbt_project']}.{model},PROD)"

    def ch_view_urn(self, model: str) -> str:
        schema = self.demo["clickhouse"]["storage_schema"]
        return f"urn:li:dataset:(urn:li:dataPlatform:clickhouse,{schema}.{model},PROD)"

    def sensitivity(self, name: str) -> str:
        return "PII" if name in self.demo.get("pii_assets", []) else "Internal"

    def search_urns(self, entity_type: str, platform: str, count: int = 200) -> list[str]:
        body = {
            "input": "*",
            "entity": entity_type,
            "start": 0,
            "count": count,
            "filter": {
                "or": [{
                    "and": [{
                        "field": "platform",
                        "values": [f"urn:li:dataPlatform:{platform}"],
                        "condition": "EQUAL",
                    }],
                }],
            },
        }
        try:
            resp = self.post("/entities?action=search", body)
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return []
            raise
        entities = resp.get("value", {}).get("entities", []) or []
        return [e["entity"] for e in entities if e.get("entity")]
