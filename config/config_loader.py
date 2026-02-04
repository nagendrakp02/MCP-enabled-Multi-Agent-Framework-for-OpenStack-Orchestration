"""
Configuration Loader

This module provides utilities for loading and validating configuration files.
Supports YAML configuration with environment variable overrides.
"""

import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


def load_config(config_path: str = "config/config.yaml") -> Dict[str, Any]:
    """
    Load configuration from YAML file with environment variable overrides.
    
    Args:
        config_path: Path to configuration file
        
    Returns:
        Configuration dictionary
    """
    try:
        # Load base configuration
        config_file = Path(config_path)
        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_file, 'r') as f:
            config = yaml.safe_load(f)
        
        # Apply environment variable overrides
        config = _apply_env_overrides(config)
        
        # Validate configuration
        _validate_config(config)
        
        logger.info(f"Configuration loaded from: {config_path}")
        return config
        
    except Exception as e:
        logger.error(f"Failed to load configuration: {e}")
        raise


def _apply_env_overrides(config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Apply environment variable overrides to configuration.
    
    Environment variables should be in the format:
    OPENSTACK_AUTH_URL, LLM_MODEL, etc.
    
    Args:
        config: Base configuration
        
    Returns:
        Configuration with environment overrides applied
    """
    # OpenStack configuration overrides
    openstack_env_vars = {
        'auth_url': 'OS_AUTH_URL',
        'project_name': 'OS_PROJECT_NAME',
        'project_domain_name': 'OS_PROJECT_DOMAIN_NAME',
        'user_domain_name': 'OS_USER_DOMAIN_NAME',
        'username': 'OS_USERNAME',
        'password': 'OS_PASSWORD',
        'region_name': 'OS_REGION_NAME',
        'interface': 'OS_INTERFACE',
        'identity_api_version': 'OS_IDENTITY_API_VERSION'
    }
    
    if 'openstack' in config:
        for key, env_var in openstack_env_vars.items():
            if env_var in os.environ:
                config['openstack'][key] = os.environ[env_var]
                logger.debug(f"Overrode openstack.{key} with environment variable {env_var}")
    
    # LLM configuration overrides
    llm_env_vars = {
        'model': 'LLM_MODEL',
        'base_url': 'LLM_BASE_URL',
        'timeout': 'LLM_TIMEOUT'
    }
    
    if 'llm' in config:
        for key, env_var in llm_env_vars.items():
            if env_var in os.environ:
                config['llm'][key] = os.environ[env_var]
                logger.debug(f"Overrode llm.{key} with environment variable {env_var}")
    
    # MCP configuration overrides
    mcp_env_vars = {
        'max_context_size': 'MCP_MAX_CONTEXT_SIZE',
        'ttl_seconds': 'MCP_TTL_SECONDS',
        'persistence_enabled': 'MCP_PERSISTENCE_ENABLED'
    }
    
    if 'mcp' in config:
        for key, env_var in mcp_env_vars.items():
            if env_var in os.environ:
                # Convert string values to appropriate types
                value = os.environ[env_var]
                if key in ['max_context_size', 'ttl_seconds']:
                    config['mcp'][key] = int(value)
                elif key == 'persistence_enabled':
                    config['mcp'][key] = value.lower() == 'true'
                else:
                    config['mcp'][key] = value
                logger.debug(f"Overrode mcp.{key} with environment variable {env_var}")
    
    # Agent configuration overrides
    agent_env_vars = {
        'enabled': 'AGENT_ENABLED',
        'max_retries': 'AGENT_MAX_RETRIES',
        'timeout': 'AGENT_TIMEOUT'
    }
    
    for agent_type in ['nova', 'neutron', 'glance']:
        if f'agents' in config and agent_type in config['agents']:
            for key, env_var in agent_env_vars.items():
                full_env_var = f"{agent_type.upper()}_{env_var}"
                if full_env_var in os.environ:
                    # Convert string values to appropriate types
                    value = os.environ[full_env_var]
                    if key in ['max_retries', 'timeout']:
                        config['agents'][agent_type][key] = int(value)
                    elif key == 'enabled':
                        config['agents'][agent_type][key] = value.lower() == 'true'
                    else:
                        config['agents'][agent_type][key] = value
                    logger.debug(f"Overrode agents.{agent_type}.{key} with environment variable {full_env_var}")
    
    return config


def _validate_config(config: Dict[str, Any]) -> None:
    """
    Validate configuration structure and required fields.
    
    Args:
        config: Configuration to validate
        
    Raises:
        ValueError: If configuration is invalid
    """
    required_sections = ['openstack', 'llm', 'mcp', 'agents', 'heat', 'evaluation', 'logging']
    
    for section in required_sections:
        if section not in config:
            raise ValueError(f"Missing required configuration section: {section}")
    
    # Validate OpenStack configuration
    openstack_config = config['openstack']
    required_openstack_fields = ['auth_url', 'project_name', 'project_domain_name', 'user_domain_name']
    
    for field in required_openstack_fields:
        if field not in openstack_config:
            raise ValueError(f"Missing required OpenStack field: {field}")
    
    # Validate LLM configuration
    llm_config = config['llm']
    required_llm_fields = ['provider', 'model', 'base_url']
    
    for field in required_llm_fields:
        if field not in llm_config:
            raise ValueError(f"Missing required LLM field: {field}")
    
    # Validate MCP configuration
    mcp_config = config['mcp']
    required_mcp_fields = ['max_context_size', 'ttl_seconds', 'persistence_enabled']
    
    for field in required_mcp_fields:
        if field not in mcp_config:
            raise ValueError(f"Missing required MCP field: {field}")
    
    # Validate agent configuration
    agents_config = config['agents']
    required_agent_fields = ['enabled', 'max_retries', 'timeout']
    
    for agent_type in ['nova', 'neutron', 'glance']:
        if agent_type not in agents_config:
            raise ValueError(f"Missing required agent configuration: {agent_type}")
        
        for field in required_agent_fields:
            if field not in agents_config[agent_type]:
                raise ValueError(f"Missing required agent field: agents.{agent_type}.{field}")
    
    # Validate Heat configuration
    heat_config = config['heat']
    required_heat_fields = ['template_timeout', 'stack_creation_timeout', 'max_stacks']
    
    for field in required_heat_fields:
        if field not in heat_config:
            raise ValueError(f"Missing required Heat field: {field}")
    
    # Validate evaluation configuration
    evaluation_config = config['evaluation']
    required_evaluation_fields = ['metrics_collection_interval', 'log_results', 'benchmark_mode']
    
    for field in required_evaluation_fields:
        if field not in evaluation_config:
            raise ValueError(f"Missing required evaluation field: {field}")
    
    # Validate logging configuration
    logging_config = config['logging']
    required_logging_fields = ['level', 'format', 'file']
    
    for field in required_logging_fields:
        if field not in logging_config:
            raise ValueError(f"Missing required logging field: {field}")
    
    logger.info("Configuration validation passed")


def get_config_value(config: Dict[str, Any], key_path: str, default: Any = None) -> Any:
    """
    Get a configuration value using dot notation path.
    
    Args:
        config: Configuration dictionary
        key_path: Dot notation path (e.g., 'openstack.auth_url')
        default: Default value if key not found
        
    Returns:
        Configuration value
    """
    keys = key_path.split('.')
    current = config
    
    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
    
    return current


def set_config_value(config: Dict[str, Any], key_path: str, value: Any) -> None:
    """
    Set a configuration value using dot notation path.
    
    Args:
        config: Configuration dictionary
        key_path: Dot notation path (e.g., 'openstack.auth_url')
        value: Value to set
    """
    keys = key_path.split('.')
    current = config
    
    for key in keys[:-1]:
        if key not in current:
            current[key] = {}
        current = current[key]
    
    current[keys[-1]] = value


def merge_configs(base_config: Dict[str, Any], override_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge two configuration dictionaries.
    
    Args:
        base_config: Base configuration
        override_config: Configuration to merge with base
        
    Returns:
        Merged configuration
    """
    result = base_config.copy()
    
    for key, value in override_config.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = value
    
    return result


def create_default_config() -> Dict[str, Any]:
    """
    Create a default configuration template.
    
    Returns:
        Default configuration dictionary
    """
    return {
        "openstack": {
            "auth_url": "http://localhost:5000/v3",
            "project_name": "admin",
            "project_domain_name": "default",
            "user_domain_name": "default",
            "region_name": "RegionOne",
            "interface": "public",
            "identity_api_version": 3
        },
        "llm": {
            "provider": "ollama",
            "model": "mistral:7b-instruct",
            "base_url": "http://localhost:11434",
            "timeout": 30
        },
        "mcp": {
            "max_context_size": 1000,
            "ttl_seconds": 3600,
            "persistence_enabled": True,
            "persistence_path": "./data/mcp_context.json"
        },
        "agents": {
            "nova": {
                "enabled": True,
                "max_retries": 3,
                "timeout": 60,
                "default_flavor": "m1.small",
                "preferred_flavors": ["m1.small", "m1.medium", "m1.large"]
            },
            "neutron": {
                "enabled": True,
                "max_retries": 3,
                "timeout": 60,
                "default_cidr": "192.168.0.0/24",
                "default_gateway": "192.168.0.1"
            },
            "glance": {
                "enabled": True,
                "max_retries": 3,
                "timeout": 60,
                "preferred_images": ["ubuntu-22.04", "ubuntu-20.04", "centos-8", "debian-11"],
                "default_image": "ubuntu-22.04"
            }
        },
        "heat": {
            "template_timeout": 1200,
            "stack_creation_timeout": 1800,
            "max_stacks": 100
        },
        "evaluation": {
            "metrics_collection_interval": 30,
            "log_results": True,
            "benchmark_mode": False,
            "comparison_baseline": "static_heat"
        },
        "logging": {
            "level": "INFO",
            "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            "file": "./logs/orchestration.log",
            "max_file_size": 10485760,
            "backup_count": 5
        }
    }


def save_config(config: Dict[str, Any], config_path: str) -> None:
    """
    Save configuration to YAML file.
    
    Args:
        config: Configuration to save
        config_path: Path to save configuration file
    """
    try:
        config_file = Path(config_path)
        config_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(config_file, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, indent=2)
        
        logger.info(f"Configuration saved to: {config_path}")
        
    except Exception as e:
        logger.error(f"Failed to save configuration: {e}")
        raise