from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    PAGE,
    PERIOD,
    TEXT,
    page,
    period,
    scoped,
    sums,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool("start end", **PERIOD, unreconciled_only=FLAG, offset=PAGE)
    def _ai_get_bank_transactions(
        self, company_id, start, end, unreconciled_only=False, offset=0
    ):
        """Bank statement lines, optionally only those not reconciled."""
        domain = period(start, end)
        if unreconciled_only:
            domain.append(("is_reconciled", "=", False))
        return page(
            scoped(self, company_id),
            "account.bank.statement.line",
            "date journal_id partner_id payment_ref amount currency_id is_reconciled",
            domain,
            offset,
            "date,id",
        )

    @tool("statement_line_id", statement_line_id=ID)
    def _ai_suggest_reconciliation(self, company_id, statement_line_id):
        """Suggest exact partner and amount matches in company currency. Never reconciles."""
        env = scoped(self, company_id)
        line = lookup(env, "account.bank.statement.line", statement_line_id)
        if (
            line.is_reconciled
            or not line.partner_id
            or line.currency_id != env.company.currency_id
        ):
            return {"candidates": []}
        domain = [
            ("commercial_partner_id", "=", line.partner_id.commercial_partner_id.id),
            ("state", "=", "posted"),
            ("amount_residual", "=", abs(line.amount)),
            ("currency_id", "=", line.currency_id.id),
            (
                "move_type",
                "in",
                ["out_invoice", "in_refund"]
                if line.amount > 0
                else ["in_invoice", "out_refund"],
            ),
        ]
        return page(
            env, "account.move", "name ref invoice_date amount_residual", domain
        )

    @tool("end", end=TEXT)
    def _ai_get_bank_balances(self, company_id, end):
        """Posted liquidity account balances through the specified date in company currency."""
        env = scoped(self, company_id)
        domain = [
            ("date", "<=", fields.Date.to_date(end)),
            ("parent_state", "=", "posted"),
            ("account_type", "=", "asset_cash"),
        ]
        return {
            "currency": env.company.currency_id.name,
            "accounts": sums(
                env, "account.move.line", domain, ["balance"], ["account_id"]
            ),
        }

    @tool("start end", **PERIOD)
    def _ai_get_cash_forecast(self, company_id, start, end):
        """Signed open receivables and payables by maturity month in company currency. Excludes unbooked flows."""
        env = scoped(self, company_id)
        domain = period(start, end, "date_maturity") + [
            ("parent_state", "=", "posted"),
            ("account_type", "in", ["asset_receivable", "liability_payable"]),
            ("reconciled", "=", False),
        ]
        return {
            "currency": env.company.currency_id.name,
            "months": sums(
                env,
                "account.move.line",
                domain,
                ["amount_residual"],
                ["date_maturity:month", "account_id"],
            ),
        }

    @tool(offset=PAGE)
    def _ai_get_payment_orders(self, company_id, offset=0):
        """Review payment orders without executing them."""
        return page(
            scoped(self, company_id),
            "account.payment.order",
            "name state payment_type payment_mode_id date_scheduled total_company_currency company_currency_id",
            offset=offset,
        )

    @tool("start end", **PERIOD, offset=PAGE)
    def _ai_get_payment_returns(self, company_id, start, end, offset=0):
        """Review returned payments."""
        return page(
            scoped(self, company_id),
            "payment.return",
            "name date journal_id state total_amount",
            period(start, end),
            offset,
        )
