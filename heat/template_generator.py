"""
Heat Template Generator

This module generates Heat orchestration templates based on agent decisions.
Converts structured orchestration decisions into executable Heat templates.
"""

import asyncio
import logging
import json
from typing import Dict, Any, List, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class HeatTemplateGenerator:
    """
    Heat Template Generator for creating orchestration templates.
    
    Converts agent decisions into Heat templates that can be executed by OpenStack Heat.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Heat template generator.
        
        Args:
            config: Heat configuration
        """
        self.config = config
        self.template_timeout = config.get('template_timeout', 1200)
    
    async def generate_template(self, nova_decisions: Dict[str, Any], 
                              neutron_decisions: Dict[str, Any], 
                              glance_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate complete Heat template from agent decisions.
        
        Args:
            nova_decisions: Nova agent decisions
            neutron_decisions: Neutron agent decisions
            glance_decisions: Glance agent decisions
            
        Returns:
            Generated Heat template
        """
        try:
            logger.info("Generating Heat template from agent decisions")
            
            # Generate template components
            resources = await self._generate_resources(
                nova_decisions, neutron_decisions, glance_decisions
            )
            
            parameters = await self._generate_parameters(
                nova_decisions, neutron_decisions, glance_decisions
            )
            
            outputs = await self._generate_outputs(resources)
            
            # Create complete template
            template = {
                "heat_template_version": "2018-08-31",
                "description": "AI-Orchestrated OpenStack Deployment",
                "parameters": parameters,
                "resources": resources,
                "outputs": outputs
            }
            
            # Validate template structure
            validation = await self._validate_template_structure(template)
            if not validation['valid']:
                logger.warning(f"Template validation warnings: {validation['warnings']}")
            
            logger.info("Heat template generated successfully")
            return template
            
        except Exception as e:
            logger.error(f"Template generation failed: {e}")
            raise
    
    async def _generate_resources(self, nova_decisions: Dict[str, Any], 
                                neutron_decisions: Dict[str, Any], 
                                glance_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate Heat resources from agent decisions.
        
        Args:
            nova_decisions: Nova agent decisions
            neutron_decisions: Neutron agent decisions
            glance_decisions: Glance agent decisions
            
        Returns:
            Heat resources dictionary
        """
        resources = {}
        
        # Generate networks
        network_resources = await self._generate_network_resources(neutron_decisions)
        resources.update(network_resources)
        
        # Generate security groups
        sg_resources = await self._generate_security_group_resources(neutron_decisions)
        resources.update(sg_resources)
        
        # Generate routers
        router_resources = await self._generate_router_resources(neutron_decisions)
        resources.update(router_resources)
        
        # Generate VMs
        vm_resources = await self._generate_vm_resources(nova_decisions, glance_decisions)
        resources.update(vm_resources)
        
        return resources
    
    async def _generate_network_resources(self, neutron_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate network resources.
        
        Args:
            neutron_decisions: Neutron agent decisions
            
        Returns:
            Network resources
        """
        resources = {}
        subnet_configs = neutron_decisions.get('subnet_configurations', [])
        
        for i, subnet_config in enumerate(subnet_configs):
            network_name = subnet_config['network_name']
            subnet_cidr = subnet_config['cidr']
            gateway_ip = subnet_config['gateway_ip']
            
            # Network resource
            network_key = f"network_{i+1}"
            resources[network_key] = {
                "type": "OS::Neutron::Net",
                "properties": {
                    "name": network_name,
                    "admin_state_up": True
                }
            }
            
            # Subnet resource
            subnet_key = f"subnet_{i+1}"
            resources[subnet_key] = {
                "type": "OS::Neutron::Subnet",
                "properties": {
                    "name": f"{network_name}-subnet",
                    "network_id": {"get_resource": network_key},
                    "cidr": subnet_cidr,
                    "gateway_ip": gateway_ip,
                    "enable_dhcp": subnet_config['enable_dhcp'],
                    "dns_nameservers": subnet_config['dns_nameservers'],
                    "allocation_pools": subnet_config['allocation_pools']
                }
            }
        
        return resources
    
    async def _generate_security_group_resources(self, neutron_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate security group resources.
        
        Args:
            neutron_decisions: Neutron agent decisions
            
        Returns:
            Security group resources
        """
        resources = {}
        sg_configs = neutron_decisions.get('security_group_rules', [])
        
        for i, sg_config in enumerate(sg_configs):
            sg_name = sg_config['name']
            
            # Security group resource
            sg_key = f"security_group_{i+1}"
            resources[sg_key] = {
                "type": "OS::Neutron::SecurityGroup",
                "properties": {
                    "name": sg_name,
                    "description": sg_config.get('description', ''),
                    "rules": sg_config.get('rules', [])
                }
            }
        
        return resources
    
    async def _generate_router_resources(self, neutron_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate router resources.
        
        Args:
            neutron_decisions: Neutron agent decisions
            
        Returns:
            Router resources
        """
        resources = {}
        router_configs = neutron_decisions.get('router_configurations', [])
        
        for i, router_config in enumerate(router_configs):
            router_name = router_config['name']
            
            # Router resource
            router_key = f"router_{i+1}"
            router_props = {
                "name": router_name,
                "admin_state_up": True
            }
            
            # Add external gateway if configured
            if router_config.get('external_gateway_info'):
                router_props['external_gateway_info'] = router_config['external_gateway_info']
            
            resources[router_key] = {
                "type": "OS::Neutron::Router",
                "properties": router_props
            }
            
            # Router interfaces
            for j, interface in enumerate(router_config.get('interfaces', [])):
                interface_key = f"router_interface_{i+1}_{j+1}"
                resources[interface_key] = {
                    "type": "OS::Neutron::RouterInterface",
                    "properties": {
                        "router_id": {"get_resource": router_key},
                        "subnet_id": {"get_resource": f"subnet_{j+1}"}
                    }
                }
        
        return resources
    
    async def _generate_vm_resources(self, nova_decisions: Dict[str, Any], 
                                    glance_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate VM resources.
        
        Args:
            nova_decisions: Nova agent decisions
            glance_decisions: Glance agent decisions
            
        Returns:
            VM resources
        """
        resources = {}
        
        # Get VM specifications
        selected_flavors = nova_decisions.get('selected_flavors', [])
        selected_images = glance_decisions.get('selected_images', [])
        
        # Get network information
        subnet_configs = []
        if 'neutron_decisions' in nova_decisions:
            subnet_configs = nova_decisions['neutron_decisions'].get('subnet_configurations', [])
        
        # Create VMs
        for i in range(len(selected_flavors)):
            flavor = selected_flavors[i]
            image_config = selected_images[0] if selected_images else {}
            
            vm_key = f"vm_{i+1}"
            resources[vm_key] = {
                "type": "OS::Nova::Server",
                "properties": {
                    "name": f"vm-{i+1}",
                    "flavor": flavor,
                    "image": image_config.get('name', 'ubuntu-22.04'),
                    "key_name": "default-keypair",  # TODO: Make configurable
                    "networks": [
                        {
                            "network": {"get_resource": f"network_{1 if subnet_configs else 1}"}
                        }
                    ],
                    "security_groups": [
                        {"get_resource": "security_group_1"}
                    ]
                }
            }
        
        return resources
    
    async def _generate_parameters(self, nova_decisions: Dict[str, Any], 
                                 neutron_decisions: Dict[str, Any], 
                                 glance_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate Heat template parameters.
        
        Args:
            nova_decisions: Nova agent decisions
            neutron_decisions: Neutron agent decisions
            glance_decisions: Glance agent decisions
            
        Returns:
            Template parameters
        """
        parameters = {
            "stack_name": {
                "type": "string",
                "description": "Name of the stack",
                "default": "ai-orchestrated-stack"
            },
            "key_name": {
                "type": "string",
                "description": "Name of keypair to assign to servers",
                "default": "default-keypair"
            }
        }
        
        # Add flavor parameter if multiple flavors available
        selected_flavors = nova_decisions.get('selected_flavors', [])
        if len(set(selected_flavors)) > 1:
            parameters["flavor"] = {
                "type": "string",
                "description": "Flavor for the server",
                "default": selected_flavors[0] if selected_flavors else "m1.small",
                "constraints": [
                    {
                        "allowed_values": list(set(selected_flavors))
                    }
                ]
            }
        
        # Add image parameter
        selected_images = glance_decisions.get('selected_images', [])
        if selected_images:
            parameters["image"] = {
                "type": "string",
                "description": "Image ID or name for the server",
                "default": selected_images[0]['name'],
                "constraints": [
                    {
                        "allowed_values": [img['name'] for img in selected_images]
                    }
                ]
            }
        
        return parameters
    
    async def _generate_outputs(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate Heat template outputs.
        
        Args:
            resources: Generated resources
            
        Returns:
            Template outputs
        """
        outputs = {}
        
        # Add outputs for VMs
        vm_resources = [key for key in resources.keys() if key.startswith('vm_')]
        for vm_key in vm_resources:
            outputs[f"{vm_key}_ip"] = {
                "description": f"IP address of {vm_key}",
                "value": {
                    "get_attr": [vm_key, "first_address"]
                }
            }
            outputs[f"{vm_key}_name"] = {
                "description": f"Name of {vm_key}",
                "value": {
                    "get_attr": [vm_key, "name"]
                }
            }
        
        # Add outputs for networks
        network_resources = [key for key in resources.keys() if key.startswith('network_')]
        for network_key in network_resources:
            outputs[f"{network_key}_id"] = {
                "description": f"ID of {network_key}",
                "value": {
                    "get_resource": network_key
                }
            }
        
        # Add deployment summary
        outputs["deployment_summary"] = {
            "description": "Summary of deployed resources",
            "value": {
                "vm_count": len(vm_resources),
                "network_count": len(network_resources),
                "total_resources": len(resources)
            }
        }
        
        return outputs
    
    async def _validate_template_structure(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate Heat template structure.
        
        Args:
            template: Generated template
            
        Returns:
            Validation results
        """
        validation = {
            "valid": True,
            "warnings": [],
            "errors": []
        }
        
        # Check required sections
        required_sections = ['heat_template_version', 'description', 'resources']
        for section in required_sections:
            if section not in template:
                validation["errors"].append(f"Missing required section: {section}")
                validation["valid"] = False
        
        # Check resources
        resources = template.get('resources', {})
        if not resources:
            validation["warnings"].append("No resources defined in template")
        
        # Check for common issues
        for resource_name, resource_def in resources.items():
            resource_type = resource_def.get('type', '')
            if not resource_type.startswith('OS::'):
                validation["warnings"].append(f"Unknown resource type for {resource_name}: {resource_type}")
        
        return validation
    
    async def save_template(self, template: Dict[str, Any], filename: str) -> str:
        """
        Save template to file.
        
        Args:
            template: Template to save
            filename: Output filename
            
        Returns:
            Path to saved file
        """
        try:
            # Ensure output directory exists
            output_dir = Path("output/templates")
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Generate filename with timestamp
            timestamp = int(asyncio.get_event_loop().time())
            filepath = output_dir / f"{filename}_{timestamp}.json"
            
            # Save template
            with open(filepath, 'w') as f:
                json.dump(template, f, indent=2)
            
            logger.info(f"Template saved to: {filepath}")
            return str(filepath)
            
        except Exception as e:
            logger.error(f"Failed to save template: {e}")
            raise
    
    async def load_template(self, filepath: str) -> Dict[str, Any]:
        """
        Load template from file.
        
        Args:
            filepath: Path to template file
            
        Returns:
            Loaded template
        """
        try:
            with open(filepath, 'r') as f:
                template = json.load(f)
            
            logger.info(f"Template loaded from: {filepath}")
            return template
            
        except Exception as e:
            logger.error(f"Failed to load template: {e}")
            raise
    
    async def optimize_template(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """
        Optimize template for better performance.
        
        Args:
            template: Template to optimize
            
        Returns:
            Optimized template
        """
        # Remove unused parameters
        parameters = template.get('parameters', {})
        resources = template.get('resources', {})
        
        # Find used parameters
        used_params = set()
        template_str = json.dumps(resources)
        for param_name in parameters.keys():
            if f"{{{{ get_param {param_name} }}}}" in template_str:
                used_params.add(param_name)
        
        # Remove unused parameters
        optimized_params = {k: v for k, v in parameters.items() if k in used_params}
        template['parameters'] = optimized_params
        
        logger.info("Template optimized")
        return template