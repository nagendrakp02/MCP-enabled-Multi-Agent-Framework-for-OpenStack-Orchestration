"""
Workflow Controller

This module implements the orchestrator that coordinates the multi-agent system
and manages the overall orchestration workflow.
"""

import asyncio
import logging
import time
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, asdict
from pathlib import Path

from agents.nova_agent import NovaAgent
from agents.neutron_agent import NeutronAgent
from agents.glance_agent import GlanceAgent
from core.mcp import MCPContext
from core.llm_integration import LLMManager
from heat.template_generator import HeatTemplateGenerator
from heat.stack_manager import HeatStackManager

logger = logging.getLogger(__name__)


@dataclass
class OrchestrationState:
    """Represents the current state of orchestration."""
    phase: str
    status: str
    progress: float
    timestamp: float
    error: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class WorkflowController:
    """
    Workflow Controller for managing the multi-agent orchestration process.
    
    Coordinates between:
    - LLM for intent parsing
    - Specialized agents (Nova, Neutron, Glance)
    - MCP for context sharing
    - Heat for execution
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize workflow controller.
        
        Args:
            config: Complete system configuration
        """
        self.config = config
        self.state = OrchestrationState(
            phase="initialized",
            status="ready",
            progress=0.0,
            timestamp=time.time()
        )
        
        # Initialize components
        self.mcp_context = None
        self.llm_manager = None
        self.agents = {}
        self.heat_generator = None
        self.heat_manager = None
        
        # Workflow callbacks
        self.progress_callback: Optional[Callable] = None
        self.status_callback: Optional[Callable] = None
    
    async def initialize(self) -> bool:
        """
        Initialize all orchestrator components.
        
        Returns:
            True if initialization successful, False otherwise
        """
        try:
            # Initialize MCP context
            self.mcp_context = MCPContext(self.config.get('mcp', {}))
            await self.mcp_context.initialize()
            
            # Initialize LLM manager
            self.llm_manager = LLMManager(self.config.get('llm', {}))
            
            # Initialize agents
            await self._init_agents()
            
            # Initialize Heat components
            await self._init_heat_components()
            
            logger.info("Workflow controller initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize workflow controller: {e}")
            return False
    
    async def _init_agents(self) -> None:
        """Initialize specialized agents."""
        agent_configs = self.config.get('agents', {})
        
        # Initialize Nova agent
        if agent_configs.get('nova', {}).get('enabled', True):
            self.agents['nova'] = NovaAgent(
                self.config,  # Pass full config instead of just agent config
                self.mcp_context,
                self.llm_manager
            )
            await self.agents['nova'].initialize()
        
        # Initialize Neutron agent
        if agent_configs.get('neutron', {}).get('enabled', True):
            self.agents['neutron'] = NeutronAgent(
                self.config,  # Pass full config instead of just agent config
                self.mcp_context,
                self.llm_manager
            )
            await self.agents['neutron'].initialize()
        
        # Initialize Glance agent
        if agent_configs.get('glance', {}).get('enabled', True):
            self.agents['glance'] = GlanceAgent(
                self.config,  # Pass full config instead of just agent config
                self.mcp_context,
                self.llm_manager
            )
            await self.agents['glance'].initialize()
    
    async def _init_heat_components(self) -> None:
        """Initialize Heat orchestration components."""
        heat_config = self.config.get('heat', {})
        
        self.heat_generator = HeatTemplateGenerator(heat_config)
        self.heat_manager = HeatStackManager(heat_config)
    
    async def orchestrate_deployment(self, user_request: str) -> Dict[str, Any]:
        """
        Execute the complete orchestration workflow.
        
        Args:
            user_request: Natural language deployment request
            
        Returns:
            Orchestration results
        """
        try:
            # Update state
            self._update_state("parsing_intent", "in_progress", 10.0)
            
            # Step 1: Parse user intent
            parsed_intent = await self._parse_user_intent(user_request)
            
            # Step 2: Coordinate agent decisions
            agent_decisions = await self._coordinate_agents(parsed_intent)
            
            # Step 3: Validate and optimize decisions
            validated_decisions = await self._validate_decisions(agent_decisions)
            
            # Step 4: Generate Heat template
            self._update_state("generating_template", "in_progress", 60.0)
            heat_template = await self._generate_heat_template(validated_decisions)
            
            # Step 5: Execute deployment
            self._update_state("executing_deployment", "in_progress", 80.0)
            deployment_result = await self._execute_deployment(heat_template)
            
            # Step 6: Monitor and report
            self._update_state("monitoring", "in_progress", 90.0)
            final_result = await self._monitor_deployment(deployment_result)
            
            self._update_state("completed", "success", 100.0, details=final_result)
            
            return {
                "success": True,
                "intent": parsed_intent,
                "decisions": validated_decisions,
                "template": heat_template,
                "deployment": deployment_result,
                "final_result": final_result,
                "orchestration_time": time.time() - self.state.timestamp
            }
            
        except Exception as e:
            logger.error(f"Orchestration failed: {e}")
            self._update_state("failed", "error", 0.0, error=str(e))
            
            return {
                "success": False,
                "error": str(e),
                "orchestration_time": time.time() - self.state.timestamp
            }
    
    async def _parse_user_intent(self, user_request: str) -> Dict[str, Any]:
        """
        Parse user intent using LLM.
        
        Args:
            user_request: Natural language request
            
        Returns:
            Parsed intent structure
        """
        logger.info(f"Parsing user intent: {user_request}")
        
        # Store user request in MCP
        await self.mcp_context.set("user_request", user_request, source="user")
        
        # Parse intent using LLM
        parsed_intent = await self.llm_manager.parse_user_intent(user_request)
        
        # Store parsed intent in MCP
        await self.mcp_context.set("parsed_intent", parsed_intent, source="llm")
        
        self._update_state("parsing_intent", "completed", 20.0)
        return parsed_intent
    
    async def _coordinate_agents(self, parsed_intent: Dict[str, Any]) -> Dict[str, Any]:
        """
        Coordinate specialized agents to make decisions.
        
        Args:
            parsed_intent: Parsed user intent
            
        Returns:
            Combined agent decisions
        """
        logger.info("Coordinating specialized agents")
        
        agent_decisions = {}
        
        # Coordinate each enabled agent
        for agent_name, agent in self.agents.items():
            if agent.is_initialized:
                logger.info(f"Processing {agent_name} agent")
                
                # Update progress for each agent (20-40% range)
                progress_start = 20.0
                progress_end = 40.0
                agent_progress = progress_start + (progress_end - progress_start) / len(self.agents)
                self._update_state(f"processing_{agent_name}", "in_progress", agent_progress)
                
                # Process request with agent
                decision = await agent.process_request(parsed_intent)
                agent_decisions[agent_name] = decision
                
                # Update progress
                self._update_state(f"processing_{agent_name}", "completed", agent_progress)
        
        # Store agent decisions in MCP
        await self.mcp_context.set("agent_decisions", agent_decisions, source="orchestrator")
        
        self._update_state("coordinating_agents", "completed", 50.0)
        return agent_decisions
    
    async def _validate_decisions(self, agent_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and optimize agent decisions.
        
        Args:
            agent_decisions: Raw agent decisions
            
        Returns:
            Validated and optimized decisions
        """
        logger.info("Validating agent decisions")
        
        validation_results = {}
        
        # Validate each agent's decisions
        for agent_name, decision in agent_decisions.items():
            if 'error' not in decision:
                validation = await self.agents[agent_name].validate_resources(decision)
                validation_results[agent_name] = validation
                
                if not validation['valid']:
                    logger.warning(f"Validation failed for {agent_name}: {validation['errors']}")
            else:
                validation_results[agent_name] = {"valid": False, "errors": [decision['error']]}
        
        # Check overall quota compliance
        quota_compliance = await self._check_quota_compliance(agent_decisions)
        
        validated_decisions = {
            "agent_decisions": agent_decisions,
            "validation_results": validation_results,
            "quota_compliance": quota_compliance
        }
        
        # Store validated decisions in MCP
        await self.mcp_context.set("validated_decisions", validated_decisions, source="orchestrator")
        
        self._update_state("validating_decisions", "completed", 55.0)
        return validated_decisions
    
    async def _check_quota_compliance(self, agent_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check if agent decisions comply with resource quotas.
        
        Args:
            agent_decisions: Agent decisions to check
            
        Returns:
            Quota compliance results
        """
        quota_checks = {}
        overall_compliance = True
        
        for agent_name, decision in agent_decisions.items():
            if 'quota_check' in decision:
                quota_check = decision['quota_check']
                quota_checks[agent_name] = quota_check
                
                if not quota_check.get('within_quota', False):
                    overall_compliance = False
        
        return {
            "compliant": overall_compliance,
            "details": quota_checks
        }
    
    async def _generate_heat_template(self, validated_decisions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate Heat template from validated decisions.
        
        Args:
            validated_decisions: Validated agent decisions
            
        Returns:
            Generated Heat template
        """
        logger.info("Generating Heat template")
        
        # Extract decisions for template generation
        nova_decisions = validated_decisions.get('agent_decisions', {}).get('nova', {})
        neutron_decisions = validated_decisions.get('agent_decisions', {}).get('neutron', {})
        glance_decisions = validated_decisions.get('agent_decisions', {}).get('glance', {})
        
        # Generate template
        template = await self.heat_generator.generate_template(
            nova_decisions=nova_decisions,
            neutron_decisions=neutron_decisions,
            glance_decisions=glance_decisions
        )
        
        # Validate template using LLM
        validation = await self.llm_manager.validate_template(template)
        
        heat_template = {
            "template": template,
            "validation": validation
        }
        
        # Store template in MCP
        await self.mcp_context.set("heat_template", heat_template, source="orchestrator")
        
        self._update_state("generating_template", "completed", 70.0)
        return heat_template
    
    async def _execute_deployment(self, heat_template: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute deployment using Heat.
        
        Args:
            heat_template: Heat template to deploy
            
        Returns:
            Deployment result
        """
        logger.info("Executing deployment via Heat")
        
        # Deploy stack
        deployment_result = await self.heat_manager.deploy_stack(
            template=heat_template['template'],
            stack_name=f"orchestrated-stack-{int(time.time())}"
        )
        
        self._update_state("executing_deployment", "completed", 85.0)
        return deployment_result
    
    async def _monitor_deployment(self, deployment_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Monitor deployment progress and collect final results.
        
        Args:
            deployment_result: Initial deployment result
            
        Returns:
            Final deployment status and metrics
        """
        logger.info("Monitoring deployment")
        
        # Monitor stack creation
        stack_id = deployment_result.get('stack_id')
        if stack_id:
            final_status = await self.heat_manager.monitor_stack_creation(stack_id)
            deployment_result['final_status'] = final_status
        
        # Collect system metrics
        system_metrics = await self._collect_system_metrics()
        
        final_result = {
            "deployment_result": deployment_result,
            "system_metrics": system_metrics,
            "orchestration_summary": {
                "total_time": time.time() - self.state.timestamp,
                "agents_used": list(self.agents.keys()),
                "template_size": len(str(deployment_result.get('template', {}))),
                "resources_created": deployment_result.get('resources_created', [])
            }
        }
        
        self._update_state("monitoring", "completed", 100.0, details=final_result)
        return final_result
    
    async def _collect_system_metrics(self) -> Dict[str, Any]:
        """
        Collect system metrics for evaluation.
        
        Returns:
            System metrics
        """
        metrics = {}
        
        # MCP metrics
        mcp_metrics = await self.mcp_context.get_metrics()
        metrics['mcp'] = mcp_metrics
        
        # Agent metrics
        agent_metrics = {}
        for agent_name, agent in self.agents.items():
            agent_metrics[agent_name] = await agent.get_status()
        metrics['agents'] = agent_metrics
        
        # Heat metrics
        if self.heat_manager:
            heat_metrics = await self.heat_manager.get_metrics()
            metrics['heat'] = heat_metrics
        
        return metrics
    
    def _update_state(self, phase: str, status: str, progress: float, 
                     error: Optional[str] = None, details: Optional[Dict[str, Any]] = None) -> None:
        """
        Update orchestration state.
        
        Args:
            phase: Current phase
            status: Current status
            progress: Progress percentage
            error: Error message (if any)
            details: Additional details
        """
        self.state = OrchestrationState(
            phase=phase,
            status=status,
            progress=progress,
            timestamp=time.time(),
            error=error,
            details=details
        )
        
        # Call progress callback if registered
        if self.progress_callback:
            self.progress_callback(self.state)
        
        logger.info(f"Orchestration state: {phase} - {status} - {progress}%")
    
    async def get_status(self) -> Dict[str, Any]:
        """
        Get current orchestration status.
        
        Returns:
            Current status information
        """
        return {
            "state": asdict(self.state),
            "agents": {name: await agent.get_status() for name, agent in self.agents.items()},
            "mcp_metrics": await self.mcp_context.get_metrics() if self.mcp_context else {}
        }
    
    async def cleanup(self) -> None:
        """
        Clean up orchestrator resources.
        """
        try:
            # Clean up agents
            for agent in self.agents.values():
                await agent.cleanup()
            
            # Clean up Heat manager
            if self.heat_manager:
                await self.heat_manager.cleanup()
            
            logger.info("Orchestrator cleaned up")
            
        except Exception as e:
            logger.error(f"Error during orchestrator cleanup: {e}")
    
    def register_progress_callback(self, callback: Callable) -> None:
        """
        Register a callback for progress updates.
        
        Args:
            callback: Function to call with progress updates
        """
        self.progress_callback = callback
    
    def register_status_callback(self, callback: Callable) -> None:
        """
        Register a callback for status updates.
        
        Args:
            callback: Function to call with status updates
        """
        self.status_callback = callback