-- Run once in the Supabase SQL editor.
create table if not exists runs (
  run_id text primary key,
  metrics jsonb not null,
  report_md text,
  created_at timestamptz default now()
);
create table if not exists bugs (
  run_id text references runs(run_id) on delete cascade,
  signature text,
  data jsonb not null,
  primary key (run_id, signature)
);
alter table runs enable row level security;
alter table bugs enable row level security;
-- Public dashboard: read-only for the anon key. Writes use the service key from your PC / CI.
create policy "public read runs" on runs for select using (true);
create policy "public read bugs" on bugs for select using (true);
-- Storage: create a PUBLIC bucket named "clips" in the dashboard (Storage > New bucket).
