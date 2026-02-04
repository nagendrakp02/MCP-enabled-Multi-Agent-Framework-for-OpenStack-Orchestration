"""
LLM Integration Module

This module provides integration with local LLM providers (Ollama, etc.)
for intent parsing and agent reasoning.
"""

import json
import time
import asyncio
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass
import logging
import requests
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """Represents a response from the LLM."""
    content: str
    usage: Dict[str, int]
    model: str
    timestamp: float


class LLMClient:
    """
    LLM Client for interacting with local LLM providers.
    
    Currently supports Ollama as the primary provider.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize LLM client.
        
        Args:
            config: LLM configuration dictionary
        """
        self.config = config
        self.provider = config.get('provider', 'ollama')
        self.model = config.get('model', 'mistral:7b-instruct')
        self.base_url = config.get('base_url', 'http://localhost:11434')
        self.timeout = config.get('timeout', 120)  # Increased timeout to 120 seconds for CPU inference
        
        # Validate provider
        if self.provider not in ['ollama']:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")
    
    async def generate(self, prompt: str, system_prompt: Optional[str] = None) -> LLMResponse:
        """
        Generate text using the LLM.
        
        Args:
            prompt: The user prompt
            system_prompt: Optional system prompt
            
        Returns:
            LLM response
        """
        if self.provider == 'ollama':
            return await self._ollama_generate(prompt, system_prompt)
        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")
    
    async def _ollama_generate(self, prompt: str, system_prompt: Optional[str] = None) -> LLMResponse:
        """
        Generate text using Ollama.
        
        Args:
            prompt: The user prompt
            system_prompt: Optional system prompt
            
        Returns:
            LLM response
        """
        try:
            # Prepare messages
            messages = []
            
            if system_prompt:
                messages.append({
                    "role": "system",
                    "content": system_prompt
                })
            
            messages.append({
                "role": "user",
                "content": prompt
            })
            
            # Prepare request payload
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": False
            }
            
            # Make request to Ollama
            url = f"{self.base_url}/api/chat"
            response = requests.post(url, json=payload, timeout=self.timeout)
            response.raise_for_status()
            
            result = response.json()
            
            # Extract response
            content = result.get('message', {}).get('content', '')
            usage = result.get('usage', {})
            
            return LLMResponse(
                content=content,
                usage=usage,
                model=self.model,
                timestamp=time.time()
            )
            
        except requests.exceptions.RequestException as e:
            logger.error(f"LLM request failed: {e}")
            raise
        except Exception as e:
            logger.error(f"LLM processing failed: {e}")
            raise


class IntentParser:
    """
    Intent Parser for converting natural language requests into structured orchestration requests.
    """
    
    def __init__(self, llm_client: LLMClient):
        """
        Initialize intent parser.
        
        Args:
            llm_client: LLM client instance
        """
        self.llm_client = llm_client
        
        # System prompt for intent parsing
        self.system_prompt = """
You are an OpenStack orchestration expert. Your task is to parse natural language requests 
and convert them into structured orchestration requests.

Analyze the user's request and extract the following information:
1. Number of virtual machines
2. VM specifications (flavor, image)
3. Network requirements (private networks, subnets, routers)
4. Storage requirements
5. Any special configurations

Return your response in JSON format with the following structure:

{
  "intent": "deploy_vms" | "create_network" | "scale_resources" | "unknown",
  "vm_count": number,
  "vm_specs": {
    "flavor": "string",
    "image": "string",
    "count": number
  },
  "network_specs": {
    "networks": [
      {
        "name": "string",
        "subnet_cidr": "string",
        "gateway_ip": "string"
      }
    ]
  },
  "storage_specs": {
    "volumes": [
      {
        "size_gb": number,
        "type": "string"
      }
    ]
  },
  "special_requirements": ["string"]
}

Only include fields that are relevant to the request. If information is not specified, omit the field.
"""
    
    async def parse_intent(self, user_request: str) -> Dict[str, Any]:
        """
        Parse user intent from natural language request.
        
        Args:
            user_request: Natural language request
            
        Returns:
            Structured orchestration request
        """
        try:
            # Generate response from LLM
            response = await self.llm_client.generate(
                prompt=user_request,
                system_prompt=self.system_prompt
            )
            
            # Parse JSON response
            try:
                parsed_intent = json.loads(response.content)
                logger.info(f"Parsed intent: {parsed_intent}")
                return parsed_intent
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse LLM response as JSON: {e}")
                logger.error(f"Raw response: {response.content}")
                
                # Return fallback structure
                return {
                    "intent": "unknown",
                    "error": "Failed to parse intent from LLM response"
                }
                
        except Exception as e:
            logger.error(f"Intent parsing failed: {e}")
            return {
                "intent": "unknown",
                "error": str(e)
            }


class AgentReasoner:
    """
    Agent Reasoner for assisting specialized agents with decision-making.
    """
    
    def __init__(self, llm_client: LLMClient):
        """
        Initialize agent reasoner.
        
        Args:
            llm_client: LLM client instance
        """
        self.llm_client = llm_client
    
    async def reason_nova_decision(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Assist Nova agent with compute decisions.
        
        Args:
            context: Current context and requirements
            
        Returns:
            Nova-specific recommendations
        """
        prompt = f"""
As an OpenStack Nova expert, analyze the following context and provide compute resource recommendations:

Context: {json.dumps(context, indent=2)}

Please provide recommendations for:
1. VM flavors to use
2. Instance placement considerations
3. Resource allocation strategy
4. Any potential issues or optimizations

Return your response in JSON format.
"""
        
        response = await self.llm_client.generate(prompt=prompt)
        
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            return {"recommendations": response.content}
    
    async def reason_neutron_decision(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Assist Neutron agent with network decisions.
        
        Args:
            context: Current context and requirements
            
        Returns:
            Neutron-specific recommendations
        """
        prompt = f"""
As an OpenStack Neutron expert, analyze the following context and provide network resource recommendations:

Context: {json.dumps(context, indent=2)}

Please provide recommendations for:
1. Network topology
2. Subnet configuration
3. Security group rules
4. Router configuration
5. Any potential issues or optimizations

Return your response in JSON format.
"""
        
        response = await self.llm_client.generate(prompt=prompt)
        
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            return {"recommendations": response.content}
    
    async def reason_glance_decision(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Assist Glance agent with image decisions.
        
        Args:
            context: Current context and requirements
            
        Returns:
            Glance-specific recommendations
        """
        prompt = f"""
As an OpenStack Glance expert, analyze the following context and provide image resource recommendations:

Context: {json.dumps(context, indent=2)}

Please provide recommendations for:
1. Base images to use
2. Image customization requirements
3. Image storage considerations
4. Any potential issues or optimizations

Return your response in JSON format.
"""
        
        response = await self.llm_client.generate(prompt=prompt)
        
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            return {"recommendations": response.content}


class LLMManager:
    """
    LLM Manager for coordinating LLM operations across the system.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize LLM manager.
        
        Args:
            config: LLM configuration dictionary
        """
        self.config = config
        self.llm_client = LLMClient(config)
        self.intent_parser = IntentParser(self.llm_client)
        self.agent_reasoner = AgentReasoner(self.llm_client)
    
    async def parse_user_intent(self, user_request: str) -> Dict[str, Any]:
        """
        Parse user intent from natural language request.
        
        Args:
            user_request: Natural language request
            
        Returns:
            Structured orchestration request
        """
        try:
            # Try LLM parsing first
            return await self.intent_parser.parse_intent(user_request)
        except Exception as e:
            logger.warning(f"LLM intent parsing failed: {e}. Using fallback parsing.")
            # Use fallback intent parsing
            return self._fallback_parse_intent(user_request)
    
    def _fallback_parse_intent(self, user_request: str) -> Dict[str, Any]:
        """
        Fallback intent parsing using simple heuristics.
        
        Args:
            user_request: Natural language request
            
        Returns:
            Structured orchestration request
        """
        user_request_lower = user_request.lower()
        
        # Simple heuristics for intent parsing
        if any(word in user_request_lower for word in ['web', 'website', 'application']):
            intent = "deploy_vms"
            vm_count = 2  # Default for web applications
        elif any(word in user_request_lower for word in ['database', 'db']):
            intent = "deploy_vms"
            vm_count = 1  # Default for database
        elif any(word in user_request_lower for word in ['network', 'subnet', 'router']):
            intent = "create_network"
            vm_count = 0
        else:
            intent = "deploy_vms"
            vm_count = 1  # Default
        
        # Extract VM count if specified
        import re
        vm_count_match = re.search(r'(\d+)\s*(vm|server|instance)', user_request_lower)
        if vm_count_match:
            vm_count = int(vm_count_match.group(1))
        
        # Default specifications
        return {
            "intent": intent,
            "vm_count": vm_count,
            "vm_specs": {
                "flavor": "m1.small",
                "image": "ubuntu-22.04",
                "count": vm_count
            },
            "network_specs": {
                "networks": [
                    {
                        "name": "private-network",
                        "subnet_cidr": "192.168.1.0/24",
                        "gateway_ip": "192.168.1.1"
                    }
                ]
            },
            "storage_specs": {
                "volumes": []
            },
            "special_requirements": []
        }
    
    async def get_agent_recommendations(self, agent_type: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Get recommendations for a specific agent type.
        
        Args:
            agent_type: Type of agent (nova, neutron, glance)
            context: Current context and requirements
            
        Returns:
            Agent-specific recommendations
        """
        if agent_type == 'nova':
            return await self.agent_reasoner.reason_nova_decision(context)
        elif agent_type == 'neutron':
            return await self.agent_reasoner.reason_neutron_decision(context)
        elif agent_type == 'glance':
            return await self.agent_reasoner.reason_glance_decision(context)
        else:
            raise ValueError(f"Unknown agent type: {agent_type}")
    
    async def validate_template(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate a Heat template using LLM analysis.
        
        Args:
            template: Heat template to validate
            
        Returns:
            Validation results and recommendations
        """
        prompt = f"""
As an OpenStack Heat expert, analyze the following template and provide validation feedback:

Template: {json.dumps(template, indent=2)}

Please check for:
1. Syntax errors
2. Best practices
3. Potential issues
4. Optimization opportunities

Return your response in JSON format with validation results.
"""
        
        response = await self.llm_client.generate(prompt=prompt)
        
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            return {"validation": response.content}