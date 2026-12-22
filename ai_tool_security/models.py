import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

# Generic CRUD cannot replace these workflows or administer the integration.
PROTECTED = (
    "ir.",
    "res.users",
    "res.groups",
    "res.company",
    "res.config",
    "res.bank",
    "res.partner.bank",
    "base.",
    "bus.",
    "mail.",
    "ai.",
    "mcp.",
    "auth.",
    "queue.",
    "payment.",
    "account.",
    "stock.",
    "purchase.",
    "sale.",
    "contract.",
    "l10n.",
    "hr.",
    "product.",
    "website.",
    "iap.",
    "sms.",
    "fetchmail.",
    "web.",
    "auditlog.",
)
FLAGS = ["ai_no_create", "ai_no_write", "ai_sensitive", "ai_require_confirmation"]
SYSTEM_FIELDS = {
    "id",
    "create_uid",
    "create_date",
    "write_uid",
    "write_date",
    "__last_update",
    "company_id",
    "company_ids",
    "active",
    "state",
    "password",
    "api_key",
    "token",
    "access_token",
    "share",
    "signup_token",
    "is_company_admin",
    "parent_path",
    "commercial_partner_id",
    "partner_share",
}


class ModelFields(models.Model):
    _inherit = "ir.model.fields"

    ai_no_create = fields.Boolean("AI create forbidden", groups="base.group_system")
    ai_no_write = fields.Boolean("AI update forbidden", groups="base.group_system")
    ai_require_confirmation = fields.Boolean(
        "AI approval required", groups="base.group_system"
    )
    ai_sensitive = fields.Boolean("AI sensitive", groups="base.group_system")

    def _ai_flag_names(self):
        return super()._ai_flag_names() + FLAGS


class Model(models.Model):
    _inherit = "ir.model"

    def _ai_forbidden_fields(self):
        blocked = super()._ai_forbidden_fields()
        sensitive = self._ai_flagged_fields("ai_sensitive")
        for field in list(sensitive):
            sensitive.update(self.env.registry.get_dependent_fields(field))
        return blocked | sensitive


class Permission(models.Model):
    _name = "ai.model.permission"
    _description = "Generic AI model permission"
    _rec_name = "model_id"
    _order = "company_id, user_id, model_id"

    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        ondelete="cascade",
    )
    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", domain=[("share", "=", False)]
    )
    model_id = fields.Many2one(
        "ir.model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    read_filters = fields.Text(
        help="Mandatory AND filters for generic reads and aggregates as a JSON list of [field, operator, value]."
    )
    allow_read = fields.Boolean("Read")
    allow_group = fields.Boolean("Aggregate")
    allow_create = fields.Boolean("Create")
    allow_write = fields.Boolean("Update")
    require_confirmation = fields.Boolean("Require separate approval", default=True)
    read_ids = fields.Many2many(
        "ir.model.fields",
        "ai_perm_read_rel",
        "permission",
        "field",
        string="Readable fields",
    )
    create_ids = fields.Many2many(
        "ir.model.fields",
        "ai_perm_create_rel",
        "permission",
        "field",
        string="Fields for creation",
    )
    write_ids = fields.Many2many(
        "ir.model.fields",
        "ai_perm_write_rel",
        "permission",
        "field",
        string="Fields for updates",
    )
    _sql_constraints = [
        (
            "unique_scope",
            "unique(company_id,user_id,model_id)",
            "One rule per company, user and model.",
        )
    ]

    @api.onchange("model_id")
    def _reset_fields(self):
        self.read_filters = False
        self.read_ids = self.create_ids = self.write_ids = False

    @api.constrains(
        "model_id",
        "read_filters",
        "read_ids",
        "create_ids",
        "write_ids",
        "allow_create",
        "allow_write",
        "allow_read",
        "allow_group",
        "company_id",
        "user_id",
    )
    def _validate_policy(self):
        for rec in self:
            if rec.user_id.share or rec.company_id not in rec.user_id.company_ids:
                raise ValidationError(
                    "Select an internal user with access to the company"
                )
            if any(
                f.model_id != rec.model_id
                for f in rec.read_ids | rec.write_ids | rec.create_ids
            ):
                raise ValidationError("Fields must belong to this model")
            if (rec.write_ids | rec.create_ids) - rec.read_ids:
                raise ValidationError("Writable fields must also be readable")
            if (
                rec.allow_group or rec.allow_create or rec.allow_write
            ) and not rec.allow_read:
                raise ValidationError("Enable read first")
            if rec.read_filters:
                if rec.allow_create or rec.allow_write:
                    raise ValidationError("Filtered policies must be read only")
                try:
                    terms = json.loads(rec.read_filters)
                except ValueError as exc:
                    raise ValidationError("Invalid JSON filters") from exc
                if (
                    not isinstance(terms, list)
                    or not terms
                    or any(
                        not isinstance(t, list)
                        or len(t) != 3
                        or t[0] not in rec.read_ids.mapped("name")
                        for t in terms
                    )
                ):
                    raise ValidationError("Use filters on readable fields")
            if rec.allow_create or rec.allow_write:
                check_target(self.env[rec.model_id.model])


def check_target(target):
    if (
        target._name.startswith(PROTECTED)
        or target._abstract
        or target._transient
        or not target._auto
        or not target._log_access
        or "company_id" not in target._fields
        or target._fields["company_id"].comodel_name != "res.company"
    ):
        raise AccessError(
            "Use a specialised tool for protected, global or technical models"
        )


def check_model(model):
    if not isinstance(model, str) or model.startswith(
        (
            "ir.",
            "ai.",
            "mcp.",
            "auth.",
            "res.users",
            "res.groups",
            "res.config",
            "res.partner.bank",
        )
    ):
        raise AccessError("Model not available")


def access(env, model, operation):
    check_model(model)
    # Only the access policy itself requires elevation.
    policy = (
        env["ai.model.permission"]
        .sudo()
        .search(
            [
                ("company_id", "=", env.company.id),
                ("user_id", "=", env.uid),
                ("model_id.model", "=", model),
            ],
            limit=1,
        )
    )
    if not policy or not policy.allow_read or not policy["allow_" + operation]:
        raise AccessError("No matching AI permission")
    meta = env["ir.model"]
    obj = meta._ai_target(model)
    if operation in ("create", "write"):
        check_target(obj)
        obj.check_access_rights(operation)
    allowed = set(policy.read_ids.mapped("name")) & meta._ai_readable_field_names(model)
    allowed = {
        n
        for n in allowed
        if obj._fields[n].type
        not in ("many2many", "one2many", "binary", "reference", "many2one_reference")
    }
    return obj, policy, allowed | {"id"}


def scope(obj):
    if obj._name == "res.company":
        return [("id", "=", obj.env.company.id)]
    domain = []
    if "company_id" in obj._fields:
        domain.append(("company_id", "in", [False, obj.env.company.id]))
    if "company_ids" in obj._fields:
        domain += [
            "|",
            ("company_ids", "=", False),
            ("company_ids", "in", [obj.env.company.id]),
        ]
    return domain
