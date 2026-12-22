# odoo-ai-tools · Odoo 16

Business tools by **lonuvol** for [OCA/ai](https://github.com/OCA/ai/tree/16.0).
The add-ons register generic tools on ai.tool. Any compatible client can use
them. For MCP, install ai_oca_mcp and explicitly select tools on a server.

## Installation

1. Add this branch and the 16.0 branches of OCA/ai and the repositories
   required by the add-ons below to the Odoo add-ons path.
2. Install only the required add-ons. Odoo resolves manifest dependencies.
3. Create a dedicated, non-administrator user with access to the intended
   companies. Start with read tools. Check the underlying model permissions
   and record rules before enabling each tool.
4. Test with disposable records before connecting to a live database.

## Selecting a smaller MCP catalogue

The optional [catalogue](ai_tool_business/catalog.py) defines 26 daily reads
and four operations that can create records or files. Review each operation
before enabling it. For read-only deployments use DAILY_READ alone.
Add OPTIONAL_READ groups for contracts or intercompany reporting.
Use select_tools with a recordset from trusted add-ons, the chosen reads and
the chosen writes. It rejects missing names, duplicates and ambiguous matches.
No server configuration changes automatically.

## Upgrading to 16.0.3

Before switching branches or images, uninstall ai_tool_loan if present while
its old code is still available. Keep account_loan installed. Back up first.
Upgrade the remaining installed add-ons together and refresh the MCP server
selection. Install ai_tool_read_multicompany and ai_tool_read_group. Review
model and field permissions per company before replacing the old calls.
The upgrade grants no permissions automatically.

Use company_search_read for detail and read_group for totals. Include
filter, order and grouping fields in the read permission. Use company currency
for ledger balances. Resolve currency IDs through res.currency when allowed.
Read Filters accepts a JSON array of mandatory AND conditions on a read-only
policy. For example, `[["loan_state","=","posted"]]` restricts both tools.
Apply mandatory filters for any former restriction that the caller must not
override. These rules apply to the scoped tools only. Review raw OCA tools
and any separately exposed workflows before granting access.

| Removed tool | Generic equivalent |
| --- | --- |
| get_debt_summary | Sum account.loan.pending_principal_amount by currency_id where state is posted |
| get_loan_schedule | Read account.loan.line for posted loan_state and date range. Sum principal_amount, interests_amount and payment_amount separately by currency_id. has_moves does not prove payment |
| get_contract_calendar | Filter contract.contract by is_terminated false and a recurring_next_date or date_end range |
| check_duplicate_invoice | Filter account.move by partner_id, move_type, non-cancelled state and ref with =ilike. Draft creation still checks duplicates when given a reference |
| get_general_ledger | Read posted account.move.line by account_id and date in date order |
| get_open_items | Read posted unreconciled receivable and payable lines. Sum amount_residual by account_id |
| get_bank_transactions | Read account.bank.statement.line in date order with optional is_reconciled false |
| get_bank_balances | Sum posted account.move.line.balance by account_id for account_type asset_cash up to the cutoff |
| get_cash_forecast | Use open items filtered by date_maturity. Sum amount_residual by date_maturity:month and account_id |
| get_vat_summary | Sum posted account.move.line.balance by nonempty tax_line_id within accounting dates |
| get_vat_book | Read the same lines filtered to move_type in_invoice, out_invoice, in_refund and out_refund |
| get_aeat_reports | Read the permitted l10n.es.aeat.modNNN.report model by year |
| get_intrastat_summary | Read intrastat.product.declaration if installed and explicitly allowed |
| get_product_history | Read sale.order.line and purchase.order.line separately by product_id excluding draft, sent and cancel |
| get_stock_history | Read done stock.move by UTC date from midnight to the next exclusive midnight. Optionally filter is_inventory |
| get_valuation_layers | Read stock.valuation.layer by product_id ordered by create_date desc |

Posted journal items use parent_state equal to posted. Open items use
account_type in asset_receivable and liability_payable and reconciled false.
For non-stored amounts or currencies, sum accepts one currency relation as
the group key and reads at most 5,000 matching records. Larger requests fail
without a partial result. Narrow the date range or loan selection.

Dedicated tools remain for operations such as draft validation, reconciliation
suggestions, inventory adjustments, linked documents, hierarchical stock
locations, ageing buckets and intercompany comparisons.

## Upgrading to 16.0.2

OCA ai_tool_read is now required by ai_tool_business. The specialised
add-ons also load ai_tool_security. Make both available before upgrading
the installed add-ons together. Install ai_tool_read_multicompany for
company_search_read and ai_tool_read_group for totals. Review server
selections and policies after upgrading. No model grants are added by the
upgrade. Existing MCP clients need to refresh their tool list.

Ten former tools are removed. Use company_search_read with explicit fields
and the following models and filters. Results use records and relation IDs.
Use get_allowed_fields first. Binary and x2many fields are excluded. For
invoice lines query account.move.line by move_id. Shared records can appear
where company scope and record rules allow them.

| Former tool | Model and suggested filters |
| --- | --- |
| query_business_records | Choose an allowed model and filter by id or permitted text fields |
| search_products | product.product with any_of on name, default_code and barcode |
| list_product_categories | product.category |
| list_warehouses | stock.warehouse |
| list_locations | stock.location with usage in internal and view |
| list_pending_transfers | stock.picking with state not in done and cancel, ordered by scheduled_date |
| list_contracts | contract.contract with optional partner_id |
| list_loans | account.loan with state equal to posted |
| get_payment_orders | account.payment.order |
| get_payment_returns | payment.return with inclusive date bounds |

All domain filters must match. When any_of is provided and nonempty,
at least one of its filters must also match. Each group accepts up to
20 filters. The company restriction always applies outside both groups.

## Generic access and optional changes

In AI → Configuration →
Model Permissions, create a rule per internal user, company and model.
Enable Read and select fields. Grant Aggregate, Create and Update separately.
Odoo access rights and record rules still apply. Without a rule access is denied.

- ai_tool_read_multicompany provides list_allowed_models, get_allowed_fields
  and company_search_read. Select these on MCP instead of the unrestricted
  catalogue of generic tools. Specify company_id even for shared records.
- ai_tool_read_group provides read_group for count, sum, avg, min and max.
  Select up to three grouping fields and keep currencies and units separate.
- ai_tool_create and ai_tool_write provide create_record and write_record.
  Install and expose each independently. Only enable reviewed fields on models
  with well-understood ORM hooks. Shared records, nested writes and protected
  models such as invoices and stock moves require dedicated workflows.
- ai_tool_audit stores the proposed and previous values in Change Requests.
  Limit administrator access and plan retention for these records and MCP logs.

With dry_run=true (default), a preview stores a request without changing the
business record. Full ORM validation occurs on application. By default another
administrator reviews the request in AI → Configuration → Change Requests.
Within 30 minutes submit the same arguments with dry_run=false and request_id.
A ready request skips manual review but still requires this second call.
Changed values, stale records and reused requests require a new preview.

Field flags ai_no_read, ai_sensitive, ai_no_create, ai_no_write and
ai_require_confirmation further restrict generic access. Review specialised
tools and raw OCA tools separately. They do not inherit the model permission
list. The shared page and sums helpers check OCA exclusions for report
fields and filter paths. Dedicated workflows still need individual review.
Installing read support does not force a preliminary search before each
specialised operation.

| Area | Additional OCA source |
| --- | --- |
| Stock packaging and secondary units | OCA/product-attribute |
| Intercompany stock | OCA/multi-company |
| Inventory sheets | Python openpyxl |
| Contracts | OCA/contract |
| Loans | OCA/account-financial-tools |
| Optional structured vendor bill import | OCA/edi |
| Bank orders and returns | OCA/bank-payment and OCA/account-payment |
| Intercompany invoices | OCA/multi-company |
| Spanish returns | OCA/l10n-spain, plus the specific form modules and optionally OCA/intrastat-extrastat |

## Operating limits

- Always select a company explicitly. Cross-company comparisons use the
  caller's allowed companies. Shared contacts and products may be visible.
  No consolidated totals, currency conversion or intercompany eliminations.
- Dates are ISO YYYY-MM-DD. List pages contain at most 50 records. For missing
  documents the offset applies to source bills, so an empty page may have a next page.
- Accounting reports use posted journal items. A balance sheet query returns
  cumulative accounts before allocation of current earnings. Cash forecasts
  use open maturities only. Loan schedules are separate and do not prove payment.
  Tax queries are for review, with no filing capability.
- For draft invoices supply a product or an income/expense account with a
  description, quantity and unit price. Payment modes require the optional
  OCA payment mode module. Credit notes use duplicate_invoice with credit_note=true.
  Draft updates cover dates and references. Review journal, tax, currency,
  discounts and totals before posting manually.
- Reference checks are advisory. They cannot guarantee idempotency under
  concurrent requests. Check for an existing record before retrying.
- The optional ai_tool_invoice_import add-on uses existing readable PDF/XML attachments up to 10 MB in the selected
  company and the installed OCA parsers. No OCR or arbitrary filesystem access.
  It requires a matched supplier, reference and matching document and expected totals.
  Attachment links require an authenticated Odoo session.
- Contract creation produces an archived header. Add lines and activate it
  manually. No tools post invoices, execute payments, reconcile or file returns.
- MCP logs can contain personal or accounting data. Limit access and retention.
  Enabling a tool never grants the user the corresponding Odoo permissions.

## Vendor bills from original documents

Install `ai_tool_document` for direct uploads. For OCA MCP also install
`ai_tool_document_mcp` to omit the binary payload from MCP request logs.
It auto-installs when both dependencies are available. Confirm it is installed
before exposing the upload tool. Filenames, invoice fields and results remain
in the logs. The direct workflow needs neither account_invoice_import nor its
simple PDF extension. The separate ai_tool_invoice_import module remains
available for OCA parser integrations.

1. The AI client reads a PDF, PNG or JPEG and extracts the accounting fields.
   The server validates the supplied values and stores the original. It does
   not perform OCR or independently read the printed values.
2. Select an allowed company, existing supplier and purchase journal. Use
   identify_invoice_company and match_invoice_partner to resolve VAT numbers.
   Supply buyer_vat and supplier_vat when printed. They are checked when provided.
3. Pass filename, standard base64 in file_base64, company_id, partner_id,
   journal_id, ref, invoice_date, currency, lines, expected_untaxed,
   expected_tax and expected_total to create_vendor_bill_from_document.
   Each line uses the create_invoice format. Supported files are unencrypted
   PDFs or JPEG/PNG images up to 10 MB, with at most 40 megapixels per image.
4. The default preview rolls back the trial draft. Review totals and company,
   then submit the same values with confirm=true to save a draft and private
   attachment. A duplicate reference or identical visible attachment in the
   company blocks creation. Review existing records before retrying.
   The caller must be trusted to create vendor bills and attachments.

## Inventory and warehouses

The product and stock tools use Odoo 16 stock units. Stock actions may create
accounting entries. Expose read tools first and enable each write separately.
The optional **Stock valuation layers (read only)** group grants read access
to valuation layers subject to Odoo company rules. It does not grant inventory
manager rights or restrict rights held through other groups.

### Physical count

1. List warehouses and internal locations. Choose a company and one exact location.
   Generate a sheet with get_inventory_sheet. Download it from the authenticated
   Odoo URL as XLSX or comma-separated UTF-8 CSV. Each page contains up to 2,000
   quants. Generate all pages before counting. Stock users in the same company
   can read stored sheets. Remove old sheets under your retention policy.
2. Fill only counted. Blank cells are skipped and zero is a count. Keep identifiers,
   expected stock, headers and location unchanged. For a new untracked product
   without a quant, add a row with company_id, location_id, product_id, quant_id
   zero, expected zero and the counted units. Use Odoo for new lots, third-party
   stock and conflicting counts.
3. Send filename and file_base64 (up to 5 MB) to compare_inventory. Review
   differences in pages of 50. Estimated impact uses the current product cost,
   so the posted valuation may differ. Use ai_tool_document_mcp to redact file
   payloads from OCA MCP logs when using that transport.
4. Only an inventory manager should enable apply_inventory_adjustment. Obtain
   explicit human approval for the location, quantities and effect. Supply the
   same sheet, the preview's sha256 as reviewed_sha256 and confirm=true. The tool
   checks the file and current quantities again. The confirmation flag is a
   client assertion. Enforce independent human approval in the client or keep
   execution disabled and post in Odoo.

### Operations and reporting

- Warehouse and location creation are immediate. Product categories are shared.
  Review routes, accounting settings and units in Odoo.
- Receipts, deliveries and internal transfers start as drafts. Validation runs
  the Odoo workflow for a fully available, untracked transfer. Use Odoo for
  partial transfers, tracked products and extra wizards. Returns can reserve
  stock. Scrap is a draft unless execute=true.
- Intercompany preparation creates an outgoing draft. Configure OCA counterpart
  policies before validation. A missing visible counterpart can reflect record rules.
- Historical quantities use Odoo stock context. Valuation sums valuation layers by
  creation time through UTC day end using current categories. Ledger comparisons
  use current automatic valuation account mappings. Rotation uses deliveries
  divided by mean opening and closing quantities. Dead stock has a positive
  closing balance and no completed moves during the period.

## Tools

### ai_tool_account

Depends on ai_tool_security, account.

- `create_invoice` **Write** Create a draft customer or vendor invoice. Use IDs from the selected company. Never posts or sends.
- `validate_invoice_totals` Compare a draft total against the source document in invoice currency.
- `update_draft_invoice` **Write** Write reference or dates to a draft only. Payment terms take precedence over manual due dates.
- `duplicate_invoice` **Write** Create a new draft from an invoice. For a full credit note select a posted invoice and credit_note=true.
- `suggest_expense_account` Most frequent expense accounts on the last 100 posted vendor bill lines.

### ai_tool_account_report

Depends on ai_tool_security, account.

- `get_financial_report` Posted account totals. Debit positive, credit negative. Balance sheet lists cumulative accounts before year-end allocation.
- `compare_periods` Compare profit and loss for two periods in one company.
- `get_aged_balances` Current open balances by maturity bucket in company currency, net of credits.

### ai_tool_business

Depends on ai_tool and ai_tool_read.

- `list_companies` List permitted companies. Confirm the company before writing.

### ai_tool_contract

Depends on ai_tool_security, contract.

- `get_contract_history` Invoices linked through contract lines.
- `simulate_contract_increase` Active contract lines and monthly run rate before tax. Simulation never changes prices.
- `create_contract` **Write** Create an archived contract header for review. Add lines and activate manually in Odoo.

### ai_tool_document

Depends on ai_tool_security, ai_tool_account.

- `get_missing_invoice_documents` Vendor bills without a visible PDF, JPEG or PNG directly attached. Offset pages through all bills.
- `get_invoice_documents` List invoice attachments and authenticated download paths. No public tokens.
- `attach_invoice_document` **Write** Copy an accessible PDF or XML from this company to a draft. Reject duplicate files.

- `identify_invoice_company` Find permitted companies by VAT.
- `create_vendor_bill_from_document` **Write** Preview or create a vendor bill and attach the original.

### ai_tool_document_mcp

Depends on ai_tool_document and ai_oca_mcp. Redacts file_base64 from the OCA MCP audit log.

### ai_tool_invoice_import

Depends on ai_tool_security, ai_tool_document, account_invoice_import.

- `analyze_invoice_document` Parse an existing Odoo document with installed OCA parsers. No OCR.
- `import_vendor_bill` **Write** Import a checked document as a draft. Requires an existing matched supplier and matching total.

### ai_tool_l10n_es

Depends on ai_tool_security, l10n_es_aeat.

- `get_347_partner_summary` Partner amounts and validation flags from existing Spanish 347 declarations.

### ai_tool_multicompany

Depends on ai_tool_security, ai_tool_account_report, account_invoice_inter_company.

- `get_intercompany_invoices` Compare outgoing invoices with visible OCA-linked vendor bills. Missing links require review.
- `compare_companies` Profit by allowed company in each local currency. No consolidation or FX conversion.
- `get_intercompany_balances` Open receivable and payable balances in each company's currency. Compare only like currencies.

### ai_tool_partner

Depends on ai_tool_security, contacts.

- `create_partner` **Write** Create one contact in the selected company. Check for duplicates first.
- `match_invoice_partner` Find visible partners by VAT number in the selected company.

### ai_tool_treasury

Depends on ai_tool_security, account.

- `suggest_reconciliation` Suggest exact partner and amount matches in company currency. Never reconciles.

### ai_tool_product

Depends on ai_tool_security, stock.

- `create_product` **Write** Create a company-specific storable product. List price is in company currency.
- `update_product` **Write** Change name, barcode or list price on a non-shared single-variant product.
- `get_product_margin` Current cost and theoretical margin at list price per stock unit, excluding discounts.
- `create_product_category` **Write** Create a shared category after explicit approval. Review valuation settings in Odoo.

### ai_tool_stock

Depends on ai_tool_product, stock.

- `create_warehouse` **Write** Create a warehouse and its standard routes immediately after approval.
- `create_location` **Write** Create an internal location under a company warehouse or internal location.
- `get_stock_by_location` On-hand, reserved and free stock by quant. Optional negative on-hand filter.
- `get_stock_available` Current availability and forecast or historical on-hand at UTC day end.

### ai_tool_stock_inventory

Depends on ai_tool_stock.

- `get_inventory_sheet` **Write** Generate a private count sheet for one exact location. Use the authenticated URL. Fill counted only. Blank means skip.
- `compare_inventory` Import counts for preview only. Estimated impact uses current product cost. Review every page before approval.
- `apply_inventory_adjustment` **Write** Post the explicitly approved count sheet. This changes stock and can generate accounting entries.

### ai_tool_stock_picking

Depends on ai_tool_stock.

- `create_stock_picking` **Write** Draft a receipt or delivery with partner, or an internal transfer with two internal locations. Stock units only.
- `get_picking_details` Review picking, quantities, units and locations before validation.
- `validate_picking` **Write** Execute all quantities after explicit approval. Stock, accounting and OCA counterpart operations may follow. Complex operations require Odoo.
- `create_return` **Write** Prepare a full return for the remaining quantities. May reserve stock. Does not validate the return.
- `create_scrap` **Write** Prepare scrap for untracked goods. execute=true posts an approved loss immediately.

### ai_tool_stock_valuation

Depends on ai_tool_stock, stock_account.

- `get_stock_valuation` Sum valuation layers through UTC day end. Current categories. Unit value is value divided by quantity, not a costing method.
- `get_stock_accounting_discrepancies` Compare real-time category layers to posted account balances using current account mappings. Investigate differences before acting.
- `get_stock_rotation` Customer deliveries divided by mean opening and closing units. Dead stock has positive closing stock and no completed movements in the interval.

### ai_tool_stock_packaging

Depends on ai_tool_stock, product_secondary_unit, product_packaging_container_deposit.

- `get_stock_packaging` Convert stock units to full packages and secondary units. Includes unit weight, volume and returnable deposit products.

### ai_tool_stock_intercompany

Depends on ai_tool_stock_picking, stock_intercompany_bidirectional.

- `prepare_intercompany_transfer` **Write** Draft a delivery to another allowed company. OCA manages counterparts on validation.
- `get_stock_counterparts` Compare completed intercompany deliveries with visible OCA counterpart receipts.
- `compare_warehouse_stock` Compare a shared product across warehouses of all allowed companies.

License AGPL-3.0.
