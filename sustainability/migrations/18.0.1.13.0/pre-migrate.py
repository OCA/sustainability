# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
import logging

from psycopg2 import sql

_logger = logging.getLogger(__name__)


def _tables_with_columns(cr, *columns):
    cr.execute(
        """
        SELECT table_name
        FROM information_schema.columns
        WHERE table_schema = current_schema() AND column_name IN %s
        GROUP BY table_name
        HAVING count(*) = %s
        """,
        (columns, len(columns)),
    )
    return [table for (table,) in cr.fetchall()]


def _clear_unused_templates(cr, carbon_type):
    """`carbon_*_use_distribution` is removed: the distribution template now
    always applies. Drop templates that were ignored (use_distribution unset),
    so they don't override the existing single-factor distribution lines.
    """
    use_column = f"carbon_{carbon_type}_use_distribution"
    template_column = f"carbon_{carbon_type}_distribution_template_id"
    for table in _tables_with_columns(cr, use_column, template_column):
        cr.execute(
            sql.SQL(
                "UPDATE {table} SET {template} = NULL "
                "WHERE {template} IS NOT NULL AND {use} IS NOT TRUE"
            ).format(
                table=sql.Identifier(table),
                template=sql.Identifier(template_column),
                use=sql.Identifier(use_column),
            )
        )
        _logger.info(
            "%s: unset %s on %s records without distribution",
            table,
            template_column,
            cr.rowcount,
        )


def _clear_unset_records(cr, carbon_type):
    """Unsetting the carbon mode didn't clear the factor, template or lines.
    `carbon_*_is_manual` is now computed from them: clear them on unset records
    so they keep using the fallback.
    """
    manual_column = f"carbon_{carbon_type}_is_manual"
    cr.execute(
        "SELECT model FROM ir_model_fields WHERE name = %s AND store",
        (manual_column,),
    )
    for (model,) in cr.fetchall():
        table = model.replace(".", "_")
        if table not in _tables_with_columns(cr, manual_column):
            continue
        for column in (
            f"carbon_{carbon_type}_factor_id",
            f"carbon_{carbon_type}_distribution_template_id",
        ):
            if table not in _tables_with_columns(cr, manual_column, column):
                continue
            cr.execute(
                sql.SQL(
                    "UPDATE {table} SET {column} = NULL "
                    "WHERE {column} IS NOT NULL AND {manual} IS NOT TRUE"
                ).format(
                    table=sql.Identifier(table),
                    column=sql.Identifier(column),
                    manual=sql.Identifier(manual_column),
                )
            )
            _logger.info("%s: unset %s on %s unset records", table, column, cr.rowcount)
        cr.execute(
            sql.SQL(
                """
                DELETE FROM carbon_distribution_line line
                USING {table} rec
                WHERE line.res_model = %(model)s
                    AND line.res_id = rec.id
                    AND line.carbon_type = %(carbon_type)s
                    AND rec.{manual} IS NOT TRUE
                """
            ).format(
                table=sql.Identifier(table),
                manual=sql.Identifier(manual_column),
            ),
            {"model": model, "carbon_type": carbon_type},
        )
        _logger.info(
            "%s: deleted %s distribution lines of unset records",
            table,
            cr.rowcount,
        )


def _factor_to_distribution_line(cr, carbon_type):
    """`carbon_*_factor_id` is removed: convert it into a 100% distribution
    line on records having no distribution line of that carbon type yet.
    """
    factor_column = f"carbon_{carbon_type}_factor_id"
    res_type_column = f"res_{carbon_type}_id"
    cr.execute(
        """
        SELECT imf.model, imf.model_id
        FROM ir_model_fields imf
        WHERE imf.name = %s AND imf.store
        """,
        (factor_column,),
    )
    for model, model_id in cr.fetchall():
        table = model.replace(".", "_")
        if table not in _tables_with_columns(cr, factor_column):
            continue
        cr.execute(
            sql.SQL(
                """
                INSERT INTO carbon_distribution_line (
                    res_model_id, res_model, res_id, {res_type_column},
                    factor_id, percentage, carbon_type,
                    create_uid, create_date, write_uid, write_date
                )
                SELECT
                    %(model_id)s, %(model)s, rec.id, rec.id,
                    rec.{factor}, 1, %(carbon_type)s,
                    1, now() AT TIME ZONE 'UTC', 1, now() AT TIME ZONE 'UTC'
                FROM {table} rec
                WHERE rec.{factor} IS NOT NULL
                    AND NOT EXISTS (
                        SELECT 1 FROM carbon_distribution_line line
                        WHERE line.res_model = %(model)s
                            AND line.{res_type_column} = rec.id
                            AND line.carbon_type = %(carbon_type)s
                    )
                """
            ).format(
                table=sql.Identifier(table),
                factor=sql.Identifier(factor_column),
                res_type_column=sql.Identifier(res_type_column),
            ),
            {"model_id": model_id, "model": model, "carbon_type": carbon_type},
        )
        _logger.info(
            "%s: %s %s converted into distribution lines",
            table,
            cr.rowcount,
            factor_column,
        )


def migrate(cr, version):
    for carbon_type in ("in", "out"):
        _clear_unset_records(cr, carbon_type)
        _clear_unused_templates(cr, carbon_type)
        _factor_to_distribution_line(cr, carbon_type)
