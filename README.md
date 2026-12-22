# odoo-ai-tools

**lonuvol** develops modular Odoo add-ons that extend [OCA/ai](https://github.com/OCA/ai) with tools for accounting, invoicing, contracts and financial reporting. The tools register with `ai_tool` and can be exposed to AI clients through the Model Context Protocol (MCP).

[Browse the Odoo 16 add-ons](https://github.com/lonuvol/odoo-ai-tools/tree/16.0) · [Read the tool catalogue](https://github.com/lonuvol/odoo-ai-tools/blob/16.0/README.md#tools)

## Choose a branch

The `main` branch contains project documentation. For installation, use the branch matching your Odoo version.

| Odoo | Status | Source |
| --- | --- | --- |
| 16.0 | Available | [16.0](https://github.com/lonuvol/odoo-ai-tools/tree/16.0) |
| 17.0 | Planned | — |
| 18.0 | Planned | — |
| 19.0 | Planned | — |

Planned versions have no scheduled release date.

## What you can do in Odoo 16

| Area | Examples |
| --- | --- |
| Contacts and invoicing | Match partners by VAT number, check duplicate references and create draft invoices or credit notes. |
| Documents | Preview a vendor bill from client-extracted data, check totals and attach the original PDF, JPEG or PNG. |
| Accounting and treasury | Review overdue balances, inspect ledger entries and suggest reconciliation matches. |
| Contracts and loans | Check upcoming expiry dates and instalments, simulate price changes and review outstanding principal. |
| Multiple companies | Compare results in each company's currency and flag missing intercompany invoice links. |
| Spanish localisation | Review existing AEAT returns, VAT entries and Intrastat declarations where the relevant modules are installed. |

The AI client reads the document and supplies the extracted values. Direct uploads do not require `account_invoice_import`. A separate optional add-on supports structured imports through OCA parsers.

## Install with Doodba

This minimal example enables company and partner tools over MCP on Odoo 16. Add the following entries to your existing files. If a repository is already configured, merge its add-on list into the existing entry.

**`odoo/custom/src/repos.yaml`**

```yaml
odoo-ai-tools:
  defaults:
    depth: $DEPTH_DEFAULT
  remotes:
    origin: https://github.com/lonuvol/odoo-ai-tools.git
  target: origin $ODOO_VERSION
  merges:
    - origin $ODOO_VERSION
```

**`odoo/custom/src/addons.yaml`**

```yaml
ai:
  - ai_tool
  - ai_oca_mcp
odoo-ai-tools:
  - ai_tool_business
  - ai_tool_partner
```

1. Set `ODOO_VERSION` to `16.0`. The example assumes Doodba's default OCA repository mapping for `ai`. If you use a custom mapping, point `ai` to [OCA/ai](https://github.com/OCA/ai/tree/16.0).
2. Rebuild the Odoo image, deploy it to a test environment and update the Apps list.
3. Install `ai_tool_partner` and `ai_oca_mcp`. Odoo installs their required dependencies.
4. Enable developer mode, open **AI → MCP Server**, create a server and select `list_companies` for a first read-only check.
5. Create a key for a dedicated user. Configure the client with the server URL and bearer token, then verify the visible companies.

For additional tools, check the [version-specific dependencies](https://github.com/lonuvol/odoo-ai-tools/blob/16.0/README.md#installation) before rebuilding.

## Permissions and data handling

- Give each integration a dedicated non-administrator user. Restrict its companies, groups and exposed tools. Odoo access rights and record rules apply.
- Enable write tools individually. Review drafts in Odoo and check for existing records before retrying an interrupted operation.
- Keep API keys outside version control. Revoke unused keys and restrict access to MCP logs.
- Before enabling document uploads over MCP, verify that `ai_tool_document_mcp` is installed. It removes the binary payload from OCA MCP request logs. Filenames, accounting fields and results may still be logged.

## Project

Maintained by [lonuvol](https://github.com/lonuvol). Licensed under [AGPL-3.0](LICENSE).
