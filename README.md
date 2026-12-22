# Odoo AI Tools · 16.0

Independent Lo Núvol add-ons built on [OCA/ai](https://github.com/OCA/ai/tree/16.0).
These tools use the calling user's Odoo permissions. They do not require a specific AI client.

| Add-on | Tools | Dependencies |
| --- | --- | --- |
| ai_tool_business | list_companies | ai_tool |
| ai_tool_partner | create_partner | ai_tool_business, contacts |
| ai_tool_account | query_business_records, create_invoice | ai_tool_business, account |

Include both repositories on the Odoo add-ons path. Install the desired add-ons.
For MCP, install ai_oca_mcp separately and select the tools on the MCP server.
Use a dedicated user with limited permissions. Start with read tools only.
OCA MCP may log request and response data.

## Usage

- List companies before selecting a company ID. Shared records can appear in queries.
- Query contacts, countries, products, taxes, journals, journal items and invoices.
  Pages contain up to 50 records. Use offset to read the next page.
- Partner creation requires company_id, name and is_company.
- Invoice creation requires company_id, partner_id, journal_id, invoice_date
  (YYYY-MM-DD), move_type (out_invoice or in_invoice) and lines with product_id,
  quantity and price_unit. Review taxes and totals in Odoo before posting.
- Creation is not idempotent. Check for duplicates before retrying.
  This release does not provide posting, payment or deletion tools.

License: AGPL-3.0.
