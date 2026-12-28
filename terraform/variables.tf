variable "project_id" {
  description = "Google Cloud Project ID where OKF Semantic Guardian is deployed."
  type        = string
}

variable "region" {
  description = "Google Cloud region for Cloud Run, Secret Manager, and Artifact Registry."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Cloud Run service name for OKF Semantic Guardian."
  type        = string
  default     = "okf-semantic-guardian"
}

variable "gemini_api_key_secret_id" {
  description = "Secret Manager ID holding the Gemini API key (never hardcoded)."
  type        = string
  default     = "okf-guardian-gemini-api-key"
}

variable "container_image" {
  description = "Artifact Registry container image URI built for the ADK agent service."
  type        = string
  default     = "us-central1-docker.pkg.dev/PROJECT_ID/okf-semantic-guardian/agent:latest"
}
