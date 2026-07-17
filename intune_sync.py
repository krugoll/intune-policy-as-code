#!/usr/bin/env python3
"""
Intune Policy-as-Code
----------------------
Reads device compliance policy definitions from YAML files and syncs
them into Microsoft Intune via the Microsoft Graph API. Idempotent:
creates a policy if it doesn't exist, updates it if the definition in
the YAML file has changed, and leaves it alone otherwise.

Usage:
    python intune_sync.py --dry-run
    python intune_sync.py --apply

Requires environment variables (see .env.example):
    TENANT_ID, CLIENT_ID, CLIENT_SECRET
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import msal
import requests
import yaml
from dotenv import load_dotenv

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
POLICY_ENDPOINT = f"{GRAPH_BASE}/deviceManagement/deviceCompliancePolicies"
POLICIES_DIR = Path(__file__).parent / "policies"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("intune-sync")


def get_access_token() -> str:
    load_dotenv()
    tenant_id = os.environ["TENANT_ID"]
    client_id = os.environ["CLIENT_ID"]
    client_secret = os.environ["CLIENT_SECRET"]

    app = msal.ConfidentialClientApplication(
        client_id,
        authority=f"https://login.microsoftonline.com/{tenant_id}",
        client_credential=client_secret,
    )
    result = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" not in result:
        log.error("Failed to acquire token: %s", result.get("error_description"))
        sys.exit(1)
    return result["access_token"]


def load_policy_definitions() -> list[dict]:
    policies = []
    for path in sorted(POLICIES_DIR.glob("*.yaml")):
        with open(path) as f:
            data = yaml.safe_load(f)
            data["_source_file"] = path.name
            policies.append(data)
    return policies


def get_existing_policy(session: requests.Session, display_name: str) -> dict | None:
    resp = session.get(
        POLICY_ENDPOINT,
        params={"$filter": f"displayName eq '{display_name}'"},
    )
    resp.raise_for_status()
    results = resp.json().get("value", [])
    return results[0] if results else None


def diff_relevant_fields(existing: dict, desired: dict) -> dict:
    """Return only the fields in `desired` that differ from `existing`."""
    changes = {}
    for key, value in desired.items():
        if key in ("_source_file",):
            continue
        if existing.get(key) != value:
            changes[key] = value
    return changes


def sync_policy(session: requests.Session, policy: dict, dry_run: bool) -> None:
    display_name = policy["displayName"]
    existing = get_existing_policy(session, display_name)

    if existing is None:
        log.info("[CREATE] %-35s (from %s)", display_name, policy["_source_file"])
        if not dry_run:
            body = {k: v for k, v in policy.items() if k != "_source_file"}
            resp = session.post(POLICY_ENDPOINT, json=body)
            if resp.status_code >= 300:
                log.error("  -> failed: %s", resp.text)
            else:
                log.info("  -> created (id=%s)", resp.json().get("id"))
        return

    changes = diff_relevant_fields(existing, policy)
    if not changes:
        log.info("[OK]     %-35s already up to date", display_name)
        return

    log.info("[UPDATE] %-35s changed fields: %s", display_name, list(changes.keys()))
    if not dry_run:
        resp = session.patch(f"{POLICY_ENDPOINT}/{existing['id']}", json=changes)
        if resp.status_code >= 300:
            log.error("  -> failed: %s", resp.text)
        else:
            log.info("  -> updated")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Show planned changes without applying them")
    group.add_argument("--apply", action="store_true", help="Apply changes to Intune")
    args = parser.parse_args()

    token = get_access_token()
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    })

    policies = load_policy_definitions()
    log.info("Loaded %d policy definition(s) from %s", len(policies), POLICIES_DIR)

    for policy in policies:
        sync_policy(session, policy, dry_run=args.dry_run)

    if args.dry_run:
        log.info("Dry run complete. Re-run with --apply to make these changes.")


if __name__ == "__main__":
    main()
