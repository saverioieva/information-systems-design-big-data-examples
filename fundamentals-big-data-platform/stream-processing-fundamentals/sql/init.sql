CREATE TABLE runs (run_id text PRIMARY KEY, max_ts bigint, accepted integer NOT NULL DEFAULT 0);
CREATE TABLE events (run_id text NOT NULL REFERENCES runs, event_id text NOT NULL, event_ts bigint NOT NULL, amount_cents integer NOT NULL, processing_ts timestamptz NOT NULL DEFAULT now(), late boolean NOT NULL, PRIMARY KEY(run_id,event_id));
CREATE TABLE windows (run_id text NOT NULL REFERENCES runs, kind text NOT NULL, start_at bigint NOT NULL, end_at bigint NOT NULL, orders integer NOT NULL, revenue_cents bigint NOT NULL, PRIMARY KEY(run_id,kind,start_at));
