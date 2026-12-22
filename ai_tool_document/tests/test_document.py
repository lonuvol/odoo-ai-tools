import base64
import io

from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from ..vendor_bill import decode_document


class TestDocument(TransactionCase):
    def test_original_pdf(self):
        buffer = io.BytesIO()
        pdf = Canvas(buffer)
        pdf.drawString(10, 10, "Invoice")
        pdf.save()
        raw = buffer.getvalue()
        self.assertEqual(
            decode_document("bill.PDF", base64.b64encode(raw).decode()),
            (raw, "application/pdf"),
        )

    def test_images(self):
        for fmt in ("PNG", "JPEG"):
            buffer = io.BytesIO()
            Image.new("RGB", (4, 4)).save(buffer, format=fmt)
            raw = buffer.getvalue()
            encoded = base64.b64encode(raw).decode()
            self.assertEqual(decode_document("scan." + fmt, encoded)[0], raw)
            with self.assertRaises(ValidationError):
                decode_document("renamed.pdf", encoded)

    def test_invalid_upload(self):
        for name, data in [
            ("../bill.pdf", "AAAA"),
            ("bad.pdf", "!"),
            ("bad.png", ""),
            ("invalid.pdf", "JVBERi0="),
            ("bad.exe", "AAAA"),
        ]:
            with self.assertRaises(ValidationError):
                decode_document(name, data)

    def test_tools(self):
        tool = self.env.ref("ai_tool_document.create_vendor_bill_from_document")
        definition = tool._get_tool_definition()
        self.assertIn("file_base64", definition["inputSchema"]["required"])
        with self.assertRaises(ValidationError):
            self.env.ref("ai_tool_document.identify_invoice_company")._execute_tool(
                vat=""
            )
