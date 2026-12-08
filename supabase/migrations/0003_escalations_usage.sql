-- Support-agent tables.
--
-- escalations:  questions the bot could not answer from the docs, handed to a human.
--               This list is also the client's "what's missing from our help center" report.
-- usage_events: one row per Claude call, with tokens and cost, so we can bill/limit each client.

create table public.escalations (
    id            uuid primary key default gen_random_uuid(),
    tenant_id     uuid not null references public.tenants(id) on delete cascade,
    thread_id     text not null,                 -- the conversation it came from
    question      text not null,
    search_query  text,                          -- what we searched for (after rewriting)
    status        text not null default 'open' check (status in ('open', 'resolved')),
    created_at    timestamptz not null default now()
);

create table public.usage_events (
    id                 bigint generated always as identity primary key,
    tenant_id          uuid not null references public.tenants(id) on delete cascade,
    thread_id          text,
    model              text not null,
    input_tokens       integer not null default 0,   -- uncached input
    cache_read_tokens  integer not null default 0,
    cache_write_tokens integer not null default 0,
    output_tokens      integer not null default 0,
    cost_usd           numeric(12, 6) not null default 0,
    created_at         timestamptz not null default now()
);

create index escalations_tenant_status_idx on public.escalations (tenant_id, status, created_at desc);
create index usage_events_tenant_time_idx on public.usage_events (tenant_id, created_at);

alter table public.escalations  enable row level security;
alter table public.usage_events enable row level security;
