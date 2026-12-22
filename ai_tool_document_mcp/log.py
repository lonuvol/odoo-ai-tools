import json

from odoo import models


class McpServerKey(models.Model):
    _inherit = "mcp.server.key"

    def _add_log(self, **values):
        # OCA records the entire argument object, including rejected requests.
        request = values.get("request")
        if isinstance(request, str) and "file_base64" in request:
            params = json.loads(request)
            args = params.get("arguments")
            if isinstance(args, dict) and "file_base64" in args:
                args["file_base64"] = "[omitted]"
                values["request"] = json.dumps(params)
        return super()._add_log(**values)
