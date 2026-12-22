# odoo-ai-tools · Odoo 16

Business tools by **lonuvol** for [OCA/ai](https://github.com/OCA/ai/tree/16.0).
Each add-on registers tools or provides shared services. With `ai_oca_mcp`,
you choose which tools to expose to each MCP client.

## Data access

| Tools | Purpose |
| --- | --- |
| `list_installed_modules` | Find installed modules by name, author or source folder. |
| `describe_model`, `get_module_models` | Inspect accessible business schemas and trace fields to module external IDs. |
| `list_companies`, `list_allowed_models`, `get_allowed_fields` | Discover accessible companies, models and fields. |
| `company_search_read` | Filter, sort and page through records in a selected company. |
| `read_group` | Count records, calculate sums, averages and ranges, and group amounts by currency. |
| `create_record`, `write_record` | Preview and apply a single permitted change. Separate approval is required by default. |

## Contacts, invoices and documents

| Tools | Purpose |
| --- | --- |
| `match_invoice_partner`, `create_partner` | Match an invoice to a contact or create a contact. |
| `create_invoice`, `update_draft_invoice`, `duplicate_invoice` | Prepare customer invoices, vendor bills and credit notes in draft. |
| `validate_invoice_totals`, `suggest_expense_account` | Check a draft against the expected total and suggest accounts from past bills. |
| `get_invoice_documents`, `get_missing_invoice_documents`, `attach_invoice_document` | Find supporting files, identify bills missing documents and attach files. |
| `identify_invoice_company`, `create_vendor_bill_from_document` | Match a company by VAT number and prepare a draft bill from extracted data and the source file. |
| `analyze_invoice_document`, `import_vendor_bill` | Parse and import supported attachments using OCA invoice import. |

## Finance and contracts

| Tools | Purpose |
| --- | --- |
| `get_financial_report`, `compare_periods`, `get_aged_balances` | Review posted balances, compare profit across periods and group open amounts by age. |
| `suggest_reconciliation` | Suggest invoices matching a bank transaction for review. |
| `get_347_partner_summary` | Review partner amounts and validation flags in Spanish Form 347 declarations. |
| `compare_companies`, `get_intercompany_invoices`, `get_intercompany_balances` | Compare profits, linked invoices and outstanding balances across companies. |
| `create_contract`, `get_contract_history`, `simulate_contract_increase` | Create an archived contract, review linked invoices and simulate a price increase. |

## Products, inventory and logistics

| Tools | Purpose |
| --- | --- |
| `create_product`, `update_product`, `create_product_category`, `get_product_margin` | Maintain products and categories and estimate margins at list price. |
| `create_warehouse`, `create_location` | Set up warehouses and storage locations. |
| `get_stock_by_location`, `get_stock_available`, `get_stock_packaging` | Check quantities, reservations, forecasts and packaging equivalents. |
| `get_inventory_sheet`, `compare_inventory`, `apply_inventory_adjustment` | Export a count sheet, review differences and post confirmed adjustments. |
| `create_stock_picking`, `get_picking_details`, `validate_picking` | Prepare, inspect and validate receipts, deliveries and internal transfers. |
| `create_return`, `create_scrap` | Prepare returns and scrap operations. |
| `get_stock_valuation`, `get_stock_accounting_discrepancies`, `get_stock_rotation` | Review stock value, differences against the ledger and inventory turnover. |
| `prepare_intercompany_transfer`, `get_stock_counterparts`, `compare_warehouse_stock` | Prepare transfers between companies, trace corresponding receipts and compare warehouse quantities. |

## Access controls

Discovery requires the AI business metadata discovery group. It grants no record access.
Generic tools use OCA `ai_tool_read` and permissions configured per user,
company, model and field. `ai_tool_audit` records generic change requests.
Review specialised tools separately before enabling them, especially those
that validate transfers or post inventory adjustments.

License AGPL-3.0.
