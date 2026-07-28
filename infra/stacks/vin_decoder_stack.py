"""VIN Decoder infrastructure stack.

Resources:
- API Gateway REST API with API key authentication
- Lambda: 1 orchestrator + 4 mock backend functions
- DynamoDB table for decode result caching (TTL-enabled)
- EventBridge custom event bus
- Step Functions Express workflow (parallel backend calls)
- S3 bucket for synthetic VIN response data
- CloudWatch custom dashboard
- X-Ray tracing on all Lambdas and API Gateway
"""

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_apigateway as apigw,
    aws_cloudwatch as cw,
    aws_dynamodb as dynamodb,
    aws_events as events,
    aws_iam as iam,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_s3 as s3,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as sfn_tasks,
)
from constructs import Construct

# Relative path from infra/ to the src/ directory
SRC_DIR = Path(__file__).resolve().parent.parent.parent / "src"


class VinDecoderStack(cdk.Stack):
    """Main stack containing all VIN Decoder resources."""

    def __init__(
        self, scope: Construct, construct_id: str, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # --- DynamoDB: Decode result cache ---
        self.table = self._create_dynamodb_table()

        # --- EventBridge: Custom event bus ---
        self.event_bus = self._create_event_bus()

        # --- S3: Synthetic VIN response data ---
        self.data_bucket = self._create_data_bucket()

        # --- Lambda: Mock backend functions ---
        self.backend_functions = self._create_backend_lambdas()

        # --- Step Functions: Parallel orchestration ---
        self.state_machine = self._create_state_machine()

        # --- Lambda: Orchestrator ---
        self.orchestrator_fn = self._create_orchestrator_lambda()

        # --- API Gateway: REST API ---
        self.api = self._create_api_gateway()

        # --- CloudWatch: Custom dashboard ---
        self._create_dashboard()

        # --- Outputs ---
        self._create_outputs()

    # ------------------------------------------------------------------
    # DynamoDB
    # ------------------------------------------------------------------

    def _create_dynamodb_table(self) -> dynamodb.Table:
        table = dynamodb.Table(
            self,
            "VinDecodeCache",
            table_name="vin-decode-cache",
            partition_key=dynamodb.Attribute(
                name="vin", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery=False,
        )
        return table

    # ------------------------------------------------------------------
    # EventBridge
    # ------------------------------------------------------------------

    def _create_event_bus(self) -> events.EventBus:
        bus = events.EventBus(
            self,
            "VinDecodeEventBus",
            event_bus_name="vin-decode-events",
        )
        # Sandbox: allow cleanup
        bus.apply_removal_policy(RemovalPolicy.DESTROY)
        return bus

    # ------------------------------------------------------------------
    # S3
    # ------------------------------------------------------------------

    def _create_data_bucket(self) -> s3.Bucket:
        bucket = s3.Bucket(
            self,
            "SyntheticDataBucket",
            bucket_name=None,  # auto-generated
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
        )
        return bucket

    # ------------------------------------------------------------------
    # Lambda: Mock Backends
    # ------------------------------------------------------------------

    def _create_backend_lambdas(self) -> dict[str, lambda_.Function]:
        backend_names = [
            "nhtsa_vpic",
            "trim_package",
            "recall_safety",
            "market_valuation",
        ]

        functions: dict[str, lambda_.Function] = {}

        for name in backend_names:
            fn = lambda_.Function(
                self,
                f"Backend-{name}",
                function_name=f"vin-decoder-{name.replace('_', '-')}",
                runtime=lambda_.Runtime.PYTHON_3_12,
                handler=f"{name}.handler",
                code=lambda_.Code.from_asset(
                    str(SRC_DIR / "mock_backends")
                ),
                timeout=Duration.seconds(5),
                memory_size=256,
                tracing=lambda_.Tracing.ACTIVE,
                log_retention=logs.RetentionDays.ONE_WEEK,
                environment={
                    "DATA_BUCKET": self.data_bucket.bucket_name,
                    "POWERTOOLS_SERVICE_NAME": f"vin-{name}",
                },
            )
            self.data_bucket.grant_read(fn)
            functions[name] = fn

        return functions

    # ------------------------------------------------------------------
    # Step Functions: Express Workflow
    # ------------------------------------------------------------------

    def _create_state_machine(self) -> sfn.StateMachine:
        # Create invoke tasks for each backend
        tasks = {}
        for name, fn in self.backend_functions.items():
            tasks[name] = sfn_tasks.LambdaInvoke(
                self,
                f"Invoke-{name}",
                lambda_function=fn,
                payload=sfn.TaskInput.from_json_path_at("$"),
                result_selector={
                    "statusCode": sfn.JsonPath.number_at(
                        "$.Payload.statusCode"
                    ),
                    "body": sfn.JsonPath.string_at("$.Payload.body"),
                },
                result_path=f"$.results.{name}",
            )

        # Parallel state: all 4 backends concurrently
        parallel = sfn.Parallel(
            self,
            "ParallelBackendCalls",
            result_path="$.backend_results",
        )
        for task in tasks.values():
            parallel.branch(task)

        # Log group for state machine
        log_group = logs.LogGroup(
            self,
            "StepFunctionsLogGroup",
            log_group_name="/aws/stepfunctions/vin-decoder-workflow",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )

        state_machine = sfn.StateMachine(
            self,
            "VinDecoderWorkflow",
            state_machine_name="vin-decoder-parallel-workflow",
            definition_body=sfn.DefinitionBody.from_chainable(parallel),
            state_machine_type=sfn.StateMachineType.EXPRESS,
            tracing_enabled=True,
            timeout=Duration.seconds(15),
            logs=sfn.LogOptions(
                destination=log_group,
                level=sfn.LogLevel.ALL,
                include_execution_data=True,
            ),
            removal_policy=RemovalPolicy.DESTROY,
        )

        return state_machine

    # ------------------------------------------------------------------
    # Lambda: Orchestrator
    # ------------------------------------------------------------------

    def _create_orchestrator_lambda(self) -> lambda_.Function:
        fn = lambda_.Function(
            self,
            "OrchestratorFunction",
            function_name="vin-decoder-orchestrator",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(SRC_DIR / "orchestrator")),
            timeout=Duration.seconds(10),
            memory_size=256,
            tracing=lambda_.Tracing.ACTIVE,
            log_retention=logs.RetentionDays.ONE_WEEK,
            environment={
                "CACHE_TABLE_NAME": self.table.table_name,
                "EVENT_BUS_NAME": self.event_bus.event_bus_name,
                "STATE_MACHINE_ARN": self.state_machine.state_machine_arn,
                "POWERTOOLS_SERVICE_NAME": "vin-orchestrator",
            },
        )

        # Grant permissions
        self.table.grant_read_write_data(fn)
        self.event_bus.grant_put_events_to(fn)
        self.state_machine.grant_start_sync_execution(fn)

        return fn

    # ------------------------------------------------------------------
    # API Gateway
    # ------------------------------------------------------------------

    def _create_api_gateway(self) -> apigw.RestApi:
        api = apigw.RestApi(
            self,
            "VinDecoderApi",
            rest_api_name="VIN Decoder API",
            description="REST API for VIN decoding with parallel backend orchestration",
            deploy_options=apigw.StageOptions(
                stage_name="v1",
                tracing_enabled=True,
                metrics_enabled=True,
                logging_level=apigw.MethodLoggingLevel.INFO,
                data_trace_enabled=True,
                throttling_rate_limit=100,
                throttling_burst_limit=50,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
        )

        # API Key + Usage Plan
        api_key = api.add_api_key(
            "VinDecoderApiKey",
            api_key_name="vin-decoder-key",
        )

        usage_plan = api.add_usage_plan(
            "VinDecoderUsagePlan",
            name="vin-decoder-usage-plan",
            throttle=apigw.ThrottleSettings(
                rate_limit=100,
                burst_limit=50,
            ),
            quota=apigw.QuotaSettings(
                limit=10000,
                period=apigw.Period.DAY,
            ),
        )
        usage_plan.add_api_key(api_key)
        usage_plan.add_api_stage(stage=api.deployment_stage)

        # Integration: Lambda proxy
        integration = apigw.LambdaIntegration(
            self.orchestrator_fn,
            proxy=True,
        )

        # Resource: /decode/{vin}
        decode_resource = api.root.add_resource("decode")
        vin_resource = decode_resource.add_resource("{vin}")
        vin_resource.add_method(
            "GET",
            integration,
            api_key_required=True,
        )

        # Resource: /decode (POST body with VIN)
        decode_resource.add_method(
            "POST",
            integration,
            api_key_required=True,
        )

        return api

    # ------------------------------------------------------------------
    # CloudWatch Dashboard
    # ------------------------------------------------------------------

    def _create_dashboard(self) -> cw.Dashboard:
        dashboard = cw.Dashboard(
            self,
            "VinDecoderDashboard",
            dashboard_name="VinDecoder-Operations",
        )

        # Row 1: API Gateway metrics
        dashboard.add_widgets(
            cw.GraphWidget(
                title="API Latency (p50 / p90 / p99)",
                left=[
                    self.api.metric_latency(
                        statistic="p50", period=Duration.minutes(1)
                    ),
                    self.api.metric_latency(
                        statistic="p90", period=Duration.minutes(1)
                    ),
                    self.api.metric_latency(
                        statistic="p99", period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
            cw.GraphWidget(
                title="API Requests (4XX / 5XX)",
                left=[
                    self.api.metric_client_error(
                        period=Duration.minutes(1)
                    ),
                    self.api.metric_server_error(
                        period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
        )

        # Row 2: Orchestrator Lambda metrics
        dashboard.add_widgets(
            cw.GraphWidget(
                title="Orchestrator Errors & Throttles",
                left=[
                    self.orchestrator_fn.metric_errors(
                        period=Duration.minutes(1)
                    ),
                    self.orchestrator_fn.metric_throttles(
                        period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
            cw.GraphWidget(
                title="Orchestrator Duration (p50 / p99)",
                left=[
                    self.orchestrator_fn.metric_duration(
                        statistic="p50", period=Duration.minutes(1)
                    ),
                    self.orchestrator_fn.metric_duration(
                        statistic="p99", period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
        )

        # Row 3: DynamoDB cache hit ratio (read vs conditional check)
        dashboard.add_widgets(
            cw.GraphWidget(
                title="DynamoDB Cache - Read Capacity & Throttles",
                left=[
                    self.table.metric_consumed_read_capacity_units(
                        period=Duration.minutes(1)
                    ),
                ],
                right=[
                    self.table.metric(
                        "ReadThrottleEvents",
                        statistic="Sum",
                        period=Duration.minutes(1),
                    ),
                ],
                width=12,
            ),
            cw.SingleValueWidget(
                title="Cache Table Item Count",
                metrics=[
                    self.table.metric(
                        "ItemCount",
                        statistic="Average",
                        period=Duration.minutes(5),
                    ),
                ],
                width=12,
            ),
        )

        # Row 4: Per-backend Lambda durations
        backend_duration_metrics = [
            fn.metric_duration(
                statistic="Average", period=Duration.minutes(1)
            )
            for fn in self.backend_functions.values()
        ]
        backend_error_metrics = [
            fn.metric_errors(period=Duration.minutes(1))
            for fn in self.backend_functions.values()
        ]

        dashboard.add_widgets(
            cw.GraphWidget(
                title="Backend Lambda Duration (avg)",
                left=backend_duration_metrics,
                width=12,
            ),
            cw.GraphWidget(
                title="Backend Lambda Errors",
                left=backend_error_metrics,
                width=12,
            ),
        )

        # Row 5: Step Functions metrics
        dashboard.add_widgets(
            cw.GraphWidget(
                title="Step Functions Executions",
                left=[
                    self.state_machine.metric_started(
                        period=Duration.minutes(1)
                    ),
                    self.state_machine.metric_succeeded(
                        period=Duration.minutes(1)
                    ),
                    self.state_machine.metric_failed(
                        period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
            cw.GraphWidget(
                title="Step Functions Execution Time",
                left=[
                    self.state_machine.metric(
                        "ExecutionTime",
                        statistic="p50",
                        period=Duration.minutes(1),
                    ),
                    self.state_machine.metric(
                        "ExecutionTime",
                        statistic="p99",
                        period=Duration.minutes(1),
                    ),
                ],
                width=12,
            ),
        )

        return dashboard

    # ------------------------------------------------------------------
    # Stack Outputs
    # ------------------------------------------------------------------

    def _create_outputs(self) -> None:
        cdk.CfnOutput(
            self,
            "ApiUrl",
            value=self.api.url,
            description="VIN Decoder API base URL",
        )
        cdk.CfnOutput(
            self,
            "ApiKeyId",
            value=self.api.node.find_child("VinDecoderApiKey").key_id,
            description="API Key ID (retrieve value via AWS console or CLI)",
        )
        cdk.CfnOutput(
            self,
            "StateMachineArn",
            value=self.state_machine.state_machine_arn,
            description="Step Functions state machine ARN",
        )
        cdk.CfnOutput(
            self,
            "CacheTableName",
            value=self.table.table_name,
            description="DynamoDB cache table name",
        )
        cdk.CfnOutput(
            self,
            "DataBucketName",
            value=self.data_bucket.bucket_name,
            description="S3 bucket for synthetic VIN data",
        )
        cdk.CfnOutput(
            self,
            "EventBusName",
            value=self.event_bus.event_bus_name,
            description="EventBridge bus for decode events",
        )
        cdk.CfnOutput(
            self,
            "DashboardUrl",
            value=(
                f"https://console.aws.amazon.com/cloudwatch/home"
                f"#dashboards:name=VinDecoder-Operations"
            ),
            description="CloudWatch dashboard URL",
        )
