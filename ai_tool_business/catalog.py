"""Explicit MCP selections. Importing this module never enables any tool."""

DAILY_READ = (
    "check_duplicate_invoice",
    "company_search_read",
    "compare_inventory",
    "compare_periods",
    "compare_warehouse_stock",
    "get_aged_balances",
    "get_allowed_fields",
    "get_bank_balances",
    "get_bank_transactions",
    "get_cash_forecast",
    "get_financial_report",
    "get_general_ledger",
    "get_invoice_documents",
    "get_missing_invoice_documents",
    "get_open_items",
    "get_picking_details",
    "get_product_history",
    "get_product_margin",
    "get_stock_accounting_discrepancies",
    "get_stock_available",
    "get_stock_by_location",
    "get_stock_counterparts",
    "get_stock_history",
    "get_stock_packaging",
    "get_stock_rotation",
    "get_stock_valuation",
    "get_valuation_layers",
    "identify_invoice_company",
    "list_allowed_models",
    "list_companies",
    "match_invoice_partner",
    "read_group",
    "suggest_expense_account",
    "suggest_reconciliation",
    "validate_invoice_totals",
)
DAILY_WRITE = (
    "create_invoice",
    "create_partner",
    "create_vendor_bill_from_document",
    "get_inventory_sheet",
)
OPTIONAL_READ = {
    "contracts": (
        "get_contract_calendar",
        "get_contract_history",
        "simulate_contract_increase",
    ),
    "loans": ("get_loan_schedule", "get_debt_summary"),
    "intercompany": (
        "compare_companies",
        "get_intercompany_balances",
        "get_intercompany_invoices",
    ),
    "tax": ("get_intrastat_summary", "get_vat_book", "get_vat_summary"),
}
# Available for separate review on the server. Never enable automatically.
OTHER_READ = ("get_347_partner_summary", "get_aeat_reports")
OTHER_WRITE = (
    "apply_inventory_adjustment",
    "attach_invoice_document",
    "create_contract",
    "create_location",
    "create_product",
    "create_product_category",
    "create_record",
    "create_return",
    "create_scrap",
    "create_stock_picking",
    "create_warehouse",
    "duplicate_invoice",
    "prepare_intercompany_transfer",
    "update_draft_invoice",
    "update_product",
    "validate_picking",
    "write_record",
)


def select_tools(catalog, reads, writes):
    """Require one generic tool per requested name, even on partial installs."""
    requested = list(reads) + list(writes)
    names = set(requested)
    if len(names) != len(requested):
        raise ValueError("Duplicate tool or conflicting read/write classification")
    selected = catalog.filtered(
        lambda tool: tool.kind == "generic" and tool.name in names
    )
    missing = names.difference(selected.mapped("name"))
    if missing or len(selected) != len(names):
        raise ValueError(f"Missing or ambiguous MCP tools {sorted(missing)}")
    return selected
