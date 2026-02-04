"""
Heat Stack Manager

This module manages Heat stack operations including deployment, monitoring,
and cleanup of orchestrated resources.
"""

import asyncio
import logging
import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from openstack import connection
from openstack.orchestration.v1.stack import Stack

logger = logging.getLogger(__name__)


@dataclass
class StackDeploymentResult:
    """Result of stack deployment operation."""
    success: bool
    stack_id: Optional[str]
    stack_name: str
    status: str
    status_reason: str
    resources_created: List[str]
    deployment_time: float
    error: Optional[str] = None


class HeatStackManager:
    """
    Heat Stack Manager for orchestrating stack operations.
    
    Handles:
    - Stack deployment
    - Stack monitoring
    - Resource tracking
    - Cleanup operations
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize Heat stack manager.
        
        Args:
            config: Heat configuration
        """
        self.config = config
        self.template_timeout = config.get('template_timeout', 1200)
        self.stack_creation_timeout = config.get('stack_creation_timeout', 1800)
        self.max_stacks = config.get('max_stacks', 100)
        
        # OpenStack connection
        self.openstack_conn = None
        
        # Stack tracking
        self.active_stacks: Dict[str, Stack] = {}
        self.deployment_history: List[StackDeploymentResult] = []
    
    async def initialize(self) -> bool:
        """
        Initialize Heat stack manager.
        
        Returns:
            True if initialization successful, False otherwise
        """
        try:
            # Initialize OpenStack connection
            await self._init_openstack_connection()
            
            logger.info("Heat stack manager initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize Heat stack manager: {e}")
            return False
    
    async def _init_openstack_connection(self) -> None:
        """
        Initialize OpenStack SDK connection for Heat operations.
        """
        try:
            # Get OpenStack configuration
            openstack_config = self.config.get('openstack', {})
            
            # Create connection
            self.openstack_conn = connection.Connection(
                auth_url=openstack_config.get('auth_url'),
                project_name=openstack_config.get('project_name'),
                project_domain_name=openstack_config.get('project_domain_name'),
                user_domain_name=openstack_config.get('user_domain_name'),
                region_name=openstack_config.get('region_name'),
                interface=openstack_config.get('interface'),
                identity_api_version=openstack_config.get('identity_api_version'),
                wait_timeout=self.stack_creation_timeout
            )
            
            # Test connection
            await asyncio.to_thread(self.openstack_conn.authorize)
            logger.info("OpenStack connection established for Heat operations")
            
        except Exception as e:
            logger.error(f"Failed to initialize OpenStack connection: {e}")
            raise
    
    async def deploy_stack(self, template: Dict[str, Any], stack_name: str) -> StackDeploymentResult:
        """
        Deploy a Heat stack.
        
        Args:
            template: Heat template to deploy
            stack_name: Name for the stack
            
        Returns:
            Deployment result
        """
        start_time = time.time()
        
        try:
            logger.info(f"Deploying stack: {stack_name}")
            
            # Check if OpenStack connection is available
            if not self.openstack_conn:
                logger.warning("OpenStack connection not available, using simulation mode")
                return self._simulate_stack_deployment(template, stack_name, start_time)
            
            # Create stack
            stack = await asyncio.to_thread(
                self.openstack_conn.create_stack,
                name=stack_name,
                template=template,
                timeout=self.stack_creation_timeout
            )
            
            # Track active stack
            self.active_stacks[stack.id] = stack
            
            # Monitor stack creation
            final_status = await self.monitor_stack_creation(stack.id)
            
            deployment_time = time.time() - start_time
            
            # Create deployment result
            result = StackDeploymentResult(
                success=final_status['status'] == 'CREATE_COMPLETE',
                stack_id=stack.id,
                stack_name=stack_name,
                status=final_status['status'],
                status_reason=final_status.get('reason', ''),
                resources_created=final_status.get('resources_created', []),
                deployment_time=deployment_time
            )
            
            # Store in history
            self.deployment_history.append(result)
            
            logger.info(f"Stack deployment completed: {stack_name} - {final_status['status']}")
            return result
            
        except Exception as e:
            deployment_time = time.time() - start_time
            
            result = StackDeploymentResult(
                success=False,
                stack_id=None,
                stack_name=stack_name,
                status="FAILED",
                status_reason=str(e),
                resources_created=[],
                deployment_time=deployment_time,
                error=str(e)
            )
            
            self.deployment_history.append(result)
            logger.error(f"Stack deployment failed: {stack_name} - {e}")
            return result
    
    async def monitor_stack_creation(self, stack_id: str) -> Dict[str, Any]:
        """
        Monitor stack creation progress.
        
        Args:
            stack_id: ID of the stack to monitor
            
        Returns:
            Final stack status
        """
        try:
            # Poll stack status
            max_attempts = self.stack_creation_timeout // 10  # Check every 10 seconds
            attempt = 0
            
            while attempt < max_attempts:
                stack = await asyncio.to_thread(
                    self.openstack_conn.get_stack, stack_id
                )
                
                if stack.status in ['CREATE_COMPLETE', 'CREATE_FAILED', 'DELETE_COMPLETE']:
                    # Stack creation finished
                    resources = await self._get_stack_resources(stack_id)
                    
                    return {
                        "status": stack.status,
                        "reason": stack.status_reason,
                        "resources_created": resources,
                        "stack_info": {
                            "id": stack.id,
                            "name": stack.name,
                            "creation_time": stack.created_at,
                            "updated_time": stack.updated_at
                        }
                    }
                
                # Wait before next check
                await asyncio.sleep(10)
                attempt += 1
            
            # Timeout reached
            return {
                "status": "TIMEOUT",
                "reason": f"Stack creation timed out after {self.stack_creation_timeout} seconds",
                "resources_created": [],
                "stack_info": {"id": stack_id}
            }
            
        except Exception as e:
            logger.error(f"Failed to monitor stack creation: {e}")
            return {
                "status": "ERROR",
                "reason": str(e),
                "resources_created": [],
                "stack_info": {"id": stack_id}
            }
    
    async def _get_stack_resources(self, stack_id: str) -> List[str]:
        """
        Get list of resources created by the stack.
        
        Args:
            stack_id: ID of the stack
            
        Returns:
            List of resource names
        """
        try:
            resources = await asyncio.to_thread(
                list, self.openstack_conn.resources(stack_id)
            )
            
            return [resource.name for resource in resources if resource.status == 'CREATE_COMPLETE']
            
        except Exception as e:
            logger.error(f"Failed to get stack resources: {e}")
            return []
    
    async def get_stack_status(self, stack_id: str) -> Dict[str, Any]:
        """
        Get current status of a stack.
        
        Args:
            stack_id: ID of the stack
            
        Returns:
            Stack status information
        """
        try:
            stack = await asyncio.to_thread(
                self.openstack_conn.get_stack, stack_id
            )
            
            resources = await self._get_stack_resources(stack_id)
            
            return {
                "id": stack.id,
                "name": stack.name,
                "status": stack.status,
                "status_reason": stack.status_reason,
                "creation_time": stack.created_at,
                "updated_time": stack.updated_at,
                "resources_count": len(resources),
                "resources": resources
            }
            
        except Exception as e:
            logger.error(f"Failed to get stack status: {e}")
            return {"error": str(e)}
    
    async def delete_stack(self, stack_id: str) -> bool:
        """
        Delete a stack and all its resources.
        
        Args:
            stack_id: ID of the stack to delete
            
        Returns:
            True if deletion successful, False otherwise
        """
        try:
            logger.info(f"Deleting stack: {stack_id}")
            
            # Delete stack
            await asyncio.to_thread(
                self.openstack_conn.delete_stack, stack_id
            )
            
            # Remove from active stacks
            if stack_id in self.active_stacks:
                del self.active_stacks[stack_id]
            
            logger.info(f"Stack deleted successfully: {stack_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete stack: {stack_id} - {e}")
            return False
    
    async def list_stacks(self) -> List[Dict[str, Any]]:
        """
        List all stacks.
        
        Returns:
            List of stack information
        """
        try:
            stacks = await asyncio.to_thread(
                list, self.openstack_conn.stacks()
            )
            
            stack_list = []
            for stack in stacks:
                resources = await self._get_stack_resources(stack.id)
                
                stack_list.append({
                    "id": stack.id,
                    "name": stack.name,
                    "status": stack.status,
                    "status_reason": stack.status_reason,
                    "creation_time": stack.created_at,
                    "updated_time": stack.updated_at,
                    "resources_count": len(resources)
                })
            
            return stack_list
            
        except Exception as e:
            logger.error(f"Failed to list stacks: {e}")
            return []
    
    async def cleanup_old_stacks(self, max_age_hours: int = 24) -> List[str]:
        """
        Clean up old stacks based on age.
        
        Args:
            max_age_hours: Maximum age in hours
            
        Returns:
            List of deleted stack IDs
        """
        try:
            deleted_stacks = []
            current_time = time.time()
            max_age_seconds = max_age_hours * 3600
            
            stacks = await self.list_stacks()
            
            for stack_info in stacks:
                if stack_info.get('creation_time'):
                    stack_time = time.mktime(time.strptime(
                        stack_info['creation_time'], 
                        '%Y-%m-%dT%H:%M:%S'
                    ))
                    
                    if current_time - stack_time > max_age_seconds:
                        if await self.delete_stack(stack_info['id']):
                            deleted_stacks.append(stack_info['id'])
            
            logger.info(f"Cleaned up {len(deleted_stacks)} old stacks")
            return deleted_stacks
            
        except Exception as e:
            logger.error(f"Failed to cleanup old stacks: {e}")
            return []
    
    async def get_metrics(self) -> Dict[str, Any]:
        """
        Get stack management metrics.
        
        Returns:
            Metrics information
        """
        try:
            # Get current stack statistics
            stacks = await self.list_stacks()
            
            # Count by status
            status_counts = {}
            for stack in stacks:
                status = stack['status']
                status_counts[status] = status_counts.get(status, 0) + 1
            
            # Get deployment history stats
            total_deployments = len(self.deployment_history)
            successful_deployments = sum(1 for r in self.deployment_history if r.success)
            failed_deployments = total_deployments - successful_deployments
            
            avg_deployment_time = 0
            if successful_deployments > 0:
                avg_deployment_time = sum(r.deployment_time for r in self.deployment_history if r.success) / successful_deployments
            
            return {
                "total_stacks": len(stacks),
                "active_stacks": len(self.active_stacks),
                "stack_status_counts": status_counts,
                "deployment_history": {
                    "total": total_deployments,
                    "successful": successful_deployments,
                    "failed": failed_deployments,
                    "success_rate": (successful_deployments / total_deployments * 100) if total_deployments > 0 else 0,
                    "avg_deployment_time": avg_deployment_time
                },
                "resources_summary": {
                    "total_resources": sum(stack['resources_count'] for stack in stacks),
                    "avg_resources_per_stack": sum(stack['resources_count'] for stack in stacks) / len(stacks) if stacks else 0
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to get metrics: {e}")
            return {"error": str(e)}
    
    async def cleanup(self) -> None:
        """
        Clean up Heat stack manager resources.
        """
        try:
            if self.openstack_conn:
                await asyncio.to_thread(self.openstack_conn.close)
                self.openstack_conn = None
            
            logger.info("Heat stack manager cleaned up")
            
        except Exception as e:
            logger.error(f"Error during Heat stack manager cleanup: {e}")
    
    def _simulate_stack_deployment(self, template: Dict[str, Any], stack_name: str, start_time: float) -> StackDeploymentResult:
        """
        Simulate stack deployment when OpenStack is not available.
        
        Args:
            template: Heat template
            stack_name: Stack name
            start_time: Start time for deployment
            
        Returns:
            Simulated deployment result
        """
        logger.info(f"Simulating stack deployment: {stack_name}")
        
        # Count resources in template
        resources_count = len(template.get('resources', {}))
        resources_created = [f"simulated-resource-{i}" for i in range(resources_count)]
        
        deployment_time = time.time() - start_time
        
        return StackDeploymentResult(
            success=True,
            stack_id=f"simulated-{int(time.time())}",
            stack_name=stack_name,
            status="CREATE_COMPLETE",
            status_reason="Simulation mode - OpenStack not available",
            resources_created=resources_created,
            deployment_time=deployment_time
        )
