from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    asset_model_id = fields.Many2one(
        comodel_name="asset.model",
        string="Asset Model",
        ondelete="set null",
        domain="[('company_id', '=', company_id)]",
    )

