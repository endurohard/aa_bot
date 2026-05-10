-- Агенты из aa.mts.ru
CREATE TABLE IF NOT EXISTS agents (
    agent_id        INTEGER PRIMARY KEY,
    name            VARCHAR(200),
    login           VARCHAR(200),
    trunk_id        VARCHAR(50),
    office_position VARCHAR(200),
    role            INTEGER,
    short_number    VARCHAR(50),
    sim_number      VARCHAR(50),
    other_number    VARCHAR(50),   -- мобильный/внешний номер агента
    synced_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Очереди из aa.mts.ru
CREATE TABLE IF NOT EXISTS queues (
    queue_id     INTEGER PRIMARY KEY,
    name         VARCHAR(200),
    short_number VARCHAR(50),
    calling_type INTEGER,
    agents_count INTEGER,
    synced_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Звонки из aa.mts.ru (статистика)
CREATE TABLE IF NOT EXISTS calls (
    call_id          BIGINT PRIMARY KEY,
    start_time       TIMESTAMPTZ NOT NULL,
    trunk_id         VARCHAR(50),
    an               VARCHAR(50),        -- A-номер (звонящий)
    an_name          VARCHAR(200),
    dn               VARCHAR(50),        -- D-номер (принявший)
    dn_name          VARCHAR(200),       -- имя/очередь принявшего
    via              VARCHAR(50),
    duration         INTEGER NOT NULL DEFAULT 0,   -- полная длительность сек
    wait             INTEGER NOT NULL DEFAULT 0,   -- время ожидания сек
    rec_dur          INTEGER NOT NULL DEFAULT 0,   -- длина записи сек
    rel              INTEGER NOT NULL DEFAULT 0,   -- код завершения

    -- Вычисляемые поля (обновляются при upsert)
    is_missed        BOOLEAN NOT NULL DEFAULT FALSE,
    -- TRUE если duration>0 && rec_dur==0 (агент ответил с мобильного)
    answered_mobile  BOOLEAN NOT NULL DEFAULT FALSE,
    -- источник записи после проверки: 'aa', 'infobot', NULL
    recording_source VARCHAR(20),

    synced_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS calls_start_time_idx ON calls (start_time DESC);
CREATE INDEX IF NOT EXISTS calls_is_missed_idx  ON calls (is_missed) WHERE is_missed = TRUE;
CREATE INDEX IF NOT EXISTS calls_an_idx         ON calls (an);
CREATE INDEX IF NOT EXISTS calls_trunk_idx      ON calls (trunk_id);
