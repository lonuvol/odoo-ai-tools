import math

from odoo import models
from odoo.addons.ai_tool_business.common import (
    ID,
    NUM,
    scoped,
    tool,
)
from odoo.addons.ai_tool_stock.tools import (
    stock_product,
)
from odoo.exceptions import ValidationError


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool("product_id", product_id=ID, units=NUM, location_id=ID)
    def _ai_get_stock_packaging(
        self, company_id, product_id, units=None, location_id=None
    ):
        """Convert stock units to full packages and secondary units. Includes unit weight, volume and returnable deposit products."""
        env = scoped(self, company_id)
        p = stock_product(env, product_id)
        if units is None:
            units = self._ai_get_stock_available(
                company_id, product_id, location_id=location_id
            )["on_hand"]
        if type(units) not in (int, float) or not math.isfinite(units):
            raise ValidationError("Invalid units")
        packages = []
        for pack in p.packaging_ids.filtered(
            lambda r: not r.company_id or r.company_id == env.company
        ):
            if pack.qty <= 0:
                continue
            n = math.trunc(units / pack.qty)
            packages.append(
                dict(
                    id=pack.id,
                    name=pack.name,
                    capacity=pack.qty,
                    full_packages=n,
                    loose_units=units - n * pack.qty,
                    deposit_product_id=pack.package_type_id.container_deposit_product_id.id,
                )
            )
        secondary = [
            dict(
                name=u.name,
                unit_id=u.id,
                factor=u.factor,
                quantity=units / u.factor
                if u.dependency_type == "dependent" and u.factor
                else None,
            )
            for u in p.secondary_uom_ids
            if not u.product_id or u.product_id == p
        ]
        return dict(
            product_id=p.id,
            units=units,
            unit=p.uom_id.name,
            weight=p.weight * units,
            volume=p.volume * units,
            packaging=packages,
            secondary=secondary,
        )
