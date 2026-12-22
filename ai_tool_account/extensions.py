from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    NUM,
    PAGE,
    TEXT,
    atomic_write,
    check_draft,
    choice,
    company,
    duplicates,
    page,
    positive,
    scoped,
    sums,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "partner_id ref",
        partner_id=ID,
        ref=TEXT,
        move_type=choice("in_invoice", "out_invoice"),
    )
    def _ai_check_duplicate_invoice(
        self, company_id, partner_id, ref, move_type="in_invoice"
    ):
        """Check non-cancelled invoices for a matching reference before creating a draft."""
        env = scoped(self, company_id)
        return {
            "matches": duplicates(env, partner_id, move_type, ref).read(
                ["name", "state", "amount_total", "currency_id"]
            )
        }

    @tool(
        side=choice("payable", "receivable", "both"),
        overdue_only=FLAG,
        partner_id=ID,
        offset=PAGE,
    )
    def _ai_get_open_items(
        self, company_id, side="both", overdue_only=False, partner_id=None, offset=0
    ):
        """Open posted instalments and credits. Signed company-currency totals include all pages."""
        env = scoped(self, company_id)
        types = {
            "payable": ["liability_payable"],
            "receivable": ["asset_receivable"],
            "both": ["liability_payable", "asset_receivable"],
        }[side]
        domain = [
            ("parent_state", "=", "posted"),
            ("account_type", "in", types),
            ("reconciled", "=", False),
        ]
        if partner_id:
            domain.append(("partner_id", "=", positive(partner_id)))
        if overdue_only:
            domain.append(("date_maturity", "<", fields.Date.context_today(self)))
        result = page(
            env,
            "account.move.line",
            "partner_id move_id date_maturity account_id amount_residual",
            domain,
            offset,
            "date_maturity,id",
        )
        result["balances"] = sums(
            env, "account.move.line", domain, ["amount_residual"], ["account_id"]
        )
        result["currency"] = env.company.currency_id.name
        return result

    @tool("invoice_id expected_total", invoice_id=ID, expected_total=NUM)
    def _ai_validate_invoice_totals(self, company_id, invoice_id, expected_total):
        """Compare a draft total against the source document in invoice currency."""
        inv = check_draft(scoped(self, company_id), invoice_id)
        return {
            "untaxed": inv.amount_untaxed,
            "tax": inv.amount_tax,
            "total": inv.amount_total,
            "currency": inv.currency_id.name,
            "matches": inv.currency_id.compare_amounts(inv.amount_total, expected_total)
            == 0,
        }

    @tool("invoice_id", invoice_id=ID, ref=TEXT, invoice_date=TEXT, due_date=TEXT)
    @atomic_write
    def _ai_update_draft_invoice(
        self, company_id, invoice_id, ref=None, invoice_date=None, due_date=None
    ):
        """Write reference or dates to a draft only. Payment terms take precedence over manual due dates."""
        env = scoped(self, company_id)
        inv = check_draft(env, invoice_id)
        vals = {}
        if ref is not None:
            if duplicates(env, inv.partner_id.id, inv.move_type, ref, inv.id):
                raise ValidationError("Duplicate reference")
            vals["ref"] = ref.strip()
        if invoice_date:
            vals["invoice_date"] = fields.Date.to_date(invoice_date)
        if due_date:
            if inv.invoice_payment_term_id:
                raise ValidationError("Due date controlled by payment terms")
            vals["invoice_date_due"] = fields.Date.to_date(due_date)
        if not vals:
            raise ValidationError("No changes supplied")
        inv.write(vals)
        return {"id": inv.id, "state": inv.state}

    @tool(
        "invoice_id invoice_date ref",
        invoice_id=ID,
        invoice_date=TEXT,
        ref=TEXT,
        credit_note=FLAG,
    )
    @atomic_write
    def _ai_duplicate_invoice(
        self, company_id, invoice_id, invoice_date, ref, credit_note=False
    ):
        """Create a new draft from an invoice. For a full credit note select a posted invoice and credit_note=true."""
        env = scoped(self, company_id)
        inv = lookup(env, "account.move", invoice_id)
        if inv.move_type not in ("in_invoice", "out_invoice") or inv.state == "cancel":
            raise ValidationError("Expected invoice")
        kind = (
            inv.move_type.replace("invoice", "refund") if credit_note else inv.move_type
        )
        if duplicates(env, inv.partner_id.id, kind, ref):
            raise ValidationError("Duplicate reference")
        day = fields.Date.to_date(invoice_date)
        if not day:
            raise ValidationError("Invoice date required")
        defaults = {
            "invoice_date": day,
            "date": day,
            "ref": ref.strip(),
            "auto_post": "no",
        }
        if credit_note:
            if inv.state != "posted":
                raise ValidationError("Expected posted invoice")
            new = inv._reverse_moves([defaults], cancel=False)
        else:
            new = inv.copy(defaults)
        if (
            new.state != "draft"
            or new.company_id != env.company
            or new.move_type != kind
        ):
            raise ValidationError("Unexpected invoice")
        return {"id": new.id, "state": new.state, "total": new.amount_total}

    @tool("partner_id", partner_id=ID)
    def _ai_suggest_expense_account(self, company_id, partner_id):
        """Most frequent expense accounts on the last 100 posted vendor bill lines."""
        env = scoped(self, company_id)
        lines = env["account.move.line"].search(
            company(env)
            + [
                ("partner_id", "=", positive(partner_id)),
                ("move_id.move_type", "=", "in_invoice"),
                ("parent_state", "=", "posted"),
                ("account_id.internal_group", "=", "expense"),
            ],
            order="date desc,id desc",
            limit=100,
        )
        counts = {}
        for line in lines:
            key = line.account_id.id
            counts[key] = counts.get(key, 0) + 1
        return {
            "accounts": [
                {"id": k, "lines": v}
                for k, v in sorted(counts.items(), key=lambda p: -p[1])[:5]
            ]
        }
