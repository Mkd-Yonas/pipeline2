# core/source_manager.py

import yaml
import os


class SourceManager:
    """
    datasets.yaml 관리
    """

    def __init__(self, config_path):

        if not os.path.exists(config_path):
            raise FileNotFoundError(f"{config_path} not found")

        with open(config_path, "r") as f:
            cfg = yaml.safe_load(f)

        if cfg is None or "datasets" not in cfg:
            raise ValueError("datasets.yaml must contain 'datasets'")

        self.sources = cfg["datasets"]

        self._validate_sources()

    def _validate_sources(self):

        required_fields = [
            "hf_name",
            "config",
            "split",
            "field",
            "domain",
            "streaming"
        ]

        for name, src in self.sources.items():

            for field in required_fields:
                if field not in src:
                    raise ValueError(
                        f"{name} missing field: {field}"
                    )

    def list_sources(self):
        return self.sources

    def get_source(self, name):
        return self.sources.get(name)