from odoo import api, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _load_pos_data_fields(self, config_id):
        """Add carbon factor value to product loading parameters."""
        fields = super()._load_pos_data_fields(config_id)
        fields.append("carbon_out_factor_value")
        return fields
