data "archive_file" "create_snapshot_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../lambda/create_snapshot"
  output_path = "${path.module}/.build/create_snapshot.zip"

  excludes = [
    "__pycache__",
    "*.pyc",
    "function.zip",
  ]
}

resource "aws_lambda_function" "create_snapshot" {
  function_name = "${var.project_name}-create-snapshot"
  role          = aws_iam_role.lambda_exec_role.arn
  handler       = "lambda_function.lambda_handler"
  runtime       = "python3.12"
  timeout       = 60

  filename         = data.archive_file.create_snapshot_zip.output_path
  source_code_hash = data.archive_file.create_snapshot_zip.output_base64sha256

  depends_on = [
    aws_cloudwatch_log_group.create_snapshot_logs,
    aws_iam_role_policy_attachment.lambda_rds_attach,
  ]

  environment {
    variables = {
      DB_INSTANCE_IDENTIFIER  = aws_db_instance.postgres.identifier
      SNS_TOPIC_ARN           = aws_sns_topic.alerts.arn
      SNAPSHOT_RETENTION_DAYS = tostring(var.snapshot_retention_days)
    }
  }

  tags = {
    Name = "${var.project_name}-create-snapshot"
  }
}
