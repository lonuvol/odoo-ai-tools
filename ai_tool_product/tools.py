import math

from odoo import models
from odoo.addons.ai_tool_business.common import (
    FLAG,
    ID,
    NUM,
    PAGE,
    TEXT,
    atomic_write,
    page,
    positive,
    scoped,
    tool,
)
from odoo.addons.ai_tool_business.tools import lookup
from odoo.exceptions import ValidationError


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValidationError("Invalid name or reference")
    return value.strip()


def category(env, key):
    rec = env["product.category"].search([("id", "=", positive(key))], limit=1)
    if not rec:
        raise ValidationError("Unknown category")
    return rec


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(text=TEXT, offset=PAGE)
    def _ai_search_products(self, company_id, text="", offset=0):
        """Search product variants by name, internal reference or barcode."""
        env = scoped(self, company_id)
        if type(offset) != int or offset < 0:
            raise ValidationError("Invalid offset")
        domain = [("company_id", "in", [False, company_id])]
        if text:
            domain += [
                "|",
                "|",
                ("name", "ilike", text),
                ("default_code", "ilike", text),
                ("barcode", "=", text),
            ]
        return {
            "products": env["product.product"].search_read(
                domain,
                [
                    "name",
                    "default_code",
                    "barcode",
                    "categ_id",
                    "uom_id",
                    "type",
                    "company_id",
                ],
                offset=offset,
                limit=50,
                order="id",
            )
        }

    @tool(
        "name reference",
        name=TEXT,
        reference=TEXT,
        category_id=ID,
        barcode=TEXT,
        price=NUM,
    )
    @atomic_write
    def _ai_create_product(
        self, company_id, name, reference, category_id=None, barcode=None, price=0
    ):
        """Create a company-specific storable product. List price is in company currency."""
        env = scoped(self, company_id)
        products = env["product.product"].with_context(active_test=False)
        if products.search_count([("default_code", "=", label(reference))]):
            raise ValidationError("Reference already exists")
        if type(price) not in (int, float) or not math.isfinite(price) or price < 0:
            raise ValidationError("Invalid price")
        vals = dict(
            name=label(name),
            company_id=company_id,
            default_code=label(reference),
            detailed_type="product",
            list_price=price,
        )
        if category_id is not None:
            vals["categ_id"] = category(env, category_id).id
        if barcode is not None:
            vals["barcode"] = label(barcode)
        return {"id": products.create(vals).id}

    @tool("product_id", product_id=ID, name=TEXT, barcode=TEXT, price=NUM)
    @atomic_write
    def _ai_update_product(
        self, company_id, product_id, name=None, barcode=None, price=None
    ):
        """Change name, barcode or list price on a non-shared single-variant product."""
        env = scoped(self, company_id)
        p = lookup(env, "product.product", product_id)
        if (
            p.company_id != env.company
            or p.product_tmpl_id.product_variant_count != 1
            or ("company_ids" in p._fields and len(p.company_ids) != 1)
        ):
            raise ValidationError("Review shared or multi-variant products in Odoo")
        vals = {}
        if name is not None:
            vals["name"] = label(name)
        if barcode is not None:
            vals["barcode"] = label(barcode)
        if price is not None:
            if type(price) not in (int, float) or not math.isfinite(price) or price < 0:
                raise ValidationError("Invalid price")
            vals["list_price"] = price
        if not vals:
            raise ValidationError("No changes")
        p.write(vals)
        return {"id": p.id}

    @tool("product_id", product_id=ID)
    def _ai_get_product_margin(self, company_id, product_id):
        """Current cost and theoretical margin at list price per stock unit, excluding discounts."""
        env = scoped(self, company_id)
        p = lookup(env, "product.product", product_id)
        cost = p.read(["standard_price"])[0]["standard_price"]
        return {
            "currency": env.company.currency_id.name,
            "cost": cost,
            "price": p.lst_price,
            "margin": p.lst_price - cost,
            "percent": 100 * (p.lst_price - cost) / p.lst_price
            if p.lst_price
            else None,
        }

    @tool("product_id", product_id=ID, offset=PAGE)
    def _ai_get_product_history(self, company_id, product_id, offset=0):
        """Purchase and sale order lines with prices in order currencies when those apps are installed."""
        env = scoped(self, company_id)
        lookup(env, "product.product", product_id)
        result = {}
        for model, qty in [
            ("purchase.order.line", "product_qty"),
            ("sale.order.line", "product_uom_qty"),
        ]:
            if model in env and env[model].check_access_rights(
                "read", raise_exception=False
            ):
                result[model] = page(
                    env,
                    model,
                    "order_id currency_id price_unit product_uom " + qty,
                    [
                        ("product_id", "=", product_id),
                        ("state", "not in", ["draft", "sent", "cancel"]),
                    ],
                    offset,
                    "id desc",
                )
        return result

    @tool(offset=PAGE)
    def _ai_list_product_categories(self, company_id, offset=0):
        """List shared product categories."""
        if type(offset) != int or offset < 0:
            raise ValidationError("Invalid offset")
        return {
            "categories": scoped(self, company_id)["product.category"].search_read(
                [], ["complete_name", "parent_id"], limit=50, offset=offset
            )
        }

    @tool("name confirm", name=TEXT, parent_id=ID, confirm=FLAG)
    @atomic_write
    def _ai_create_product_category(self, company_id, name, confirm, parent_id=None):
        """Create a shared category after explicit approval. Review valuation settings in Odoo."""
        env = scoped(self, company_id)
        parent = category(env, parent_id).id if parent_id else False
        obj = env["product.category"]
        if confirm is not True or obj.search_count(
            [("name", "=", label(name)), ("parent_id", "=", parent)]
        ):
            raise ValidationError("Confirmation required or duplicate category")
        return {"id": obj.create({"name": label(name), "parent_id": parent}).id}
