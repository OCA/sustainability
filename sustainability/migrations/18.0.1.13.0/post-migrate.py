# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import logging

from psycopg2 import sql

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """`carbon_*_is_manual` is now computed from the distribution (lines or
    template). Set it in SQL, and only recompute the mode (fallback search)
    of the records whose value changed.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    for model_name in env.registry.descendants(["carbon.mixin"], "_inherit"):
        model = env[model_name]
        if model._abstract or model._transient or not model._auto:
            continue
        for carbon_type in model._carbon_types:
            manual = f"carbon_{carbon_type}_is_manual"
            template = f"carbon_{carbon_type}_distribution_template_id"
            cr.execute(
                sql.SQL(
                    """
                    UPDATE {table} rec
                    SET {manual} = new.value
                    FROM (
                        SELECT r.id, (
                            r.{template} IS NOT NULL OR EXISTS (
                                SELECT 1 FROM carbon_distribution_line line
                                WHERE line.res_model = %(model)s
                                    AND line.res_id = r.id
                                    AND line.carbon_type = %(carbon_type)s
                            )
                        ) AS value,
                        COALESCE(r.{manual}, FALSE) AS old_value
                        FROM {table} r
                    ) new
                    WHERE new.id = rec.id
                        AND rec.{manual} IS DISTINCT FROM new.value
                    RETURNING rec.id, new.old_value IS DISTINCT FROM new.value
                    """
                ).format(
                    table=sql.Identifier(model._table),
                    manual=sql.Identifier(manual),
                    template=sql.Identifier(template),
                ),
                {"model": model_name, "carbon_type": carbon_type},
            )
            # NULL -> False (columns pre-created by the pre_init_hook) is no
            # real change: no need to recompute the mode
            ids = [rec_id for rec_id, changed in cr.fetchall() if changed]
            _logger.info("%s: %s changed on %s records", model_name, manual, len(ids))
            if ids:
                records = model.browse(ids)
                records.invalidate_recordset([manual])
                env.add_to_compute(model._fields[f"carbon_{carbon_type}_mode"], records)
    env.flush_all()
