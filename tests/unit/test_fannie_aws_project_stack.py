import aws_cdk as core
import aws_cdk.assertions as assertions

from fannie_aws_project.fannie_aws_project_stack import FannieAwsProjectStack


def test_simplified_collateral_risk_platform_created():
    app = core.App()
    stack = FannieAwsProjectStack(app, "fannie-aws-project")
    template = assertions.Template.from_stack(stack)

    template.resource_count_is("AWS::S3::Bucket", 2)
    template.resource_count_is("AWS::DynamoDB::Table", 2)
    template.resource_count_is("AWS::SQS::Queue", 2)
    template.resource_count_is("AWS::Glue::Database", 1)
    template.resource_count_is("AWS::Glue::Table", 1)
    template.resource_count_is("AWS::Glue::Crawler", 1)
    template.resource_count_is("AWS::ApiGateway::RestApi", 1)
    template.resource_count_is("AWS::Lambda::EventSourceMapping", 1)

    template.has_resource_properties("AWS::Lambda::Function", {
        "Handler": "api_upload_init_handler.lambda_handler",
        "Runtime": "python3.12",
        "Environment": {
            "Variables": assertions.Match.object_like({
                "INPUT_BUCKET_NAME": assertions.Match.any_value(),
                "RISK_JOB_TABLE_NAME": assertions.Match.any_value(),
            })
        }
    })

    template.has_resource_properties("AWS::Lambda::Function", {
        "Handler": "worker_handler.lambda_handler",
        "Runtime": "python3.12",
        "Environment": {
            "Variables": assertions.Match.object_like({
                "INPUT_BUCKET_NAME": assertions.Match.any_value(),
                "OUTPUT_BUCKET_NAME": assertions.Match.any_value(),
                "RISK_JOB_TABLE_NAME": assertions.Match.any_value(),
                "RESULT_INDEX_TABLE_NAME": assertions.Match.any_value(),
                "GLUE_DATABASE_NAME": assertions.Match.any_value(),
                "GLUE_RAW_TABLE_NAME": assertions.Match.any_value(),
                "GLUE_OUTPUT_CRAWLER_NAME": "fannie-collateral-results-crawler",
            })
        }
    })

    template.has_resource_properties("AWS::Glue::Table", {
        "TableInput": {
            "Name": "raw_property_collateral_tapes",
            "Parameters": {
                "classification": "csv",
                "skip.header.line.count": "1",
            }
        }
    })

    template.has_resource_properties("AWS::S3::Bucket", {
        "CorsConfiguration": {
            "CorsRules": assertions.Match.array_with([
                assertions.Match.object_like({
                    "AllowedMethods": ["PUT", "GET", "HEAD"],
                    "AllowedOrigins": ["http://localhost:5173", "http://127.0.0.1:5173"],
                })
            ])
        }
    })
