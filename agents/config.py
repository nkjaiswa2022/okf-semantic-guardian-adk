"""Central configuration, model routing policy, and GCP Secret Manager resolution.

No API keys or secrets are hardcoded anywhere in this repository. Secrets are
resolved exclusively from Google Cloud Secret Manager (in production) or
environment variables (for local development), failing closed if unavailable.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parent.parent


class MissingSecretError(RuntimeError):
    """Raised when a required secret cannot be resolved from Secret Manager or env."""


class SecretManagerProvider:
    """Resolves runtime secrets via GCP Secret Manager with env-var fallback.

    Resolution order:
    1. Google Cloud Secret Manager (`projects/{project}/secrets/{name}/versions/latest`)
       when `GCP_PROJECT_ID` is configured and `google-cloud-secret-manager` is available.
    2. Environment variable (`env_var_name`) for local development / CI.
    3. Fail-closed: raises `MissingSecretError` (never returns a hardcoded literal).
    """

    def __init__(self, project_id: str | None = None) -> None:
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")

    def get_secret(
        self,
        secret_name: str,
        env_var_name: str,
        required: bool = True,
    ) -> str | None:
        """Retrieve a secret securely without logging or hardcoding its value."""
        if self.project_id and secret_name:
            try:
                from google.cloud import secretmanager  # type: ignore[import-untyped]

                client = secretmanager.SecretManagerServiceClient()
                resource_name = (
                    f"projects/{self.project_id}/secrets/{secret_name}/versions/latest"
                )
                response = client.access_secret_version(request={"name": resource_name})
                payload = response.payload.data.decode("utf-8").strip()
                if payload:
                    return payload
            except Exception:
                # Fall through to environment variable when running locally without ADC.
                pass

        env_val = os.getenv(env_var_name, "").strip()
        if env_val:
            return env_val

        if required:
            raise MissingSecretError(
                f"Required secret '{secret_name}' (env '{env_var_name}') is not configured. "
                "Provision it in GCP Secret Manager or export it in your local shell."
            )
        return None


@dataclass(frozen=True)
class ModelRoutingPolicy:
    """Explicit Gemini 4 tiered model routing policy across the 4-agent hierarchy.

    - `gemini-4-neon`: High-efficiency fast model for intent routing, frontmatter validation,
      and cross-department conflict checks.
    - `gemini-4-carbon`: Frontier reasoning model for complex DDL/policy synthesis into OKF
      and grounded NL2SQL reasoning.
    """

    flash_model: str = field(
        default_factory=lambda: os.getenv(
            "OKF_FAST_MODEL", os.getenv("OKF_FLASH_MODEL", "gemini-4-neon")
        )
    )
    pro_model: str = field(
        default_factory=lambda: os.getenv(
            "OKF_REASONING_MODEL", os.getenv("OKF_PRO_MODEL", "gemini-4-carbon")
        )
    )

    def model_for_agent(
        self,
        agent_name: Literal[
            "semantic_coordinator",
            "okf_curator_agent",
            "conflict_validator_agent",
            "governed_query_agent",
        ],
    ) -> str:
        """Return the assigned Gemini model tier for a given agent role."""
        routing_table = {
            "semantic_coordinator": self.flash_model,
            "conflict_validator_agent": self.flash_model,
            "okf_curator_agent": self.pro_model,
            "governed_query_agent": self.pro_model,
        }
        return routing_table[agent_name]


@dataclass(frozen=True)
class GuardianConfig:
    """Top-level runtime settings for OKF Semantic Guardian."""

    okf_bundle_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("OKF_BUNDLE_DIR", str(REPO_ROOT / "okf_bundle"))
        ).resolve()
    )
    warehouse_db_path: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "OKF_WAREHOUSE_DB",
                str(REPO_ROOT / "data" / "synthetic" / "enterprise_warehouse.sqlite"),
            )
        ).resolve()
    )
    session_db_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("OKF_SESSION_DB", str(REPO_ROOT / ".okf_sessions.sqlite"))
        ).resolve()
    )
    otel_service_name: str = field(
        default_factory=lambda: os.getenv("OTEL_SERVICE_NAME", "okf-semantic-guardian")
    )
    otel_exporter_endpoint: str | None = field(
        default_factory=lambda: os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or None
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    models: ModelRoutingPolicy = field(default_factory=ModelRoutingPolicy)
    secrets: SecretManagerProvider = field(default_factory=SecretManagerProvider)

    def get_gemini_api_key(self, required: bool = False) -> str | None:
        """Fetch the Gemini API key via Secret Manager or GOOGLE_API_KEY."""
        secret_name = os.getenv(
            "SECRET_MANAGER_GEMINI_KEY_NAME", "okf-guardian-gemini-api-key"
        )
        return self.secrets.get_secret(
            secret_name=secret_name,
            env_var_name="GOOGLE_API_KEY",
            required=required,
        )


DEFAULT_CONFIG = GuardianConfig()
