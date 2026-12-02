class YadunexRouter:
    """Migrations run only through the table-owner alias. Runtime traffic uses `default` (RLS-bound).

    The data-placement extension (dedicated tenant DBs, ADR-002) plugs in here: db_for_read/db_for_write
    will look up the active tenant's placement alias.
    """

    def db_for_read(self, model, **hints):
        return "default"

    def db_for_write(self, model, **hints):
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        return True

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == "owner"
