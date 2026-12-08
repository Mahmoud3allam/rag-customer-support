"""API helper CLI.

  python -m app.api create-key acme publishable    # prints a new pk_live_... key (shown once)
  python -m app.api create-key acme secret         # prints a new sk_live_... key (shown once)

Same as POST /admin/tenants/{slug}/keys, but straight against the database (no server needed).
"""

import argparse
import sys

from app.api.keys import KeyKind, generate_key
from app.core.config import ConfigError
from app.db import repository
from app.db.session import get_engine


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.api", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-key", help="issue an API key for a tenant")
    create.add_argument("tenant")
    create.add_argument("kind", choices=[kind.value for kind in KeyKind])
    args = parser.parse_args()

    try:
        new_key = generate_key(KeyKind(args.kind))
        with get_engine().begin() as conn:
            tenant = repository.get_tenant_by_slug(conn, args.tenant)
            if tenant is None:
                print(f"Unknown tenant '{args.tenant}'.")
                return 1
            repository.create_api_key(conn, tenant.id, args.kind, new_key.key_hash,
                                      new_key.display_prefix)
    except ConfigError as error:
        print(f"Config problem: {error}")
        return 1

    print(f"New {args.kind} key for {tenant.name} (shown only once, store it safely):\n")
    print(f"  {new_key.plaintext}\n")
    if args.kind == KeyKind.PUBLISHABLE.value:
        print(f"Try the widget: http://127.0.0.1:8000/demo?key={new_key.plaintext}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
