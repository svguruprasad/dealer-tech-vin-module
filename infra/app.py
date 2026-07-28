#!/usr/bin/env python3
"""CDK app entry point for the VIN Decoder module."""

import aws_cdk as cdk

from stacks.vin_decoder_stack import VinDecoderStack

app = cdk.App()

VinDecoderStack(
    app,
    "VinDecoderStack",
    description="VIN Decoder module: API Gateway, Lambda orchestrator, "
    "Step Functions parallel workflow, DynamoDB cache, EventBridge, "
    "CloudWatch dashboard, and X-Ray tracing.",
)

app.synth()
