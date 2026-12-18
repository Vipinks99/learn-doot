from django.conf import settings


class AppLabelRouter:
    """Route each Django app to the datastore that serves its purpose.

    Mapping comes from settings.DATABASE_APP_ROUTES ({app_label: alias});
    unmapped apps use "default". Cross-alias relations are refused.
    """

    def _alias(self, app_label: str) -> str:
        return settings.DATABASE_APP_ROUTES.get(app_label, "default")

    def db_for_read(self, model, **hints):
        return self._alias(model._meta.app_label)

    def db_for_write(self, model, **hints):
        return self._alias(model._meta.app_label)

    def allow_relation(self, obj1, obj2, **hints):
        return self._alias(obj1._meta.app_label) == self._alias(obj2._meta.app_label)

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return db == self._alias(app_label)
