from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command


class AssetAsset(models.Model):
    _name = "asset.asset"
    _description = "Asset Card"
    _order = "purchase_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(related="company_id.currency_id", readonly=True)

    asset_model_id = fields.Many2one(
        comodel_name="asset.model",
        string="Asset Model",
        required=True,
        check_company=True,
        domain="[('company_id', '=', company_id)]",
    )

    purchase_date = fields.Date(required=True, default=fields.Date.context_today)
    original_value = fields.Monetary(currency_field="currency_id", required=True)
    current_book_value = fields.Monetary(
        currency_field="currency_id",
        compute="_compute_current_book_value",
        store=True,
    )

    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("running", "Running"),
            ("closed", "Closed"),
        ],
        default="draft",
        required=True,
    )

    depreciation_method = fields.Selection(related="asset_model_id.depreciation_method", store=True, readonly=True)
    duration = fields.Integer(related="asset_model_id.duration", store=True, readonly=True)
    salvage_value_rate = fields.Float(related="asset_model_id.salvage_value_rate", store=True, readonly=True)
    fixed_asset_account_id = fields.Many2one(related="asset_model_id.fixed_asset_account_id", store=True, readonly=True)
    accumulated_depreciation_account_id = fields.Many2one(
        related="asset_model_id.accumulated_depreciation_account_id",
        store=True,
        readonly=True,
    )
    depreciation_expense_account_id = fields.Many2one(
        related="asset_model_id.depreciation_expense_account_id",
        store=True,
        readonly=True,
    )
    journal_id = fields.Many2one(related="asset_model_id.journal_id", store=True, readonly=True)

    depreciation_schedule_ids = fields.One2many(
        comodel_name="asset.depreciation.line",
        inverse_name="asset_id",
        string="Depreciation Schedule",
        copy=False,
    )

    purchase_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Source Bill",
        readonly=True,
        copy=False,
        check_company=True,
    )
    purchase_move_line_id = fields.Many2one(
        comodel_name="account.move.line",
        string="Source Bill Line",
        readonly=True,
        copy=False,
        check_company=True,
    )

    @api.depends("original_value", "depreciation_schedule_ids.amount", "depreciation_schedule_ids.move_id.state")
    def _compute_current_book_value(self):
        for asset in self:
            posted_amount = 0.0
            for line in asset.depreciation_schedule_ids:
                if line.move_id and line.move_id.state == "posted":
                    posted_amount += line.amount
            asset.current_book_value = asset.original_value - posted_amount

    @api.constrains("original_value")
    def _check_original_value(self):
        for asset in self:
            if asset.original_value <= 0.0:
                raise ValidationError(_("Original value must be greater than 0."))

    @api.onchange("asset_model_id")
    def _onchange_asset_model_id(self):
        for asset in self:
            if asset.asset_model_id and not asset.name:
                asset.name = asset.asset_model_id.name

    def action_set_running(self):
        for asset in self:
            if asset.state == "closed":
                continue
            asset.state = "running"

    def action_set_closed(self):
        for asset in self:
            asset.state = "closed"

    def _get_depreciation_start_date(self):
        self.ensure_one()
        if not self.purchase_date:
            raise UserError(_("Please set the purchase date first."))
        start = fields.Date.to_date(self.purchase_date)
        return start + relativedelta(day=31)

    def _compute_schedule_lines(self):
        self.ensure_one()
        currency = self.currency_id
        duration = int(self.duration or 0)
        if duration <= 0:
            raise UserError(_("Duration must be greater than 0."))

        original = float(self.original_value or 0.0)
        salvage = currency.round(original * float(self.salvage_value_rate or 0.0) / 100.0)
        depreciable = original - salvage
        if depreciable <= 0.0:
            raise UserError(_("Depreciable amount must be greater than 0."))

        lines = []
        depreciation_date = self._get_depreciation_start_date()

        if self.depreciation_method == "straight_line":
            monthly = currency.round(depreciable / duration)
            running_total = 0.0
            for i in range(duration):
                if i == duration - 1:
                    amount = currency.round(depreciable - running_total)
                else:
                    amount = monthly
                running_total = currency.round(running_total + amount)
                lines.append((depreciation_date, amount, running_total))
                depreciation_date = depreciation_date + relativedelta(months=1, day=31)
            return lines

        if self.depreciation_method == "declining_balance":
            if original <= 0.0:
                raise UserError(_("Original value must be greater than 0."))
            target_ratio = salvage / original if original else 0.0
            if target_ratio <= 0.0:
                target_ratio = 0.0001
            monthly_rate = 1.0 - pow(target_ratio, 1.0 / duration)
            monthly_rate = min(max(monthly_rate, 0.0), 1.0)

            book = original
            running_total = 0.0
            for i in range(duration):
                if i == duration - 1:
                    amount = currency.round(max(0.0, book - salvage))
                else:
                    amount = currency.round(book * monthly_rate)
                    if currency.round(book - amount) < salvage:
                        amount = currency.round(max(0.0, book - salvage))
                book = currency.round(book - amount)
                running_total = currency.round(running_total + amount)
                lines.append((depreciation_date, amount, running_total))
                depreciation_date = depreciation_date + relativedelta(months=1, day=31)
            return lines

        raise UserError(_("Unsupported depreciation method."))

    def action_compute_depreciation(self):
        for asset in self:
            if asset.state == "closed":
                continue

            to_remove = asset.depreciation_schedule_ids.filtered(lambda l: not l.move_id)
            asset.depreciation_schedule_ids = [Command.unlink(line.id) for line in to_remove]

            schedule = asset._compute_schedule_lines()
            asset.depreciation_schedule_ids = [
                *[Command.create({"depreciation_date": d, "amount": a, "cumulative_amount": c}) for d, a, c in schedule]
            ]

    def _get_depreciation_journal(self):
        self.ensure_one()
        journal = self.journal_id
        if journal:
            return journal
        journal = self.env["account.journal"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("type", "=", "general"),
            ],
            limit=1,
        )
        if not journal:
            raise UserError(_("No general journal found to post depreciation entries."))
        return journal

    def action_post_due_depreciation(self):
        return self._post_due_depreciation_moves(fields.Date.context_today(self))

    def _post_due_depreciation_moves(self, as_of_date):
        as_of_date = fields.Date.to_date(as_of_date)
        Move = self.env["account.move"]
        for asset in self.filtered(lambda a: a.state == "running"):
            journal = asset._get_depreciation_journal()
            due_lines = asset.depreciation_schedule_ids.filtered(
                lambda l: not l.move_id and l.depreciation_date and l.depreciation_date <= as_of_date
            ).sorted("depreciation_date")
            for line in due_lines:
                amount = asset.currency_id.round(line.amount)
                if asset.currency_id.is_zero(amount):
                    continue
                move_vals = {
                    "move_type": "entry",
                    "date": line.depreciation_date,
                    "ref": f"Depreciation - {asset.name}",
                    "journal_id": journal.id,
                    "company_id": asset.company_id.id,
                    "line_ids": [
                        Command.create(
                            {
                                "name": asset.name,
                                "account_id": asset.depreciation_expense_account_id.id,
                                "debit": amount,
                                "credit": 0.0,
                            }
                        ),
                        Command.create(
                            {
                                "name": asset.name,
                                "account_id": asset.accumulated_depreciation_account_id.id,
                                "debit": 0.0,
                                "credit": amount,
                            }
                        ),
                    ],
                }
                move = Move.create(move_vals)
                move.action_post()
                line.move_id = move.id
        return {"type": "ir.actions.act_window_close"}

    @api.model
    def cron_post_due_depreciation(self):
        assets = self.search([("state", "=", "running")])
        assets._post_due_depreciation_moves(fields.Date.context_today(self))

    @api.model
    def _create_assets_from_posted_vendor_bills(self, moves):
        moves = moves.filtered(lambda m: m.state == "posted" and m.move_type in ("in_invoice", "in_refund"))
        if not moves:
            return
        companies = moves.mapped("company_id")
        models = self.env["asset.model"].search([("company_id", "in", companies.ids), ("active", "=", True)])
        if not models:
            return

        model_by_account = {}
        for model in models:
            model_by_account.setdefault(model.fixed_asset_account_id.id, model)

        existing_sources = set(
            self.search(
                [
                    ("purchase_move_id", "in", moves.ids),
                    ("purchase_move_line_id", "!=", False),
                ]
            ).mapped(lambda a: (a.purchase_move_id.id, a.purchase_move_line_id.id))
        )

        for move in moves:
            purchase_date = move.invoice_date or move.date
            for line in move.line_ids.filtered(lambda l: not l.display_type and l.account_id):
                model = line.asset_model_id or model_by_account.get(line.account_id.id)
                if not model:
                    continue
                if (move.id, line.id) in existing_sources:
                    continue
                amount = line.debit or abs(line.balance)
                if not amount:
                    continue
                self.create(
                    {
                        "name": line.name or move.name or model.name,
                        "company_id": move.company_id.id,
                        "asset_model_id": model.id,
                        "purchase_date": purchase_date,
                        "original_value": amount,
                        "state": "draft",
                        "purchase_move_id": move.id,
                        "purchase_move_line_id": line.id,
                    }
                )


class AssetDepreciationLine(models.Model):
    _name = "asset.depreciation.line"
    _description = "Asset Depreciation Line"
    _order = "depreciation_date, id"
    _check_company_auto = True

    asset_id = fields.Many2one(comodel_name="asset.asset", required=True, ondelete="cascade", check_company=True)
    company_id = fields.Many2one(related="asset_id.company_id", store=True, readonly=True)
    currency_id = fields.Many2one(related="asset_id.currency_id", readonly=True)

    depreciation_date = fields.Date(required=True)
    amount = fields.Monetary(currency_field="currency_id", required=True)
    cumulative_amount = fields.Monetary(currency_field="currency_id", required=True)
    move_id = fields.Many2one(comodel_name="account.move", string="Depreciation Entry", copy=False, check_company=True)
