variable "region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Project name prefix used for every resource."
  type        = string
  default     = "maas-hw2"
}

# ------------------------------------------------------------
# Image URIs — you MUST set these on the second `terraform apply`
# after you have built and pushed the two container images.
# Example:
#   api_image_uri    = "123456789012.dkr.ecr.us-east-1.amazonaws.com/maas-hw2-api-handler:latest"
#   worker_image_uri = "123456789012.dkr.ecr.us-east-1.amazonaws.com/maas-hw2-simulation-worker:latest"
# ------------------------------------------------------------
variable "api_image_uri" {
  description = "ECR image URI for the API handler Lambda."
  type        = string
  default     = ""
}

variable "worker_image_uri" {
  description = "ECR image URI for the simulation worker Lambda."
  type        = string
  default     = ""
}

variable "worker_memory_mb" {
  description = "Memory size (MB) for the simulation worker Lambda. 1769 MB = 1 full vCPU."
  type        = number
  default     = 1769
}

variable "worker_timeout_s" {
  description = "Timeout (seconds) for the simulation worker Lambda."
  type        = number
  default     = 900
}
