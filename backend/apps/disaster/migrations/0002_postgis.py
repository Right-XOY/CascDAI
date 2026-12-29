from django.db import migrations


def create(apps, editor):
    if editor.connection.vendor != "postgresql":
        return
    editor.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    for table, field, geom in [
        ("disaster_events", "location", "Point"),
        ("disaster_events", "gully_location", "Point"),
        ("regions", "boundary", "MultiPolygon"),
        ("datasets", "spatial_extent", "Polygon"),
    ]:
        expr = (
            f"ST_SetSRID(ST_MakePoint(({field}->>'lon')::float8,({field}->>'lat')::float8),4326)"
            if geom == "Point"
            else f"ST_SetSRID(ST_GeomFromGeoJSON({field}::text),4326)"
        )
        editor.execute(
            f"ALTER TABLE {table} ADD COLUMN {field}_geom geometry({geom},4326) GENERATED ALWAYS AS ({expr}) STORED"
        )
        editor.execute(f"CREATE INDEX {table}_{field}_gist ON {table} USING gist({field}_geom)")
    for field in ("tags", "metric_keys"):
        editor.execute(f"CREATE INDEX knowledge_{field} ON knowledge_cards USING gin({field})")


def drop(apps, editor):
    if editor.connection.vendor == "postgresql":
        editor.execute(
            "ALTER TABLE disaster_events DROP COLUMN location_geom, DROP COLUMN gully_location_geom"
        )
        editor.execute("ALTER TABLE regions DROP COLUMN boundary_geom")
        editor.execute("ALTER TABLE datasets DROP COLUMN spatial_extent_geom")
        editor.execute("DROP INDEX knowledge_tags, knowledge_metric_keys")


class Migration(migrations.Migration):
    dependencies = [("disaster", "0001_initial"), ("knowledge", "0001_initial")]
    operations = [migrations.RunPython(create, drop)]
