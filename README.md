# Intune Policy-as-Code

A small CLI tool that syncs Microsoft Intune device compliance policies
from version-controlled YAML files, using the Microsoft Graph API.

Instead of clicking through the Intune admin center to create or edit
compliance policies, define them declaratively in `policies/*.yaml` and
run the sync tool. It's idempotent: policies that don't exist yet are
created, policies that have drifted from the YAML definition are
updated, and policies that already match are left alone.

## Why

Manually managing endpoint policies through a GUI doesn't scale and
leaves no audit trail of what changed or when. This treats Intune
compliance policies the same way infrastructure-as-code treats cloud
resources — reviewable, versioned, and repeatable.

## Setup

1. **Register an app in Entra ID (Azure AD):**
   - Entra ID → App registrations → New registration
   - API permissions → Microsoft Graph → Application permissions →
     add `DeviceManagementConfiguration.ReadWrite.All` → Grant admin consent
   - Certificates & secrets → New client secret → copy the value immediately

2. **Configure credentials:**
   ```bash
   cp .env.example .env
   # fill in TENANT_ID, CLIENT_ID, CLIENT_SECRET
   ```

3. **Install dependencies:**
   ```bash
   python -m venv venv
   source venv/bin/activate  
   pip install -r requirements.txt
   ```

## Usage

Preview what would change, without touching Intune:
```bash
python intune_sync.py --dry-run
```

Apply the changes:
```bash
python intune_sync.py --apply
```

## Defining a policy

Add a new YAML file under `policies/`. Any field from the relevant
Graph API compliance policy schema (e.g.
[`windows10CompliancePolicy`](https://learn.microsoft.com/graph/api/resources/intune-deviceconfig-windows10compliancepolicy))
can be included. See `policies/windows-baseline-compliance.yaml` for
an example.

## Notes

- Tested against a Microsoft 365 Developer Program tenant.
- The app registration only needs `DeviceManagementConfiguration.ReadWrite.All`
  — no device enrollment or user data access required.
- Update detection is a simple field-by-field diff against the current
  policy state returned by Graph; it's intentionally conservative
  (only touches fields present in the YAML file).
