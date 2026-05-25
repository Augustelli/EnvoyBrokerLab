CREATE TABLE IF NOT EXISTS routes (
    id SERIAL PRIMARY KEY,
    host TEXT NOT NULL,
    prefix TEXT NOT NULL DEFAULT '/',
    target TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now(),
    UNIQUE(host, prefix)
);

CREATE TABLE IF NOT EXISTS operations (
    id SERIAL PRIMARY KEY,
    route_id INTEGER REFERENCES routes(id),
    operation_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT now(),
    updated_at TIMESTAMP NOT NULL DEFAULT now()
);