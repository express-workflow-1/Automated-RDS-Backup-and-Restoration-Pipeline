from datetime import datetime, timedelta, timezone
import json
import os
import boto3
from botocore.exceptions import ClientError

rds = boto3.client("rds")
sns = boto3.client("sns")

DB_INSTANCE_IDENTIFIER = os.environ["DB_INSTANCE_IDENTIFIER"]
SNS_TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]
SNAPSHOT_RETENTION_DAYS = int(os.environ.get("SNAPSHOT_RETENTION_DAYS", "7"))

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


def delete_expired_snapshots(started_at: datetime) -> list[str]:
    cutoff = started_at - timedelta(days=SNAPSHOT_RETENTION_DAYS)
    deleted_ids = []
    paginator = rds.get_paginator("describe_db_snapshots")

    for page in paginator.paginate(
        DBInstanceIdentifier=DB_INSTANCE_IDENTIFIER,
        SnapshotType="manual",
    ):
        for snapshot in page.get("DBSnapshots", []):
            snapshot_id = snapshot["DBSnapshotIdentifier"]
            created_at = snapshot.get("SnapshotCreateTime")
            status = snapshot.get("Status")

            if status != "available" or created_at is None:
                continue

            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)

            if (
                snapshot_id.startswith(f"{DB_INSTANCE_IDENTIFIER}-snapshot-")
                and created_at < cutoff
            ):
                rds.delete_db_snapshot(DBSnapshotIdentifier=snapshot_id)
                deleted_ids.append(snapshot_id)

    return deleted_ids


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
            raise RuntimeError(
                f"Skipped snapshot '{snapshot_id}' for '{DB_INSTANCE_IDENTIFIER}': "
                f"instance is currently in '{db_status}' state."
            )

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

        deleted_snapshot_ids = delete_expired_snapshots(started_at)

        if deleted_snapshot_ids:
            deletion_message = (
                f"Expired manual RDS snapshots were deleted for "
                f"'{DB_INSTANCE_IDENTIFIER}'.\n\nDeleted snapshots:\n"
                + "\n".join(f"- {snapshot_id}" for snapshot_id in deleted_snapshot_ids)
            )
            publish_sns("RDS Snapshots Deleted", deletion_message)

        print(json.dumps({
            "message": "Snapshot creation started successfully",
            "snapshot_id": snapshot_id,
            "db_instance": DB_INSTANCE_IDENTIFIER,
            "db_status": db_status,
            "engine": engine,
            "region": region,
            "initiated_at_utc": started_at.isoformat(),
            "deleted_snapshot_ids": deleted_snapshot_ids,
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
        print(json.dumps({
            "message": "Snapshot backup failed",
            "snapshot_id": snapshot_id,
            "db_instance": DB_INSTANCE_IDENTIFIER,
            "error": str(exc),
        }))
        publish_sns("RDS Backup Failed", error_message)

        raise
