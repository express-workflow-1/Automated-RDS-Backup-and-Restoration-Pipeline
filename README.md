# 🛡️ Automated RDS Backup & Restore Validation Pipeline on AWS

## Overview

This project demonstrates how to build a lightweight disaster recovery and backup validation workflow on AWS using Terraform and AWS-native services.

The goal was not just to create backups, but to prove that backups can be restored, monitored, and validated in a way that reflects real operational thinking.

The solution includes automated RDS snapshot creation and retention cleanup, scheduled execution with EventBridge, failure alerting with CloudWatch and SNS, encrypted database credentials, and restore validation by creating a temporary PostgreSQL instance from a snapshot.

## Objectives

- Automate backup creation for an AWS RDS PostgreSQL database
- Schedule backup jobs with EventBridge
- Monitor backup failures with CloudWatch
- Send email notifications with SNS when backup jobs fail
- Validate recoverability by restoring the latest snapshot to a temporary database
- Control cost by deleting temporary restore infrastructure after validation
- Provision the environment with Terraform
- Encrypt RDS storage and database credentials
- Enforce snapshot retention without leaving old manual snapshots indefinitely
- Scope IAM permissions to project RDS, SNS, and CloudWatch resources
- Package Lambda deployment artifacts without generated cache or archive files

## Architecture Diagram

```mermaid
flowchart LR
    Admin[Database Administrator]
    TF[Terraform]

    subgraph AWS[AWS Account]
        subgraph VPC[VPC]
            subgraph PrivateSubnets[Private Subnets]
                RDS[(Amazon RDS PostgreSQL)]
                Restore[(Temporary Restore-Test RDS)]
            end
        end

        EB[Amazon EventBridge]
        Lambda[AWS Lambda Snapshot Function]
        IAM[IAM Execution Role]
        CW[Amazon CloudWatch Logs and Alarm]
        SNS[Amazon SNS Email Topic]
        SSM[AWS Systems Manager Parameter Store]
        Snapshots[(Manual RDS Snapshots)]
    end

    TF -->|Provision resources| VPC
    TF -->|Provision resources| RDS
    TF -->|Create SecureString| SSM
    TF -->|Deploy| Lambda

    Admin -->|Retrieve with authorized IAM access| SSM
    SSM -->|Ephemeral password during deployment| RDS

    EB -->|rate: 1 day| Lambda
    Lambda -->|Assume role| IAM
    IAM -->|Scoped RDS access| RDS
    Lambda -->|Check state and create snapshot| RDS
    RDS -->|Manual snapshots| Snapshots
    Lambda -->|Delete snapshots older than retention| Snapshots
    Lambda -->|Logs and invocation errors| CW
    Lambda -->|Success and failure notifications| SNS
    CW -->|Alarm notification| SNS
    SNS -->|Email| Admin

    Admin -->|Restore snapshot for validation| Snapshots
    Snapshots -->|Create test instance| Restore
    Admin -->|Verify and delete| Restore
```

This architecture shows Terraform provisioning the private RDS database and supporting AWS resources, EventBridge triggering the Lambda snapshot workflow on schedule, Lambda checking RDS state and managing snapshots, and CloudWatch/SNS reporting failures. Parameter Store stores the encrypted RDS master password, while database administration and snapshot restore validation are performed separately by authorized operators.

The project uses the following AWS services:

- **Amazon RDS PostgreSQL** for the primary database
- **AWS Lambda** for snapshot automation
- **Amazon EventBridge** for scheduling backup jobs
- **Amazon CloudWatch** for logs and alarms
- **Amazon SNS** for email alerting
- **Terraform** for infrastructure provisioning



## Workflow

1. Terraform provisions the private RDS database, networking, Parameter Store credential, SNS topic, Lambda function, EventBridge rule, IAM policy, and CloudWatch alarm.
2. Terraform generates an ephemeral random RDS master password and writes it as a write-only value to RDS and AWS Systems Manager Parameter Store `SecureString`.
3. Follow [Create the First Manual Snapshot Immediately](#create-the-first-manual-snapshot-immediately) and invoke the Lambda manually once after RDS reaches `available`. This creates the initial snapshot and establishes Lambda invocation metrics.
4. EventBridge invokes the Lambda function on the defined 24-hour schedule.
5. Lambda verifies that RDS is available and creates a tagged manual snapshot.
6. Lambda removes available project-created manual snapshots older than the configured 7-day retention period and sends a deletion notice when it removes snapshots.
7. CloudWatch captures structured execution logs and monitors both Lambda `Errors` and missing invocations over a 24-hour period.
8. SNS sends snapshot started, snapshot deleted, failure, and CloudWatch alarm notifications by email.
9. A restore validation test creates a temporary PostgreSQL instance from a snapshot and verifies that it reaches `Available`.
10. The temporary restore-test database is deleted after validation to reduce cost.

## Tools and Services Used

- Terraform
- AWS RDS PostgreSQL
- AWS Lambda
- Amazon EventBridge
- Amazon CloudWatch
- Amazon SNS
- AWS Systems Manager Parameter Store
- AWS IAM
- VPC, subnets, route tables, and security groups

## Project Phases

### Phase 1 — Base Infrastructure

Provisioned the following with Terraform:

- VPC
- Public and private subnets
- RDS PostgreSQL instance
- SNS topic

### Phase 2 — Automated Snapshot Backups

Built a Lambda function that creates manual RDS snapshots and triggered it using EventBridge.

Validated the phase by:
- manually invoking the Lambda function
- confirming successful execution
- verifying the manual snapshot in the RDS console
- confirming the EventBridge schedule exists

### Phase 3 — Alerting and Failure Monitoring

Created a CloudWatch alarm for Lambda errors and connected it to SNS email notifications.

Validated the phase by:
- intentionally breaking the Lambda configuration
- confirming the function failed
- verifying the CloudWatch alarm entered the ALARM state
- confirming the SNS email alert was received
- restoring the correct configuration and verifying the Lambda succeeded again

### Phase 4 — Restore Validation

Validated backup recoverability by restoring the latest RDS snapshot into a temporary PostgreSQL instance.

Confirmed:
- the restore was successful
- the restored database reached the `Available` state
- the original and restored databases existed side by side during validation

The restore-test database was deleted afterward to control cost.

## RPO and RTO

For this demo project, I used the following recovery targets:

- **RPO (Recovery Point Objective):** 24 hours  
  This means the acceptable maximum data loss window is one day.

- **RTO (Recovery Time Objective):** 30 to 60 minutes  
  This means the target recovery time for restoring the database from snapshot is under one hour for the demo environment.

## Evidence and Screenshots

Each phase includes its own screenshot evidence folder for easier review.

- [Phase 1 Evidence](rds-dr-pipeline/docs/screenshots/phase-1/README.md)
- [Phase 2 Evidence](rds-dr-pipeline/docs/screenshots/phase-2/README.md)
- [Phase 3 Evidence](rds-dr-pipeline/docs/screenshots/phase-3/README.md)
- [Phase 4 Evidence](rds-dr-pipeline/docs/screenshots/phase-4/README.md)
- [Phase 5 Evidence](rds-dr-pipeline/docs/screenshots/phase-5/README.md)


## Lessons Learned

- Backups are not enough unless restores are tested
- Alerting is essential for backup reliability
- Temporary restore validation is a practical way to prove recoverability without building a complex DR platform
- Terraform makes the solution repeatable and easier to explain
- Cost control matters when testing disaster recovery workflows

## Cleanup

To avoid unnecessary cost:
- The restore-test database should be deleted after validation.
- The Lambda automatically deletes available manual snapshots older than `snapshot_retention_days`.
- Terraform resources, including the RDS instance and Parameter Store credential, should be destroyed when the demo environment is no longer needed.

## Implemented Enhancements

- RDS storage is encrypted with AWS-managed encryption, and automated RDS backups are retained for 1 day.
- The database remains private in private subnets and is not publicly accessible.
- A generated ephemeral master password is delivered to RDS using write-only arguments.
- The same password is stored as an encrypted Parameter Store `SecureString` at `/rds-dr-pipeline/rds/master-password`.
- IAM permissions are scoped to the project RDS instance and snapshot ARN pattern where AWS supports resource-level permissions.
- CloudWatch log permissions are scoped to the project Lambda log group and streams.
- Separate alarms detect Lambda execution failures and scheduled runs with fewer than one invocation in 24 hours.
- Lambda packaging produces a dedicated `.build/create_snapshot.zip` archive and excludes Python caches and old zip files.
- Lambda explicitly depends on the CloudWatch log group and IAM policy attachment.
- Manual snapshot retention is configurable through `snapshot_retention_days` and defaults to 7 days.
- The Lambda sends a separate `RDS Snapshots Deleted` SNS notification listing successfully removed project snapshots.
- Transient RDS states and application failures re-raise so CloudWatch records Lambda errors.
- SNS publishes backup status and failure notifications.
- `rds_instance_id` exposes the stable RDS identifier instead of the provider resource ID.
- The Terraform AWS, Archive, and Random providers are explicitly declared.
- RDS teardown uses an explicit delete timeout and the security group revokes rules before deletion to reduce ENI cleanup failures.
- Terraform outputs expose the RDS port/security group, Lambda ARN/package hash, Parameter Store ARN, retention setting, and AWS account ID.

## Future Improvements

- Automate restore validation with Lambda or Step Functions.
- Add database connectivity and data-integrity checks after restore.
- Add cross-region snapshot copy or replication.
- Add customer-managed KMS keys and key rotation policies.
- Rotate database credentials and automate password consumers.
- Add a private database administration tunnel or VPN workflow.
- Add Multi-AZ deployment for higher availability in production.
- Replace manual snapshots with retention-aware lifecycle operations where appropriate.

## Database Credential Retrieval

After deployment, an authorized database administrator can retrieve the master password with:

```bash
aws ssm get-parameter \
  --name "/rds-dr-pipeline/rds/master-password" \
  --with-decryption \
  --query "Parameter.Value" \
  --output text
```

Access should be limited through IAM and AWS KMS permissions. The password should not be printed in logs or shell history when operationally avoidable.

### Create the First Manual Snapshot Immediately

The EventBridge `rate(1 day)` rule starts counting after deployment and does not create the first manual snapshot immediately. Invoke the Lambda manually after RDS becomes `available` to create the initial snapshot and establish invocation metrics:

```bash
aws lambda invoke \
  --function-name rds-dr-pipeline-create-snapshot \
  out.json

cat out.json
```

The Lambda creates the snapshot only when RDS is in the `available` state. If RDS is unavailable or in a transient state, the invocation reports failure through CloudWatch and SNS.
