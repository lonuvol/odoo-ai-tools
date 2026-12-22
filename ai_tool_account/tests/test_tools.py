from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestBusinessTools(TransactionCase):
    def test_company_scope(self):
        tool = self.env.ref("ai_tool_business.companies")
        companies = tool._execute_tool()["companies"]
        self.assertIn(self.env.company.id, [row["id"] for row in companies])
        query = self.env.ref("ai_tool_account.query")
        with self.assertRaises(ValidationError):
            query._execute_tool(company_id=0, model="res.partner")
        with self.assertRaises(ValidationError):
            query._execute_tool(company_id=self.env.company.id, model="res.users")
        result = query._execute_tool(
            company_id=self.env.company.id,
            model="res.partner",
            record_id=self.env.company.partner_id.id,
        )
        self.assertEqual(result["records"][0]["id"], self.env.company.partner_id.id)
