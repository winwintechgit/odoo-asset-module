from odoo import api, fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    asset_model_id = fields.Many2one(
        comodel_name="asset.model",
        string="Asset Model",
        ondelete="set null",
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )

    @api.onchange("product_id")
    def _onchange_product_id_set_asset_model(self):
        for line in self:
            if not line.product_id or not line.move_id:
                continue
            if line.display_type:
                continue
            if line.move_id.move_type not in ("in_invoice", "in_refund", "in_receipt"):
                continue
            model = line.product_id.product_tmpl_id.asset_model_id
            if not model:
                continue
            line.asset_model_id = model
            if model.fixed_asset_account_id and (not line.account_id or line.account_id.account_type == "expense"):
                line.account_id = model.fixed_asset_account_id

    @api.onchange("asset_model_id")
    def _onchange_asset_model_id_set_account(self):
        for line in self:
            if not line.asset_model_id or not line.move_id:
                continue
            if line.display_type:
                continue
            if line.move_id.move_type not in ("in_invoice", "in_refund", "in_receipt"):
                continue
            model = line.asset_model_id
            if model.fixed_asset_account_id:
                line.account_id = model.fixed_asset_account_id

