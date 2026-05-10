import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    # Telegram
    bot_token: str
    # aa.mts.ru
    api_key: str
    domain: str
    trunk_id: str
    base_url: str
    # Наша БД
    database_url: str
    # Infobot (внешняя БД)
    infobot_dsn: str
    infobot_recording_query: str
    infobot_recording_mode: str   # 'file_path' | 'bytea'
    # Синхронизация
    sync_interval_sec: int
    sync_days: int

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            bot_token=os.environ["BOT_TOKEN"],
            api_key=os.environ["AA_API_KEY"],
            domain=os.environ["AA_DOMAIN"],
            trunk_id=os.environ["AA_TRUNK_ID"],
            base_url=os.getenv("AA_BASE_URL", "https://aa.mts.ru/api/ac20"),
            database_url=os.environ["DATABASE_URL"],
            infobot_dsn=os.getenv("INFOBOT_DB_DSN", ""),
            infobot_recording_query=os.getenv(
                "INFOBOT_RECORDING_QUERY",
                "SELECT file_path FROM calls WHERE call_id=$1",
            ),
            infobot_recording_mode=os.getenv("INFOBOT_RECORDING_MODE", "file_path"),
            sync_interval_sec=int(os.getenv("SYNC_INTERVAL_SEC", "300")),
            sync_days=int(os.getenv("SYNC_DAYS", "14")),
        )

    @property
    def infobot_enabled(self) -> bool:
        return bool(self.infobot_dsn)
