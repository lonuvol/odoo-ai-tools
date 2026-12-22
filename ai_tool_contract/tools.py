from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    ID,
    NUM,
    PAGE,
    PERIOD,
    TEXT,
    atomic_write,
    choice,
    page,
    period,
    positive,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(offset=PAGE, partner_id=ID)
    def _ai_list_contracts(self, company_id, offset=0, partner_id=None):
        """List contracts, recurrence and next invoice dates."""
        domain = [("partner_id", "=", positive(partner_id))] if partner_id else []
        return page(
            scoped(self, company_id),
            "contract.contract",
            "name contract_type partner_id date_start date_end recurring_next_date recurring_rule_type recurring_interval currency_id is_terminated",
            domain,
            offset,
        )

    @tool("start end", **PERIOD, event=choice("invoice", "expiry"), offset=PAGE)
    def _ai_get_contract_calendar(
        self, company_id, start, end, event="invoice", offset=0
    ):
        """Next invoice or expiry dates of non-terminated contracts, not all future occurrences."""
        key = {"invoice": "recurring_next_date", "expiry": "date_end"}[event]
        return page(
            scoped(self, company_id),
            "contract.contract",
            "name contract_type partner_id recurring_next_date date_end currency_id",
            period(start, end, key) + [("is_terminated", "=", False)],
            offset,
            key + ",id",
        )

    @tool("contract_id", contract_id=ID, offset=PAGE)
    def _ai_get_contract_history(self, company_id, contract_id, offset=0):
        """Invoices linked through contract lines."""
        env = scoped(self, company_id)
        contract = lookup(env, "contract.contract", contract_id)
        return page(
            env,
            "account.move",
            "name invoice_date state currency_id amount_total amount_residual",
            [("invoice_line_ids.contract_line_id.contract_id", "=", contract.id)],
            offset,
            "invoice_date desc,id",
        )

    @tool("contract_id", contract_id=ID, increase_percent=NUM)
    def _ai_simulate_contract_increase(
        self, company_id, contract_id, increase_percent=0
    ):
        """Active contract lines and monthly run rate before tax. Simulation never changes prices."""
        env = scoped(self, company_id)
        contract = lookup(env, "contract.contract", contract_id)
        if not -100 <= increase_percent <= 1000:
            raise ValidationError("Invalid percentage")
        today = fields.Date.context_today(self)
        lines = contract.contract_line_ids.filtered(
            lambda l: (
                not l.display_type
                and not l.is_canceled
                and (not l.date_start or l.date_start <= today)
                and (not l.date_end or l.date_end >= today)
            )
        )
        amount = sum(lines.mapped("monthly_recurring"))
        return {
            "currency": contract.currency_id.name,
            "type": contract.contract_type,
            "monthly": amount,
            "simulated": contract.currency_id.round(
                amount * (1 + increase_percent / 100)
            ),
        }

    @tool(
        "name partner_id start contract_type",
        name=TEXT,
        partner_id=ID,
        start=TEXT,
        contract_type=choice("sale", "purchase"),
        frequency=choice("monthly", "quarterly", "yearly"),
    )
    @atomic_write
    def _ai_create_contract(
        self, company_id, name, partner_id, start, contract_type, frequency="monthly"
    ):
        """Create an archived contract header for review. Add lines and activate manually in Odoo."""
        env = scoped(self, company_id)
        partner = lookup(env, "res.partner", partner_id)
        if (
            not name.strip()
            or contract_type not in ("sale", "purchase")
            or frequency not in ("monthly", "quarterly", "yearly")
        ):
            raise ValidationError("Invalid contract")
        contracts = env["contract.contract"].with_context(active_test=False)
        if contracts.search_count(
            [
                ("company_id", "=", company_id),
                ("partner_id", "=", partner.id),
                ("name", "=", name.strip()),
            ]
        ):
            raise ValidationError("Existing contract")
        rec = contracts.create(
            dict(
                company_id=company_id,
                partner_id=partner.id,
                name=name.strip(),
                date_start=fields.Date.to_date(start),
                contract_type=contract_type,
                recurring_rule_type=frequency,
                recurring_interval=1,
                active=False,
            )
        )
        return {"id": rec.id, "active": rec.active}
