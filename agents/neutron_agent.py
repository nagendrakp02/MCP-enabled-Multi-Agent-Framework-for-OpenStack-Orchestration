"""
Neutron Agent

Specialized agent for network resource decisions in OpenStack.
Handles network topology, subnet configuration, and network optimization.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from openstack import connection
from openstack.network.v2.network import Network
from openstack.network.v2.subnet import Subnet
from openstack.network.v2.router import Router
from openstack.network.v2.security_group import SecurityGroup

from agents.base_agent import BaseAgent
from core.mcp import MCPContext
from core.llm_integration import LLMManager

logger = logging.getLogger(__name__)


@dataclass
class NeutronDecision:
    """Neutron agent decision structure."""
    network_topology: Dict[str, Any]
    subnet_configurations: List[Dict[str, Any]]
    router_configurations: List[Dict[str, Any]]
    security_group_rules: List[Dict[str, Any]]
    network_optimizations: List[str]


class NeutronAgent(BaseAgent):
    """
    Neutron Agent for network resource orchestration.
    
    Responsible for:
    - Network topology design
    - Subnet configuration
    - Router and gateway setup
    - Security group rules
    - Network quota validation
    """
    
    def __init__(self, config: Dict[str, Any], mcp_context: MCPContext, llm_manager: LLMManager):
        """
        Initialize Neutron agent.
        
        Args:
            config: Neutron agent configuration
            mcp_context: MCP context instance
            llm_manager: LLM manager instance
        """
        super().__init__("neutron", config, mcp_context, llm_manager)
        
        # Neutron-specific configuration
        self.default_cidr = config.get('default_cidr', '192.168.0.0/24')
        self.default_gateway = config.get('default_gateway', '192.168.0.1')
        self.preferred_network_type = config.get('preferred_network_type', 'vxlan')
    
    async def _init_agent(self) -> None:
        """Initialize Neutron-specific components."""
        logger.info("Initializing Neutron agent")
        
        # Load available networks
        self.available_networks = await self._get_available_networks()
        logger.info(f"Loaded {len(self.available_networks)} available networks")
    
    async def _get_available_networks(self) -> Dict[str, Network]:
        """
        Get all available networks.
        
        Returns:
            Dictionary of network names to network objects
        """
        try:
            networks = await asyncio.to_thread(
                list, self.openstack_conn.network.networks()
            )
            
            return {network.name: network for network in networks}
            
        except Exception as e:
            logger.error(f"Failed to get available networks: {e}")
            return {}
    
    async def _make_decisions(self, context: Dict[str, Any], llm_recommendations: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make Neutron-specific network decisions.
        
        Args:
            context: Current orchestration context
            llm_recommendations: LLM recommendations
            
        Returns:
            Neutron agent decisions
        """
        try:
            # Extract network requirements from context
            network_specs = context.get('network_specs', {})
            networks = network_specs.get('networks', [])
            
            # Design network topology
            topology = await self._design_network_topology(networks, context)
            
            # Configure subnets
            subnets = await self._configure_subnets(networks, topology)
            
            # Configure routers
            routers = await self._configure_routers(networks, subnets, context)
            
            # Configure security groups
            security_groups = await self._configure_security_groups(context)
            
            # Generate network optimizations
            optimizations = await self._generate_network_optimizations(
                networks, subnets, routers, context
            )
            
            # Validate against quota
            quota_check = await self.check_quota({
                'networks': len(networks),
                'subnets': len(subnets),
                'routers': len(routers),
                'security_groups': len(security_groups)
            })
            
            decision = NeutronDecision(
                network_topology=topology,
                subnet_configurations=subnets,
                router_configurations=routers,
                security_group_rules=security_groups,
                network_optimizations=optimizations
            )
            
            # Convert to dict for MCP storage
            decision_dict = {
                "network_topology": decision.network_topology,
                "subnet_configurations": decision.subnet_configurations,
                "router_configurations": decision.router_configurations,
                "security_group_rules": decision.security_group_rules,
                "network_optimizations": decision.network_optimizations,
                "quota_check": quota_check,
                "llm_recommendations": llm_recommendations
            }
            
            return decision_dict
            
        except Exception as e:
            logger.error(f"Neutron decision making failed: {e}")
            return {"error": str(e)}
    
    async def _design_network_topology(self, networks: List[Dict[str, Any]], context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Design network topology based on requirements.
        
        Args:
            networks: Network specifications
            context: Orchestration context
            
        Returns:
            Network topology design
        """
        topology = {
            "type": "private_isolated",
            "external_connectivity": False,
            "inter_network_routing": False,
            "network_count": len(networks)
        }
        
        # Determine topology based on network count and requirements
        if len(networks) == 1:
            topology["type"] = "single_private"
        elif len(networks) > 1:
            topology["type"] = "multi_tenant_isolated"
            topology["inter_network_routing"] = True
        
        # Check for external connectivity requirements
        for network in networks:
            if network.get('external', False):
                topology["external_connectivity"] = True
                topology["type"] = "hybrid"
        
        # Consider VM count for topology complexity
        vm_count = context.get('vm_specs', {}).get('count', 1)
        if vm_count > 10:
            topology["type"] = "enterprise_multi_tier"
        
        return topology
    
    async def _configure_subnets(self, networks: List[Dict[str, Any]], topology: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Configure subnet settings for networks.
        
        Args:
            networks: Network specifications
            topology: Network topology design
            
        Returns:
            Subnet configurations
        """
        subnets = []
        
        for i, network in enumerate(networks):
            network_name = network.get('name', f'network-{i+1}')
            subnet_cidr = network.get('subnet_cidr')
            
            # Generate CIDR if not provided
            if not subnet_cidr:
                # Use sequential private IP ranges
                base_octet = 10 + i
                subnet_cidr = f'192.168.{base_octet}.0/24'
            
            # Determine gateway IP
            gateway_ip = network.get('gateway_ip')
            if not gateway_ip:
                # Use first usable IP in subnet
                gateway_ip = subnet_cidr.replace('0/24', '1')
            
            # Configure DHCP
            enable_dhcp = network.get('enable_dhcp', True)
            
            # Configure DNS
            dns_nameservers = network.get('dns_nameservers', ['8.8.8.8', '8.8.4.4'])
            
            subnet_config = {
                "network_name": network_name,
                "cidr": subnet_cidr,
                "gateway_ip": gateway_ip,
                "enable_dhcp": enable_dhcp,
                "dns_nameservers": dns_nameservers,
                "allocation_pools": [
                    {
                        "start": subnet_cidr.replace('0/24', '10'),
                        "end": subnet_cidr.replace('0/24', '250')
                    }
                ]
            }
            
            subnets.append(subnet_config)
        
        return subnets
    
    async def _configure_routers(self, networks: List[Dict[str, Any]], subnets: List[Dict[str, Any]], 
                               context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Configure router settings.
        
        Args:
            networks: Network specifications
            subnets: Subnet configurations
            context: Orchestration context
            
        Returns:
            Router configurations
        """
        routers = []
        
        # Check if external connectivity is needed
        has_external = any(network.get('external', False) for network in networks)
        
        if has_external or len(networks) > 1:
            # Create main router
            router_config = {
                "name": "main-router",
                "external_gateway_info": None,
                "interfaces": []
            }
            
            # Add external gateway if needed
            if has_external:
                # Find external network
                external_networks = await self._find_external_networks()
                if external_networks:
                    router_config["external_gateway_info"] = {
                        "network_id": external_networks[0].id
                    }
            
            # Add internal interfaces
            for subnet in subnets:
                router_config["interfaces"].append({
                    "subnet_name": subnet["network_name"],
                    "subnet_id": None  # Will be set during Heat template generation
                })
            
            routers.append(router_config)
        
        return routers
    
    async def _configure_security_groups(self, context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Configure security group rules.
        
        Args:
            context: Orchestration context
            
        Returns:
            Security group configurations
        """
        security_groups = []
        
        # Default security group for VMs
        vm_security_group = {
            "name": "default-vm-sg",
            "description": "Default security group for VMs",
            "rules": [
                {
                    "direction": "ingress",
                    "ethertype": "IPv4",
                    "protocol": "tcp",
                    "port_range_min": 22,
                    "port_range_max": 22,
                    "remote_ip_prefix": "0.0.0.0/0",
                    "description": "SSH access"
                },
                {
                    "direction": "ingress",
                    "ethertype": "IPv4",
                    "protocol": "icmp",
                    "description": "ICMP ping"
                }
            ]
        }
        
        # Add additional rules based on context
        vm_count = context.get('vm_specs', {}).get('count', 1)
        
        if vm_count > 1:
            # Allow communication between VMs in same network
            vm_security_group["rules"].append({
                "direction": "ingress",
                "ethertype": "IPv4",
                "protocol": "tcp",
                "port_range_min": 1,
                "port_range_max": 65535,
                "remote_group_id": None,  # Will be set during Heat template generation
                "description": "Internal network communication"
            })
        
        security_groups.append(vm_security_group)
        
        # Add web server security group if needed
        if context.get('special_requirements', []):
            for requirement in context['special_requirements']:
                if 'web' in requirement.lower() or 'http' in requirement.lower():
                    web_sg = {
                        "name": "web-server-sg",
                        "description": "Security group for web servers",
                        "rules": [
                            {
                                "direction": "ingress",
                                "ethertype": "IPv4",
                                "protocol": "tcp",
                                "port_range_min": 80,
                                "port_range_max": 80,
                                "remote_ip_prefix": "0.0.0.0/0",
                                "description": "HTTP access"
                            },
                            {
                                "direction": "ingress",
                                "ethertype": "IPv4",
                                "protocol": "tcp",
                                "port_range_min": 443,
                                "port_range_max": 443,
                                "remote_ip_prefix": "0.0.0.0/0",
                                "description": "HTTPS access"
                            }
                        ]
                    }
                    security_groups.append(web_sg)
                    break
        
        return security_groups
    
    async def _generate_network_optimizations(self, networks: List[Dict[str, Any]], 
                                            subnets: List[Dict[str, Any]], 
                                            routers: List[Dict[str, Any]], 
                                            context: Dict[str, Any]) -> List[str]:
        """
        Generate network optimization recommendations.
        
        Args:
            networks: Network specifications
            subnets: Subnet configurations
            routers: Router configurations
            context: Orchestration context
            
        Returns:
            List of optimization recommendations
        """
        optimizations = []
        
        # Check for network efficiency
        if len(networks) > 3:
            optimizations.append("Consider consolidating networks to reduce complexity")
        
        # Check for subnet efficiency
        for subnet in subnets:
            cidr = subnet.get('cidr', '')
            if '/16' in cidr:
                optimizations.append(f"Consider using smaller CIDR blocks for {subnet['network_name']} to improve security")
        
        # Check for router optimization
        if len(routers) > 1:
            optimizations.append("Consider consolidating routers to reduce management overhead")
        
        # Check for security optimization
        if any('0.0.0.0/0' in str(rule) for sg in self._configure_security_groups(context) for rule in sg.get('rules', [])):
            optimizations.append("Review security group rules for overly permissive access")
        
        # Check for high availability
        vm_count = context.get('vm_specs', {}).get('count', 1)
        if vm_count > 5:
            optimizations.append("Consider implementing network load balancing for high availability")
        
        return optimizations
    
    async def _find_external_networks(self) -> List[Network]:
        """
        Find external networks in the OpenStack environment.
        
        Returns:
            List of external networks
        """
        try:
            networks = await asyncio.to_thread(
                list, self.openstack_conn.network.networks()
            )
            
            return [net for net in networks if net.is_router_external]
            
        except Exception as e:
            logger.error(f"Failed to find external networks: {e}")
            return []
    
    async def validate_resources(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate network resource specifications.
        
        Args:
            resources: Resource specifications to validate
            
        Returns:
            Validation results
        """
        errors = []
        warnings = []
        
        # Check network configurations
        for network in resources.get('network_topology', {}).get('networks', []):
            if not network.get('name'):
                errors.append("Network name is required")
        
        # Check subnet configurations
        for subnet in resources.get('subnet_configurations', []):
            cidr = subnet.get('cidr', '')
            if not cidr:
                errors.append("Subnet CIDR is required")
            elif not self._validate_cidr(cidr):
                errors.append(f"Invalid CIDR format: {cidr}")
        
        # Check for overlapping subnets
        subnets = resources.get('subnet_configurations', [])
        for i, subnet1 in enumerate(subnets):
            for j, subnet2 in enumerate(subnets[i+1:], i+1):
                if self._cidr_overlap(subnet1['cidr'], subnet2['cidr']):
                    warnings.append(f"Overlapping subnets detected: {subnet1['cidr']} and {subnet2['cidr']}")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
    
    def _validate_cidr(self, cidr: str) -> bool:
        """
        Validate CIDR format.
        
        Args:
            cidr: CIDR string to validate
            
        Returns:
            True if valid, False otherwise
        """
        try:
            import ipaddress
            ipaddress.ip_network(cidr, strict=False)
            return True
        except ValueError:
            return False
    
    def _cidr_overlap(self, cidr1: str, cidr2: str) -> bool:
        """
        Check if two CIDR blocks overlap.
        
        Args:
            cidr1: First CIDR block
            cidr2: Second CIDR block
            
        Returns:
            True if they overlap, False otherwise
        """
        try:
            import ipaddress
            net1 = ipaddress.ip_network(cidr1, strict=False)
            net2 = ipaddress.ip_network(cidr2, strict=False)
            return net1.overlaps(net2)
        except ValueError:
            return False
    
    async def get_available_resources(self) -> Dict[str, Any]:
        """
        Get available network resources.
        
        Returns:
            Available network resources information
        """
        try:
            # Get network statistics
            networks = await asyncio.to_thread(
                list, self.openstack_conn.network.networks()
            )
            
            subnets = await asyncio.to_thread(
                list, self.openstack_conn.network.subnets()
            )
            
            routers = await asyncio.to_thread(
                list, self.openstack_conn.network.routers()
            )
            
            security_groups = await asyncio.to_thread(
                list, self.openstack_conn.network.security_groups()
            )
            
            return {
                "total_networks": len(networks),
                "total_subnets": len(subnets),
                "total_routers": len(routers),
                "total_security_groups": len(security_groups),
                "external_networks": [net.name for net in networks if net.is_router_external],
                "network_types": list(set(net.provider_network_type for net in networks if hasattr(net, 'provider_network_type')))
            }
            
        except Exception as e:
            logger.error(f"Failed to get available network resources: {e}")
            return {}
    
    async def check_quota(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check network quota.
        
        Args:
            resources: Resource requirements
            
        Returns:
            Quota check results
        """
        try:
            # Get network quotas
            quotas = await asyncio.to_thread(
                self.openstack_conn.get_network_quotas,
                self.openstack_conn.current_project_id
            )
            
            # Check specific quotas
            checks = {}
            
            # Network quota
            network_limit = quotas.get('network', 100)
            network_used = quotas.get('network_used', 0)
            network_needed = resources.get('networks', 0)
            
            checks['networks'] = {
                'limit': network_limit,
                'used': network_used,
                'needed': network_needed,
                'available': network_limit - network_used,
                'within_quota': (network_used + network_needed) <= network_limit
            }
            
            # Subnet quota
            subnet_limit = quotas.get('subnet', 100)
            subnet_used = quotas.get('subnet_used', 0)
            subnet_needed = resources.get('subnets', 0)
            
            checks['subnets'] = {
                'limit': subnet_limit,
                'used': subnet_used,
                'needed': subnet_needed,
                'available': subnet_limit - subnet_used,
                'within_quota': (subnet_used + subnet_needed) <= subnet_limit
            }
            
            # Router quota
            router_limit = quotas.get('router', 10)
            router_used = quotas.get('router_used', 0)
            router_needed = resources.get('routers', 0)
            
            checks['routers'] = {
                'limit': router_limit,
                'used': router_used,
                'needed': router_needed,
                'available': router_limit - router_used,
                'within_quota': (router_used + router_needed) <= router_limit
            }
            
            # Security group quota
            sg_limit = quotas.get('security_group', 10)
            sg_used = quotas.get('security_group_used', 0)
            sg_needed = resources.get('security_groups', 0)
            
            checks['security_groups'] = {
                'limit': sg_limit,
                'used': sg_used,
                'needed': sg_needed,
                'available': sg_limit - sg_used,
                'within_quota': (sg_used + sg_needed) <= sg_limit
            }
            
            # Overall quota status
            within_quota = all(check['within_quota'] for check in checks.values())
            
            return {
                "within_quota": within_quota,
                "quota_details": checks,
                "quota_summary": {
                    "total_networks": network_limit,
                    "used_networks": network_used,
                    "available_networks": network_limit - network_used,
                    "total_subnets": subnet_limit,
                    "used_subnets": subnet_used,
                    "available_subnets": subnet_limit - subnet_used,
                    "total_routers": router_limit,
                    "used_routers": router_used,
                    "available_routers": router_limit - router_used,
                    "total_security_groups": sg_limit,
                    "used_security_groups": sg_used,
                    "available_security_groups": sg_limit - sg_used
                }
            }
            
        except Exception as e:
            logger.error(f"Network quota check failed: {e}")
            return {
                "within_quota": False,
                "error": str(e)
            }