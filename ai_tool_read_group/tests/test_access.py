from odoo.addons.ai_tool_business.common import check_report_fields
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestAccess(TransactionCase):
    def test_access(self):
        actor = new_test_user(
            self.env,
            login="ai_read_group_trial",
            groups="base.group_user,base.group_partner_manager",
        )
        tool = self.env.ref("ai_tool_read_group.read_group").with_user(actor)
        company = actor.company_id
        model = self.env["ir.model"]._get("res.partner")
        email = model.field_id.filtered(lambda f: f.name == "email")
        params = {"company_id": company.id, "model": model.model}
        params.update(
            operation="count", domain=[["email", "=", "probe@example.invalid"]]
        )
        run = tool._ai_read_group
        with self.assertRaises(AccessError):
            run(**params)
        policy = self.env["ai.model.permission"].create(
            {
                "user_id": actor.id,
                "company_id": company.id,
                "model_id": model.id,
                "allow_read": True,
                "read_ids": [(6, 0, email.ids)],
                "allow_group": True,
            }
        )
        self.assertIn("groups", run(**params))
        self.assertEqual(run(**params, offset=1)["groups"], [])
        models = tool._ai_list_allowed_models(company.id)["models"]
        self.assertEqual([m["model"] for m in models], [model.model])
        for columns in ([], ["email", "email"]):
            with self.assertRaises(AccessError):
                tool._ai_company_search_read(company.id, model.model, columns)
        read = tool._ai_company_search_read
        alternatives = [
            ["id", "=", actor.partner_id.id],
            ["email", "=", "probe@example.invalid"],
        ]
        result = read(
            company.id,
            model.model,
            ["id"],
            domain=[["id", "=", 0]],
            any_of=alternatives,
        )
        self.assertFalse(result["records"])
        with self.assertRaises(AccessError):
            read(company.id, model.model, ["id"], any_of=[["phone", "=", "x"]])
        policy.read_filters = '[["email","=","nobody@example.invalid"]]'
        self.assertFalse(
            read(company.id, model.model, ["id"], any_of=alternatives)["records"]
        )
        self.assertEqual(run(**params)["groups"][0]["value"], 0)
        policy.read_filters = False
        email.ai_sensitive = True
        with self.assertRaises(AccessError):
            check_report_fields(tool.env, model.model, ["id"], [("email", "=", False)])
        with self.assertRaises(AccessError):
            read(company.id, model.model, ["id"], any_of=alternatives)
        with self.assertRaises(AccessError):
            run(**params)

    def test_computed_currency_sum(self):
        from unittest.mock import Mock, patch
        from odoo.exceptions import ValidationError
        from .. import tools

        records = Mock()
        records.read.return_value = [
            {"amount": 0.1, "currency_id": 1},
            {"amount": 0.2, "currency_id": 1},
            {"amount": 2, "currency_id": 2},
        ]
        rows = tools.computed_sum
        model = Mock()
        from unittest.mock import MagicMock

        model.search.return_value = MagicMock()
        model.search.return_value.__len__.return_value = 3
        model.search.return_value.read = records.read
        first = rows(model, [], "amount", "currency_id", 0, 1)
        self.assertEqual(first["groups"], [{"by": {"currency_id": 1}, "value": 0.3}])
        self.assertEqual(first["next_offset"], 1)
        with (
            patch.object(tools, "COMPUTED_LIMIT", 2),
            self.assertRaises(ValidationError),
        ):
            rows(model, [], "amount", "currency_id", 0, 1)
