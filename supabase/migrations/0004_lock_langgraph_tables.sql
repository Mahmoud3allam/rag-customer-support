-- LangGraph's checkpointer (`python -m app.agent setup`) creates its conversation-memory
-- tables in `public` with Row Level Security OFF. On Supabase, `public` is exposed through
-- the auto-generated REST API, so anyone holding the project's public anon key could read
-- customers' conversations. The security advisor flags this as an ERROR.
-- RLS on with no policies = only our backend's direct database connection can use them.
alter table public.checkpoints           enable row level security;
alter table public.checkpoint_blobs      enable row level security;
alter table public.checkpoint_writes     enable row level security;
alter table public.checkpoint_migrations enable row level security;
