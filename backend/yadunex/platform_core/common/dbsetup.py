"""Database bootstrap helpers: roles and default privileges (run once per database by an operator)."""

from psycopg import sql


def grant_app_privileges(cursor, owner_role: str, app_role: str) -> None:
    """Run as `owner_role` inside the target database."""
    cursor.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(app_role)))
    cursor.execute(
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
        ).format(sql.Identifier(owner_role), sql.Identifier(app_role))
    )
    cursor.execute(
        sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {}").format(
            sql.Identifier(owner_role), sql.Identifier(app_role)
        )
    )
