-- Пример схемы infobot (для локального dev-стенда).
-- Реальная схема зависит от вашей инсталляции infobot.

CREATE TABLE IF NOT EXISTS calls (
    call_id     BIGINT PRIMARY KEY,
    started_at  TIMESTAMPTZ,
    caller      VARCHAR(50),
    callee      VARCHAR(50),
    duration    INTEGER,
    file_path   TEXT,         -- путь к файлу на диске / NFS
    audio       BYTEA         -- или бинарные данные напрямую
);
