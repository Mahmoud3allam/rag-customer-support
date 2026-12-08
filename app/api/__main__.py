"""API helper CLI.

  python -m app.api create-key acme publishable    # prints a new pk_live_... key (shown once)
  python -m app.api create-key acme secret         # prints a new sk_live_... key (shown once)
  python -m app.api configure-tenant portfolio --name "Mahmoud Allam" \
      --brief-file tenant_data/portfolio-assistant.md --handoff "..." \
      --origins https://mahmoudallam.dev https://www.mahmoudallam.dev --budget 1.00

Same as POST /admin/tenants/{slug}/keys, but straight against the database (no server needed).
"""

import argparse
import sys
from pathlib import Path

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
    configure = commands.add_parser("configure-tenant", help="create/update a tenant's settings")
    configure.add_argument("tenant")
    configure.add_argument("--name", help="display name (used when creating the tenant)")
    configure.add_argument("--brief-file", type=Path, help="text file: who the assistant is")
    configure.add_argument("--handoff", help="reply when the bot can't answer")
    configure.add_argument("--origins", nargs="*", help="websites allowed to use the pk_ key")
    configure.add_argument("--budget", type=float, help="max Claude spend per day, USD")
    args = parser.parse_args()

    if args.command == "configure-tenant":
        return configure_tenant(args)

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


def configure_tenant(args: argparse.Namespace) -> int:
    brief = args.brief_file.read_text().strip() if args.brief_file else None
    with get_engine().begin() as conn:
        repository.get_or_create_tenant(conn, args.tenant, args.name)
        repository.update_tenant_settings(conn, args.tenant, assistant_brief=brief,
                                          handoff_message=args.handoff,
                                          allowed_origins=args.origins,
                                          daily_budget_usd=args.budget)
        tenant = repository.get_tenant_by_slug(conn, args.tenant)
    print(f"Tenant '{tenant.slug}' ({tenant.name})")
    print(f"  brief:   {(tenant.assistant_brief or '(default support assistant)')[:90]}…")
    print(f"  handoff: {tenant.handoff_message or '(default)'}")
    print(f"  origins: {', '.join(tenant.allowed_origins) or '(any)'}")
    print(f"  budget:  ${tenant.daily_budget_usd:.2f} / day")
    return 0


if __name__ == "__main__":
    sys.exit(main())
