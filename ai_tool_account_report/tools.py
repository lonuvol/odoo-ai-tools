from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    ID,
    PAGE,
    PERIOD,
    TEXT,
    choice,
    company,
    page,
    period,
    positive,
    scoped,
    sums,
    tool,
)


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "start end",
        **PERIOD,
        report=choice("trial_balance", "profit_loss", "balance_sheet", "expenses"),
    )
    def _ai_get_financial_report(self, company_id, start, end, report="trial_balance"):
        """Posted account totals. Debit positive, credit negative. Balance sheet lists cumulative accounts before year-end allocation."""
        env = scoped(self, company_id)
        domain = period(start, end) + [("parent_state", "=", "posted")]
        groups = {
            "trial_balance": [],
            "profit_loss": ["income", "expense"],
            "expenses": ["expense"],
            "balance_sheet": ["asset", "liability", "equity"],
        }[report]
        if report == "balance_sheet":
            domain = domain[1:]
        if groups:
            domain.append(("account_id.internal_group", "in", groups))
        rows = sums(
            env,
            "account.move.line",
            domain,
            ["debit", "credit", "balance"],
            ["account_id"],
        )
        return {
            "currency": env.company.currency_id.name,
            "accounts": rows,
            "net_credit": env.company.currency_id.round(
                -sum(r["balance"] for r in rows)
            ),
        }

    @tool("start end account_id", **PERIOD, account_id=ID, offset=PAGE)
    def _ai_get_general_ledger(self, company_id, start, end, account_id, offset=0):
        """Posted journal items by account in date order."""
        env = scoped(self, company_id)
        domain = period(start, end) + [
            ("parent_state", "=", "posted"),
            ("account_id", "=", positive(account_id)),
        ]
        return page(
            env,
            "account.move.line",
            "date move_id partner_id name debit credit balance",
            domain,
            offset,
            "date,id",
        )

    @tool(
        "start end previous_start previous_end",
        **PERIOD,
        previous_start=TEXT,
        previous_end=TEXT,
    )
    def _ai_compare_periods(self, company_id, start, end, previous_start, previous_end):
        """Compare profit and loss for two periods in one company."""
        now = self._ai_get_financial_report(company_id, start, end, "profit_loss")
        prior = self._ai_get_financial_report(
            company_id, previous_start, previous_end, "profit_loss"
        )
        return {
            "currency": now["currency"],
            "profit": now["net_credit"],
            "previous_profit": prior["net_credit"],
            "difference": now["net_credit"] - prior["net_credit"],
        }

    @tool("side", side=choice("receivable", "payable"), partner_id=ID)
    def _ai_get_aged_balances(self, company_id, side, partner_id=None):
        """Current open balances by maturity bucket in company currency, net of credits."""
        env = scoped(self, company_id)
        kind = {"receivable": "asset_receivable", "payable": "liability_payable"}[side]
        today = fields.Date.context_today(self)
        domain = company(env) + [
            ("parent_state", "=", "posted"),
            ("account_type", "=", kind),
            ("reconciled", "=", False),
        ]
        if partner_id:
            domain.append(("partner_id", "=", positive(partner_id)))
        buckets = dict(
            not_due=0, days_1_30=0, days_31_60=0, days_61_90=0, over_90=0, no_due_date=0
        )
        for line in env["account.move.line"].search(domain):
            key = "no_due_date"
            if line.date_maturity:
                days = (today - line.date_maturity).days
                key = next(
                    label
                    for upper, label in [
                        (0, "not_due"),
                        (30, "days_1_30"),
                        (60, "days_31_60"),
                        (90, "days_61_90"),
                        (float("inf"), "over_90"),
                    ]
                    if days <= upper
                )
            buckets[key] += line.amount_residual * (1 if side == "receivable" else -1)
        return {
            "currency": env.company.currency_id.name,
            "as_of": str(today),
            "buckets": {
                k: env.company.currency_id.round(v) for k, v in buckets.items()
            },
        }
