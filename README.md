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

| Area | Additional OCA source |
| --- | --- |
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

## Tools

### ai_tool_account

Depends on ai_tool_business, account.

- `query_business_records` Read records in one company, including shared contacts. Filter by ID or text.
- `create_invoice` **Write** Create a draft customer or vendor invoice. Use IDs from the selected company. Never posts or sends.
- `check_duplicate_invoice` Check non-cancelled invoices for a matching reference before creating a draft.
- `get_open_items` Open posted instalments and credits. Signed company-currency totals include all pages.
- `validate_invoice_totals` Compare a draft total against the source document in invoice currency.
- `update_draft_invoice` **Write** Write reference or dates to a draft only. Payment terms take precedence over manual due dates.
- `duplicate_invoice` **Write** Create a new draft from an invoice. For a full credit note select a posted invoice and credit_note=true.
- `suggest_expense_account` Most frequent expense accounts on the last 100 posted vendor bill lines.

### ai_tool_account_report

Depends on ai_tool_business, account.

- `get_financial_report` Posted account totals. Debit positive, credit negative. Balance sheet lists cumulative accounts before year-end allocation.
- `get_general_ledger` Posted journal items by account in date order.
- `compare_periods` Compare profit and loss for two periods in one company.
- `get_aged_balances` Current open balances by maturity bucket in company currency, net of credits.

### ai_tool_business

Depends on ai_tool.

- `list_companies` List permitted companies. Confirm the company before writing.

### ai_tool_contract

Depends on ai_tool_business, contract.

- `list_contracts` List contracts, recurrence and next invoice dates.
- `get_contract_calendar` Next invoice or expiry dates of non-terminated contracts, not all future occurrences.
- `get_contract_history` Invoices linked through contract lines.
- `simulate_contract_increase` Active contract lines and monthly run rate before tax. Simulation never changes prices.
- `create_contract` **Write** Create an archived contract header for review. Add lines and activate manually in Odoo.

### ai_tool_document

Depends on ai_tool_business, ai_tool_account.

- `get_missing_invoice_documents` Vendor bills without a visible PDF, JPEG or PNG directly attached. Offset pages through all bills.
- `get_invoice_documents` List invoice attachments and authenticated download paths. No public tokens.
- `attach_invoice_document` **Write** Copy an accessible PDF or XML from this company to a draft. Reject duplicate files.

- `identify_invoice_company` Find permitted companies by VAT.
- `create_vendor_bill_from_document` **Write** Preview or create a vendor bill and attach the original.

### ai_tool_document_mcp

Depends on ai_tool_document and ai_oca_mcp. Redacts file_base64 from the OCA MCP audit log.

### ai_tool_invoice_import

Depends on ai_tool_business, ai_tool_document, account_invoice_import.

- `analyze_invoice_document` Parse an existing Odoo document with installed OCA parsers. No OCR.
- `import_vendor_bill` **Write** Import a checked document as a draft. Requires an existing matched supplier and matching total.

### ai_tool_l10n_es

Depends on ai_tool_business, l10n_es_aeat.

- `get_aeat_reports` Review existing Spanish returns and recorded errors. No filing or recalculation.
- `get_vat_summary` Posted tax lines by tax, including withholdings. Signed accounting amounts, not a tax return.
- `get_vat_book` Invoice tax journal lines by accounting date, including credit notes.
- `get_intrastat_summary` Inspect existing Intrastat declarations if the optional module is installed.
- `get_347_partner_summary` Partner amounts and validation flags from existing Spanish 347 declarations.

### ai_tool_loan

Depends on ai_tool_business, account_loan.

- `list_loans` List loans and principal by currency. Defaults to posted loans.
- `get_loan_schedule` Scheduled instalments of posted loans. A booked entry does not prove payment.
- `get_debt_summary` Outstanding principal of posted loans, grouped by currency.

### ai_tool_multicompany

Depends on ai_tool_business, ai_tool_account_report, account_invoice_inter_company.

- `get_intercompany_invoices` Compare outgoing invoices with visible OCA-linked vendor bills. Missing links require review.
- `compare_companies` Profit by allowed company in each local currency. No consolidation or FX conversion.
- `get_intercompany_balances` Open receivable and payable balances in each company's currency. Compare only like currencies.

### ai_tool_partner

Depends on ai_tool_business, contacts.

- `create_partner` **Write** Create one contact in the selected company. Check for duplicates first.
- `match_invoice_partner` Find visible partners by VAT number in the selected company.

### ai_tool_treasury

Depends on ai_tool_business, account_payment_order, account_payment_return.

- `get_bank_transactions` Bank statement lines, optionally only those not reconciled.
- `suggest_reconciliation` Suggest exact partner and amount matches in company currency. Never reconciles.
- `get_bank_balances` Posted liquidity account balances through the specified date in company currency.
- `get_cash_forecast` Signed open receivables and payables by maturity month in company currency. Excludes unbooked flows.
- `get_payment_orders` Review payment orders without executing them.
- `get_payment_returns` Review returned payments.

License AGPL-3.0.
