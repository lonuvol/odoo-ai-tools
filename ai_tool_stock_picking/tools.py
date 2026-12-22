from odoo import Command, models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    NUM,
    PAGE,
    TEXT,
    atomic_write,
    choice,
    company,
    page,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.addons.ai_tool_stock.tools import (
    internal,
    quantity,
    require_confirmation,
    stock_product,
)
from odoo.exceptions import ValidationError

LINES = {
    "type": "array",
    "minItems": 1,
    "maxItems": 100,
    "items": {
        "type": "object",
        "properties": {"product_id": ID, "quantity": NUM},
        "required": ["product_id", "quantity"],
        "additionalProperties": False,
    },
}


def draft(
    env,
    warehouse_id,
    kind,
    lines,
    reference,
    partner_id=None,
    source_id=None,
    destination_id=None,
):
    wh = lookup(env, "stock.warehouse", warehouse_id)
    pt = {
        "internal": wh.int_type_id,
        "receipt": wh.in_type_id,
        "delivery": wh.out_type_id,
    }[kind]
    if (
        not pt
        or not reference.strip()
        or not isinstance(lines, list)
        or not 1 <= len(lines) <= 100
    ):
        raise ValidationError("Select operation, lines and a unique reference")
    obj = env["stock.picking"]
    if obj.search_count(
        company(env) + [("origin", "=", reference.strip()), ("state", "!=", "cancel")]
    ):
        raise ValidationError("Existing reference")
    partner = lookup(env, "res.partner", partner_id) if partner_id else None
    if kind == "internal":
        src = internal(env, source_id)
        dst = internal(env, destination_id)
        if src == dst or src.warehouse_id != wh or partner:
            raise ValidationError("Invalid internal locations")
    else:
        if not partner or source_id or destination_id:
            raise ValidationError("Use a partner and warehouse defaults")
        src = pt.default_location_src_id
        dst = pt.default_location_dest_id
        if kind == "receipt":
            src = src or partner.property_stock_supplier
        else:
            dst = dst or partner.property_stock_customer
        if not src or not dst:
            raise ValidationError("Configure operation locations")
    moves = []
    for item in lines:
        if not isinstance(item, dict) or set(item) != {"product_id", "quantity"}:
            raise ValidationError("Invalid movement line")
        p = stock_product(env, item["product_id"])
        moves.append(
            Command.create(
                dict(
                    name=p.display_name,
                    product_id=p.id,
                    product_uom=p.uom_id.id,
                    product_uom_qty=quantity(item["quantity"], p),
                    location_id=src.id,
                    location_dest_id=dst.id,
                    company_id=env.company.id,
                )
            )
        )
    rec = obj.create(
        dict(
            picking_type_id=pt.id,
            origin=reference.strip(),
            partner_id=partner.id if partner else False,
            location_id=src.id,
            location_dest_id=dst.id,
            move_ids=moves,
        )
    )
    if rec.state != "draft" or rec.company_id != env.company:
        raise ValidationError("Expected a draft")
    return {"id": rec.id, "name": rec.name, "state": rec.state}


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "warehouse_id operation lines reference",
        warehouse_id=ID,
        operation=choice("receipt", "delivery", "internal"),
        lines=LINES,
        reference=TEXT,
        partner_id=ID,
        source_id=ID,
        destination_id=ID,
    )
    @atomic_write
    def _ai_create_stock_picking(
        self,
        company_id,
        warehouse_id,
        operation,
        lines,
        reference,
        partner_id=None,
        source_id=None,
        destination_id=None,
    ):
        """Draft a receipt or delivery with partner, or an internal transfer with two internal locations. Stock units only."""
        return draft(
            scoped(self, company_id),
            warehouse_id,
            operation,
            lines,
            reference,
            partner_id,
            source_id,
            destination_id,
        )

    @tool(offset=PAGE)
    def _ai_list_pending_transfers(self, company_id, offset=0):
        """List open receipts, deliveries and internal transfers."""
        return page(
            scoped(self, company_id),
            "stock.picking",
            "name state scheduled_date origin picking_type_id location_id location_dest_id partner_id",
            [("state", "not in", ["done", "cancel"])],
            offset,
            "scheduled_date,id",
        )

    @tool("picking_id", picking_id=ID)
    def _ai_get_picking_details(self, company_id, picking_id):
        """Review picking, quantities, units and locations before validation."""
        p = lookup(scoped(self, company_id), "stock.picking", picking_id)
        return {
            "name": p.name,
            "state": p.state,
            "origin": p.origin,
            "partner_id": p.partner_id.id,
            "moves": p.move_ids.read(
                [
                    "product_id",
                    "product_uom",
                    "product_uom_qty",
                    "quantity_done",
                    "location_id",
                    "location_dest_id",
                ]
            ),
        }

    @tool(
        "picking_id expected_name confirm",
        picking_id=ID,
        expected_name=TEXT,
        confirm=FLAG,
    )
    @atomic_write
    def _ai_validate_picking(self, company_id, picking_id, expected_name, confirm):
        """Execute all quantities after explicit approval. Stock, accounting and OCA counterpart operations may follow. Complex operations require Odoo."""
        require_confirmation(confirm)
        env = scoped(self, company_id)
        p = lookup(env, "stock.picking", picking_id)
        if p.name != expected_name or p.state in ("cancel", "done") or not p.move_ids:
            raise ValidationError("Check name and state")
        if p.state == "draft":
            p.action_confirm()
        p.action_assign()
        if p.state != "assigned":
            raise ValidationError("Not fully available")
        for move in p.move_ids:
            if (
                move.product_id.tracking != "none"
                or move.state != "assigned"
                or move.quantity_done not in (0, move.product_uom_qty)
            ):
                raise ValidationError("Review tracked or partial movements in Odoo")
            if not move.quantity_done:
                move.quantity_done = move.product_uom_qty
        p.button_validate()
        if p.state != "done":
            raise ValidationError("Complete the wizard in Odoo")
        return {"id": p.id, "state": p.state}

    @tool("picking_id confirm", picking_id=ID, confirm=FLAG)
    @atomic_write
    def _ai_create_return(self, company_id, picking_id, confirm):
        """Prepare a full return for the remaining quantities. May reserve stock. Does not validate the return."""
        require_confirmation(confirm)
        env = scoped(self, company_id)
        p = lookup(env, "stock.picking", picking_id)
        if p.state != "done" or p.move_ids.move_dest_ids.filtered(
            lambda m: m.origin_returned_move_id and m.state not in ("cancel", "done")
        ):
            raise ValidationError(
                "Expected a completed transfer with no pending return"
            )
        wizard = (
            env["stock.return.picking"]
            .with_context(active_id=p.id, active_ids=p.ids, active_model=p._name)
            .create({"picking_id": p.id})
        )
        wizard._onchange_picking_id()
        if not any(l.quantity > 0 for l in wizard.product_return_moves):
            raise ValidationError("Nothing to return")
        action = wizard.create_returns()
        return {"id": action["res_id"]}

    @tool(
        "product_id location_id units confirm",
        product_id=ID,
        location_id=ID,
        units=NUM,
        confirm=FLAG,
        execute=FLAG,
    )
    @atomic_write
    def _ai_create_scrap(
        self, company_id, product_id, location_id, units, confirm, execute=False
    ):
        """Prepare scrap for untracked goods. execute=true posts an approved loss immediately."""
        require_confirmation(confirm)
        env = scoped(self, company_id)
        p = stock_product(env, product_id)
        loc = internal(env, location_id)
        if p.tracking != "none" or env["stock.quant"]._get_available_quantity(
            p, loc, strict=True
        ) < quantity(units, p):
            raise ValidationError("Check free stock and tracking")
        scrap = env["stock.scrap"].create(
            dict(
                company_id=company_id,
                product_id=p.id,
                location_id=loc.id,
                product_uom_id=p.uom_id.id,
                scrap_qty=units,
            )
        )
        if execute is True:
            scrap.action_validate()
            if scrap.state != "done":
                raise ValidationError("Review in Odoo")
        return {"id": scrap.id, "state": scrap.state}
