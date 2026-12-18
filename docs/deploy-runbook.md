# GitHub Actions OIDC Deployment & Rollback Runbook

## 1. Keyless Authentication (Why OIDC Instead of Static Keys)

`.github/workflows/deploy.yml` never stores `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY`. Instead:
1. GitHub mints a short-lived signed JWT token (`id-token: write`) containing `repo:TheTechBud/Business_Copilot:ref:refs/heads/main`.
2. `aws-actions/configure-aws-credentials@v4` calls AWS STS `AssumeRoleWithWebIdentity`.
3. AWS STS verifies the signature against the IAM OIDC provider (`token.actions.githubusercontent.com`) and issues temporary credentials valid only for that job run.

---

## 2. One-Time AWS & GitHub Setup

1. **Create GitHub OIDC Provider in AWS IAM:**
   - Provider URL: `https://token.actions.githubusercontent.com`
   - Audience: `sts.amazonaws.com`
2. **Create IAM Role (`bic-github-oidc-deploy-role`):**
   - Trust policy: `infra/iam/github-oidc-trust-policy.json` (replace `${AWS_ACCOUNT_ID}`).
   - Permissions policy: `infra/iam/github-oidc-deploy-policy.json` (ECR push + SSM Run Command).
3. **Create ECR Repositories:**
   - `bic-backend` and `bic-frontend`.
4. **Configure GitHub Repository Variables** (*Settings → Secrets and variables → Actions → Variables*):

| Variable | Example / Description |
|---|---|
| `ENABLE_AWS_DEPLOY` | `true` (leave unset until AWS EC2/RDS/ECR are provisioned) |
| `AWS_ROLE_ARN` | `arn:aws:iam::<account-id>:role/bic-github-oidc-deploy-role` |
| `AWS_REGION` | `us-east-1` |
| `EC2_INSTANCE_ID` | Terraform output `ec2_instance_id` (`i-...`) |
| `EC2_PUBLIC_HOST` | Terraform output `ec2_public_ip` |
| `ECR_BACKEND_REPO` | `bic-backend` |
| `ECR_FRONTEND_REPO` | `bic-frontend` |

---

## 3. Rollback Procedure (Zero Rebuild)

Because every deployment tags images with the exact Git commit SHA (`${{ github.sha }}`):
1. Open **GitHub → Actions → Deploy to AWS (OIDC) → Run workflow**.
2. Enter the previous known-good commit SHA in `image_tag` (e.g., `50340f8...`).
3. The workflow skips rebuilding, instructs EC2 via SSM to pull that exact SHA tag, restarts `docker-compose.prod.yml`, and re-verifies `/health/ready`.
