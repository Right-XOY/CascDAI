"""Enforce append-only history even for queryset updates and SQL clients."""

from django.db import migrations

TABLES = (
    "analysis_snapshots",
    "snapshot_artifacts",
    "warning_assessments",
    "interpretation_reports",
)


def protect(apps, editor):
    if editor.connection.vendor != "postgresql":
        return
    editor.execute("""
    CREATE FUNCTION cascdai_protect_history() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP = 'UPDATE' AND TG_TABLE_NAME = 'analysis_snapshots' THEN
            IF OLD.status <> 'succeeded' OR
               (to_jsonb(OLD) - 'is_active') = (to_jsonb(NEW) - 'is_active') THEN
                RETURN NEW;
            END IF;
        END IF;
        RAISE EXCEPTION 'published facts are immutable' USING ERRCODE = '23514';
    END;
    $$""")
    for table in TABLES:
        editor.execute(
            f"CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION cascdai_protect_history()"
        )


def unprotect(apps, editor):
    if editor.connection.vendor == "postgresql":
        for table in TABLES:
            editor.execute(f"DROP TRIGGER protect_history ON {table}")
        editor.execute("DROP FUNCTION cascdai_protect_history()")


class Migration(migrations.Migration):
    dependencies = [("disaster", "0002_postgis"), ("report", "0001_initial")]
    operations = [migrations.RunPython(protect, unprotect)]
