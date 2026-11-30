from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    invoice_report_footer = fields.Html(
        related="company_id.invoice_report_footer",
        readonly=False,
        translate=True,
    )
    invoice_display_co2 = fields.Boolean(
        related="company_id.invoice_display_co2",
        readonly=False,
    )
    carbon_lock_date = fields.Date(
        related="company_id.carbon_lock_date", readonly=False
    )
    carbon_default_data_uncertainty_percentage = fields.Float(
        related="company_id.carbon_default_data_uncertainty_percentage", readonly=False
    )

    available_module_names = fields.Char(compute="_compute_available_modules")
    extra_module_names = fields.Char(compute="_compute_available_modules")

    module_sustainability_purchase = fields.Boolean()
    module_sustainability_account_asset = fields.Boolean()
    module_sustainability_mis_builder = fields.Boolean()
    module_sustainability_account_asset_management = fields.Boolean()
    module_sustainability_employee_commuting = fields.Boolean()
    module_sustainability_hr_expense_report = fields.Boolean()
    module_sustainability_website_sale = fields.Boolean()
    module_sustainability_point_of_sale = fields.Boolean()
    module_sustainability_product_label_print = fields.Boolean()
    module_sustainability_stock = fields.Boolean()
    module_sustainability_purchase_stock = fields.Boolean()
    module_sustainability_sale = fields.Boolean()

    def action_open_company_carbon_distribution(self):
        """Company default CO2e distributions are edited on the company form"""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "res.company",
            "res_id": self.company_id.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.depends("company_id")
    def _compute_available_modules(self):
        """
        These fields are used in attrs['invisible'] to know which options we should display in the settings
        It does not make sense to display options for modules that are not installable as the user will get an error

        Fields infos:
            available_module_names: comma separated list of modules that are available in the database
            extra_module_names: comma separated list of modules that are not available in the database
        """
        modules_names = {
            # Community
            "purchase",
            "hr",
            "website_sale",
            "point_of_sale",
            # Enterprise
            "account_asset",
            # OCA
            "mis_builder",
            "account_asset_management",
            "hr_expense",
            "stock",
            "purchase_stock",
            "sale",
        }
        available_module_names = (
            self.env["ir.module.module"]
            .search([("name", "in", list(modules_names))])
            .mapped("name")
        )
        self.available_module_names = ",".join(available_module_names)
        self.extra_module_names = ", ".join(modules_names - set(available_module_names))
