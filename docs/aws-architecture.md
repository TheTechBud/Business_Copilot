# AWS Free-Tier Architecture & Manual Deployment Guide

This document defines the target AWS architecture for **Business Copilot** and provides a step-by-step manual Console/CLI checklist (so every component is understood before automating with Terraform in Phase 5).

---

## 1. Architecture Diagram

```mermaid
flowchart TB
    User["User / Browser / Curl"] -->|"HTTPS / HTTP (:8501 UI, :8000 API)"| IGW["Internet Gateway (IGW)"]
    GitHub["GitHub Actions\n(OIDC Federation, No Keys)"] -->|"STS AssumeRoleWithWebIdentity"| IAMRole["IAM OIDC Deploy Role"]
    IAMRole -->|"Push Images"| ECR["Amazon ECR\n(bic-backend, bic-frontend)"]
    IAMRole -->|"SSM SendCommand"| EC2

    subgraph VPC ["Custom VPC: 10.0.0.0/16"]
        IGW --- PubSub["Public Subnet (AZ-a)\n10.0.1.0/24"]

        subgraph PubSub_SG ["EC2 Security Group (sg-bic-ec2)"]
            EC2["EC2 Ubuntu (t3.micro / t2.micro)\nDocker Compose: api (:8000) + frontend (:8501)\nIAM Instance Profile + awslogs"]
        end

        subgraph PrivSub ["Private DB Subnet Group (AZ-a: 10.0.10.0/24, AZ-b: 10.0.11.0/24)"]
            subgraph RDSSG ["RDS Security Group (sg-bic-rds): 5432 from sg-bic-ec2 ONLY"]
                RDS[("Amazon RDS PostgreSQL 16\ndb.t3.micro / db.t4g.micro\nPubliclyAccessible = false")]
            end
        end

        EC2 -->|"TCP 5432 (Private VPC)"| RDS
    end

    EC2 -->|"Pull Images"| ECR
    EC2 -->|"IAM Instance Profile (S3 Read/Write)"| S3["Amazon S3 (Private, Versioned)\nbic-data-lake-<account>\nbronze/ + backups/"]
    EC2 -->|"awslogs Docker Driver"| CW["Amazon CloudWatch\nLog Groups + CPU/Error Alarm"]
```

---

## 2. Component Rationale & Free-Tier Cost Controls

| Component | Configuration | Why This Design |
|---|---|---|
| **VPC (`10.0.0.0/16`)** | 1 Public Subnet (`10.0.1.0/24`) + 2 Private Subnets (`10.0.10.0/24`, `10.0.11.0/24`) | RDS DB Subnet Groups require at least 2 Availability Zones. |
| **No NAT Gateway** | EC2 sits in the Public Subnet with a strict Security Group | Avoids a NAT Gateway (`~$32/month` fixed cost + per-GB fees) while keeping RDS 100% isolated in private subnets. |
| **Security Groups** | `sg-bic-ec2`: inbound `22` (your `/32` IP only), `8000`, `8501`<br>`sg-bic-rds`: inbound `5432` **source = `sg-bic-ec2`** only | Stateful least-privilege perimeter; RDS is unreachable from the public internet. |
| **EC2 Compute** | Ubuntu 24.04/22.04 LTS `t3.micro`/`t2.micro` + IAM Instance Profile | Runs `docker-compose.prod.yml` (`api` + `frontend`) with zero stored AWS access keys. |
| **RDS PostgreSQL 16** | `db.t3.micro` or `db.t4g.micro` (Single-AZ, 20 GB gp2/gp3, `PubliclyAccessible=false`) | Managed backups and patching inside AWS Free Tier limits (750 hrs/mo). |
| **S3 Bucket** | Private, Block Public Access ON, Versioning ON (`bronze/` + `backups/`) | Durable object storage for raw `.asc`/Parquet Bronze data and `pg_dump` snapshots. |
| **CloudWatch** | Log groups `/bic/prod/api`, `/bic/prod/frontend` + CPU/5xx alarm | Persistent container logs survive EC2 replacement; alarm detects runaway load. |

---

## 3. Manual Setup Checklist (Execute in Order)

### Step 1: Account Security & Billing Guardrails (Do First)
1. Enable **MFA** on your AWS root account and create an admin/power-user **IAM User** with MFA for daily CLI/Console work.
2. In **AWS Billing & Cost Management → Budgets**, create a `$5/month` zero-spend alert budget.
3. In **CloudWatch (us-east-1) → Alarms**, enable billing alerts and create a Billing Alarm for `EstimatedCharges > $1.00`.

### Step 2: VPC & Security Groups
1. Create VPC `bic-vpc` (`10.0.0.0/16`) + Internet Gateway `bic-igw` attached to `bic-vpc`.
2. Create `bic-public-a` (`10.0.1.0/24` in AZ `a`) with auto-assign public IP enabled and route table `0.0.0.0/0 -> bic-igw`.
3. Create `bic-private-a` (`10.0.10.0/24` in AZ `a`) and `bic-private-b` (`10.0.11.0/24` in AZ `b`) using a private route table (`local` route only, no IGW).
4. Create `sg-bic-ec2` (inbound TCP `22` from `<YOUR_IP>/32`, TCP `8000` & `8501` from `<YOUR_IP>/32` or `0.0.0.0/0` during demo).
5. Create `sg-bic-rds` (inbound TCP `5432` with Source = `sg-bic-ec2`).

### Step 3: S3 Bucket & IAM Instance Profile
1. Create S3 bucket `bic-data-lake-<aws-account-id>` with Block All Public Access ON and Versioning ON.
2. Create IAM Policy from `infra/iam/ec2-instance-profile-policy.json` (replace `<BUCKET_NAME>` and `<ACCOUNT_ID>`).
3. Create IAM Role `bic-ec2-role` (Trusted entity: EC2), attach the custom policy + `AmazonSSMManagedInstanceCore` (enables keyless AWS SSM Run Command).

### Step 4: Private RDS PostgreSQL 16
1. Create DB Subnet Group `bic-rds-subnets` spanning `bic-private-a` and `bic-private-b`.
2. Launch RDS PostgreSQL 16 (`db.t3.micro` / `db.t4g.micro`, 20 GB, Free Tier template, VPC `bic-vpc`, `PubliclyAccessible = No`, SG = `sg-bic-rds`, DB name `business_analytics_copilot`).

### Step 5: EC2 Ubuntu Host & Compose Stack
1. Launch Ubuntu 24.04 LTS `t3.micro` in `bic-public-a` with `sg-bic-ec2` and IAM Instance Profile `bic-ec2-role`.
2. SSH to EC2 (`ssh -i ~/.ssh/bic-ec2.pem ubuntu@<EC2_PUBLIC_IP>`), install Docker Engine & Compose plugin, clone repo, and copy `.env` configured with RDS endpoint (`API_DB_HOST=<RDS_ENDPOINT>`).
3. Initialize schemas & reader roles against RDS from EC2 (`psql`, `src/load_raw_data.py`, `src/build_warehouse.py --rebuild --yes`, `src/create_db_roles.py`, `src/build_segments.py --write-db`).
4. Start production stack (`docker compose -f docker-compose.prod.yml up -d`).

### Step 6: Verification & Teardown
1. Verify `curl -i http://<EC2_PUBLIC_IP>:8000/health/ready` returns `200` (`"database": "ok"`).
2. From your laptop, verify `psql -h <RDS_ENDPOINT> -U postgres` **times out** (proves private RDS isolation).
3. Save console/terminal screenshots to `docs/evidence/aws-manual/`.
4. **Teardown when finished:** Delete EC2 instance, delete RDS instance (skip final snapshot for free-tier cleanup), empty & delete S3/ECR if unused, or run `terraform destroy` once managed by Phase 5.
