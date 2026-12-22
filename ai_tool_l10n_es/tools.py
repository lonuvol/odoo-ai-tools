from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    PAGE,
    PERIOD,
    choice,
    page,
    period,
    positive,
    scoped,
    sums,
    tool,
)
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "form year",
        form=choice("111", "190", "303", "347", "349", "390"),
        year=ID,
        offset=PAGE,
    )
    def _ai_get_aeat_reports(self, company_id, form, year, offset=0):
        """Review existing Spanish returns and recorded errors. No filing or recalculation."""
        env = scoped(self, company_id)
        model = "l10n.es.aeat.mod%s.report" % form
        if form not in ("111", "190", "303", "347", "349", "390") or model not in env:
            raise ValidationError("Install the corresponding AEAT module")
        cols = "name year period_type date_start date_end state error_count"
        if form == "347":
            cols += " total_amount total_partner_records"
        return page(env, model, cols, [("year", "=", positive(year))], offset)

    @tool("start end", **PERIOD)
    def _ai_get_vat_summary(self, company_id, start, end):
        """Posted tax lines by tax, including withholdings. Signed accounting amounts, not a tax return."""
        env = scoped(self, company_id)
        domain = period(start, end) + [
            ("parent_state", "=", "posted"),
            ("tax_line_id", "!=", False),
        ]
        return {
            "currency": env.company.currency_id.name,
            "taxes": sums(
                env, "account.move.line", domain, ["balance"], ["tax_line_id"]
            ),
        }

    @tool("start end", **PERIOD, offset=PAGE)
    def _ai_get_vat_book(self, company_id, start, end, offset=0):
        """Invoice tax journal lines by accounting date, including credit notes."""
        env = scoped(self, company_id)
        return page(
            env,
            "account.move.line",
            "date move_id partner_id tax_line_id tax_base_amount balance",
            period(start, end)
            + [
                ("parent_state", "=", "posted"),
                ("tax_line_id", "!=", False),
                (
                    "move_id.move_type",
                    "in",
                    ["in_invoice", "out_invoice", "in_refund", "out_refund"],
                ),
            ],
            offset,
            "date,id",
        )

    @tool(offset=PAGE)
    def _ai_get_intrastat_summary(self, company_id, offset=0):
        """Inspect existing Intrastat declarations if the optional module is installed."""
        env = scoped(self, company_id)
        if "intrastat.product.declaration" not in env:
            raise ValidationError("Intrastat is not installed")
        return page(
            env,
            "intrastat.product.declaration",
            "year_month declaration_type state total_amount currency_id",
            offset=offset,
        )

    @tool("year", year=ID, offset=PAGE)
    def _ai_get_347_partner_summary(self, company_id, year, offset=0):
        """Partner amounts and validation flags from existing Spanish 347 declarations."""
        env = scoped(self, company_id)
        model = "l10n.es.aeat.mod347.partner_record"
        if model not in env or type(offset) is not int or offset < 0:
            raise ValidationError("Check module 347 and page offset")
        rows = env[model].search_read(
            [
                ("report_id.company_id", "=", company_id),
                ("report_id.year", "=", positive(year)),
            ],
            [
                "report_id",
                "partner_id",
                "operation_key",
                "amount",
                "first_quarter",
                "second_quarter",
                "third_quarter",
                "fourth_quarter",
                "check_ok",
            ],
            offset=offset,
            limit=51,
            order="id",
        )
        return {
            "records": rows[:50],
            "next_offset": offset + 50 if len(rows) > 50 else None,
        }
