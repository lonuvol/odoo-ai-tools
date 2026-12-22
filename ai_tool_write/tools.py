from odoo import models
from odoo.addons.ai_tool_audit.models import change
from odoo.addons.ai_tool_business.common import FLAG, ID, TEXT, atomic_write, tool


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "model values record_id",
        model=TEXT,
        values={"type": "object", "additionalProperties": True},
        record_id=ID,
        dry_run=FLAG,
        request_id=ID,
    )
    @atomic_write
    def _ai_write_record(
        self, company_id, model, values, record_id, dry_run=True, request_id=None
    ):
        """Preview a single authorised write operation. After approval resubmit identical parameters with dry_run=false and the returned request_id. No nested writes."""
        return change(
            self,
            "write",
            company_id,
            model,
            values,
            record_id=record_id,
            dry_run=dry_run,
            request_id=request_id,
        )
