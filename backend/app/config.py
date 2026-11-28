from functools import lru_cache
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEMO_SECRET = "local-fictional-demo-only-change-this-secret-before-deployment"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: str = "development"
    database_url: str = "sqlite:///./context.db"
    neo4j_uri: str = ""
    neo4j_user: str = "neo4j"
    neo4j_password: str = "context-demo-password"
    neo4j_database: str = "neo4j"
    jwt_secret: str = DEMO_SECRET
    token_minutes: int = 60
    demo_mode: bool = True
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    dataset_path: str = "datasets/PS01_Missing_Context.xlsx"
    dataset_mapping: str = "datasets/mapping.json"
    frontend_dist: str = "../frontend/dist"
    embeddings_enabled: bool = False
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    upload_limit_bytes: int = 5_000_000
    context_max_bytes: int = 60_000
    graph_retry_seconds: int = 10
    slack_client_id: str = ""
    slack_client_secret: SecretStr = SecretStr("")
    slack_redirect_uri: str = ""
    slack_bot_token: SecretStr = SecretStr("")
    local_answer_model: str = ""

    @model_validator(mode="after")
    def production_guards(self):
        if self.environment == "judge-demo":
            if (
                not self.demo_mode
                or self.database_url != "sqlite:////tmp/lore-judges.db"
                or self.dataset_path != "datasets/PS01_Missing_Context.xlsx"
                or self.dataset_mapping != "datasets/mapping.json"
                or self.neo4j_uri
                or self.slack_bot_token.get_secret_value()
                or self.slack_client_secret.get_secret_value()
                or self.jwt_secret == DEMO_SECRET
                or len(self.jwt_secret) < 32
            ):
                raise ValueError("Judge demo requires isolated SQLite, bundled data, and a unique JWT secret")
        if self.environment == "production":
            if self.demo_mode or self.jwt_secret == DEMO_SECRET or len(self.jwt_secret) < 32:
                raise ValueError(
                    "Production requires demo_mode=false and a unique JWT secret of 32+ characters"
                )
            if not self.database_url.startswith("postgresql") or not self.neo4j_uri:
                raise ValueError("Production requires PostgreSQL and Neo4j")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
