output "alarm_topic_arn" {
  description = "SNS topic that receives alarm and budget notifications."
  value       = aws_sns_topic.alarms.arn
}

output "dashboard_name" {
  description = "CloudWatch dashboard name."
  value       = aws_cloudwatch_dashboard.this.dashboard_name
}

output "dashboard_url" {
  description = "Console URL of the dashboard."
  value       = "https://${local.region}.console.aws.amazon.com/cloudwatch/home?region=${local.region}#dashboards:name=${aws_cloudwatch_dashboard.this.dashboard_name}"
}

output "alarm_names" {
  description = "Names of the CloudWatch alarms."
  value = [
    aws_cloudwatch_metric_alarm.query_errors.alarm_name,
    aws_cloudwatch_metric_alarm.ingest_errors.alarm_name,
    aws_cloudwatch_metric_alarm.api_5xx.alarm_name,
    aws_cloudwatch_metric_alarm.query_latency_p95.alarm_name,
    aws_cloudwatch_metric_alarm.estimated_cost.alarm_name,
    aws_cloudwatch_metric_alarm.dlq_depth.alarm_name,
  ]
}
