import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv('DATABASE_URL', 'mysql+pymysql://tem:tem_dev_password@127.0.0.1:3306/tem_agent?charset=utf8mb4'))
    storage_dir: Path = field(default_factory=lambda: Path(os.getenv('STORAGE_DIR', './data')).resolve())
    frontend_dir: Path = field(default_factory=lambda: Path(os.getenv('FRONTEND_DIR', '../frontend/dist')).resolve())
    provider: str = field(default_factory=lambda: os.getenv('GENERATION_PROVIDER', 'codex'))
    llm_base_url: str = field(default_factory=lambda: os.getenv('LLM_BASE_URL', ''))
    llm_model: str = field(default_factory=lambda: os.getenv('LLM_MODEL', ''))
    llm_api_key: str = field(default_factory=lambda: os.getenv('LLM_API_KEY', ''))
    llm_vision: bool = field(default_factory=lambda: os.getenv('LLM_VISION', 'false').lower() == 'true')
    max_upload: int = 40 * 1024 * 1024
    max_pixels: int = 40_000_000

    def __post_init__(self):
        if self.provider not in ('codex', 'openai_compatible'):
            raise ValueError('GENERATION_PROVIDER must be codex or openai_compatible.')
        if self.provider == 'openai_compatible' and (not self.llm_base_url or not self.llm_model):
            raise ValueError('Set LLM_BASE_URL and LLM_MODEL for automatic generation.')
