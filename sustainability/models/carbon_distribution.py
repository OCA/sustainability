import logging
from collections import defaultdict
from typing import Any

from odoo import Command, _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class CarbonDistribution(models.Model):
    """Emission factors distribution, shared by the carbon records using it"""

    _name = "carbon.distribution"
    _description = "Carbon Distribution"
    _inherit = ["carbon.common.mixin"]

    name = fields.Char(required=True)
    carbon_distribution_line_ids = fields.One2many(
        "carbon.distribution.line",
        "distribution_id",
        "Distribution lines",
        copy=True,
        required=True,
    )
    carbon_has_valid_distribution = fields.Boolean(
        compute="_compute_carbon_has_valid_distribution"
    )

    product_template_qty = fields.Integer(compute="_compute_product_template_qty")
    product_product_qty = fields.Integer(compute="_compute_product_product_qty")

    @api.constrains("carbon_distribution_line_ids")
    def _check_carbon_distribution(self):
        for record in self:
            if not record.has_valid_carbon_distribution():
                raise ValidationError(
                    _(
                        "The total percentage of distribution lines must be equal to 100%"
                    )
                )

    @api.depends("carbon_distribution_line_ids.percentage")
    def _compute_carbon_has_valid_distribution(self):
        for distribution in self:
            distribution.carbon_has_valid_distribution = (
                distribution.has_valid_carbon_distribution()
            )

    def has_valid_carbon_distribution(self):
        if not self:
            return False
        self.ensure_one()
        total_percentage = sum(
            [line.percentage for line in self.carbon_distribution_line_ids]
        )
        return total_percentage == 1

    def get_carbon_factor_value(self) -> float:
        """Percentage-weighted value of the emission factors"""
        self.ensure_one()
        return sum(
            line.percentage * line.factor_id.carbon_value
            for line in self.carbon_distribution_line_ids
        )

    @api.model
    def _create_single_factor(self, factor, name=None):
        """Create a distribution holding `factor` at 100%"""
        return self.create(
            {
                "name": name or factor.name,
                "carbon_distribution_line_ids": [
                    Command.create({"factor_id": factor.id, "percentage": 1})
                ],
            }
        )

    def _compute_product_template_qty(self):
        count_data = self._get_count_by_model(model="product.template")
        for distribution in self:
            distribution.product_template_qty = count_data.get(distribution.id, 0)

    def _compute_product_product_qty(self):
        count_data = self._get_count_by_model(model="product.product")
        for distribution in self:
            distribution.product_product_qty = count_data.get(distribution.id, 0)

    def action_see_product_template_ids(self):
        return self._generate_action(
            title=_("Product Templates for"),
            model="product.template",
            ids=self._get_distribution_res_ids("product.template"),
        )

    def action_see_product_product_ids(self):
        return self._generate_action(
            title=_("Product Variants for"),
            model="product.product",
            ids=self._get_distribution_res_ids("product.product"),
        )

    def _get_distribution_res_ids(self, model: str) -> list[int]:
        domain = [
            "|",
            ("carbon_in_distribution_id", "in", self.ids),
            ("carbon_out_distribution_id", "in", self.ids),
        ]
        return self.env[model].search(domain).ids

    def _get_count_by_model(self, model: str) -> dict:
        total_count = defaultdict(int)
        records = self.env[model].browse(self._get_distribution_res_ids(model))
        for record in records:
            # to avoid adding 2 for the same record (e.g. in and out have the same value)
            record_distribution_ids = {
                record.carbon_in_distribution_id.id,
                record.carbon_out_distribution_id.id,
            } - {False}
            for distribution_id in record_distribution_ids:
                total_count[distribution_id] += 1

        return total_count

    @api.model
    def _carbon_get_button_list(cls) -> list[dict[str, Any]]:
        return super()._carbon_get_button_list() + [
            # Product Templates button
            dict(
                field="product_template_qty",
                icon="fa-th-list",
                string=cls.env._("Product Templates"),
            ),
            # Product Variants button
            dict(
                field="product_product_qty",
                icon="fa-th-list",
                string=cls.env._("Product Variants"),
            ),
        ]
