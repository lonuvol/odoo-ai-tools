from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    page,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup


class AiTool(models.Model):
    _inherit = "ai.tool"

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
