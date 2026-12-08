-- Per-tenant settings, so one platform can host different kinds of assistants, safely in public.
--
-- assistant_brief   who the bot is and what it covers (replaces the default
--                   "customer support assistant for <company>" opening of the prompt)
-- handoff_message   what the bot says when it can't answer (default: "passed to our support team")
-- allowed_origins   websites allowed to use this tenant's publishable key, e.g.
--                   {https://mahmoudallam.dev}. Empty = any origin (fine for local demos).
-- daily_budget_usd  maximum Claude spend per UTC day; after that, chat replies "come back later".
alter table public.tenants
    add column assistant_brief  text,
    add column handoff_message  text,
    add column allowed_origins  text[] not null default '{}',
    add column daily_budget_usd numeric(10, 2) not null default 1.00;
