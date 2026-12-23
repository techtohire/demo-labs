output "gwlb_endpoint_service_name" {
  value = aws_vpc_endpoint_service.gwlb_svc.service_name
}

output "spoke_gwlbe_ids" {
  description = "Each spoke's own GWLBe ID; associate each with its VM-Series subinterface (e.g. ethernet1/1.101/.102/.103)"
  value       = { for k, e in aws_vpc_endpoint.spoke_gwlbe : "vpce-spoke-${k}" => e.id }
}

output "vmseries_untrust_eip" {
  value = aws_eip.fw_untrust_eip.public_ip
}
