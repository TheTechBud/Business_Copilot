output "vpc_id" {
  description = "VPC identifier."
  value       = module.network.vpc_id
}

output "ec2_instance_id" {
  description = "EC2 instance ID (used for AWS SSM Run Command deployments)."
  value       = module.compute.instance_id
}

output "ec2_public_ip" {
  description = "Public IPv4 address of the EC2 application host."
  value       = module.compute.public_ip
}

output "api_health_url" {
  description = "FastAPI readiness endpoint URL."
  value       = "http://${module.compute.public_ip}:8000/health/ready"
}

output "streamlit_url" {
  description = "Streamlit analytics dashboard URL."
  value       = "http://${module.compute.public_ip}:8501"
}

output "rds_endpoint" {
  description = "Private RDS PostgreSQL endpoint (unreachable from public internet)."
  value       = module.database.db_endpoint
}

output "s3_bucket_name" {
  description = "Private versioned S3 bucket for Bronze Parquet & pg_dump backups."
  value       = module.storage.bucket_id
}
