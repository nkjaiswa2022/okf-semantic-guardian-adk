output "cloud_run_service_url" {
  description = "Deployed Cloud Run service URI for OKF Semantic Guardian."
  value       = google_cloud_run_v2_service.okf_guardian_service.uri
}

output "runtime_service_account_email" {
  description = "Least-privilege service account email bound to the agent runtime."
  value       = google_service_account.guardian_runtime.email
}

output "okf_bundle_bucket_name" {
  description = "Versioned GCS bucket storing OKF semantic bundles."
  value       = google_storage_bucket.okf_bundle_bucket.name
}

output "gemini_secret_manager_id" {
  description = "Secret Manager resource ID for the Gemini API key."
  value       = google_secret_manager_secret.gemini_api_key.id
}
