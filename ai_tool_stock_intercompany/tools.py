from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    PAGE,
    TEXT,
    atomic_write,
    company,
    page,
    scoped,
    tool,
)
from odoo.addons.ai_tool_stock.tools import stock_product
from odoo.addons.ai_tool_stock_picking.tools import LINES, draft
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "other_company_id warehouse_id lines reference",
        other_company_id=ID,
        warehouse_id=ID,
        lines=LINES,
        reference=TEXT,
    )
    @atomic_write
    def _ai_prepare_intercompany_transfer(
        self, company_id, other_company_id, warehouse_id, lines, reference
    ):
        """Draft a delivery to another allowed company. OCA manages counterparts on validation."""
        src = scoped(self, company_id)
        dst = scoped(self, other_company_id)
        if company_id == other_company_id:
            raise ValidationError("Choose different companies")
        for line in lines:
            stock_product(dst, line["product_id"])
        return draft(
            src, warehouse_id, "delivery", lines, reference, dst.company.partner_id.id
        )

    @tool("other_company_id", other_company_id=ID, offset=PAGE)
    def _ai_get_stock_counterparts(self, company_id, other_company_id, offset=0):
        """Compare completed intercompany deliveries with visible OCA counterpart receipts."""
        src = scoped(self, company_id)
        dst = scoped(self, other_company_id)
        if company_id == other_company_id:
            raise ValidationError("Choose different companies")
        result = page(
            src,
            "stock.picking",
            "name date_done origin",
            [
                ("partner_id", "=", dst.company.partner_id.id),
                ("state", "=", "done"),
                ("picking_type_id.code", "=", "outgoing"),
            ],
            offset,
        )
        for row in result["records"]:
            linked = dst["stock.picking"].search(
                company(dst)
                + [
                    ("counterpart_of_picking_id", "=", row["id"]),
                    ("state", "!=", "cancel"),
                ]
            )
            row["counterparts"] = linked.read(["name", "state"])
            row["missing"] = not linked
        return result

    @tool("product_id", product_id=ID)
    def _ai_compare_warehouse_stock(self, company_id, product_id):
        """Compare a shared product across warehouses of all allowed companies."""
        env = scoped(self, company_id)
        stock_product(env, product_id)
        result = []
        for cid in env.user.company_ids.ids:
            other = scoped(self, cid)
            if not other["product.product"].search_count(
                [("id", "=", product_id), ("company_id", "in", [False, cid])]
            ):
                continue
            for wh in other["stock.warehouse"].search(company(other)):
                result.append(
                    dict(
                        company_id=cid,
                        warehouse_id=wh.id,
                        name=wh.name,
                        **self._ai_get_stock_available(
                            cid, product_id, warehouse_id=wh.id
                        ),
                    )
                )
        return {"warehouses": result}
