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

Holmes remediation:
- Monolithic stack broken into logical CDK Constructs
- Hardcoded resource names externalized to CDK context (cdk.json)
- Operational params externalized to a config dataclass
"""

from dataclasses import dataclass, field
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    aws_apigateway as apigw,
    aws_cloudwatch as cw,
    aws_dynamodb as dynamodb,
    aws_events as events,
    aws_lambda as lambda_,
    aws_logs as logs,
    aws_s3 as s3,
    aws_stepfunctions as sfn,
    aws_stepfunctions_tasks as sfn_tasks,
)
from constructs import Construct

# Relative path from infra/ to the src/ directory
SRC_DIR = Path(__file__).resolve().parent.parent.parent / "src"


# ------------------------------------------------------------------
# Configuration dataclass — operational params externalized
# ------------------------------------------------------------------


@dataclass(frozen=True)
class VinDecoderConfig:
    """Operational configuration for the VIN Decoder stack.

    All values can be overridden via CDK context in cdk.json.
    """

    # Resource names
    table_name: str = "vin-decode-cache"
    event_bus_name: str = "vin-decode-events"
    function_name_prefix: str = "vin-decoder"
    state_machine_name: str = "vin-decoder-parallel-workflow"
    dashboard_name: str = "VinDecoder-Operations"
    api_stage_name: str = "v1"

    # Lambda operational params
    orchestrator_timeout_seconds: int = 10
    backend_timeout_seconds: int = 5
    lambda_memory_size: int = 256

    # API Gateway throttling and quota
    throttling_rate_limit: int = 100
    throttling_burst_limit: int = 50
    quota_limit: int = 10000

    # Observability
    log_retention_days: int = 7

    # Backend function names
    backend_names: tuple[str, ...] = field(
        default_factory=lambda: (
            "nhtsa_vpic",
            "trim_package",
            "recall_safety",
            "market_valuation",
        )
    )

    @classmethod
    def from_context(cls, node: cdk.App | Construct) -> "VinDecoderConfig":
        """Build config from CDK context with defaults."""

        def _ctx(key: str, default):
            value = node.node.try_get_context(key)
            return value if value is not None else default

        defaults = cls()
        return cls(
            table_name=_ctx("tableName", defaults.table_name),
            event_bus_name=_ctx("eventBusName", defaults.event_bus_name),
            function_name_prefix=_ctx(
                "functionNamePrefix", defaults.function_name_prefix
            ),
            state_machine_name=_ctx(
                "stateMachineName", defaults.state_machine_name
            ),
            dashboard_name=_ctx("dashboardName", defaults.dashboard_name),
            api_stage_name=_ctx("apiStageName", defaults.api_stage_name),
            orchestrator_timeout_seconds=int(
                _ctx(
                    "orchestratorTimeoutSeconds",
                    defaults.orchestrator_timeout_seconds,
                )
            ),
            backend_timeout_seconds=int(
                _ctx(
                    "backendTimeoutSeconds",
                    defaults.backend_timeout_seconds,
                )
            ),
            lambda_memory_size=int(
                _ctx("lambdaMemorySize", defaults.lambda_memory_size)
            ),
            throttling_rate_limit=int(
                _ctx("throttlingRateLimit", defaults.throttling_rate_limit)
            ),
            throttling_burst_limit=int(
                _ctx("throttlingBurstLimit", defaults.throttling_burst_limit)
            ),
            quota_limit=int(_ctx("quotaLimit", defaults.quota_limit)),
            log_retention_days=int(
                _ctx("logRetentionDays", defaults.log_retention_days)
            ),
            backend_names=defaults.backend_names,
        )


# ------------------------------------------------------------------
# Construct: Data Layer (DynamoDB + EventBridge + S3)
# ------------------------------------------------------------------


class DataLayerConstruct(Construct):
    """Groups data-related resources: DynamoDB cache, EventBridge bus, S3 bucket."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        config: VinDecoderConfig,
    ) -> None:
        super().__init__(scope, construct_id)

        self.table = dynamodb.Table(
            self,
            "VinDecodeCache",
            table_name=config.table_name,
            partition_key=dynamodb.Attribute(
                name="vin", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",
            removal_policy=RemovalPolicy.DESTROY,
            point_in_time_recovery=False,
        )

        self.event_bus = events.EventBus(
            self,
            "VinDecodeEventBus",
            event_bus_name=config.event_bus_name,
        )
        self.event_bus.apply_removal_policy(RemovalPolicy.DESTROY)

        self.data_bucket = s3.Bucket(
            self,
            "SyntheticDataBucket",
            bucket_name=None,  # auto-generated
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
        )


# ------------------------------------------------------------------
# Construct: Compute Layer (Lambdas + Step Functions)
# ------------------------------------------------------------------


_LOG_RETENTION_MAP = {
    1: logs.RetentionDays.ONE_DAY,
    3: logs.RetentionDays.THREE_DAYS,
    5: logs.RetentionDays.FIVE_DAYS,
    7: logs.RetentionDays.ONE_WEEK,
    14: logs.RetentionDays.TWO_WEEKS,
    30: logs.RetentionDays.ONE_MONTH,
    60: logs.RetentionDays.TWO_MONTHS,
    90: logs.RetentionDays.THREE_MONTHS,
    180: logs.RetentionDays.SIX_MONTHS,
    365: logs.RetentionDays.ONE_YEAR,
}


def _resolve_log_retention(days: int) -> logs.RetentionDays:
    """Map integer days to the nearest CDK RetentionDays enum value."""
    if days in _LOG_RETENTION_MAP:
        return _LOG_RETENTION_MAP[days]
    # Fall back to the closest lower bound
    valid = sorted(_LOG_RETENTION_MAP.keys())
    for v in reversed(valid):
        if days >= v:
            return _LOG_RETENTION_MAP[v]
    return logs.RetentionDays.ONE_DAY


class ComputeLayerConstruct(Construct):
    """Groups compute resources: backend Lambdas, orchestrator Lambda, Step Functions."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        config: VinDecoderConfig,
        data_layer: DataLayerConstruct,
    ) -> None:
        super().__init__(scope, construct_id)

        log_retention = _resolve_log_retention(config.log_retention_days)

        # --- Backend Lambda functions ---
        self.backend_functions: dict[str, lambda_.Function] = {}
        for name in config.backend_names:
            fn = lambda_.Function(
                self,
                f"Backend-{name}",
                function_name=f"{config.function_name_prefix}-{name.replace('_', '-')}",
                runtime=lambda_.Runtime.PYTHON_3_12,
                handler=f"{name}.handler",
                code=lambda_.Code.from_asset(
                    str(SRC_DIR / "mock_backends")
                ),
                timeout=Duration.seconds(config.backend_timeout_seconds),
                memory_size=config.lambda_memory_size,
                tracing=lambda_.Tracing.ACTIVE,
                log_retention=log_retention,
                environment={
                    "DATA_BUCKET": data_layer.data_bucket.bucket_name,
                    "POWERTOOLS_SERVICE_NAME": f"vin-{name}",
                },
            )
            data_layer.data_bucket.grant_read(fn)
            self.backend_functions[name] = fn

        # --- Step Functions: Express Workflow ---
        self.state_machine = self._create_state_machine(config, log_retention)

        # --- Orchestrator Lambda ---
        self.orchestrator_fn = lambda_.Function(
            self,
            "OrchestratorFunction",
            function_name=f"{config.function_name_prefix}-orchestrator",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(SRC_DIR / "orchestrator")),
            timeout=Duration.seconds(config.orchestrator_timeout_seconds),
            memory_size=config.lambda_memory_size,
            tracing=lambda_.Tracing.ACTIVE,
            log_retention=log_retention,
            environment={
                "CACHE_TABLE_NAME": data_layer.table.table_name,
                "EVENT_BUS_NAME": data_layer.event_bus.event_bus_name,
                "STATE_MACHINE_ARN": self.state_machine.state_machine_arn,
                "POWERTOOLS_SERVICE_NAME": "vin-orchestrator",
            },
        )

        # Grant permissions
        data_layer.table.grant_read_write_data(self.orchestrator_fn)
        data_layer.event_bus.grant_put_events_to(self.orchestrator_fn)
        self.state_machine.grant_start_sync_execution(self.orchestrator_fn)

    def _create_state_machine(
        self,
        config: VinDecoderConfig,
        log_retention: logs.RetentionDays,
    ) -> sfn.StateMachine:
        """Build the parallel Express workflow for backend calls."""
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

        parallel = sfn.Parallel(
            self,
            "ParallelBackendCalls",
            result_path="$.backend_results",
        )
        for task in tasks.values():
            parallel.branch(task)

        log_group = logs.LogGroup(
            self,
            "StepFunctionsLogGroup",
            log_group_name="/aws/stepfunctions/vin-decoder-workflow",
            retention=log_retention,
            removal_policy=RemovalPolicy.DESTROY,
        )

        return sfn.StateMachine(
            self,
            "VinDecoderWorkflow",
            state_machine_name=config.state_machine_name,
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


# ------------------------------------------------------------------
# Construct: API Layer (API Gateway)
# ------------------------------------------------------------------


class ApiLayerConstruct(Construct):
    """Groups API Gateway resources: REST API, usage plan, API key."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        config: VinDecoderConfig,
        orchestrator_fn: lambda_.Function,
    ) -> None:
        super().__init__(scope, construct_id)

        self.api = apigw.RestApi(
            self,
            "VinDecoderApi",
            rest_api_name="VIN Decoder API",
            description="REST API for VIN decoding with parallel backend orchestration",
            deploy_options=apigw.StageOptions(
                stage_name=config.api_stage_name,
                tracing_enabled=True,
                metrics_enabled=True,
                logging_level=apigw.MethodLoggingLevel.INFO,
                data_trace_enabled=True,
                throttling_rate_limit=config.throttling_rate_limit,
                throttling_burst_limit=config.throttling_burst_limit,
            ),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=["GET", "POST", "OPTIONS"],
            ),
        )

        # API Key + Usage Plan
        api_key = self.api.add_api_key(
            "VinDecoderApiKey",
            api_key_name=f"{config.function_name_prefix}-key",
        )

        usage_plan = self.api.add_usage_plan(
            "VinDecoderUsagePlan",
            name=f"{config.function_name_prefix}-usage-plan",
            throttle=apigw.ThrottleSettings(
                rate_limit=config.throttling_rate_limit,
                burst_limit=config.throttling_burst_limit,
            ),
            quota=apigw.QuotaSettings(
                limit=config.quota_limit,
                period=apigw.Period.DAY,
            ),
        )
        usage_plan.add_api_key(api_key)
        usage_plan.add_api_stage(stage=self.api.deployment_stage)

        # Integration: Lambda proxy
        integration = apigw.LambdaIntegration(
            orchestrator_fn,
            proxy=True,
        )

        # Resource: /decode/{vin}
        decode_resource = self.api.root.add_resource("decode")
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


# ------------------------------------------------------------------
# Construct: Observability Layer (CloudWatch Dashboard)
# ------------------------------------------------------------------


class ObservabilityConstruct(Construct):
    """Groups observability resources: CloudWatch dashboard."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        config: VinDecoderConfig,
        api: apigw.RestApi,
        orchestrator_fn: lambda_.Function,
        backend_functions: dict[str, lambda_.Function],
        table: dynamodb.Table,
        state_machine: sfn.StateMachine,
    ) -> None:
        super().__init__(scope, construct_id)

        self.dashboard = cw.Dashboard(
            self,
            "VinDecoderDashboard",
            dashboard_name=config.dashboard_name,
        )

        self._add_api_widgets(api)
        self._add_orchestrator_widgets(orchestrator_fn)
        self._add_dynamodb_widgets(table)
        self._add_backend_widgets(backend_functions)
        self._add_step_functions_widgets(state_machine)

    def _add_api_widgets(self, api: apigw.RestApi) -> None:
        self.dashboard.add_widgets(
            cw.GraphWidget(
                title="API Latency (p50 / p90 / p99)",
                left=[
                    api.metric_latency(
                        statistic="p50", period=Duration.minutes(1)
                    ),
                    api.metric_latency(
                        statistic="p90", period=Duration.minutes(1)
                    ),
                    api.metric_latency(
                        statistic="p99", period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
            cw.GraphWidget(
                title="API Requests (4XX / 5XX)",
                left=[
                    api.metric_client_error(period=Duration.minutes(1)),
                    api.metric_server_error(period=Duration.minutes(1)),
                ],
                width=12,
            ),
        )

    def _add_orchestrator_widgets(
        self, orchestrator_fn: lambda_.Function
    ) -> None:
        self.dashboard.add_widgets(
            cw.GraphWidget(
                title="Orchestrator Errors & Throttles",
                left=[
                    orchestrator_fn.metric_errors(
                        period=Duration.minutes(1)
                    ),
                    orchestrator_fn.metric_throttles(
                        period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
            cw.GraphWidget(
                title="Orchestrator Duration (p50 / p99)",
                left=[
                    orchestrator_fn.metric_duration(
                        statistic="p50", period=Duration.minutes(1)
                    ),
                    orchestrator_fn.metric_duration(
                        statistic="p99", period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
        )

    def _add_dynamodb_widgets(self, table: dynamodb.Table) -> None:
        self.dashboard.add_widgets(
            cw.GraphWidget(
                title="DynamoDB Cache - Read Capacity & Throttles",
                left=[
                    table.metric_consumed_read_capacity_units(
                        period=Duration.minutes(1)
                    ),
                ],
                right=[
                    table.metric(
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
                    table.metric(
                        "ItemCount",
                        statistic="Average",
                        period=Duration.minutes(5),
                    ),
                ],
                width=12,
            ),
        )

    def _add_backend_widgets(
        self, backend_functions: dict[str, lambda_.Function]
    ) -> None:
        backend_duration_metrics = [
            fn.metric_duration(
                statistic="Average", period=Duration.minutes(1)
            )
            for fn in backend_functions.values()
        ]
        backend_error_metrics = [
            fn.metric_errors(period=Duration.minutes(1))
            for fn in backend_functions.values()
        ]

        self.dashboard.add_widgets(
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

    def _add_step_functions_widgets(
        self, state_machine: sfn.StateMachine
    ) -> None:
        self.dashboard.add_widgets(
            cw.GraphWidget(
                title="Step Functions Executions",
                left=[
                    state_machine.metric_started(
                        period=Duration.minutes(1)
                    ),
                    state_machine.metric_succeeded(
                        period=Duration.minutes(1)
                    ),
                    state_machine.metric_failed(
                        period=Duration.minutes(1)
                    ),
                ],
                width=12,
            ),
            cw.GraphWidget(
                title="Step Functions Execution Time",
                left=[
                    state_machine.metric(
                        "ExecutionTime",
                        statistic="p50",
                        period=Duration.minutes(1),
                    ),
                    state_machine.metric(
                        "ExecutionTime",
                        statistic="p99",
                        period=Duration.minutes(1),
                    ),
                ],
                width=12,
            ),
        )


# ------------------------------------------------------------------
# Main Stack — composes the constructs
# ------------------------------------------------------------------


class VinDecoderStack(cdk.Stack):
    """Main stack containing all VIN Decoder resources.

    Organized into logical CDK Constructs:
    - DataLayerConstruct: DynamoDB, EventBridge, S3
    - ComputeLayerConstruct: Lambda functions, Step Functions
    - ApiLayerConstruct: API Gateway, usage plans
    - ObservabilityConstruct: CloudWatch dashboard
    """

    def __init__(
        self, scope: Construct, construct_id: str, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Load configuration from CDK context with defaults
        config = VinDecoderConfig.from_context(self)

        # --- Data Layer ---
        data_layer = DataLayerConstruct(self, "DataLayer", config=config)

        # --- Compute Layer ---
        compute_layer = ComputeLayerConstruct(
            self, "ComputeLayer", config=config, data_layer=data_layer
        )

        # --- API Layer ---
        api_layer = ApiLayerConstruct(
            self,
            "ApiLayer",
            config=config,
            orchestrator_fn=compute_layer.orchestrator_fn,
        )

        # --- Observability ---
        ObservabilityConstruct(
            self,
            "Observability",
            config=config,
            api=api_layer.api,
            orchestrator_fn=compute_layer.orchestrator_fn,
            backend_functions=compute_layer.backend_functions,
            table=data_layer.table,
            state_machine=compute_layer.state_machine,
        )

        # --- Outputs ---
        self._create_outputs(
            config=config,
            data_layer=data_layer,
            compute_layer=compute_layer,
            api_layer=api_layer,
        )

    def _create_outputs(
        self,
        config: VinDecoderConfig,
        data_layer: DataLayerConstruct,
        compute_layer: ComputeLayerConstruct,
        api_layer: ApiLayerConstruct,
    ) -> None:
        cdk.CfnOutput(
            self,
            "ApiUrl",
            value=api_layer.api.url,
            description="VIN Decoder API base URL",
        )
        cdk.CfnOutput(
            self,
            "ApiKeyId",
            value=api_layer.api.node.find_child(
                "VinDecoderApiKey"
            ).key_id,
            description="API Key ID (retrieve value via AWS console or CLI)",
        )
        cdk.CfnOutput(
            self,
            "StateMachineArn",
            value=compute_layer.state_machine.state_machine_arn,
            description="Step Functions state machine ARN",
        )
        cdk.CfnOutput(
            self,
            "CacheTableName",
            value=data_layer.table.table_name,
            description="DynamoDB cache table name",
        )
        cdk.CfnOutput(
            self,
            "DataBucketName",
            value=data_layer.data_bucket.bucket_name,
            description="S3 bucket for synthetic VIN data",
        )
        cdk.CfnOutput(
            self,
            "EventBusName",
            value=data_layer.event_bus.event_bus_name,
            description="EventBridge bus for decode events",
        )
        cdk.CfnOutput(
            self,
            "DashboardUrl",
            value=(
                f"https://console.aws.amazon.com/cloudwatch/home"
                f"#dashboards:name={config.dashboard_name}"
            ),
            description="CloudWatch dashboard URL",
        )
