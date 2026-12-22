import base64
import csv
import io

import openpyxl
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase

from ..tools import COLUMNS, read_counts


class TestCounts(TransactionCase):
    def setUp(self):
        super().setUp()
        self.location = (
            self.env["stock.warehouse"]
            .search([("company_id", "=", self.env.company.id)], limit=1)
            .lot_stock_id
        )
        self.product = self.env["product.product"].create(
            {"name": "Count test", "detailed_type": "product"}
        )
        self.row = [
            self.env.company.id,
            self.location.id,
            self.product.id,
            0,
            "",
            "Count test",
            "",
            "",
            "",
            "",
            0,
            4,
        ]

    def encode(self, rows):
        stream = io.StringIO()
        csv.writer(stream).writerows([COLUMNS] + rows)
        return base64.b64encode(stream.getvalue().encode()).decode()

    def test_blank_and_zero(self):
        raw = self.encode([self.row[:-1] + [""], self.row[:-1] + [0]])
        counts, _ = read_counts("sheet.csv", raw)
        self.assertEqual(len(counts), 1)
        self.assertEqual(counts[0][-1], 0)

    def test_xlsx(self):
        result = self.env.ref(
            "ai_tool_stock_inventory.get_inventory_sheet"
        )._execute_tool(company_id=self.env.company.id, location_id=self.location.id)
        sheet = self.env["ai.inventory.sheet"].browse(result["sheet_id"])
        book = openpyxl.load_workbook(io.BytesIO(base64.b64decode(sheet.content)))
        self.assertEqual([cell.value for cell in book.active[1]], COLUMNS)

    def test_preview_apply_and_replay(self):
        args = dict(
            company_id=self.env.company.id,
            location_id=self.location.id,
            filename="sheet.csv",
            file_base64=self.encode([self.row]),
        )
        compare = self.env.ref("ai_tool_stock_inventory.compare_inventory")
        apply = self.env.ref("ai_tool_stock_inventory.apply_inventory_adjustment")
        preview = compare._execute_tool(**args)
        self.assertEqual(preview["differences"], 1)
        for confirm, digest in [(False, preview["sha256"]), (True, "changed")]:
            with self.assertRaises(ValidationError):
                apply._execute_tool(**args, confirm=confirm, reviewed_sha256=digest)
        apply._execute_tool(**args, confirm=True, reviewed_sha256=preview["sha256"])
        self.assertEqual(
            self.product.with_context(location=self.location.id).qty_available, 4
        )
        with self.assertRaises(ValidationError):
            compare._execute_tool(**args)

    def test_duplicate_rows(self):
        with self.assertRaises(ValidationError):
            self.env.ref("ai_tool_stock_inventory.compare_inventory")._execute_tool(
                company_id=self.env.company.id,
                location_id=self.location.id,
                filename="sheet.csv",
                file_base64=self.encode([self.row, self.row]),
            )
