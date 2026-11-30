from datetime import datetime

from odoo import Command
from odoo.exceptions import ValidationError

from odoo.addons.sustainability.tests.common import CarbonCommon


class TestDistributionLine(CarbonCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = datetime.today().strftime("%Y-%m-%d")
        cls.carbon_factor_a, cls.carbon_factor_b, cls.carbon_factor_c = cls.env[
            "carbon.factor"
        ].create(
            [
                dict(
                    name="Test A",
                    carbon_compute_method="monetary",
                    value_ids=[
                        Command.create(
                            dict(
                                date=today,
                                carbon_monetary_currency_id=cls.currency_usd.id,
                                carbon_value=4,
                            )
                        )
                    ],
                ),
                dict(
                    name="Test B",
                    carbon_compute_method="monetary",
                    value_ids=[
                        Command.create(
                            dict(
                                date=today,
                                carbon_monetary_currency_id=cls.currency_usd.id,
                                carbon_value=6,
                            )
                        )
                    ],
                ),
                dict(
                    name="Test C",
                    carbon_compute_method="monetary",
                    value_ids=[
                        Command.create(
                            dict(
                                date=today,
                                carbon_monetary_currency_id=cls.currency_usd.id,
                                carbon_value=10,
                            )
                        )
                    ],
                ),
            ]
        )

        cls.carbon_distribution = cls.env["carbon.distribution"].create(
            dict(
                name="Distribution Test",
                carbon_distribution_line_ids=[
                    Command.create(
                        dict(
                            factor_id=cls.carbon_factor_b.id,
                            percentage=0.3,
                        )
                    ),
                    Command.create(
                        dict(
                            factor_id=cls.carbon_factor_c.id,
                            percentage=0.7,
                        )
                    ),
                ],
            )
        )

        cls.carbon_distribution_50_50 = cls.env["carbon.distribution"].create(
            dict(
                name="Distribution 50/50",
                carbon_distribution_line_ids=[
                    Command.create(
                        dict(factor_id=cls.carbon_factor_b.id, percentage=0.5)
                    ),
                    Command.create(
                        dict(factor_id=cls.carbon_factor_c.id, percentage=0.5)
                    ),
                ],
            )
        )

        cls.product_product = cls.env.ref("product.product_product_3")
        cls.account_move, cls.account_move_product = cls.env["account.move"].create(
            [
                dict(
                    move_type="in_invoice",
                    partner_id=cls.partner.id,
                    invoice_date=today,
                    invoice_line_ids=[
                        Command.create(
                            dict(
                                name="Super test product",
                                account_id=cls.expense_account.id,
                                quantity=1.0,
                                price_unit=100.0,
                                tax_ids=False,
                            )
                        )
                    ],
                ),
                dict(
                    move_type="out_invoice",
                    partner_id=cls.partner.id,
                    invoice_date=today,
                    invoice_line_ids=[
                        Command.create(
                            dict(
                                product_id=cls.product_product.id,
                                account_id=cls.expense_account.id,
                                quantity=1.0,
                                price_unit=100.0,
                                tax_ids=False,
                            )
                        )
                    ],
                ),
            ]
        )

    def test_single_factor_distribution(self):
        distribution = self.env["carbon.distribution"]._create_single_factor(
            self.carbon_factor_a
        )
        self.product_product.carbon_in_distribution_id = distribution
        lines = (
            self.product_product.carbon_in_distribution_id.carbon_distribution_line_ids
        )
        self.assertEqual(distribution.name, self.carbon_factor_a.name)
        self.assertEqual(lines.factor_id, self.carbon_factor_a)
        self.assertEqual(lines.percentage, 1.0)

    def test_shared_distribution(self):
        self.product_product.carbon_out_distribution_id = self.carbon_distribution
        self.expense_account.carbon_in_distribution_id = self.carbon_distribution
        # 6 * 0.3 + 10 * 0.7
        self.assertAlmostEqual(self.product_product.carbon_out_factor_value, 8.8)
        self.assertAlmostEqual(self.expense_account.carbon_in_factor_value, 8.8)
        self.carbon_distribution.carbon_distribution_line_ids.filtered(
            lambda line: line.factor_id == self.carbon_factor_b
        ).factor_id = self.carbon_factor_a
        # 4 * 0.3 + 10 * 0.7
        self.assertAlmostEqual(self.product_product.carbon_out_factor_value, 8.2)
        self.assertAlmostEqual(self.expense_account.carbon_in_factor_value, 8.2)

    def test_account_without_distribution(self):
        self.expense_account.write(
            {
                "carbon_in_distribution_id": self.env["carbon.distribution"]
                ._create_single_factor(self.carbon_factor_a)
                .id,
            }
        )
        self.check_sign(self.account_move)

        invoice_line = self.account_move.invoice_line_ids
        invoice_line.action_recompute_carbon()
        invoice_line.carbon_origin_ids._clean_orphan_lines()  # TODO: ABO check that pls!
        carbon_origins = invoice_line.carbon_origin_ids

        self.assertEqual(len(carbon_origins), 1)
        self.assertEqual(carbon_origins.signed_value, 400.0)  # 4 * 100
        self.assertEqual(carbon_origins.distribution, 1.0)

    def test_account_with_distribution_50_50(self):
        self.expense_account.write(
            {
                "carbon_in_distribution_id": self.carbon_distribution_50_50.id,
            }
        )
        self.check_sign(self.account_move)

        invoice_line = self.account_move.invoice_line_ids
        invoice_line.action_recompute_carbon()
        invoice_line.carbon_origin_ids._clean_orphan_lines()  # TODO: ABO check that pls!
        carbon_origins = invoice_line.carbon_origin_ids.sorted("signed_value")

        self.assertEqual(len(carbon_origins), 2)
        self.assertEqual(carbon_origins[0].signed_value, 300.0)  # 6 * 100 * 0.5
        self.assertEqual(carbon_origins[0].distribution, 0.5)
        self.assertEqual(carbon_origins[1].signed_value, 500.0)  # 10 * 100 * 0.5
        self.assertEqual(carbon_origins[1].distribution, 0.5)

    def test_account_with_distribution_30_70(self):
        self.expense_account.write(
            {
                "carbon_in_distribution_id": self.carbon_distribution.id,
            }
        )
        self.check_sign(self.account_move)

        invoice_line = self.account_move.invoice_line_ids
        invoice_line.action_recompute_carbon()
        invoice_line.carbon_origin_ids._clean_orphan_lines()  # TODO: ABO check that pls!
        carbon_origins = invoice_line.carbon_origin_ids.sorted("signed_value")

        self.assertEqual(len(carbon_origins), 2)
        self.assertEqual(carbon_origins[0].signed_value, 180.0)  # 6 * 100 * 0.3
        self.assertEqual(carbon_origins[0].distribution, 0.3)
        self.assertEqual(carbon_origins[1].signed_value, 700.0)  # 10 * 100 * 0.7
        self.assertEqual(carbon_origins[1].distribution, 0.7)

    def test_product_without_out_distribution(self):
        self.product_product.write(
            {
                "carbon_out_distribution_id": self.env["carbon.distribution"]
                ._create_single_factor(self.carbon_factor_a)
                .id,
            }
        )
        self.check_sign(self.account_move_product)

        invoice_line = self.account_move_product.invoice_line_ids
        invoice_line.action_recompute_carbon()
        invoice_line.carbon_origin_ids._clean_orphan_lines()  # TODO: ABO check that pls!
        carbon_origins = invoice_line.carbon_origin_ids

        self.assertEqual(len(carbon_origins), 1)
        self.assertEqual(carbon_origins.signed_value, -400.0)  # 4 * 100
        self.assertEqual(carbon_origins.distribution, 1.0)

    def test_product_with_out_distribution_50_50(self):
        self.product_product.write(
            {
                "carbon_out_distribution_id": self.carbon_distribution_50_50.id,
            }
        )
        self.check_sign(self.account_move_product)

        invoice_line = self.account_move_product.invoice_line_ids
        invoice_line.action_recompute_carbon()
        invoice_line.carbon_origin_ids._clean_orphan_lines()  # TODO: ABO check that pls!
        carbon_origins = invoice_line.carbon_origin_ids.sorted("signed_value", True)

        self.assertEqual(len(carbon_origins), 2)
        self.assertEqual(carbon_origins[0].signed_value, -300.0)  # 6 * 100 * 0.5
        self.assertEqual(carbon_origins[0].distribution, 0.5)
        self.assertEqual(carbon_origins[1].signed_value, -500.0)  # 10 * 100 * 0.5
        self.assertEqual(carbon_origins[1].distribution, 0.5)

    def test_product_with_out_distribution_30_70(self):
        self.product_product.write(
            {
                "carbon_out_distribution_id": self.carbon_distribution.id,
            }
        )
        self.check_sign(self.account_move_product)

        invoice_line = self.account_move_product.invoice_line_ids
        invoice_line.action_recompute_carbon()
        invoice_line.carbon_origin_ids._clean_orphan_lines()  # TODO: ABO check that pls!
        carbon_origins = invoice_line.carbon_origin_ids.sorted("signed_value", True)

        self.assertEqual(len(carbon_origins), 2)
        self.assertEqual(carbon_origins[0].signed_value, -180.0)  # 6 * 100 * 0.3
        self.assertEqual(carbon_origins[0].distribution, 0.3)
        self.assertEqual(carbon_origins[1].signed_value, -700.0)  # 10 * 100 * 0.7
        self.assertEqual(carbon_origins[1].distribution, 0.7)

    def test_is_manual_from_distribution(self):
        self.assertFalse(self.product_product.carbon_in_is_manual)
        self.assertEqual(self.product_product.carbon_in_mode, "auto")
        self.product_product.write(
            {
                "carbon_in_distribution_id": self.env["carbon.distribution"]
                ._create_single_factor(self.carbon_factor_a)
                .id,
            }
        )
        self.assertTrue(self.product_product.carbon_in_is_manual)
        self.assertEqual(self.product_product.carbon_in_mode, "manual")
        self.product_product.carbon_in_distribution_id = False
        self.assertFalse(self.product_product.carbon_in_is_manual)
        self.assertEqual(self.product_product.carbon_in_mode, "auto")

    def test_distribution_must_total_100(self):
        with self.assertRaises(ValidationError):
            self.env["carbon.distribution"].create(
                dict(
                    name="Invalid",
                    carbon_distribution_line_ids=[
                        Command.create(
                            dict(factor_id=self.carbon_factor_b.id, percentage=0.5)
                        ),
                    ],
                )
            )

    def test_factor_value(self):
        self.product_product.write(
            {
                "carbon_out_distribution_id": self.carbon_distribution.id,
            }
        )
        # 6 * 0.3 + 10 * 0.7
        self.assertAlmostEqual(self.product_product.carbon_out_factor_value, 8.8)
