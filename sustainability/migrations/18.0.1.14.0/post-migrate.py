# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import logging
from collections import defaultdict

from openupgradelib import openupgrade
from psycopg2 import sql

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def _name_migrated_distributions(env):
    """Distributions created from the records' own lines are named after them"""
    env.cr.execute(
        """
        SELECT id, legacy_res_model, legacy_res_id, legacy_carbon_type
        FROM carbon_distribution
        WHERE legacy_res_model IS NOT NULL
        """
    )
    by_model = defaultdict(list)
    for dist_id, model, res_id, carbon_type in env.cr.fetchall():
        by_model[model].append((dist_id, res_id, carbon_type))
    type_names = {"in": env._("Purchases"), "out": env._("Sales")}
    for model, rows in by_model.items():
        if model not in env:
            continue
        records = (
            env[model]
            .with_context(active_test=False)
            .browse([res_id for _dist_id, res_id, _carbon_type in rows])
        )
        names = {record.id: record.display_name for record in records.exists()}
        env.cr.executemany(
            "UPDATE carbon_distribution SET name = %s WHERE id = %s",
            [
                (f"{names[res_id]} ({type_names[carbon_type]})", dist_id)
                for dist_id, res_id, carbon_type in rows
                if res_id in names
            ],
        )
    openupgrade.drop_columns(
        env.cr,
        [
            ("carbon_distribution", column)
            for column in ("legacy_res_model", "legacy_res_id", "legacy_carbon_type")
        ],
    )


def _sync_is_manual(env):
    """`carbon_*_is_manual` is now computed from `carbon_*_distribution_id`.
    Set it in SQL, and only recompute the mode of the records it changed on.
    """
    for model_name in env.registry.descendants(["carbon.mixin"], "_inherit"):
        model = env[model_name]
        if model._abstract or model._transient or not model._auto:
            continue
        for carbon_type in model._carbon_types:
            manual = f"carbon_{carbon_type}_is_manual"
            env.cr.execute(
                sql.SQL(
                    """
                    UPDATE {table}
                    SET {manual} = {distribution} IS NOT NULL
                    WHERE COALESCE({manual}, FALSE) != ({distribution} IS NOT NULL)
                    RETURNING id
                    """
                ).format(
                    table=sql.Identifier(model._table),
                    manual=sql.Identifier(manual),
                    distribution=sql.Identifier(
                        f"carbon_{carbon_type}_distribution_id"
                    ),
                )
            )
            ids = [row[0] for row in env.cr.fetchall()]
            _logger.info("%s: %s changed on %s records", model_name, manual, len(ids))
            if ids:
                records = model.browse(ids)
                records.invalidate_recordset([manual])
                env.add_to_compute(model._fields[f"carbon_{carbon_type}_mode"], records)
    env.flush_all()


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _name_migrated_distributions(env)
    _sync_is_manual(env)
