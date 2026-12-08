-- Core multi-tenant schema for the RAG customer-support platform.
--
--   tenants ──< api_keys
--      │
--      └────< documents ──< chunks (text + embedding vector)
--
-- Every row that holds client data carries tenant_id, so every query can be
-- filtered to one client. That is our main data-isolation guarantee.

-- One row per client company that buys the support bot.
create table public.tenants (
    id          uuid primary key default gen_random_uuid(),
    slug        text not null unique,          -- short name used in URLs/CLI, e.g. 'acme'
    name        text not null,                 -- display name, e.g. 'Acme Gadgets'
    created_at  timestamptz not null default now()
);

-- Keys the client's website/widget uses to call our API.
-- We store only a SHA-256 hash of the key, never the key itself
-- (same idea as storing password hashes).
create table public.api_keys (
    id          uuid primary key default gen_random_uuid(),
    tenant_id   uuid not null references public.tenants(id) on delete cascade,
    key_hash    text not null unique,
    key_prefix  text not null,                 -- first chars, e.g. 'pk_live_ab12', to recognise a key in the UI
    created_at  timestamptz not null default now(),
    revoked_at  timestamptz
);

-- One row per uploaded file / web page.
create table public.documents (
    id           uuid primary key default gen_random_uuid(),
    tenant_id    uuid not null references public.tenants(id) on delete cascade,
    source       text not null,                -- file name or URL
    content_hash text not null,                -- SHA-256 of the raw file, to skip re-ingesting unchanged files
    status       text not null default 'pending'
                 check (status in ('pending', 'processing', 'ready', 'failed')),
    error        text,
    chunk_count  integer not null default 0,
    created_at   timestamptz not null default now(),
    updated_at   timestamptz not null default now(),
    unique (tenant_id, content_hash)
);

-- The searchable pieces of each document.
-- Column names match what LangChain's PGVectorStore expects
-- (langchain_id, content, embedding, langchain_metadata), plus our own
-- metadata columns so we can filter with plain, indexed SQL.
create table public.chunks (
    langchain_id        uuid primary key,
    content             text not null,
    embedding           extensions.vector(1024) not null,   -- voyage-4 outputs 1024 numbers per text
    tenant_id           uuid not null references public.tenants(id) on delete cascade,
    document_id         uuid not null references public.documents(id) on delete cascade,
    source              text not null,
    chunk_index         integer not null,
    page                integer,
    langchain_metadata  json
);

-- HNSW = an approximate-nearest-neighbour graph index. Without it Postgres
-- compares the question against EVERY chunk (exact but slow); with it,
-- search stays fast at millions of rows. vector_cosine_ops = cosine distance (<=>),
-- the metric Voyage embeddings are designed for.
create index chunks_embedding_hnsw on public.chunks
    using hnsw (embedding extensions.vector_cosine_ops);

-- Every search is "within one tenant", so index the filter columns too.
create index chunks_tenant_idx    on public.chunks (tenant_id);
create index chunks_document_idx  on public.chunks (document_id);
create index documents_tenant_idx on public.documents (tenant_id);
create index api_keys_tenant_idx  on public.api_keys (tenant_id);

-- Row Level Security ON with no policies = Supabase's public (anon) API can't
-- read or write these tables at all. Our Python backend connects as the
-- database owner, which bypasses RLS, so only our server code touches the data.
alter table public.tenants   enable row level security;
alter table public.api_keys  enable row level security;
alter table public.documents enable row level security;
alter table public.chunks    enable row level security;
