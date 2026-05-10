from aws_cdk import (
    CfnOutput,
    Duration,
    RemovalPolicy,
    Stack,
    aws_apigateway as apigateway,
    aws_dynamodb as dynamodb,
    aws_glue as glue,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_lambda_event_sources as lambda_event_sources,
    aws_s3 as s3,
    aws_sqs as sqs,
)
from constructs import Construct


class FannieAwsProjectStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        input_bucket = s3.Bucket(
            self,
            "InputDataBucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            versioned=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            lifecycle_rules=[
                s3.LifecycleRule(
                    id="ExpireUploadsAfter30Days",
                    enabled=True,
                    expiration=Duration.days(30),
                    abort_incomplete_multipart_upload_after=Duration.days(7),
                    noncurrent_version_expiration=Duration.days(30),
                )
            ],
            cors=[
                s3.CorsRule(
                    allowed_methods=[
                        s3.HttpMethods.PUT,
                        s3.HttpMethods.GET,
                        s3.HttpMethods.HEAD,
                    ],
                    allowed_origins=[
                        "http://localhost:5173",
                        "http://127.0.0.1:5173",
                    ],
                    allowed_headers=["*"],
                    exposed_headers=["ETag"],
                )
            ],
        )

        output_bucket = s3.Bucket(
            self,
            "OutputAnalyticsBucket",
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            versioned=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            cors=[
                s3.CorsRule(
                    allowed_methods=[
                        s3.HttpMethods.GET,
                        s3.HttpMethods.HEAD,
                    ],
                    allowed_origins=[
                        "http://localhost:5173",
                        "http://127.0.0.1:5173",
                    ],
                    allowed_headers=["*"],
                    exposed_headers=["ETag"],
                )
            ],
        )

        risk_job_table = dynamodb.Table(
            self,
            "RiskJobTable",
            partition_key=dynamodb.Attribute(
                name="job_id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery=True,
            time_to_live_attribute="expires_at",
            stream=dynamodb.StreamViewType.NEW_AND_OLD_IMAGES,
            encryption=dynamodb.TableEncryption.AWS_MANAGED,
        )
        risk_job_table.add_global_secondary_index(
            index_name="created_at_index",
            partition_key=dynamodb.Attribute(
                name="status",
                type=dynamodb.AttributeType.STRING,
            ),
            sort_key=dynamodb.Attribute(
                name="created_at",
                type=dynamodb.AttributeType.STRING,
            ),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        result_index_table = dynamodb.Table(
            self,
            "ResultIndexTable",
            partition_key=dynamodb.Attribute(
                name="job_id",
                type=dynamodb.AttributeType.STRING,
            ),
            sort_key=dynamodb.Attribute(
                name="result_id",
                type=dynamodb.AttributeType.STRING,
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery=True,
            encryption=dynamodb.TableEncryption.AWS_MANAGED,
        )

        processing_dlq = sqs.Queue(
            self,
            "RiskProcessingDlq",
            retention_period=Duration.days(14),
        )

        processing_queue = sqs.Queue(
            self,
            "RiskProcessingQueue",
            visibility_timeout=Duration.minutes(5),
            dead_letter_queue=sqs.DeadLetterQueue(
                max_receive_count=3,
                queue=processing_dlq,
            ),
        )

        glue_db = glue.CfnDatabase(
            self,
            "AnalyticsGlueDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name="fannie_collateral_analytics"
            ),
        )

        raw_input_table = glue.CfnTable(
            self,
            "RawCollateralGlueTable",
            catalog_id=self.account,
            database_name=glue_db.ref,
            table_input=glue.CfnTable.TableInputProperty(
                name="raw_property_collateral_tapes",
                table_type="EXTERNAL_TABLE",
                parameters={
                    "classification": "csv",
                    "skip.header.line.count": "1",
                },
                storage_descriptor=glue.CfnTable.StorageDescriptorProperty(
                    columns=[
                        glue.CfnTable.ColumnProperty(name="property_id", type="string"),
                        glue.CfnTable.ColumnProperty(name="address_state", type="string"),
                        glue.CfnTable.ColumnProperty(name="property_type", type="string"),
                        glue.CfnTable.ColumnProperty(name="appraised_value", type="double"),
                        glue.CfnTable.ColumnProperty(name="loan_amount", type="double"),
                        glue.CfnTable.ColumnProperty(name="fico", type="int"),
                    ],
                    input_format="org.apache.hadoop.mapred.TextInputFormat",
                    output_format=(
                        "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"
                    ),
                    location=f"s3://{input_bucket.bucket_name}/uploads/",
                    serde_info=glue.CfnTable.SerdeInfoProperty(
                        serialization_library=(
                            "org.apache.hadoop.hive.serde2.OpenCSVSerde"
                        ),
                        parameters={
                            "separatorChar": ",",
                            "quoteChar": "\"",
                        },
                    ),
                ),
            ),
        )

        crawler_role = iam.Role(
            self,
            "ProcessedResultsCrawlerRole",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSGlueServiceRole"
                )
            ],
        )
        output_bucket.grant_read(crawler_role)

        processed_results_crawler = glue.CfnCrawler(
            self,
            "ProcessedResultsCrawler",
            role=crawler_role.role_arn,
            database_name=glue_db.ref,
            name="fannie-collateral-results-crawler",
            description="Indexes processed collateral analytics results in S3.",
            targets=glue.CfnCrawler.TargetsProperty(
                s3_targets=[
                    glue.CfnCrawler.S3TargetProperty(
                        path=f"s3://{output_bucket.bucket_name}/processed/"
                    )
                ]
            ),
            recrawl_policy=glue.CfnCrawler.RecrawlPolicyProperty(
                recrawl_behavior="CRAWL_EVERYTHING"
            ),
            schema_change_policy=glue.CfnCrawler.SchemaChangePolicyProperty(
                update_behavior="UPDATE_IN_DATABASE",
                delete_behavior="LOG",
            ),
            table_prefix="processed_",
        )

        upload_init_lambda = _lambda.Function(
            self,
            "UploadInitLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="api_upload_init_handler.lambda_handler",
            code=_lambda.Code.from_asset("lambda_code"),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                "INPUT_BUCKET_NAME": input_bucket.bucket_name,
                "RISK_JOB_TABLE_NAME": risk_job_table.table_name,
            },
        )

        scenarios_lambda = _lambda.Function(
            self,
            "ScenariosApiLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="api_scenarios_handler.lambda_handler",
            code=_lambda.Code.from_asset("lambda_code"),
            timeout=Duration.seconds(15),
            memory_size=256,
        )

        upload_file_lambda = _lambda.Function(
            self,
            "UploadFileLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="api_upload_file_handler.lambda_handler",
            code=_lambda.Code.from_asset("lambda_code"),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                "RISK_JOB_TABLE_NAME": risk_job_table.table_name,
            },
        )

        start_job_lambda = _lambda.Function(
            self,
            "StartJobLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="api_start_job_handler.lambda_handler",
            code=_lambda.Code.from_asset("lambda_code"),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                "RISK_JOB_TABLE_NAME": risk_job_table.table_name,
                "PROCESSING_QUEUE_URL": processing_queue.queue_url,
            },
        )

        jobs_api_lambda = _lambda.Function(
            self,
            "JobsApiLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="api_jobs_handler.lambda_handler",
            code=_lambda.Code.from_asset("lambda_code"),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                "RISK_JOB_TABLE_NAME": risk_job_table.table_name,
                "RESULT_INDEX_TABLE_NAME": result_index_table.table_name,
            },
        )

        worker_lambda = _lambda.Function(
            self,
            "CollateralWorkerLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="worker_handler.lambda_handler",
            code=_lambda.Code.from_asset("lambda_code"),
            timeout=Duration.minutes(5),
            memory_size=512,
            environment={
                "INPUT_BUCKET_NAME": input_bucket.bucket_name,
                "OUTPUT_BUCKET_NAME": output_bucket.bucket_name,
                "RISK_JOB_TABLE_NAME": risk_job_table.table_name,
                "RESULT_INDEX_TABLE_NAME": result_index_table.table_name,
                "GLUE_DATABASE_NAME": glue_db.ref,
                "GLUE_RAW_TABLE_NAME": raw_input_table.ref,
                "GLUE_OUTPUT_CRAWLER_NAME": processed_results_crawler.name,
            },
        )

        worker_lambda.add_event_source(
            lambda_event_sources.SqsEventSource(processing_queue, batch_size=1)
        )

        risk_job_table.grant_read_write_data(upload_init_lambda)
        risk_job_table.grant_read_write_data(upload_file_lambda)
        input_bucket.grant_put(upload_file_lambda)
        input_bucket.grant_read(upload_file_lambda)

        risk_job_table.grant_read_write_data(start_job_lambda)
        input_bucket.grant_read(start_job_lambda)
        processing_queue.grant_send_messages(start_job_lambda)

        risk_job_table.grant_read_data(jobs_api_lambda)
        result_index_table.grant_read_data(jobs_api_lambda)
        output_bucket.grant_read(jobs_api_lambda)

        input_bucket.grant_read(worker_lambda)
        output_bucket.grant_read_write(worker_lambda)
        risk_job_table.grant_read_write_data(worker_lambda)
        result_index_table.grant_read_write_data(worker_lambda)
        processing_queue.grant_consume_messages(worker_lambda)
        worker_lambda.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "glue:GetTable",
                    "glue:GetDatabase",
                    "glue:StartCrawler",
                ],
                resources=["*"],
            )
        )

        api = apigateway.RestApi(
            self,
            "CollateralRiskApi",
            rest_api_name="Collateral Risk API",
            cloud_watch_role=True,
            deploy_options=apigateway.StageOptions(
                logging_level=apigateway.MethodLoggingLevel.INFO,
                tracing_enabled=True,
                metrics_enabled=True,
            ),
            default_cors_preflight_options=apigateway.CorsOptions(
                allow_origins=apigateway.Cors.ALL_ORIGINS,
                allow_methods=apigateway.Cors.ALL_METHODS,
                allow_headers=["*"],
                allow_credentials=False,
            ),
        )

        scenarios_resource = api.root.add_resource("scenarios")
        scenarios_resource.add_method("GET", apigateway.LambdaIntegration(scenarios_lambda))

        uploads_resource = api.root.add_resource("uploads")
        uploads_init_resource = uploads_resource.add_resource("init")
        uploads_init_resource.add_method("POST", apigateway.LambdaIntegration(upload_init_lambda))
        upload_job_resource = uploads_resource.add_resource("{job_id}")
        upload_file_resource = upload_job_resource.add_resource("file")
        upload_file_resource.add_method("PUT", apigateway.LambdaIntegration(upload_file_lambda))

        jobs_resource = api.root.add_resource("jobs")
        jobs_resource.add_method("GET", apigateway.LambdaIntegration(jobs_api_lambda))

        job_resource = jobs_resource.add_resource("{job_id}")
        job_resource.add_method("GET", apigateway.LambdaIntegration(jobs_api_lambda))

        job_start_resource = job_resource.add_resource("start")
        job_start_resource.add_method("POST", apigateway.LambdaIntegration(start_job_lambda))

        job_summary_resource = job_resource.add_resource("summary")
        job_summary_resource.add_method("GET", apigateway.LambdaIntegration(jobs_api_lambda))

        job_results_resource = job_resource.add_resource("results")
        job_results_resource.add_method("GET", apigateway.LambdaIntegration(jobs_api_lambda))

        CfnOutput(self, "ApiUrl", value=api.url)
        CfnOutput(self, "InputBucketName", value=input_bucket.bucket_name)
        CfnOutput(self, "OutputBucketName", value=output_bucket.bucket_name)
        CfnOutput(self, "RiskJobTableName", value=risk_job_table.table_name)
        CfnOutput(self, "ResultIndexTableName", value=result_index_table.table_name)
        CfnOutput(self, "ProcessingQueueUrl", value=processing_queue.queue_url)
        CfnOutput(self, "GlueDatabaseName", value=glue_db.ref)
        CfnOutput(self, "GlueRawTableName", value=raw_input_table.ref)
        CfnOutput(self, "GlueOutputCrawlerName", value=processed_results_crawler.name)
