output "data_url" {
  description = "Public URL of the page data. The site's Rx Price Watch page reads its JSON files from here."
  value       = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "function_name" {
  description = "Lambda function name."
  value       = aws_lambda_function.pipeline.function_name
}

output "lake_bucket" {
  description = "Private S3 bucket holding the Parquet lake."
  value       = aws_s3_bucket.lake.bucket
}

output "site_bucket" {
  description = "Private S3 bucket holding the page's JSON files. CloudFront serves it."
  value       = aws_s3_bucket.site.bucket
}

output "distribution_id" {
  description = "CloudFront distribution ID."
  value       = aws_cloudfront_distribution.site.id
}

output "github_deploy_role_arn" {
  description = "Role GitHub Actions assumes to deploy new code."
  value       = aws_iam_role.github_deploy.arn
}
