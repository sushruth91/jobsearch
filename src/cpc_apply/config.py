from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / "config" / "candidate_profile.yaml").exists():
            return parent
    return Path.cwd()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    usajobs_api_key: str = ""
    usajobs_user_agent: str = "n.chandrika94@gmail.com"

    rapidapi_jsearch_key: str = ""
    rapidapi_linkedin_key: str = ""
    rapidapi_linkedin_host: str = "linkedin-data-api.p.rapidapi.com"
    serpapi_api_key: str = ""
    jooble_api_key: str = ""
    careeronestop_user_id: str = ""
    careeronestop_api_token: str = ""
    ziprecruiter_api_key: str = ""

    cpc_data_dir: str = "data"
    cpc_db_path: str = "data/jobs.db"

    # Optional Basic Auth for cloud/hosted deployments (leave blank for local use)
    dashboard_user: str = "chandrika"
    dashboard_password: str = ""

    @property
    def root_dir(self) -> Path:
        return find_project_root()

    @property
    def data_dir(self) -> Path:
        path = Path(self.cpc_data_dir)
        return path if path.is_absolute() else self.root_dir / path

    @property
    def db_path(self) -> Path:
        path = Path(self.cpc_db_path)
        return path if path.is_absolute() else self.root_dir / path

    @property
    def generated_dir(self) -> Path:
        return self.data_dir / "generated"

    @property
    def config_dir(self) -> Path:
        return self.root_dir / "config"


def load_yaml_config(filename: str, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or Settings()
    path = cfg.config_dir / filename
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_candidate_profile(settings: Settings | None = None) -> dict[str, Any]:
    return load_yaml_config("candidate_profile.yaml", settings)


def load_scoring_rules(settings: Settings | None = None) -> dict[str, Any]:
    return load_yaml_config("scoring_rules.yaml", settings)


def load_sources_config(settings: Settings | None = None) -> dict[str, Any]:
    return load_yaml_config("sources.yaml", settings)
