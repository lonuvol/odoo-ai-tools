from odoo import models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    PAGE,
    PERIOD,
    company,
    page,
    period,
    positive,
    scoped,
    tool,
)


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(offset=PAGE, include_closed=FLAG)
    def _ai_list_loans(self, company_id, offset=0, include_closed=False):
        """List loans and principal by currency. Defaults to posted loans."""
        domain = [] if include_closed else [("state", "=", "posted")]
        return page(
            scoped(self, company_id),
            "account.loan",
            "name partner_id state start_date currency_id loan_amount pending_principal_amount rate",
            domain,
            offset,
        )

    @tool("start end", **PERIOD, loan_id=ID, offset=PAGE)
    def _ai_get_loan_schedule(self, company_id, start, end, loan_id=None, offset=0):
        """Scheduled instalments of posted loans. A booked entry does not prove payment."""
        env = scoped(self, company_id)
        domain = period(start, end) + [("loan_state", "=", "posted")]
        if loan_id:
            domain.append(("loan_id", "=", positive(loan_id)))
        result = page(
            env,
            "account.loan.line",
            "loan_id date currency_id principal_amount interests_amount payment_amount final_pending_principal_amount has_moves",
            domain,
            offset,
            "date,id",
        )
        totals = {}
        for line in env["account.loan.line"].search(company(env) + domain):
            bucket = totals.setdefault(
                line.currency_id.name, {"principal": 0, "interest": 0, "payment": 0}
            )
            bucket["principal"] += line.principal_amount
            bucket["interest"] += line.interests_amount
            bucket["payment"] += line.payment_amount
        result["schedule_totals"] = totals
        return result

    @tool()
    def _ai_get_debt_summary(self, company_id):
        """Outstanding principal of posted loans, grouped by currency."""
        env = scoped(self, company_id)
        totals = {}
        for loan in env["account.loan"].search(
            company(env) + [("state", "=", "posted")]
        ):
            code = loan.currency_id.name
            totals[code] = totals.get(code, 0) + loan.pending_principal_amount
        return {"principal": totals}
