variable "aws_account_id" {
  description = "Personal AWS account ID. Terraform refuses to run against any other account."
  type        = string
}

variable "aws_region" {
  description = "AWS region for every resource."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name used for the function, buckets, roles and alarms."
  type        = string
  default     = "rx-price-watch"
}

variable "github_oidc_subject_prefix" {
  description = "OIDC subject prefix of the repository allowed to deploy, from GitHub's actions/oidc/customization/sub API."
  type        = string
}

variable "alert_email" {
  description = "Email address for pipeline failure alerts."
  type        = string
}

variable "schedule_expression" {
  description = "When the pipeline runs, in EventBridge Scheduler cron format."
  type        = string
  default     = "cron(0 9 ? * SAT *)"
}

variable "schedule_timezone" {
  description = "Time zone for the schedule."
  type        = string
  default     = "America/New_York"
}
