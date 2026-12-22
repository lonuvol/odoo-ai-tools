import re
from pathlib import Path

from odoo import models
from odoo.exceptions import AccessError, ValidationError
from odoo.modules.module import get_module_path

from .common import PAGE, TEXT, scoped, tool

# Metadata only. Record access is controlled independently by model policies.
BUSINESS = (
    "product.",
    "uom.",
    "stock.",
    "sale.",
    "purchase.",
    "account.",
    "contract.",
    "crm.",
    "project.",
    "mrp.",
)
EXCLUDED = (
    "account.payment.provider",
    "account.online.",
    "account.bank.statement.import",
    "account.edi.",
    "account.journal.dashboard",
)
PRIVATE = (
    "password",
    "secret",
    "token",
    "api_key",
    "private_key",
    "credential",
    "signature",
    "certificate",
)


def discovery(tool_record, company_id, offset):
    env = scoped(tool_record, company_id)
    if not env.user.has_group("ai_tool_business.group_discovery"):
        raise AccessError("Discovery access required")
    if type(offset) != int or offset < 0:
        raise ValidationError("Invalid offset")
    return env


def visible(env, name):
    return (
        isinstance(name, str)
        and name in env
        and (
            name in ("res.partner", "res.currency", "res.country")
            or name.startswith(BUSINESS)
        )
        and not name.startswith(EXCLUDED)
        and not any(part in name for part in PRIVATE)
        and env["ir.model"]._ai_is_queryable_model(name)
        and env[name].check_access_rights("read", raise_exception=False)
    )


def schema(env, name):
    if not visible(env, name):
        raise AccessError("Business model unavailable")
    obj = env[name]
    allowed = env["ir.model"]._ai_readable_field_names(name)
    return {
        n: f
        for n, f in obj._fields.items()
        if n in allowed
        and not any(part in n.lower() for part in PRIVATE)
        and f.type not in ("binary", "reference", "many2one_reference")
        and (not f.relational or visible(env, f.comodel_name))
    }


def source(name):
    path = get_module_path(name, display_warning=False)
    if path:
        parent = Path(path).resolve().parent.name
        if re.fullmatch(r"[a-zA-Z0-9_-]+", parent):
            return parent
    return False


class AiTool(models.Model):
    _inherit = "ai.tool"

    @tool(query=TEXT, offset=PAGE)
    def _ai_list_installed_modules(self, company_id, query="", offset=0):
        """List installed modules by name, author or source folder. The folder is not proof of repository ownership."""
        env = discovery(self, company_id, offset)
        query = query.strip().casefold()
        rows = []
        # Elevate only catalogue lookups, never business data or field ACLs.
        for module in (
            env["ir.module.module"]
            .sudo()
            .search([("state", "=", "installed")], order="name")
        ):
            folder = source(module.name)
            if (
                query
                and query
                not in " ".join(
                    (module.name, module.author or "", folder or "")
                ).casefold()
            ):
                continue
            rows.append(
                {
                    "module": module.name,
                    "version": module.latest_version,
                    "author": module.author,
                    "source_folder": folder,
                }
            )
            if len(rows) > offset + 50:
                break
        return {
            "modules": rows[offset : offset + 50],
            "next_offset": offset + 50 if len(rows) > offset + 50 else None,
        }

    @tool("model", model=TEXT, offset=PAGE)
    def _ai_describe_model(self, company_id, model, offset=0):
        """Describe business fields and relations. Use get_allowed_fields to check which values the MCP profile can read."""
        env = discovery(self, company_id, offset)
        fields = schema(env, model)
        names = sorted(fields)[offset : offset + 100]
        data = (
            env["ir.model.fields"]
            .sudo()
            .search([("model", "=", model), ("name", "in", names)])
        )
        origins = {
            f.name: sorted(filter(None, (f.modules or "").split(", "))) for f in data
        }
        return {
            "model": model,
            "fields": [
                {
                    "name": n,
                    "type": fields[n].type,
                    "stored": fields[n].store,
                    "relation": fields[n].comodel_name or False,
                    "modules": origins.get(n, []),
                }
                for n in names
            ],
            "next_offset": offset + 100 if len(fields) > offset + 100 else None,
        }

    @tool("module", module=TEXT, offset=PAGE)
    def _ai_get_module_models(self, company_id, module, offset=0):
        """List visible business models and fields linked to an installed module through Odoo external IDs."""
        env = discovery(self, company_id, offset)
        if (
            not env["ir.module.module"]
            .sudo()
            .search_count([("state", "=", "installed"), ("name", "=", module)])
        ):
            raise ValidationError("Installed module required")
        data = (
            env["ir.model.data"]
            .sudo()
            .search(
                [
                    ("module", "=", module),
                    ("model", "in", ["ir.model", "ir.model.fields"]),
                ]
            )
        )
        ids = data.filtered(lambda r: r.model == "ir.model.fields").mapped("res_id")
        fields = env["ir.model.fields"].sudo().browse(ids).exists()
        models = (
            env["ir.model"]
            .sudo()
            .browse(data.filtered(lambda r: r.model == "ir.model").mapped("res_id"))
            .exists()
        )
        names = sorted(
            n
            for n in set(models.mapped("model") + fields.mapped("model"))
            if visible(env, n)
        )
        result = []
        for name in names[offset : offset + 20]:
            allowed = schema(env, name)
            columns = sorted(
                f.name for f in fields if f.model == name and f.name in allowed
            )
            if columns or name in models.mapped("model"):
                result.append({"model": name, "fields": columns})
        return {
            "models": result,
            "next_offset": offset + 20 if len(names) > offset + 20 else None,
        }
