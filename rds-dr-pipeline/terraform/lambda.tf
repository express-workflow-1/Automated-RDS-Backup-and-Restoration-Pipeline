data "archive_file" "create_snapshot_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../lambda/create_snapshot"
  output_path = "${path.module}/../lambda/create_snapshot/function.zip"
}

resource "aws_lambda_function" "create_snapshot" {
  function_name = "${var.project_name}-create-snapshot"
  role          = aws_iam_role.lambda_exec_role.arn
  handler       = "lambda_function.lambda_handler"
  runtime       = "python3.12"
  timeout       = 60

  filename         = "${path.module}/../lambda/create_snapshot/function.zip"
  #source_code_hash = filebase64sha256("${path.module}/../lambda/create_snapshot/function.zip")
  source_code_hash = data.archive_file.create_snapshot_zip.output_base64sha256

  environment {
    variables = {
      DB_INSTANCE_IDENTIFIER = aws_db_instance.postgres.identifier
      SNS_TOPIC_ARN          = aws_sns_topic.alerts.arn
    }
  }

  tags = {
    Name = "${var.project_name}-create-snapshot"
  }
}
