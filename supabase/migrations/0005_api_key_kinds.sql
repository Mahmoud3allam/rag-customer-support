-- Two kinds of API key per tenant (the same model Stripe uses):
--   publishable (pk_...)  embedded in the client's website for the chat widget. Anyone can
--                         see it in the page source, so it can ONLY chat.
--   secret      (sk_...)  kept on the client's server: upload/delete documents, read usage
--                         and escalations.
alter table public.api_keys
    add column kind text not null default 'secret'
    check (kind in ('publishable', 'secret'));
