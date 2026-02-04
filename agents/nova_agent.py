"""
Nova Agent

Specialized agent for compute resource decisions in OpenStack.
Handles VM flavor selection, instance placement, and compute optimization.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from openstack import connection
from openstack.compute.v2.flavor import Flavor
from openstack.compute.v2.server import Server

from agents.base_agent import BaseAgent
from core.mcp import MCPContext
from core.llm_integration import LLMManager

logger = logging.getLogger(__name__)


@dataclass
class NovaDecision:
    """Nova agent decision structure."""
    selected_flavors: List[str]
    instance_count: int
    placement_strategy: str
    resource_allocation: Dict[str, Any]
    optimization_recommendations: List[str]


class NovaAgent(BaseAgent):
    """
    Nova Agent for compute resource orchestration.
    
    Responsible for:
    - VM flavor selection based on requirements
    - Instance placement optimization
    - Resource allocation strategy
    - Compute quota validation
    """
    
    def __init__(self, config: Dict[str, Any], mcp_context: MCPContext, llm_manager: LLMManager):
        """
        Initialize Nova agent.
        
        Args:
            config: Nova agent configuration
            mcp_context: MCP context instance
            llm_manager: LLM manager instance
        """
        super().__init__("nova", config, mcp_context, llm_manager)
        
        # Nova-specific configuration
        self.default_flavor = config.get('default_flavor', 'm1.small')
        self.preferred_flavors = config.get('preferred_flavors', ['m1.small', 'm1.medium', 'm1.large'])
        self.max_instances_per_host = config.get('max_instances_per_host', 10)
    
    async def _init_agent(self) -> None:
        """Initialize Nova-specific components."""
        logger.info("Initializing Nova agent")
        
        # Load available flavors
        self.available_flavors = await self._get_available_flavors()
        logger.info(f"Loaded {len(self.available_flavors)} available flavors")
    
    async def _get_available_flavors(self) -> Dict[str, Flavor]:
        """
        Get all available VM flavors.
        
        Returns:
            Dictionary of flavor names to flavor objects
        """
        try:
            flavors = await asyncio.to_thread(
                list,
                self.openstack_conn.compute.flavors(details=True)
            )
            
            return {flavor.name: flavor for flavor in flavors}
            
        except Exception as e:
            logger.error(f"Failed to get available flavors: {e}")
            return {}
    
    async def _make_decisions(self, context: Dict[str, Any], llm_recommendations: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make Nova-specific compute decisions.
        
        Args:
            context: Current orchestration context
            llm_recommendations: LLM recommendations
            
        Returns:
            Nova agent decisions
        """
        try:
            # Extract requirements from context
            vm_specs = context.get('vm_specs', {})
            vm_count = vm_specs.get('count', 1)
            requested_flavor = vm_specs.get('flavor')
            
            # Select appropriate flavors
            selected_flavors = await self._select_flavors(vm_specs, requested_flavor)
            
            # Determine placement strategy
            placement_strategy = await self._determine_placement_strategy(vm_count, selected_flavors)
            
            # Calculate resource allocation
            resource_allocation = await self._calculate_resource_allocation(
                vm_count, selected_flavors, placement_strategy
            )
            
            # Generate optimization recommendations
            optimizations = await self._generate_optimizations(
                vm_count, selected_flavors, context
            )
            
            # Validate against quota
            quota_check = await self.check_quota(resource_allocation)
            
            decision = NovaDecision(
                selected_flavors=selected_flavors,
                instance_count=vm_count,
                placement_strategy=placement_strategy,
                resource_allocation=resource_allocation,
                optimization_recommendations=optimizations
            )
            
            # Convert to dict for MCP storage
            decision_dict = {
                "selected_flavors": decision.selected_flavors,
                "instance_count": decision.instance_count,
                "placement_strategy": decision.placement_strategy,
                "resource_allocation": decision.resource_allocation,
                "optimization_recommendations": decision.optimization_recommendations,
                "quota_check": quota_check,
                "llm_recommendations": llm_recommendations
            }
            
            return decision_dict
            
        except Exception as e:
            logger.error(f"Nova decision making failed: {e}")
            return {"error": str(e)}
    
    async def _select_flavors(self, vm_specs: Dict[str, Any], requested_flavor: Optional[str]) -> List[str]:
        """
        Select appropriate VM flavors based on requirements.
        
        Args:
            vm_specs: VM specifications from context
            requested_flavor: User-requested flavor (if any)
            
        Returns:
            List of selected flavor names
        """
        # If specific flavor requested, try to use it
        if requested_flavor and requested_flavor in self.available_flavors:
            return [requested_flavor] * vm_specs.get('count', 1)
        
        # Otherwise, select based on requirements
        cpu_req = vm_specs.get('vcpus', 1)
        ram_req = vm_specs.get('ram_gb', 2)
        disk_req = vm_specs.get('disk_gb', 20)
        
        suitable_flavors = []
        
        for flavor_name, flavor in self.available_flavors.items():
            if (flavor.vcpus >= cpu_req and 
                flavor.ram >= ram_req * 1024 and  # Convert GB to MB
                flavor.disk >= disk_req):
                suitable_flavors.append((flavor_name, flavor))
        
        # Sort by resource efficiency (smallest suitable flavor first)
        suitable_flavors.sort(key=lambda x: (x[1].vcpus, x[1].ram, x[1].disk))
        
        if suitable_flavors:
            selected_flavor = suitable_flavors[0][0]
            return [selected_flavor] * vm_specs.get('count', 1)
        else:
            # Fall back to default flavor
            logger.warning(f"No suitable flavors found, using default: {self.default_flavor}")
            return [self.default_flavor] * vm_specs.get('count', 1)
    
    async def _determine_placement_strategy(self, vm_count: int, selected_flavors: List[str]) -> str:
        """
        Determine instance placement strategy.
        
        Args:
            vm_count: Number of VMs to deploy
            selected_flavors: Selected flavor names
            
        Returns:
            Placement strategy description
        """
        if vm_count <= 2:
            return "single_host"  # Small deployments on single host for simplicity
        
        # For larger deployments, consider anti-affinity
        total_vcpus = sum(self.available_flavors[flavor].vcpus for flavor in selected_flavors)
        
        if total_vcpus > 8:
            return "anti_affinity"  # Distribute across hosts for high CPU usage
        else:
            return "balanced_distribution"
    
    async def _calculate_resource_allocation(self, vm_count: int, selected_flavors: List[str], 
                                           placement_strategy: str) -> Dict[str, Any]:
        """
        Calculate resource allocation requirements.
        
        Args:
            vm_count: Number of VMs
            selected_flavors: Selected flavor names
            placement_strategy: Placement strategy
            
        Returns:
            Resource allocation details
        """
        total_vcpus = 0
        total_ram = 0
        total_disk = 0
        
        for flavor_name in selected_flavors:
            flavor = self.available_flavors[flavor_name]
            total_vcpus += flavor.vcpus
            total_ram += flavor.ram
            total_disk += flavor.disk
        
        # Calculate host requirements based on placement strategy
        if placement_strategy == "single_host":
            hosts_required = 1
        elif placement_strategy == "anti_affinity":
            hosts_required = min(vm_count, 4)  # Limit to 4 hosts maximum
        else:  # balanced_distribution
            hosts_required = min(vm_count // 2, 3)  # Distribute across 2-3 hosts
        
        return {
            "total_vcpus": total_vcpus,
            "total_ram_mb": total_ram,
            "total_disk_gb": total_disk,
            "hosts_required": hosts_required,
            "avg_vcpus_per_host": total_vcpus / max(hosts_required, 1),
            "avg_ram_per_host_mb": total_ram / max(hosts_required, 1)
        }
    
    async def _generate_optimizations(self, vm_count: int, selected_flavors: List[str], 
                                    context: Dict[str, Any]) -> List[str]:
        """
        Generate optimization recommendations.
        
        Args:
            vm_count: Number of VMs
            selected_flavors: Selected flavor names
            context: Orchestration context
            
        Returns:
            List of optimization recommendations
        """
        optimizations = []
        
        # Check for resource efficiency
        if vm_count > 5:
            optimizations.append("Consider using larger flavors to reduce management overhead")
        
        # Check for memory optimization
        total_ram = sum(self.available_flavors[flavor].ram for flavor in selected_flavors)
        if total_ram > 32768:  # > 32GB
            optimizations.append("Consider memory-optimized instances for better performance")
        
        # Check for storage optimization
        total_disk = sum(self.available_flavors[flavor].disk for flavor in selected_flavors)
        if total_disk > 500:
            optimizations.append("Consider using external storage volumes for better I/O performance")
        
        # Check for network optimization
        if context.get('network_specs', {}).get('networks'):
            optimizations.append("Consider network optimization for multi-VM deployments")
        
        return optimizations
    
    async def validate_resources(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate compute resource specifications.
        
        Args:
            resources: Resource specifications to validate
            
        Returns:
            Validation results
        """
        errors = []
        warnings = []
        
        # Check flavor availability
        for flavor in resources.get('selected_flavors', []):
            if flavor not in self.available_flavors:
                errors.append(f"Flavor '{flavor}' is not available")
        
        # Check resource limits
        allocation = resources.get('resource_allocation', {})
        if allocation.get('total_vcpus', 0) > 100:
            warnings.append("High CPU allocation detected, ensure sufficient host resources")
        
        if allocation.get('total_ram_mb', 0) > 131072:  # > 128GB
            warnings.append("High memory allocation detected, consider memory optimization")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
    
    async def get_available_resources(self) -> Dict[str, Any]:
        """
        Get available compute resources.
        
        Returns:
            Available compute resources information
        """
        try:
            # Get hypervisor statistics
            hypervisors = await asyncio.to_thread(
                list, self.openstack_conn.compute.hypervisors()
            )
            
            total_vcpus = sum(h.vcpus for h in hypervisors)
            total_ram = sum(h.memory_mb for h in hypervisors)
            total_disk = sum(h.local_gb for h in hypervisors)
            
            # Get used resources
            used_vcpus = sum(h.vcpus_used for h in hypervisors)
            used_ram = sum(h.memory_mb_used for h in hypervisors)
            used_disk = sum(h.local_gb_used for h in hypervisors)
            
            return {
                "total_vcpus": total_vcpus,
                "total_ram_mb": total_ram,
                "total_disk_gb": total_disk,
                "used_vcpus": used_vcpus,
                "used_ram_mb": used_ram,
                "used_disk_gb": used_disk,
                "available_vcpus": total_vcpus - used_vcpus,
                "available_ram_mb": total_ram - used_ram,
                "available_disk_gb": total_disk - used_disk,
                "hypervisor_count": len(hypervisors),
                "flavors": list(self.available_flavors.keys())
            }
            
        except Exception as e:
            logger.error(f"Failed to get available compute resources: {e}")
            return {}
    
    async def check_quota(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check compute quota.
        
        Args:
            resources: Resource requirements
            
        Returns:
            Quota check results
        """
        try:
            # Get compute quotas
            quotas = await asyncio.to_thread(
                self.openstack_conn.get_compute_quotas,
                self.openstack_conn.current_project_id
            )
            
            # Check specific quotas
            checks = {}
            
            # Instance quota
            instance_limit = quotas.get('instances', 10)
            instance_used = quotas.get('instances_in_use', 0)
            instance_needed = resources.get('instance_count', 1)
            
            checks['instances'] = {
                'limit': instance_limit,
                'used': instance_used,
                'needed': instance_needed,
                'available': instance_limit - instance_used,
                'within_quota': (instance_used + instance_needed) <= instance_limit
            }
            
            # Core quota
            core_limit = quotas.get('cores', 20)
            core_used = quotas.get('cores_in_use', 0)
            core_needed = resources.get('total_vcpus', 0)
            
            checks['cores'] = {
                'limit': core_limit,
                'used': core_used,
                'needed': core_needed,
                'available': core_limit - core_used,
                'within_quota': (core_used + core_needed) <= core_limit
            }
            
            # RAM quota
            ram_limit = quotas.get('ram', 51200)  # MB
            ram_used = quotas.get('ram_in_use', 0)
            ram_needed = resources.get('total_ram_mb', 0)
            
            checks['ram'] = {
                'limit': ram_limit,
                'used': ram_used,
                'needed': ram_needed,
                'available': ram_limit - ram_used,
                'within_quota': (ram_used + ram_needed) <= ram_limit
            }
            
            # Overall quota status
            within_quota = all(check['within_quota'] for check in checks.values())
            
            return {
                "within_quota": within_quota,
                "quota_details": checks,
                "quota_summary": {
                    "total_instances": instance_limit,
                    "used_instances": instance_used,
                    "available_instances": instance_limit - instance_used,
                    "total_cores": core_limit,
                    "used_cores": core_used,
                    "available_cores": core_limit - core_used,
                    "total_ram_mb": ram_limit,
                    "used_ram_mb": ram_used,
                    "available_ram_mb": ram_limit - ram_used
                }
            }
            
        except Exception as e:
            logger.error(f"Quota check failed: {e}")
            return {
                "within_quota": False,
                "error": str(e)
            }