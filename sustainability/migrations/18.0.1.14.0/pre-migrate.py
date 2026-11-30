# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import logging

from openupgradelib import openupgrade
from psycopg2 import sql

_logger = logging.getLogger(__name__)

LEGACY_COLUMNS = {
    "legacy_res_model": "varchar",
    "legacy_res_id": "integer",
    "legacy_carbon_type": "varchar",
}


def _carbon_tables(cr, carbon_type):
    """(model, table) of the carbon mixin models having `carbon_type`"""
    cr.execute(
        "SELECT model FROM ir_model_fields WHERE name = %s AND store",
        (f"carbon_{carbon_type}_is_manual",),
    )
    return [
        (model, model.replace(".", "_"))
        for (model,) in cr.fetchall()
        if openupgrade.table_exists(cr, model.replace(".", "_"))
    ]


def _link_distributions(cr, carbon_type):
    """Link each record to a distribution: its template, or a new distribution
    holding its own lines."""
    distribution_column = f"carbon_{carbon_type}_distribution_id"
    template_column = f"carbon_{carbon_type}_distribution_template_id"
    for model, table in _carbon_tables(cr, carbon_type):
        query_args = {
            "table": sql.Identifier(table),
            "distribution": sql.Identifier(distribution_column),
            "template": sql.Identifier(template_column),
        }
        if not openupgrade.column_exists(cr, table, distribution_column):
            openupgrade.logged_query(
                cr,
                sql.SQL("ALTER TABLE {table} ADD COLUMN {distribution} integer").format(
                    **query_args
                ),
            )
        # The template (now a distribution) is shared as is: its lines
        # copied on the record are deleted later on
        openupgrade.logged_query(
            cr,
            sql.SQL(
                "UPDATE {table} SET {distribution} = {template} "
                "WHERE {template} IS NOT NULL"
            ).format(**query_args),
        )
        params = {"model": model, "carbon_type": carbon_type}
        openupgrade.logged_query(
            cr,
            sql.SQL(
                """
                INSERT INTO carbon_distribution (
                    name, legacy_res_model, legacy_res_id, legacy_carbon_type,
                    create_uid, create_date, write_uid, write_date
                )
                SELECT
                    %(model)s || ',' || rec.id || ' (' || %(carbon_type)s || ')',
                    %(model)s, rec.id, %(carbon_type)s,
                    1, now() AT TIME ZONE 'UTC', 1, now() AT TIME ZONE 'UTC'
                FROM {table} rec
                WHERE rec.{template} IS NULL
                    AND EXISTS (
                        SELECT 1 FROM carbon_distribution_line line
                        WHERE line.res_model = %(model)s
                            AND line.res_id = rec.id
                            AND line.carbon_type = %(carbon_type)s
                    )
                """
            ).format(**query_args),
            params,
        )
        openupgrade.logged_query(
            cr,
            """
            UPDATE carbon_distribution_line line
            SET distribution_id = dist.id
            FROM carbon_distribution dist
            WHERE dist.legacy_res_model = %(model)s
                AND dist.legacy_carbon_type = %(carbon_type)s
                AND line.res_model = dist.legacy_res_model
                AND line.res_id = dist.legacy_res_id
                AND line.carbon_type = dist.legacy_carbon_type
            """,
            params,
        )
        openupgrade.logged_query(
            cr,
            sql.SQL(
                """
                UPDATE {table} rec
                SET {distribution} = dist.id
                FROM carbon_distribution dist
                WHERE dist.legacy_res_model = %(model)s
                    AND dist.legacy_carbon_type = %(carbon_type)s
                    AND dist.legacy_res_id = rec.id
                """
            ).format(**query_args),
            params,
        )


def migrate(cr, version):
    openupgrade.rename_models(
        cr, [("carbon.distribution.template", "carbon.distribution")]
    )
    openupgrade.rename_tables(
        cr, [("carbon_distribution_template", "carbon_distribution")]
    )
    openupgrade.rename_xmlids(
        cr,
        [
            (
                f"sustainability.carbon_distribution_template_{name}",
                f"sustainability.carbon_distribution_{name}",
            )
            for name in ("form", "action", "menu", "rule_access")
        ],
    )
    openupgrade.logged_query(
        cr, "ALTER TABLE carbon_distribution_line ADD COLUMN distribution_id integer"
    )
    # Template lines already belong to the template, now a distribution
    openupgrade.logged_query(
        cr,
        """
        UPDATE carbon_distribution_line SET distribution_id = res_id
        WHERE carbon_type = 'template'
        """,
    )
    for column, column_type in LEGACY_COLUMNS.items():
        openupgrade.logged_query(
            cr,
            sql.SQL("ALTER TABLE carbon_distribution ADD COLUMN {} {}").format(
                sql.Identifier(column), sql.SQL(column_type)
            ),
        )
    for carbon_type in ("in", "out"):
        _link_distributions(cr, carbon_type)
    # Lines copied from templates, and orphans
    openupgrade.logged_query(
        cr, "DELETE FROM carbon_distribution_line WHERE distribution_id IS NULL"
    )
    # Lines now only belong to a distribution (NOT NULL columns would block
    # new lines until the end of the upgrade)
    openupgrade.drop_columns(
        cr,
        [
            ("carbon_distribution_line", column)
            for column in (
                "res_model_id",
                "res_model",
                "res_id",
                "res_in_id",
                "res_out_id",
                "carbon_type",
            )
        ],
    )
