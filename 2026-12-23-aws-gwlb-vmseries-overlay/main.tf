# ============================================================================
# AWS Gateway Load Balancer + Palo Alto VM-Series Overlay Routing Lab
# Illustrative reference topology for multi-spoke egress, east-west & ingress
# ============================================================================

# --- 1. Security VPC (Service Provider) ---
resource "aws_vpc" "security" {
  cidr_block           = var.security_vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "security-vpc" }
}

resource "aws_internet_gateway" "security" {
  vpc_id = aws_vpc.security.id
  tags   = { Name = "security-igw" }
}

resource "aws_subnet" "sec_mgmt" {
  vpc_id            = aws_vpc.security.id
  cidr_block        = cidrsubnet(var.security_vpc_cidr, 8, 0) # 10.100.0.0/24
  availability_zone = var.az
  tags              = { Name = "sec-mgmt-subnet" }
}

resource "aws_subnet" "sec_trust" {
  vpc_id            = aws_vpc.security.id
  cidr_block        = cidrsubnet(var.security_vpc_cidr, 8, 1) # 10.100.1.0/24 (GWLB + eth1/1)
  availability_zone = var.az
  tags              = { Name = "sec-trust-dataplane-subnet" }
}

resource "aws_subnet" "sec_untrust" {
  vpc_id            = aws_vpc.security.id
  cidr_block        = cidrsubnet(var.security_vpc_cidr, 8, 2) # 10.100.2.0/24 (eth1/2 + EIP)
  availability_zone = var.az
  tags              = { Name = "sec-untrust-dataplane-subnet" }
}

resource "aws_route_table" "sec_untrust" {
  vpc_id = aws_vpc.security.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.security.id
  }
  tags = { Name = "sec-untrust-rt" }
}

resource "aws_route_table_association" "sec_untrust" {
  subnet_id      = aws_subnet.sec_untrust.id
  route_table_id = aws_route_table.sec_untrust.id
}

resource "aws_route_table_association" "sec_mgmt" {
  subnet_id      = aws_subnet.sec_mgmt.id
  route_table_id = aws_route_table.sec_untrust.id
}

# --- 2. Gateway Load Balancer, GENEVE Target Group & Endpoint Service ---
resource "aws_lb" "gwlb" {
  name                             = "vmseries-overlay-gwlb"
  load_balancer_type               = "gateway"
  enable_cross_zone_load_balancing = false
  subnets                          = [aws_subnet.sec_trust.id]
  tags                             = { Name = "vmseries-overlay-gwlb" }
}

resource "aws_lb_target_group" "gwlb_tg" {
  name        = "vmseries-geneve-tg"
  port        = 6081
  protocol    = "GENEVE"
  target_type = "ip"
  vpc_id      = aws_vpc.security.id

  health_check {
    port     = "443"
    protocol = "HTTPS"
    path     = "/php/login.php"
  }
}

resource "aws_lb_listener" "gwlb_listener" {
  load_balancer_arn = aws_lb.gwlb.arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.gwlb_tg.arn
  }
}

resource "aws_vpc_endpoint_service" "gwlb_svc" {
  acceptance_required        = false
  gateway_load_balancer_arns = [aws_lb.gwlb.arn]
  tags                       = { Name = "vmseries-gwlb-endpoint-svc" }
}

# --- 3. VM-Series Firewall ENIs (Mgmt Swap + Source/Dest Check OFF) ---
resource "aws_security_group" "fw_mgmt" {
  name   = "vmseries-mgmt-sg"
  vpc_id = aws_vpc.security.id
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [var.mgmt_allowed_cidr]
  }
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.mgmt_allowed_cidr]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "fw_dataplane" {
  name   = "vmseries-dataplane-sg"
  vpc_id = aws_vpc.security.id
  ingress {
    from_port   = 6081
    to_port     = 6081
    protocol    = "udp"
    cidr_blocks = [var.security_vpc_cidr]
  }
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [var.security_vpc_cidr]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# With mgmt-interface-swap=enable, device_index 0 becomes ethernet1/1 (trust dataplane)
resource "aws_network_interface" "fw_trust" {
  subnet_id         = aws_subnet.sec_trust.id
  security_groups   = [aws_security_group.fw_dataplane.id]
  source_dest_check = false
  tags              = { Name = "vmseries-eth1-1-trust" }
}

resource "aws_network_interface" "fw_mgmt" {
  subnet_id       = aws_subnet.sec_mgmt.id
  security_groups = [aws_security_group.fw_mgmt.id]
  tags            = { Name = "vmseries-mgmt" }
}

resource "aws_network_interface" "fw_untrust" {
  subnet_id         = aws_subnet.sec_untrust.id
  security_groups   = [aws_security_group.fw_dataplane.id]
  source_dest_check = false
  tags              = { Name = "vmseries-eth1-2-untrust" }
}

resource "aws_eip" "fw_untrust_eip" {
  domain            = "vpc"
  network_interface = aws_network_interface.fw_untrust.id
  tags              = { Name = "vmseries-eth1-2-eip" }
}

resource "aws_instance" "vmseries" {
  ami           = var.vmseries_ami_id
  instance_type = var.vmseries_instance_type

  # Bootstrap user-data enables mgmt-interface-swap, GWLB inspection, and overlay routing
  user_data = <<-EOF
    mgmt-interface-swap=enable
    plugin-op-commands=aws-gwlb-inspect:enable,aws-gwlb-overlay-routing:enable
  EOF

  network_interface {
    device_index         = 0
    network_interface_id = aws_network_interface.fw_trust.id
  }
  network_interface {
    device_index         = 1
    network_interface_id = aws_network_interface.fw_mgmt.id
  }
  network_interface {
    device_index         = 2
    network_interface_id = aws_network_interface.fw_untrust.id
  }

  tags = { Name = "vmseries-fw-1" }
}

resource "aws_lb_target_group_attachment" "fw_trust_reg" {
  target_group_arn = aws_lb_target_group.gwlb_tg.arn
  target_id        = aws_network_interface.fw_trust.private_ip
  port             = 6081
}

# --- 4. Transit Gateway Underlay for Multi-Spoke East-West ---
resource "aws_ec2_transit_gateway" "underlay" {
  description = "Underlay TGW for symmetric spoke-to-spoke east-west traffic"
  tags        = { Name = "spokes-underlay-tgw" }
}

# --- 5. Spoke VPCs: A, B and C, each with its OWN GWLB endpoint ---
# Distributed overlay east-west over a Transit Gateway underlay. Every spoke steers
# traffic that arrives on its TGW attachment through that spoke's local GWLB endpoint,
# so spoke-to-spoke traffic is inspected twice (once per spoke endpoint).
locals {
  spokes = {
    a = { cidr = var.spoke_a_cidr, peers = [var.spoke_b_cidr, var.spoke_c_cidr] }
    b = { cidr = var.spoke_b_cidr, peers = [var.spoke_a_cidr, var.spoke_c_cidr] }
    c = { cidr = var.spoke_c_cidr, peers = [var.spoke_a_cidr, var.spoke_b_cidr] }
  }
}

resource "aws_vpc" "spoke" {
  for_each             = local.spokes
  cidr_block           = each.value.cidr
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = "spoke-${each.key}-vpc" }
}

# Spoke A keeps its own Internet Gateway for the Spoke IGW edge-ingress design
resource "aws_internet_gateway" "spoke_a" {
  vpc_id = aws_vpc.spoke["a"].id
  tags   = { Name = "spoke-a-igw" }
}

resource "aws_subnet" "spoke_workload" {
  for_each          = local.spokes
  vpc_id            = aws_vpc.spoke[each.key].id
  cidr_block        = cidrsubnet(each.value.cidr, 8, 1) # x.x.1.0/24
  availability_zone = var.az
  tags              = { Name = "spoke-${each.key}-workload-subnet" }
}

resource "aws_subnet" "spoke_gwlbe" {
  for_each          = local.spokes
  vpc_id            = aws_vpc.spoke[each.key].id
  cidr_block        = cidrsubnet(each.value.cidr, 8, 2) # x.x.2.0/24 (separate subnet required)
  availability_zone = var.az
  tags              = { Name = "spoke-${each.key}-gwlbe-subnet" }
}

resource "aws_subnet" "spoke_tgw" {
  for_each          = local.spokes
  vpc_id            = aws_vpc.spoke[each.key].id
  cidr_block        = cidrsubnet(each.value.cidr, 8, 3) # x.x.3.0/24
  availability_zone = var.az
  tags              = { Name = "spoke-${each.key}-tgw-att-subnet" }
}

# One GWLB endpoint per spoke: vpce-spoke-a, vpce-spoke-b, vpce-spoke-c
resource "aws_vpc_endpoint" "spoke_gwlbe" {
  for_each          = local.spokes
  service_name      = aws_vpc_endpoint_service.gwlb_svc.service_name
  subnet_ids        = [aws_subnet.spoke_gwlbe[each.key].id]
  vpc_endpoint_type = "GatewayLoadBalancer"
  vpc_id            = aws_vpc.spoke[each.key].id
  tags              = { Name = "vpce-spoke-${each.key}" }
}

resource "aws_ec2_transit_gateway_vpc_attachment" "spoke" {
  for_each           = local.spokes
  transit_gateway_id = aws_ec2_transit_gateway.underlay.id
  vpc_id             = aws_vpc.spoke[each.key].id
  subnet_ids         = [aws_subnet.spoke_tgw[each.key].id]
  tags               = { Name = "spoke-${each.key}-tgw-att" }
}

# Workload RT: steer Internet egress + every peer spoke CIDR to the spoke's LOCAL GWLBe
resource "aws_route_table" "spoke_workload" {
  for_each = local.spokes
  vpc_id   = aws_vpc.spoke[each.key].id
  route {
    cidr_block      = "0.0.0.0/0"
    vpc_endpoint_id = aws_vpc_endpoint.spoke_gwlbe[each.key].id
  }
  dynamic "route" {
    for_each = each.value.peers
    content {
      cidr_block      = route.value
      vpc_endpoint_id = aws_vpc_endpoint.spoke_gwlbe[each.key].id
    }
  }
  tags = { Name = "spoke-${each.key}-workload-rt" }
}

resource "aws_route_table_association" "spoke_workload" {
  for_each       = local.spokes
  subnet_id      = aws_subnet.spoke_workload[each.key].id
  route_table_id = aws_route_table.spoke_workload[each.key].id
}

# GWLBe RT: consulted after the firewall returns the packet to the originating endpoint.
# Peer spoke CIDRs go to the TGW underlay; Spoke A also sends ingress return 0.0.0.0/0 to its IGW.
resource "aws_route_table" "spoke_gwlbe" {
  for_each = local.spokes
  vpc_id   = aws_vpc.spoke[each.key].id
  dynamic "route" {
    for_each = each.value.peers
    content {
      cidr_block         = route.value
      transit_gateway_id = aws_ec2_transit_gateway.underlay.id
    }
  }
  dynamic "route" {
    for_each = each.key == "a" ? [1] : []
    content {
      cidr_block = "0.0.0.0/0"
      gateway_id = aws_internet_gateway.spoke_a.id
    }
  }
  depends_on = [aws_ec2_transit_gateway_vpc_attachment.spoke]
  tags       = { Name = "spoke-${each.key}-gwlbe-rt" }
}

resource "aws_route_table_association" "spoke_gwlbe" {
  for_each       = local.spokes
  subnet_id      = aws_subnet.spoke_gwlbe[each.key].id
  route_table_id = aws_route_table.spoke_gwlbe[each.key].id
}

# TGW Attachment RT: steer traffic arriving from the TGW to the spoke's LOCAL GWLBe,
# so both the forward (destination spoke) and the return (source spoke) are inspected.
resource "aws_route_table" "spoke_tgw" {
  for_each = local.spokes
  vpc_id   = aws_vpc.spoke[each.key].id
  route {
    cidr_block      = aws_subnet.spoke_workload[each.key].cidr_block
    vpc_endpoint_id = aws_vpc_endpoint.spoke_gwlbe[each.key].id
  }
  tags = { Name = "spoke-${each.key}-tgw-att-rt" }
}

resource "aws_route_table_association" "spoke_tgw" {
  for_each       = local.spokes
  subnet_id      = aws_subnet.spoke_tgw[each.key].id
  route_table_id = aws_route_table.spoke_tgw[each.key].id
}

# --- 6. Spoke A IGW Edge-Associated Route Table for Inbound Ingress Inspection
resource "aws_route_table" "spoke_a_igw_edge" {
  vpc_id = aws_vpc.spoke["a"].id
  route {
    cidr_block      = aws_subnet.spoke_workload["a"].cidr_block
    vpc_endpoint_id = aws_vpc_endpoint.spoke_gwlbe["a"].id
  }
  tags = { Name = "spoke-a-igw-edge-rt" }
}

resource "aws_route_table_association" "spoke_a_igw_edge" {
  gateway_id     = aws_internet_gateway.spoke_a.id
  route_table_id = aws_route_table.spoke_a_igw_edge.id
}

