from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestTransfer(TransactionCase):
    def test_internal(self):
        cid = self.env.company.id
        wh = self.env["stock.warehouse"].search([("company_id", "=", cid)], limit=1)
        p = self.env["product.product"].create(
            {"name": "Stock test", "detailed_type": "product"}
        )
        loc = self.env["stock.location"].create(
            {"location_id": wh.lot_stock_id.id, "name": "Test shelf", "company_id": cid}
        )
        self.env["stock.quant"]._update_available_quantity(p, wh.lot_stock_id, 5)
        pick = self.env.ref("ai_tool_stock_picking.create_stock_picking")._execute_tool(
            company_id=cid,
            warehouse_id=wh.id,
            operation="internal",
            source_id=wh.lot_stock_id.id,
            destination_id=loc.id,
            reference="AI transfer test",
            lines=[{"product_id": p.id, "quantity": 3}],
        )
        self.assertEqual(pick["state"], "draft")
        validate = self.env.ref("ai_tool_stock_picking.validate_picking")
        args = dict(company_id=cid, picking_id=pick["id"], expected_name=pick["name"])
        with self.assertRaises(ValidationError):
            validate._execute_tool(**args, confirm=False)
        self.assertEqual(validate._execute_tool(**args, confirm=True)["state"], "done")
        self.assertEqual(p.with_context(location=loc.id).qty_available, 3)
