from datetime import timedelta

from odoo import fields, models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    PAGE,
    PERIOD,
    TEXT,
    company,
    page,
    positive,
    scoped,
    sums,
    tool,
)
from odoo.addons.ai_tool_stock.tools import (
    dates,
)
from odoo.exceptions import ValidationError


def layers(env, at_date=None, product_id=None):
    domain = company(env)
    if at_date:
        day = fields.Date.to_date(at_date)
        if day > fields.Date.today():
            raise ValidationError("Future valuation unavailable")
        domain.append(("create_date", "<", day + timedelta(days=1)))
    if product_id:
        domain.append(("product_id", "=", positive(product_id)))
    return env["stock.valuation.layer"].read_group(
        domain, ["product_id", "value:sum", "quantity:sum"], ["product_id"], lazy=False
    )


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(product_id=ID, at_date=TEXT, by_category=FLAG, offset=PAGE)
    def _ai_get_stock_valuation(
        self, company_id, product_id=None, at_date=None, by_category=False, offset=0
    ):
        """Sum valuation layers through UTC day end. Current categories. Unit value is value divided by quantity, not a costing method."""
        env = scoped(self, company_id)
        if type(offset) != int or offset < 0:
            raise ValidationError("Invalid offset")
        groups = {}
        for row in layers(env, at_date, product_id):
            prod = env["product.product"].browse(row["product_id"][0])
            rec = prod.categ_id if by_category else prod
            item = groups.setdefault(
                rec.id, dict(id=rec.id, name=rec.display_name, value=0)
            )
            item["value"] += row["value"]
            if not by_category:
                item.update(
                    quantity=row["quantity"],
                    unit=prod.uom_id.name,
                    unit_value=row["value"] / row["quantity"]
                    if row["quantity"]
                    else None,
                )
        records = sorted(groups.values(), key=lambda i: i["id"])
        return {
            "currency": env.company.currency_id.name,
            "value": env.company.currency_id.round(sum(i["value"] for i in records)),
            "records": records[offset : offset + 50],
            "count": len(records),
        }

    @tool("product_id", product_id=ID, offset=PAGE)
    def _ai_get_valuation_layers(self, company_id, product_id, offset=0):
        """Layer history with accounting entry, original and remaining quantity and value."""
        return page(
            scoped(self, company_id),
            "stock.valuation.layer",
            "create_date product_id quantity unit_cost value remaining_qty remaining_value currency_id stock_move_id account_move_id",
            [("product_id", "=", positive(product_id))],
            offset,
            "create_date desc,id desc",
        )

    @tool()
    def _ai_get_stock_accounting_discrepancies(self, company_id):
        """Compare real-time category layers to posted account balances using current account mappings. Investigate differences before acting."""
        env = scoped(self, company_id)
        totals = {}
        for c in env["product.category"].search(
            [("property_valuation", "=", "real_time")]
        ):
            if c.property_stock_valuation_account_id:
                totals[c.property_stock_valuation_account_id.id] = 0
        for row in layers(env):
            c = env["product.product"].browse(row["product_id"][0]).categ_id
            if (
                c.property_valuation == "real_time"
                and c.property_stock_valuation_account_id
            ):
                key = c.property_stock_valuation_account_id.id
                totals[key] = totals.get(key, 0) + row["value"]
        gl = sums(
            env,
            "account.move.line",
            [("parent_state", "=", "posted"), ("account_id", "in", list(totals))],
            ["balance"],
            ["account_id"],
        )
        balances = {r["account_id"][0]: r["balance"] for r in gl}
        return {
            "currency": env.company.currency_id.name,
            "accounts": [
                dict(
                    account_id=k,
                    valuation=v,
                    ledger=balances.get(k, 0),
                    difference=env.company.currency_id.round(v - balances.get(k, 0)),
                )
                for k, v in totals.items()
            ],
        }

    @tool("start end", **PERIOD, product_id=ID, dead_only=FLAG, offset=PAGE)
    def _ai_get_stock_rotation(
        self, company_id, start, end, product_id=None, dead_only=False, offset=0
    ):
        """Customer deliveries divided by mean opening and closing units. Dead stock has positive closing stock and no completed movements in the interval."""
        env = scoped(self, company_id)
        if (
            type(offset) != int
            or offset < 0
            or fields.Date.to_date(end) > fields.Date.today()
        ):
            raise ValidationError("Check date and page")
        domain = dates(start, end) + company(env) + [("state", "=", "done")]
        products = [("type", "=", "product"), ("company_id", "in", [False, company_id])]
        if product_id:
            products.append(("id", "=", positive(product_id)))
        batch = env["product.product"].search(
            products, offset=offset, limit=51, order="id"
        )
        rows = []
        for p in batch[:50]:
            opening = p.with_context(
                to_date=str(fields.Date.to_date(start) - timedelta(days=1))
                + " 23:59:59"
            ).qty_available
            closing = p.with_context(to_date=end + " 23:59:59").qty_available
            moves = env["stock.move"].search(domain + [("product_id", "=", p.id)])
            delivered = sum(
                m.product_qty
                for m in moves
                if m.location_id.usage == "internal"
                and m.location_dest_id.usage == "customer"
            )
            dead = not moves and closing > 0
            if not dead_only or dead:
                rows.append(
                    dict(
                        product_id=p.id,
                        name=p.display_name,
                        opening=opening,
                        closing=closing,
                        delivered=delivered,
                        rotation=2 * delivered / (opening + closing)
                        if opening + closing > 0
                        else None,
                        dead=dead,
                    )
                )
        return {
            "records": rows,
            "next_offset": offset + 50 if len(batch) > 50 else None,
        }
