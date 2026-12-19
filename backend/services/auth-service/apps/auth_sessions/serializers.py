from rest_framework import serializers

from common.http import ip_prefix


def user_payload(user) -> dict:
    return {
        "id": str(user.pk),
        "email": user.email,
        "full_name": user.full_name,
        "email_verified": user.email_verified,
    }


class SessionSerializer(serializers.Serializer):
    """An active refresh family, as shown on the sessions page (LLD §5.10)."""

    id = serializers.UUIDField(source="family_id")
    auth_method = serializers.CharField()
    created_at = serializers.DateTimeField(source="family_started_at")
    last_used_at = serializers.DateTimeField(source="issued_at")
    expires_at = serializers.DateTimeField()
    ip_network = serializers.SerializerMethodField()
    user_agent = serializers.CharField()
    current = serializers.SerializerMethodField()

    def get_ip_network(self, obj) -> str | None:
        return ip_prefix(obj.ip_address)

    def get_current(self, obj) -> bool:
        return str(obj.family_id) == self.context.get("current_family_id")
