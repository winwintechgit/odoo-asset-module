from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def action_post(self):
        res = super().action_post()
        if self.env.context.get("skip_asset_auto_create"):
            return res
        self.env["asset.asset"]._create_assets_from_posted_vendor_bills(self)
        return res

