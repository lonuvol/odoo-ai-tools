import math
from datetime import timedelta

from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    PAGE,
    PERIOD,
    TEXT,
    atomic_write,
    company,
    page,
    period,
    positive,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.exceptions import ValidationError
from odoo.tools.float_utils import float_round


def require_confirmation(confirm):
    if confirm is not True:
        raise ValidationError("Explicit confirmation required")


def quantity(value, product, zero=False):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or value < 0
        or (not zero and value == 0)
    ):
        raise ValidationError("Invalid quantity")
    if (
        abs(float_round(value, precision_rounding=product.uom_id.rounding) - value)
        > 1e-8
    ):
        raise ValidationError("Quantity does not respect the stock unit rounding")
    return value


def internal(env, key):
    loc = lookup(env, "stock.location", key)
    if loc.usage != "internal" or loc.company_id != env.company or loc.scrap_location:
        raise ValidationError("Select an internal location in this company")
    return loc


def stock_product(env, key):
    p = lookup(env, "product.product", key)
    if p.type != "product":
        raise ValidationError("Select a storable product")
    return p


def dates(start, end, field="date"):
    period(start, end)
    return [
        (field, ">=", start + " 00:00:00"),
        (field, "<", fields.Date.to_date(end) + timedelta(days=1)),
    ]


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(offset=PAGE)
    def _ai_list_warehouses(self, company_id, offset=0):
        """Warehouses, stock locations and operation type IDs."""
        return page(
            scoped(self, company_id),
            "stock.warehouse",
            "name code view_location_id lot_stock_id in_type_id out_type_id int_type_id",
            offset=offset,
        )

    @tool(offset=PAGE)
    def _ai_list_locations(self, company_id, offset=0):
        """List warehouse and internal locations."""
        return page(
            scoped(self, company_id),
            "stock.location",
            "complete_name location_id usage barcode",
            [("usage", "in", ["internal", "view"])],
            offset,
        )

    @tool("name code confirm", name=TEXT, code=TEXT, confirm=FLAG)
    @atomic_write
    def _ai_create_warehouse(self, company_id, name, code, confirm):
        """Create a warehouse and its standard routes immediately after approval."""
        require_confirmation(confirm)
        env = scoped(self, company_id)
        obj = env["stock.warehouse"]
        if (
            not name.strip()
            or not 1 <= len(code.strip()) <= 5
            or obj.with_context(active_test=False).search_count(
                company(env)
                + [
                    "|",
                    ("code", "=ilike", code.strip()),
                    ("name", "=ilike", name.strip()),
                ]
            )
        ):
            raise ValidationError("Invalid or duplicate warehouse name/code")
        wh = obj.create(
            dict(company_id=company_id, name=name.strip(), code=code.strip().upper())
        )
        return {"id": wh.id, "stock_location_id": wh.lot_stock_id.id}

    @tool("name parent_id confirm", name=TEXT, parent_id=ID, confirm=FLAG)
    @atomic_write
    def _ai_create_location(self, company_id, name, parent_id, confirm):
        """Create an internal location under a company warehouse or internal location."""
        require_confirmation(confirm)
        env = scoped(self, company_id)
        parent = lookup(env, "stock.location", parent_id)
        obj = env["stock.location"]
        if (
            parent.company_id != env.company
            or parent.usage not in ("view", "internal")
            or not name.strip()
            or obj.search_count(
                [("location_id", "=", parent.id), ("name", "=", name.strip())]
            )
        ):
            raise ValidationError("Invalid parent or duplicate location")
        return {
            "id": obj.create(
                dict(
                    company_id=company_id,
                    name=name.strip(),
                    location_id=parent.id,
                    usage="internal",
                )
            ).id
        }

    @tool(product_id=ID, location_id=ID, negative_only=FLAG, offset=PAGE)
    def _ai_get_stock_by_location(
        self,
        company_id,
        product_id=None,
        location_id=None,
        negative_only=False,
        offset=0,
    ):
        """On-hand, reserved and free stock by quant. Optional negative on-hand filter."""
        env = scoped(self, company_id)
        domain = [("location_id.usage", "=", "internal")]
        if product_id:
            domain.append(("product_id", "=", positive(product_id)))
        if location_id:
            domain.append(("location_id", "child_of", internal(env, location_id).id))
        if negative_only:
            domain.append(("quantity", "<", 0))
        return page(
            env,
            "stock.quant",
            "product_id location_id product_uom_id lot_id package_id owner_id quantity reserved_quantity available_quantity",
            domain,
            offset,
        )

    @tool("product_id", product_id=ID, warehouse_id=ID, location_id=ID, at_date=TEXT)
    def _ai_get_stock_available(
        self, company_id, product_id, warehouse_id=None, location_id=None, at_date=None
    ):
        """Current availability and forecast or historical on-hand at UTC day end."""
        env = scoped(self, company_id)
        p = stock_product(env, product_id)
        if warehouse_id and location_id:
            raise ValidationError("Choose one scope")
        if warehouse_id:
            p = p.with_context(
                warehouse=lookup(env, "stock.warehouse", warehouse_id).id
            )
        if location_id:
            p = p.with_context(location=internal(env, location_id).id)
        if at_date:
            day = fields.Date.to_date(at_date)
            if day > fields.Date.today():
                raise ValidationError("Use forecast for future stock")
            p = p.with_context(to_date=str(day) + " 23:59:59")
            return {
                "on_hand": p.qty_available,
                "unit": p.uom_id.name,
                "at_date": str(day),
            }
        return {
            "on_hand": p.qty_available,
            "free": p.free_qty,
            "forecast": p.virtual_available,
            "incoming": p.incoming_qty,
            "outgoing": p.outgoing_qty,
            "unit": p.uom_id.name,
        }

    @tool("start end", **PERIOD, product_id=ID, inventory_only=FLAG, offset=PAGE)
    def _ai_get_stock_history(
        self, company_id, start, end, product_id=None, inventory_only=False, offset=0
    ):
        """Completed movements by UTC date, optionally only inventory adjustments."""
        env = scoped(self, company_id)
        domain = dates(start, end) + [("state", "=", "done")]
        if product_id:
            domain.append(("product_id", "=", positive(product_id)))
        if inventory_only:
            domain.append(("is_inventory", "=", True))
        return page(
            env,
            "stock.move",
            "date reference product_id product_qty location_id location_dest_id picking_id is_inventory",
            domain,
            offset,
            "date desc,id desc",
        )
