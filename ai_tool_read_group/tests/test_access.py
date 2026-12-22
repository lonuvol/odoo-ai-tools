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
        self.env["ai.model.permission"].create(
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
        email.ai_sensitive = True
        with self.assertRaises(AccessError):
            check_report_fields(tool.env, model.model, ["id"], [("email", "=", False)])
        with self.assertRaises(AccessError):
            read(company.id, model.model, ["id"], any_of=alternatives)
        with self.assertRaises(AccessError):
            run(**params)
