-- Frozen schema-v1 DDL from Step 03C; identifiers supplied only by the owned test fixture.
CREATE SCHEMA {schema};
CREATE TABLE {version_table} (
    singleton boolean PRIMARY KEY CHECK (singleton),
    version integer NOT NULL CHECK (version > 0)
);
INSERT INTO {version_table} VALUES (true, 1);
CREATE TABLE {publications} (
    revision_key bytea PRIMARY KEY CHECK (octet_length(revision_key) = 32),
    identity bytea NOT NULL,
    metadata bytea NOT NULL,
    content bytea NOT NULL CHECK (octet_length(content) > 0),
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{{64}}$'),
    publication_id bytea NOT NULL,
    published_by bytea NOT NULL,
    published_at timestamptz NOT NULL,
    state text NOT NULL CHECK (state IN ('published', 'withdrawn')),
    withdrawn_by bytea,
    withdrawn_at timestamptz,
    CHECK (revision_key = sha256(identity)),
    CHECK (content_sha256 = encode(sha256(content), 'hex')),
    CHECK (
        (state = 'published' AND withdrawn_by IS NULL AND withdrawn_at IS NULL)
        OR (state = 'withdrawn' AND withdrawn_by IS NOT NULL
            AND withdrawn_at IS NOT NULL AND withdrawn_at >= published_at)
    )
);
