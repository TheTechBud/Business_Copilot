module "network" {
  source = "./modules/network"

  project_name         = var.project_name
  environment          = var.environment
  vpc_cidr             = var.vpc_cidr
  public_subnet_cidr   = var.public_subnet_cidr
  private_subnet_cidrs = var.private_subnet_cidrs
  availability_zones   = var.availability_zones
  admin_cidr           = var.admin_cidr
  app_allowed_cidr     = var.app_allowed_cidr
}

module "storage" {
  source = "./modules/storage"

  bucket_name = var.s3_bucket_name
}

module "database" {
  source = "./modules/database"

  project_name        = var.project_name
  environment         = var.environment
  private_subnet_ids  = module.network.private_subnet_ids
  rds_sg_id           = module.network.rds_sg_id
  db_instance_class   = var.db_instance_class
  db_name             = var.db_name
  db_username         = var.db_username
  db_password         = var.db_password
  skip_final_snapshot = var.skip_final_snapshot
}

module "compute" {
  source = "./modules/compute"

  project_name     = var.project_name
  environment      = var.environment
  aws_region       = var.aws_region
  public_subnet_id = module.network.public_subnet_id
  ec2_sg_id        = module.network.ec2_sg_id
  instance_type    = var.ec2_instance_type
  key_name         = var.ec2_key_name
  s3_bucket_arn    = module.storage.bucket_arn
  repo_url         = var.repo_url
  db_endpoint      = module.database.db_address
  db_name          = var.db_name
  log_group_prefix = "/${var.project_name}/${var.environment}"
}

module "monitoring" {
  source = "./modules/monitoring"

  project_name = var.project_name
  environment  = var.environment
  instance_id  = module.compute.instance_id
}
