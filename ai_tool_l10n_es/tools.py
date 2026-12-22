from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    PAGE,
    positive,
    scoped,
    tool,
)
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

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
