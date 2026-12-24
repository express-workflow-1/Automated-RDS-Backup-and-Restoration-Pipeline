ephemeral "random_password" "db_password" {
  length           = 32
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

resource "aws_ssm_parameter" "db_master_password" {
  name        = "/${var.project_name}/rds/master-password"
  description = "PostgreSQL master password for the RDS DB instance"
  type        = "SecureString"
  key_id      = "alias/aws/ssm"

  value_wo         = ephemeral.random_password.db_password.result
  value_wo_version = 1

  tags = {
    Name = "${var.project_name}-db-master-password"
  }
}

resource "aws_db_instance" "postgres" {
  identifier          = "${var.project_name}-postgres"
  engine              = "postgres"
  instance_class      = var.db_instance_class
  allocated_storage   = var.db_allocated_storage
  storage_type        = "gp3"
  storage_encrypted   = true
  db_name             = var.db_name
  username            = var.db_username
  password_wo         = ephemeral.random_password.db_password.result
  password_wo_version = 1
  port                = 5432

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds_sg.id]

  publicly_accessible     = false
  multi_az                = false
  backup_retention_period = 1
  backup_window           = "03:00-04:00"
  maintenance_window      = "sun:04:30-sun:05:30"

  skip_final_snapshot = true
  deletion_protection = false

  timeouts {
    delete = "30m"
  }

  depends_on = [
    aws_db_subnet_group.main,
    aws_security_group.rds_sg,
  ]

  tags = {
    Name = "${var.project_name}-postgres"
  }
}
