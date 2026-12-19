variable "aws_region" {
  description = "AWS region for Business Copilot infrastructure."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project prefix for naming AWS resources."
  type        = string
  default     = "bic"
}

variable "environment" {
  description = "Deployment environment label (e.g., dev, prod)."
  type        = string
  default     = "prod"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public EC2 subnet."
  type        = string
  default     = "10.0.1.0/24"
}

variable "private_subnet_cidrs" {
  description = "Two private subnet CIDRs across two AZs for RDS."
  type        = list(string)
  default     = ["10.0.10.0/24", "10.0.11.0/24"]
}

variable "availability_zones" {
  description = "Availability zones matching the subnets."
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "admin_cidr" {
  description = "Your public /32 IP CIDR allowed for SSH/demo access (never use 0.0.0.0/0 for SSH)."
  type        = string
  default     = "127.0.0.1/32"
}

variable "app_allowed_cidr" {
  description = "CIDR allowed to reach ports 8000 (API) and 8501 (Streamlit UI)."
  type        = string
  # Demo-grade default: restrict to your /32 IP or put behind an ALB/TLS proxy for production.
  default     = "0.0.0.0/0"
}

variable "ec2_instance_type" {
  description = "Free-tier eligible EC2 instance type."
  type        = string
  default     = "t3.micro"
}

variable "ec2_key_name" {
  description = "Optional EC2 SSH key pair name (leave null when using AWS SSM)."
  type        = string
  default     = null
}

variable "db_instance_class" {
  description = "Free-tier eligible RDS PostgreSQL instance class."
  type        = string
  default     = "db.t3.micro"
}

variable "db_name" {
  description = "PostgreSQL database name."
  type        = string
  default     = "business_analytics_copilot"
}

variable "db_username" {
  description = "RDS master username."
  type        = string
  default     = "postgres"
}

variable "db_password" {
  description = "RDS master password (pass via TF_VAR_db_password, never commit)."
  type        = string
  sensitive   = true
}

variable "skip_final_snapshot" {
  description = "Skip RDS final snapshot on terraform destroy (true for free-tier lab cleanup)."
  type        = bool
  # Demo-grade default for disposable lab teardowns; set false in production.
  default     = true
}

variable "s3_bucket_name" {
  description = "Globally unique S3 bucket name for Bronze data lake & DB backups."
  type        = string
}

variable "repo_url" {
  description = "Git repository URL cloned on EC2 boot."
  type        = string
  default     = "https://github.com/TheTechBud/Business_Copilot.git"
}
