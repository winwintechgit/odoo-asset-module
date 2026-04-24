from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AssetModel(models.Model):
    _name = "asset.model"
    _description = "Asset Model"
    _order = "name, id"
    _check_company_auto = True

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )

    depreciation_method = fields.Selection(
        selection=[
            ("straight_line", "Straight-line"),
            ("declining_balance", "Declining-balance"),
        ],
        required=True,
        default="straight_line",
    )
    duration = fields.Integer(string="Duration (Months)", required=True, default=36)
    salvage_value_rate = fields.Float(string="Salvage Value Rate (%)", default=5.0)

    fixed_asset_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Fixed Asset Account",
        required=True,
        check_company=True,
        domain="[('account_type', 'in', ('asset_fixed', 'asset_non_current', 'asset_current'))]",
    )
    accumulated_depreciation_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Accumulated Depreciation Account",
        required=True,
        check_company=True,
        domain="[('account_type', 'in', ('asset_fixed', 'asset_non_current', 'asset_current'))]",
    )
    depreciation_expense_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Depreciation Expense Account",
        required=True,
        check_company=True,
        domain="[('account_type', 'in', ('expense', 'expense_direct_cost'))]",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Depreciation Journal",
        check_company=True,
        domain="[('type', '=', 'general')]",
    )

    @api.constrains("salvage_value_rate")
    def _check_salvage_value_rate(self):
        for rec in self:
            if rec.salvage_value_rate < 0.0 or rec.salvage_value_rate >= 100.0:
                raise ValidationError("Salvage value rate must be between 0 and 100 (exclusive).")
