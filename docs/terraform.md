# Terraform Infrastructure as Code Guide (`infra/terraform/`)

## 1. Module Architecture

| Module | AWS Resources Managed |
|---|---|
| `modules/network` | VPC (`10.0.0.0/16`), 1 Public Subnet (`10.0.1.0/24`), 2 Private Subnets (`10.0.10.0/24`, `10.0.11.0/24`), Internet Gateway, route tables, `ec2-sg`, `rds-sg` (`5432` from `ec2-sg` only) |
| `modules/storage` | Private S3 bucket (`bronze/` & `backups/`), Public Access Block, Versioning, AES-256 encryption, Lifecycle expiration |
| `modules/database` | DB Subnet Group + RDS PostgreSQL 16 (`db.t3.micro`, `publicly_accessible = false`) |
| `modules/compute` | IAM Role & Instance Profile (S3 + ECR + CloudWatch + SSM), Ubuntu 24.04 EC2 `t3.micro` with IMDSv2 and Docker `user_data.sh` |
| `modules/monitoring` | CloudWatch Log Groups (`/bic/prod/api`, `/bic/prod/frontend`) + EC2 CPU > 80% alarm |

---

## 2. How to Provision & Destroy

### Prerequisites
1. Configure AWS CLI credentials (`aws configure`) or SSO for your IAM user.
2. Copy `terraform.tfvars.example` → `terraform.tfvars` (git-ignored) and set `admin_cidr` + unique `s3_bucket_name`.
3. Pass the DB password via environment variable (never commit it):
   ```bash
   export TF_VAR_db_password="your-strong-rds-password"
   ```

### Commands
```bash
cd infra/terraform

# 1. Initialize providers & modules (and generate .terraform.lock.hcl locally)
terraform init

# 2. Check formatting and configuration syntax
terraform fmt -check -recursive
terraform validate

# 3. Preview all changes before touching AWS
terraform plan -out=tfplan

# 4. Provision infrastructure
terraform apply tfplan

# 5. Inspect outputs (EC2 public IP, private RDS endpoint, S3 bucket)
terraform output
```

### Teardown (Avoid Idle AWS Charges)
```bash
cd infra/terraform
terraform destroy
```
Verify in the AWS Console that EC2, RDS, and EBS volumes are terminated (and confirm `$0` unexpected spend in AWS Billing).

---

## 3. State Management & CI Guardrails

- **Local vs. Remote State:** By default, Terraform stores `terraform.tfstate` locally (git-ignored). Once an S3 state bucket is bootstrapped, copy `backend.tf.example` → `backend.tf` to enable encrypted remote state with S3 native locking (`use_lockfile = true`) so two engineers/CI runs cannot apply concurrently.
- **CI Checks (`.github/workflows/ci.yml`):** Every push/PR runs `terraform fmt -check -recursive`, `terraform init -backend=false`, and `terraform validate` automatically (`apply` never runs automatically from CI).
