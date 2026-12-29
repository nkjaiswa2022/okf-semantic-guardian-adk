terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.30"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# 1. Enable required GCP APIs for Cloud Run, Vertex AI Agent Engine, Secret Manager, and OTel
resource "google_project_service" "required_apis" {
  for_each = toset([
    "run.googleapis.com",
    "aiplatform.googleapis.com",
    "secretmanager.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudtrace.googleapis.com",
    "logging.googleapis.com",
    "storage.googleapis.com",
  ])

  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# 2. Least-privilege runtime Service Account for OKF Semantic Guardian
resource "google_service_account" "guardian_runtime" {
  account_id   = "okf-semantic-guardian-sa"
  display_name = "OKF Semantic Guardian Runtime Service Account"
  description  = "Least-privilege identity for Cloud Run / Vertex AI Agent Engine execution."
}

# 3. Secret Manager secret for Gemini API Key (value provisioned out-of-band; zero hardcoded keys)
resource "google_secret_manager_secret" "gemini_api_key" {
  secret_id = var.gemini_api_key_secret_id

  replication {
    auto {}
  }

  depends_on = [google_project_service.required_apis]
}

resource "google_secret_manager_secret_iam_member" "guardian_secret_accessor" {
  secret_id = google_secret_manager_secret.gemini_api_key.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.guardian_runtime.email}"
}

# 4. GCS Bucket for versioned OKF knowledge bundles
resource "google_storage_bucket" "okf_bundle_bucket" {
  name                        = "${var.project_id}-okf-semantic-bundle"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }

  depends_on = [google_project_service.required_apis]
}

resource "google_storage_bucket_iam_member" "guardian_bundle_access" {
  bucket = google_storage_bucket.okf_bundle_bucket.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.guardian_runtime.email}"
}

# 5. Least-privilege Vertex AI, Cloud Trace, and Structured Logging IAM bindings
resource "google_project_iam_member" "guardian_runtime_roles" {
  for_each = toset([
    "roles/aiplatform.user",
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
  ])

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.guardian_runtime.email}"
}

# 6. Artifact Registry repository for container images
resource "google_artifact_registry_repository" "guardian_repo" {
  location      = var.region
  repository_id = "okf-semantic-guardian"
  description   = "Container images for OKF Semantic Guardian ADK service"
  format        = "DOCKER"

  depends_on = [google_project_service.required_apis]
}

# 7. Cloud Run v2 Service hosting the ADK Multi-Agent API (authenticated ingress)
resource "google_cloud_run_v2_service" "okf_guardian_service" {
  name     = var.service_name
  location = var.region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"

  template {
    service_account = google_service_account.guardian_runtime.email

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    containers {
      image = var.container_image

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_REGION"
        value = var.region
      }
      env {
        name  = "OKF_FAST_MODEL"
        value = "gemini-4-neon"
      }
      env {
        name  = "OKF_REASONING_MODEL"
        value = "gemini-4-carbon"
      }
      env {
        name  = "OTEL_SERVICE_NAME"
        value = var.service_name
      }
      env {
        name  = "SECRET_MANAGER_GEMINI_KEY_NAME"
        value = google_secret_manager_secret.gemini_api_key.secret_id
      }
      env {
        name = "GOOGLE_API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.gemini_api_key.secret_id
            version = "latest"
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.required_apis,
    google_secret_manager_secret_iam_member.guardian_secret_accessor,
  ]
}
