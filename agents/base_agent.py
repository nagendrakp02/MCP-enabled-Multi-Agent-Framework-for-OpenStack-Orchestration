"""
Base Agent Class

This module defines the base class for all specialized agents in the system.
Provides common functionality for OpenStack interactions and MCP communication.
"""

import asyncio
import logging
import os
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from pathlib import Path

from openstack import connection
from openstack.exceptions import OpenStackCloudException

from core.mcp import MCPContext
from core.llm_integration import LLMManager

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """
    Base class for all specialized agents.
    
    Provides common functionality for:
    - OpenStack SDK connection
    - MCP context interaction
    - LLM integration
    - Error handling and retry logic
    """
    
    def __init__(self, agent_type: str, config: Dict[str, Any], mcp_context: MCPContext, llm_manager: LLMManager):
        """
        Initialize base agent.
        
        Args:
            agent_type: Type of agent (nova, neutron, glance)
            config: Agent configuration
            mcp_context: MCP context instance
            llm_manager: LLM manager instance
        """
        self.agent_type = agent_type
        self.config = config
        self.mcp_context = mcp_context
        self.llm_manager = llm_manager
        
        # Agent configuration
        self.enabled = config.get('enabled', True)
        self.max_retries = config.get('max_retries', 3)
        self.timeout = config.get('timeout', 60)
        
        # OpenStack connection
        self.openstack_conn = None
        
        # Agent state
        self.is_initialized = False
        self.decisions_made = 0
        self.last_decision_time = None
    
    async def initialize(self) -> bool:
        """
        Initialize the agent.
        
        Returns:
            True if initialization successful, False otherwise
        """
        try:
            if not self.enabled:
                logger.warning(f"Agent {self.agent_type} is disabled")
                return False
            
            # Initialize OpenStack connection
            await self._init_openstack_connection()
            
            # Initialize agent-specific components
            await self._init_agent()
            
            self.is_initialized = True
            logger.info(f"Agent {self.agent_type} initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize agent {self.agent_type}: {e}")
            return False
    
    async def _init_openstack_connection(self) -> None:
        """
        Initialize OpenStack SDK connection.
        """
        try:
            # Get OpenStack configuration from the full config
            # The config passed to agents should contain the full system config
            openstack_config = self.config.get('openstack', {})
            
            # If openstack config is not in agent config, try to get it from the full config
            if not openstack_config:
                # The config should be the full system config now
                openstack_config = self.config.get('openstack', {})
            
            # Create connection using environment variables (DevStack style)
            # This will automatically use OS_* environment variables
            self.openstack_conn = connection.Connection(
                auth_url=os.environ.get('OS_AUTH_URL'),
                project_name=os.environ.get('OS_PROJECT_NAME'),
                username=os.environ.get('OS_USERNAME'),
                password=os.environ.get('OS_PASSWORD'),
                user_domain_name=os.environ.get('OS_USER_DOMAIN_NAME'),
                project_domain_name=os.environ.get('OS_PROJECT_DOMAIN_NAME'),
                region_name=os.environ.get('OS_REGION_NAME'),
                interface=os.environ.get('OS_INTERFACE'),
                identity_api_version=3,
                wait_timeout=self.timeout
            )
            
            # Test connection
            await asyncio.to_thread(self.openstack_conn.authorize)
            logger.info(f"OpenStack connection established for agent {self.agent_type}")
            
        except Exception as e:
            logger.error(f"Failed to initialize OpenStack connection: {e}")
            raise
    
    async def _init_agent(self) -> None:
        """
        Initialize agent-specific components.
        Override in subclasses.
        """
        pass
    
    async def process_request(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a request and make decisions.
        
        Args:
            context: Current orchestration context
            
        Returns:
            Agent decisions and recommendations
        """
        if not self.is_initialized:
            logger.error(f"Agent {self.agent_type} not initialized")
            return {"error": "Agent not initialized"}
        
        try:
            # Get LLM recommendations
            llm_recommendations = await self.llm_manager.get_agent_recommendations(
                self.agent_type, context
            )
            
            # Make agent decisions
            decisions = await self._make_decisions(context, llm_recommendations)
            
            # Update MCP context
            await self._update_context(decisions)
            
            # Update agent state
            self.decisions_made += 1
            self.last_decision_time = asyncio.get_event_loop().time()
            
            logger.info(f"Agent {self.agent_type} made decisions: {decisions}")
            return decisions
            
        except Exception as e:
            logger.error(f"Agent {self.agent_type} processing failed: {e}")
            return {"error": str(e)}
    
    @abstractmethod
    async def _make_decisions(self, context: Dict[str, Any], llm_recommendations: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make agent-specific decisions.
        
        Args:
            context: Current orchestration context
            llm_recommendations: LLM recommendations
            
        Returns:
            Agent decisions
        """
        pass
    
    async def _update_context(self, decisions: Dict[str, Any]) -> None:
        """
        Update MCP context with agent decisions.
        
        Args:
            decisions: Agent decisions to store
        """
        # Store decisions in MCP context
        await self.mcp_context.set(
            f"{self.agent_type}_decisions",
            decisions,
            source=self.agent_type
        )
        
        # Store timestamp
        await self.mcp_context.set(
            f"{self.agent_type}_last_decision",
            asyncio.get_event_loop().time(),
            source=self.agent_type
        )
    
    async def get_status(self) -> Dict[str, Any]:
        """
        Get agent status.
        
        Returns:
            Agent status information
        """
        return {
            "agent_type": self.agent_type,
            "enabled": self.enabled,
            "initialized": self.is_initialized,
            "decisions_made": self.decisions_made,
            "last_decision_time": self.last_decision_time,
            "config": {
                "max_retries": self.max_retries,
                "timeout": self.timeout
            }
        }
    
    async def cleanup(self) -> None:
        """
        Clean up agent resources.
        """
        try:
            if self.openstack_conn:
                await asyncio.to_thread(self.openstack_conn.close)
                self.openstack_conn = None
            
            logger.info(f"Agent {self.agent_type} cleaned up")
            
        except Exception as e:
            logger.error(f"Error during agent {self.agent_type} cleanup: {e}")
    
    async def retry_with_backoff(self, func, *args, **kwargs):
        """
        Execute a function with exponential backoff retry.
        
        Args:
            func: Function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments
            
        Returns:
            Function result
        """
        for attempt in range(self.max_retries):
            try:
                return await func(*args, **kwargs)
            except OpenStackCloudException as e:
                if attempt == self.max_retries - 1:
                    logger.error(f"Final attempt failed for {func.__name__}: {e}")
                    raise
                
                # Calculate backoff delay
                delay = min(2 ** attempt, 30)  # Cap at 30 seconds
                logger.warning(f"Attempt {attempt + 1} failed for {func.__name__}, retrying in {delay}s: {e}")
                
                await asyncio.sleep(delay)
            except Exception as e:
                logger.error(f"Non-retryable error in {func.__name__}: {e}")
                raise
    
    async def validate_resources(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate resource specifications.
        
        Args:
            resources: Resource specifications to validate
            
        Returns:
            Validation results
        """
        # This is a basic implementation
        # Override in subclasses for specific validation logic
        return {
            "valid": True,
            "errors": [],
            "warnings": []
        }
    
    async def get_available_resources(self) -> Dict[str, Any]:
        """
        Get available resources for decision making.
        
        Returns:
            Available resources information
        """
        # This is a basic implementation
        # Override in subclasses for specific resource queries
        return {}
    
    async def check_quota(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check if requested resources are within quota.
        
        Args:
            resources: Resource requirements
            
        Returns:
            Quota check results
        """
        try:
            # Get current quotas
            quotas = await asyncio.to_thread(
                self.openstack_conn.get_compute_quotas,
                self.openstack_conn.current_project_id
            )
            
            # Basic quota check (override in subclasses for specific logic)
            return {
                "within_quota": True,
                "quota_details": quotas
            }
            
        except Exception as e:
            logger.error(f"Quota check failed: {e}")
            return {
                "within_quota": False,
                "error": str(e)
            }