from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    PAGE,
    PERIOD,
    company,
    page,
    period,
    scoped,
    sums,
    tool,
)
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool("other_company_id start end", other_company_id=ID, **PERIOD, offset=PAGE)
    def _ai_get_intercompany_invoices(
        self, company_id, other_company_id, start, end, offset=0
    ):
        """Compare outgoing invoices with visible OCA-linked vendor bills. Missing links require review."""
        src = scoped(self, company_id)
        dst = scoped(self, other_company_id)
        if company_id == other_company_id:
            raise ValidationError("Select two different companies")
        domain = period(start, end, "invoice_date") + [
            (
                "commercial_partner_id",
                "=",
                dst.company.partner_id.commercial_partner_id.id,
            ),
            ("move_type", "in", ["out_invoice", "out_refund"]),
            ("state", "=", "posted"),
        ]
        result = page(
            src,
            "account.move",
            "name amount_total currency_id invoice_date",
            domain,
            offset,
        )
        for row in result["records"]:
            linked = dst["account.move"].search(
                company(dst)
                + [("auto_invoice_id", "=", row["id"]), ("state", "!=", "cancel")]
            )
            row["counterparts"] = linked.read(
                ["name", "state", "currency_id", "amount_total"]
            )
            row["review"] = (
                len(linked) != 1
                or linked.currency_id.id != row["currency_id"][0]
                or linked.currency_id.compare_amounts(
                    linked.amount_total, row["amount_total"]
                )
                != 0
            )
        return result

    @tool("start end", **PERIOD)
    def _ai_compare_companies(self, company_id, start, end):
        """Profit by allowed company in each local currency. No consolidation or FX conversion."""
        env = scoped(self, company_id)
        rows = []
        for cid in env.user.company_ids.ids:
            result = self._ai_get_financial_report(cid, start, end, "profit_loss")
            rows.append(
                {
                    "company_id": cid,
                    "currency": result["currency"],
                    "profit": result["net_credit"],
                }
            )
        return {"companies": rows}

    @tool("other_company_id", other_company_id=ID)
    def _ai_get_intercompany_balances(self, company_id, other_company_id):
        """Open receivable and payable balances in each company's currency. Compare only like currencies."""
        left = scoped(self, company_id)
        right = scoped(self, other_company_id)
        if company_id == other_company_id:
            raise ValidationError("Choose distinct companies")
        rows = []
        for env, other in [(left, right), (right, left)]:
            domain = [
                ("parent_state", "=", "posted"),
                ("reconciled", "=", False),
                ("partner_id", "=", other.company.partner_id.commercial_partner_id.id),
                ("account_type", "in", ["asset_receivable", "liability_payable"]),
            ]
            rows.append(
                {
                    "company_id": env.company.id,
                    "currency": env.company.currency_id.name,
                    "balances": sums(
                        env,
                        "account.move.line",
                        domain,
                        ["amount_residual"],
                        ["account_id"],
                    ),
                }
            )
        return {"companies": rows}
