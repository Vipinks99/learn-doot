from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.security.keys import (
    KeyRotationError,
    bootstrap_signing_key,
    generate_next_key,
    promote_next_key,
    retire_expired_keys,
)
from apps.security.models import SigningKey


class Command(BaseCommand):
    help = "Manage JWT signing keys: generate | promote | retire | bootstrap | list (LLD §4.4)."

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest="action", required=True)

        generate = sub.add_parser("generate", help="Create a 'next' key (published, not signing).")
        generate.add_argument("--key-dir", type=Path, help="Where to write the private PEM.")
        generate.add_argument(
            "--ref", help="Runtime reference instead of the written file, e.g. env:JWT_PRIVATE_KEY"
        )

        promote = sub.add_parser("promote", help="'next' -> 'active'; 'active' -> 'retiring'.")
        promote.add_argument("--force", action="store_true", help="Skip the JWKS cache wait.")

        sub.add_parser("retire", help="'retiring' keys past retire_after -> 'retired'.")

        bootstrap = sub.add_parser("bootstrap", help="Create and activate a key if none active.")
        bootstrap.add_argument("--key-dir", type=Path)

        sub.add_parser("list", help="Show keys and status.")

    def handle(self, *args, action, **options):
        try:
            getattr(self, f"_{action}")(**options)
        except KeyRotationError as exc:
            raise CommandError(str(exc)) from exc

    def _generate(self, key_dir=None, ref=None, **_):
        key = generate_next_key(key_dir=key_dir, ref=ref)
        self.stdout.write(f"Created next key {key.kid}; runtime reference: {key.private_key_ref}")
        if ref:
            self.stdout.write(
                "Move the generated PEM into the referenced secret, then delete the file."
            )

    def _promote(self, force=False, **_):
        key = promote_next_key(force=force)
        self.stdout.write(f"Promoted {key.kid} to active.")

    def _retire(self, **_):
        kids = retire_expired_keys()
        self.stdout.write(f"Retired: {', '.join(kids) or 'none'}")

    def _bootstrap(self, key_dir=None, **_):
        key = bootstrap_signing_key(key_dir=key_dir)
        self.stdout.write(f"Activated {key.kid}." if key else "Active key already present.")

    def _list(self, **_):
        for key in SigningKey.objects.order_by("created_at"):
            self.stdout.write(f"{key.kid}  {key.status:<8}  {key.private_key_ref}")
