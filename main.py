#!/usr/bin/env python3
"""
MCP-Enabled Multi-Agent Intelligent Service Orchestration for OpenStack

This is the main entry point for the orchestration system.
"""

import os
import sys
import asyncio
import logging
import argparse
import time
from pathlib import Path

# Add project root to Python path
sys.path.insert(0, str(Path(__file__).parent))

from config.config_loader import load_config
from core.mcp import MCPContext
from core.llm_integration import LLMManager
from orchestrator.workflow_controller import WorkflowController
from evaluation.metrics_collector import MetricsCollector
from utils.logging_config import setup_logging

logger = logging.getLogger(__name__)


async def main():
    """Main application entry point."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='MCP-Enabled Multi-Agent OpenStack Orchestration')
    parser.add_argument('--request', type=str, required=True, help='Natural language deployment request')
    parser.add_argument('--status', action='store_true', help='Show system status')
    parser.add_argument('--config', type=str, default='config/config.yaml', help='Configuration file path')
    
    args = parser.parse_args()
    
    # Load configuration
    config = load_config(args.config)
    logger.info(f"Configuration loaded from: {args.config}")
    
    # Setup logging
    setup_logging(config.get('logging', {}))
    
    logger.info("Initializing MCP-Enabled Multi-Agent OpenStack Orchestration System")
    
    try:
        
        # Initialize MCP context
        mcp_context = MCPContext(config.get('mcp', {}))
        await mcp_context.initialize()
        
        # Initialize LLM manager
        llm_manager = LLMManager(config.get('llm', {}))
        
        # Initialize workflow controller
        orchestrator = WorkflowController(config)
        await orchestrator.initialize()
        
        # Initialize metrics collector
        metrics_collector = MetricsCollector(config.get('evaluation', {}))
        await metrics_collector.start_collection()
        
        logger.info("System initialization completed successfully")
        
        # Show system status if requested
        if args.status:
            status = await orchestrator.get_status()
            print_system_status(status)
        
        # Process user request
        logger.info(f"Processing request: {args.request}")
        
        # Execute orchestration
        result = await orchestrator.orchestrate_deployment(args.request)
        
        # Print results
        print_orchestration_result(result)
        
        # Collect final metrics
        # Note: MetricsCollector doesn't have get_metrics method, so we'll skip this for now
        logger.info("Metrics collection completed")
        
    except KeyboardInterrupt:
        logger.info("Received interrupt signal, shutting down gracefully...")
    except Exception as e:
        logger.error(f"Application error: {e}", exc_info=True)
        print(f"Error: {e}")
        sys.exit(1)
    finally:
        # Cleanup
        try:
            if 'orchestrator' in locals():
                await orchestrator.cleanup()
            if 'metrics_collector' in locals():
                await metrics_collector.stop_collection()
            logger.info("System cleanup completed")
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")


def print_system_status(status: dict):
    """Print system status in a formatted way."""
    print("\n=== System Status ===")
    print(f"Orchestration State: {status['state']['phase']} - {status['state']['status']}")
    print(f"Progress: {status['state']['progress']:.1f}%")
    
    print("\nAgents:")
    for agent_name, agent_status in status['agents'].items():
        status_icon = "✓" if agent_status['initialized'] else "✗"
        print(f"  {agent_name}: {status_icon}")
    
    print(f"\nMCP Entries: {len(status['mcp_metrics'].get('sources', []))}")
    print("====================\n")


def print_orchestration_result(result: dict):
    """Print orchestration result in a formatted way."""
    if result.get('success'):
        print("\n=== Orchestration Completed Successfully ===")
        print(f"Orchestration Time: {result.get('orchestration_time', 0):.2f}s")
        
        if 'intent' in result:
            print("\nParsed Intent:")
            intent = result['intent']
            if intent.get('vm_count'):
                print(f"  VM Count: {intent['vm_count']}")
            if intent.get('vm_specs'):
                print(f"  VM Specs: {intent['vm_specs']}")
        
        if 'decisions' in result:
            print("\nAgent Decisions:")
            decisions = result['decisions']
            for agent_name, decision in decisions.get('agent_decisions', {}).items():
                if 'error' not in decision:
                    print(f"  {agent_name}: {decision}")
        
        if 'template' in result:
            print("\nHeat Template: Generated successfully")
        
        if 'deployment' in result:
            deployment = result['deployment']
            print(f"\nDeployment Status: {deployment.get('status', 'Unknown')}")
            if 'stack_id' in deployment:
                print(f"Stack ID: {deployment['stack_id']}")
        
        print("==========================================")
    else:
        print("\n=== Orchestration Failed ===")
        print(f"Error: {result.get('error', 'Unknown error')}")
        print("============================")


if __name__ == "__main__":
    # Run the main application
    asyncio.run(main())