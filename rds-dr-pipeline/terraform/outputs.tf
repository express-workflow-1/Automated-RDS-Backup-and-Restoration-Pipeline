output "vpc_id" {
  value = aws_vpc.main.id
}

output "rds_instance_id" {
  description = "Stable RDS DB instance identifier"
  value       = aws_db_instance.postgres.identifier
}

output "rds_endpoint" {
  value = aws_db_instance.postgres.endpoint
}

output "rds_port" {
  description = "Port for the PostgreSQL RDS endpoint"
  value       = aws_db_instance.postgres.port
}

output "rds_security_group_id" {
  description = "Security group ID attached to the PostgreSQL RDS instance"
  value       = aws_security_group.rds_sg.id
}

output "db_master_password_parameter_store_name" {
  description = "Encrypted Systems Manager parameter containing the RDS master password"
  value       = aws_ssm_parameter.db_master_password.name
}

output "db_master_password_parameter_arn" {
  description = "ARN of the encrypted Systems Manager parameter containing the RDS master password"
  value       = aws_ssm_parameter.db_master_password.arn
}

output "snapshot_retention_days" {
  description = "Configured day-based retention period for Lambda-managed manual RDS snapshots. Lambda will delete snapshots older than this value."
  value       = var.snapshot_retention_days
}

output "sns_topic_arn" {
  value = aws_sns_topic.alerts.arn
}

output "lambda_role_arn" {
  value = aws_iam_role.lambda_exec_role.arn
}
output "snapshot_lambda_name" {
  value = aws_lambda_function.create_snapshot.function_name
}

output "snapshot_lambda_arn" {
  description = "ARN of the snapshot Lambda function"
  value       = aws_lambda_function.create_snapshot.arn
}

output "snapshot_lambda_package_sha" {
  description = "Base64-encoded SHA-256 source hash of the Lambda deployment package"
  value       = data.archive_file.create_snapshot_zip.output_base64sha256
}

output "aws_account_id" {
  description = "AWS account ID where Terraform deployed the resources"
  value       = data.aws_caller_identity.current.account_id
}

output "eventbridge_rule_name" {
  value = aws_cloudwatch_event_rule.snapshot_schedule.name
}

output "snapshot_lambda_not_invoked_alarm_name" {
  value = aws_cloudwatch_metric_alarm.snapshot_lambda_not_invoked.alarm_name
}

output "snapshot_lambda_error_alarm_name" {
  value = aws_cloudwatch_metric_alarm.snapshot_lambda_errors.alarm_name
}
