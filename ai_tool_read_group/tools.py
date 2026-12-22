import json
from decimal import Decimal

from odoo import models
from odoo.addons.ai_tool_business.common import ID, PAGE, TEXT, choice, scoped, tool
from odoo.addons.ai_tool_read_multicompany.tools import (
    FILTERS,
    STRINGS,
    bounds,
    domain_for,
)
from odoo.addons.ai_tool_security.models import access
from odoo.exceptions import AccessError, ValidationError


COMPUTED_LIMIT = 5000


def computed_sum(obj, filters, measure, key, offset, limit):
    """Sum readable numeric values without truncating the source records."""
    records = obj.search(filters, order="id", limit=COMPUTED_LIMIT + 1)
    if len(records) > COMPUTED_LIMIT:
        raise ValidationError("Over 5000 computed rows. Narrow the domain.")
    totals = {}
    for row in records.read([measure, key], load=None):
        value = row[key]
        totals[value] = totals.get(value, Decimal(0)) + Decimal(str(row[measure] or 0))
    groups = sorted(totals)
    return {
        "groups": [
            {"by": {key: k}, "value": float(totals[k])}
            for k in groups[offset : offset + limit]
        ],
        "next_offset": offset + limit if len(groups) > offset + limit else None,
    }


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(
        "model operation",
        model=TEXT,
        operation=choice("count", "sum", "avg", "min", "max"),
        measure=TEXT,
        group_by=STRINGS,
        domain=FILTERS,
        offset=PAGE,
        limit=ID,
    )
    def _ai_read_group(
        self,
        company_id,
        model,
        operation,
        measure=None,
        group_by=None,
        domain=None,
        offset=0,
        limit=50,
    ):
        """Aggregate stored fields or sum computed amounts by currency for up to 5000 rows. Group by up to three fields, using date:month or date:year for dates. Keep currencies and units separate."""
        env = scoped(self, company_id)
        obj, policy, allowed = access(env, model, "group")
        bounds(limit, offset)
        filters = domain_for(obj, policy, allowed, domain)
        keys = [] if group_by is None else group_by
        if not isinstance(keys, list) or len(keys) > 3:
            raise ValidationError("Up to three grouping fields")
        # Currency may be a non-stored related field, as on loan instalments.
        if (
            operation == "sum"
            and len(keys) == 1
            and keys[0] in allowed
            and measure in allowed
            and measure != "id"
            and measure != keys[0]
        ):
            currency = obj._fields[keys[0]]
            amount = obj._fields[measure]
            if (
                currency.type == "many2one"
                and currency.comodel_name == "res.currency"
                and amount.type in ("float", "monetary", "integer")
                and (not currency.store or not amount.store)
            ):
                return computed_sum(obj, filters, measure, keys[0], offset, limit)
        columns = []
        for key in keys:
            name, sep, interval = key.partition(":")
            if name not in allowed or name in columns or name == "id":
                raise AccessError("Group not available")
            field = obj._fields[name]
            if not field.store or field.group_expand:
                raise ValidationError("Select stored fields without group expansion")
            if field.type in ("date", "datetime"):
                if interval not in ("day", "week", "month", "quarter", "year"):
                    raise ValidationError("Specify a date interval")
            elif sep or field.type not in (
                "integer",
                "char",
                "selection",
                "boolean",
                "many2one",
            ):
                raise ValidationError("Unsupported grouping")
            columns.append(name)
        if operation == "count":
            if measure:
                raise ValidationError("Count uses records, omit measure")
            if not keys:
                if offset:
                    return {"groups": [], "next_offset": None}
                return {
                    "groups": [{"value": obj.search_count(filters)}],
                    "next_offset": None,
                }
        else:
            if (
                operation not in ("sum", "avg", "min", "max")
                or measure not in allowed
                or measure in columns
                or measure == "id"
            ):
                raise AccessError("Invalid aggregate")
            field = obj._fields[measure]
            if not field.store or field.type not in ("integer", "float", "monetary"):
                raise ValidationError("Select a stored numeric field")
            columns.append(measure + ":" + operation)
        rows = obj.read_group(
            filters, columns, keys, lazy=False, limit=limit + 1, offset=offset
        )
        result = []
        for row in rows[:limit]:
            item = {}
            for key in keys:
                value = row[key]
                item[key] = value[0] if isinstance(value, tuple) else value
            result.append(
                {
                    "by": item,
                    "value": row["__count"] if operation == "count" else row[measure],
                }
            )
        return {
            "groups": json.loads(json.dumps(result, default=str)),
            "next_offset": offset + limit if len(rows) > limit else None,
        }
