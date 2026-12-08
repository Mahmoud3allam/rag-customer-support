-- Turn on pgvector: adds the `vector` column type and similarity operators
-- (<=> cosine distance, <-> L2 distance, <#> negative inner product).
-- Supabase convention: extensions live in their own schema, not `public`.
create extension if not exists vector with schema extensions;
