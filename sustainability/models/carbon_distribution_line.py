import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)


class CarbonDistributionLine(models.Model):
    _name = "carbon.distribution.line"
    _description = "Carbon Distribution Line"

    _sql_constraints = [
        (
            "positive_percentage",
            "CHECK(percentage > 0)",
            "Percentage must be higher than zero",
        ),
        (
            "max_limit_percentage",
            "CHECK(percentage <= 1)",
            "Percentage cannot be higher than 100%",
        ),
    ]

    distribution_id = fields.Many2one(
        "carbon.distribution", required=True, index=True, ondelete="cascade"
    )
    factor_id = fields.Many2one(
        comodel_name="carbon.factor",
        string="Carbon Factor",
        required=True,
        domain="[('recent_value_id', '!=', False)]",
    )
    percentage = fields.Float(required=True)
