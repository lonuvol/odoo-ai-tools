from odoo import models
from odoo.addons.ai_tool_audit.models import change
from odoo.addons.ai_tool_business.common import FLAG, ID, TEXT, atomic_write, tool


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "model values",
        model=TEXT,
        values={"type": "object", "additionalProperties": True},
        dry_run=FLAG,
        request_id=ID,
    )
    @atomic_write
    def _ai_create_record(
        self, company_id, model, values, dry_run=True, request_id=None
    ):
        """Preview a single authorised create operation. After approval resubmit identical parameters with dry_run=false and the returned request_id. No nested writes."""
        return change(
            self,
            "create",
            company_id,
            model,
            values,
            dry_run=dry_run,
            request_id=request_id,
        )
