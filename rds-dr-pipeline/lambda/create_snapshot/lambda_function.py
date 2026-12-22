from datetime import datetime, timezone
import json
import os
import boto3
from botocore.exceptions import ClientError

rds = boto3.client("rds")
sns = boto3.client("sns")

DB_INSTANCE_IDENTIFIER = os.environ["DB_INSTANCE_IDENTIFIER"]
SNS_TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]

TRANSIENT_DB_STATES = {
    "backing-up",
    "modifying",
    "creating",
    "storage-optimization",
}


def publish_sns(subject: str, message: str) -> None:
    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=subject[:100],
            Message=message,
        )
    except ClientError as sns_exc:
        print(json.dumps({
            "message": "Failed to publish SNS notification",
            "topic_arn": SNS_TOPIC_ARN,
            "subject": subject,
            "error": str(sns_exc),
        }))


def lambda_handler(event, context):
    started_at = datetime.now(timezone.utc)
    timestamp = started_at.strftime("%Y-%m-%d-%H-%M-%S")
    snapshot_id = f"{DB_INSTANCE_IDENTIFIER}-snapshot-{timestamp}"

    try:
        db_response = rds.describe_db_instances(
            DBInstanceIdentifier=DB_INSTANCE_IDENTIFIER
        )
        db_instances = db_response.get("DBInstances", [])
        if not db_instances:
            raise RuntimeError(f"DB instance '{DB_INSTANCE_IDENTIFIER}' not found.")

        db = db_instances[0]
        db_status = db.get("DBInstanceStatus", "unknown")
        engine = db.get("Engine", "unknown")
        region = os.environ.get("AWS_REGION", "unknown")

        if db_status in TRANSIENT_DB_STATES:
            message = (
                f"Skipped snapshot '{snapshot_id}' for '{DB_INSTANCE_IDENTIFIER}': "
                f"instance is currently in '{db_status}' state."
            )
            print(json.dumps({
                "message": message,
                "db_instance": DB_INSTANCE_IDENTIFIER,
                "db_status": db_status,
                "snapshot_id": snapshot_id,
            }))
            return {
                "statusCode": 200,
                "body": json.dumps({
                    "message": message,
                    "db_status": db_status,
                }),
            }

        if db_status != "available":
            raise RuntimeError(
                f"Cannot create snapshot '{snapshot_id}': DB instance "
                f"'{DB_INSTANCE_IDENTIFIER}' is in unexpected state '{db_status}'."
            )

        rds.create_db_snapshot(
            DBSnapshotIdentifier=snapshot_id,
            DBInstanceIdentifier=DB_INSTANCE_IDENTIFIER,
            Tags=[
                {"Key": "Project", "Value": "rds-dr-pipeline"},
                {"Key": "CreatedBy", "Value": "lambda"},
                {"Key": "Purpose", "Value": "backup"},
            ],
        )

        started_message = (
            f"RDS manual snapshot creation has been initiated.\n\n"
            f"Details:\n"
            f"- DB Instance: {DB_INSTANCE_IDENTIFIER}\n"
            f"- Engine: {engine}\n"
            f"- Region: {region}\n"
            f"- Snapshot ID: {snapshot_id}\n"
            f"- Initial DB Status: {db_status}\n"
            f"- Initiated At (UTC): {started_at.isoformat()}\n\n"
            f"What to expect next:\n"
            f"- RDS creates manual snapshots asynchronously in the background after CreateDBSnapshot succeeds.\n"
            f"- Completion time depends on database size, storage type/size, and write activity; "
            f"the snapshot typically starts in 'creating' status before becoming 'available'.\n"
            f"- This Lambda does not poll for completion, so a 'Started' notice confirms the "
            f"request was accepted rather than that the snapshot is already 'available'.\n"
            f"- To check progress, view RDS -> Snapshots in the AWS Console or run "
            f"aws rds describe-db-snapshots --db-snapshot-identifier {snapshot_id}."
        )

        print(json.dumps({
            "message": "Snapshot creation started successfully",
            "snapshot_id": snapshot_id,
            "db_instance": DB_INSTANCE_IDENTIFIER,
            "db_status": db_status,
            "engine": engine,
            "region": region,
            "initiated_at_utc": started_at.isoformat(),
        }))
        publish_sns("RDS Backup Started", started_message)

        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "Snapshot creation started successfully",
                "snapshot_id": snapshot_id,
            }),
        }

    except (ClientError, RuntimeError) as exc:
        error_message = (
            f"Snapshot creation failed for {DB_INSTANCE_IDENTIFIER} "
            f"(snapshot_id={snapshot_id}): {exc}"
        )
        print(error_message)
        publish_sns("RDS Backup Failed", error_message)

        return {
            "statusCode": 500,
            "body": json.dumps({"message": error_message}),
        }
