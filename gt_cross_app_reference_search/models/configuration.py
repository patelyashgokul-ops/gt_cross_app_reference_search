from odoo import api, fields, models
from odoo.exceptions import AccessError

MANAGER = "gt_cross_app_reference_search.group_search_manager"


class ResCompany(models.Model):
    _inherit = "res.company"

    gt_search_enabled = fields.Boolean(string="Enable Cross-App Reference Search", default=True)
    gt_search_partial = fields.Boolean(string="Allow partial matches", default=True)
    gt_search_sales = fields.Boolean(string="Sales", default=True)
    gt_search_purchase = fields.Boolean(string="Purchases", default=True)
    gt_search_accounting = fields.Boolean(string="Invoices, bills and credit notes", default=True)
    gt_search_inventory = fields.Boolean(string="Transfers and tracking references", default=True)
    gt_search_lots = fields.Boolean(string="Lots and serial numbers", default=True)

    def _check_search_settings(self, values):
        if self.env.su:
            return
        if any(key.startswith("gt_search_") for key in values):
            user = self.env.user
            if not (user.has_group(MANAGER) and user.has_group("base.group_system")
                    and not (self - self.env.companies)):
                raise AccessError(self.env._("You cannot change reference search settings."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_search_settings(vals)
        self._check_search_settings(k.removeprefix("default_") for k in self.env.context)
        return super().create(vals_list)

    def write(self, vals):
        self._check_search_settings(vals)
        return super().write(vals)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    gt_search_enabled = fields.Boolean(
        related="company_id.gt_search_enabled", readonly=False, compute_sudo=False, groups=MANAGER,
    )
    gt_search_partial = fields.Boolean(
        related="company_id.gt_search_partial", readonly=False, compute_sudo=False, groups=MANAGER,
    )
    gt_search_sales = fields.Boolean(
        related="company_id.gt_search_sales", readonly=False, compute_sudo=False, groups=MANAGER,
    )
    gt_search_purchase = fields.Boolean(
        related="company_id.gt_search_purchase", readonly=False, compute_sudo=False, groups=MANAGER,
    )
    gt_search_accounting = fields.Boolean(
        related="company_id.gt_search_accounting", readonly=False, compute_sudo=False, groups=MANAGER,
    )
    gt_search_inventory = fields.Boolean(
        related="company_id.gt_search_inventory", readonly=False, compute_sudo=False, groups=MANAGER,
    )
    gt_search_lots = fields.Boolean(
        related="company_id.gt_search_lots", readonly=False, compute_sudo=False, groups=MANAGER,
    )
