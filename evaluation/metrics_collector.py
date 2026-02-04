"""
Metrics Collector

This module collects and analyzes performance metrics for the orchestration system.
Provides quantitative data for evaluation and comparison with static orchestration.
"""

import asyncio
import logging
import time
import statistics
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from pathlib import Path
import json

logger = logging.getLogger(__name__)


@dataclass
class OrchestrationMetrics:
    """Comprehensive orchestration metrics."""
    # Timing metrics
    intent_parsing_time: float
    agent_coordination_time: float
    template_generation_time: float
    deployment_time: float
    total_orchestration_time: float
    
    # Resource metrics
    resources_requested: Dict[str, int]
    resources_created: Dict[str, int]
    resource_utilization_efficiency: float
    
    # Quality metrics
    decision_accuracy: float
    template_validity_score: float
    deployment_success_rate: float
    
    # System metrics
    agent_performance: Dict[str, Dict[str, Any]]
    mcp_performance: Dict[str, Any]
    system_throughput: float
    
    # Comparison metrics
    static_orchestration_baseline: Dict[str, Any]
    improvement_percentage: Dict[str, float]


class MetricsCollector:
    """
    Metrics Collector for gathering orchestration performance data.
    
    Collects metrics across all system components for comprehensive evaluation.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize metrics collector.
        
        Args:
            config: Evaluation configuration
        """
        self.config = config
        self.metrics_collection_interval = config.get('metrics_collection_interval', 30)
        self.log_results = config.get('log_results', True)
        self.benchmark_mode = config.get('benchmark_mode', False)
        self.comparison_baseline = config.get('comparison_baseline', 'static_heat')
        
        # Metrics storage
        self.collected_metrics: List[OrchestrationMetrics] = []
        self.baseline_metrics: Dict[str, Any] = {}
        
        # Collection state
        self.collection_active = False
        self.collection_task: Optional[asyncio.Task] = None
    
    async def start_collection(self) -> None:
        """
        Start metrics collection.
        """
        if self.collection_active:
            logger.warning("Metrics collection already active")
            return
        
        self.collection_active = True
        self.collection_task = asyncio.create_task(self._collection_loop())
        logger.info("Metrics collection started")
    
    async def stop_collection(self) -> None:
        """
        Stop metrics collection.
        """
        if not self.collection_active:
            logger.warning("Metrics collection not active")
            return
        
        self.collection_active = False
        if self.collection_task:
            self.collection_task.cancel()
            try:
                await self.collection_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Metrics collection stopped")
    
    async def _collection_loop(self) -> None:
        """
        Main collection loop.
        """
        while self.collection_active:
            try:
                # Collect system-wide metrics
                metrics = await self._collect_current_metrics()
                self.collected_metrics.append(metrics)
                
                # Log metrics if enabled
                if self.log_results:
                    await self._log_metrics(metrics)
                
                # Save to file periodically
                if len(self.collected_metrics) % 10 == 0:
                    await self._save_metrics_to_file()
                
                await asyncio.sleep(self.metrics_collection_interval)
                
            except Exception as e:
                logger.error(f"Error in metrics collection loop: {e}")
                await asyncio.sleep(5)  # Wait before retrying
    
    async def _collect_current_metrics(self) -> OrchestrationMetrics:
        """
        Collect current system metrics.
        
        Returns:
            Current orchestration metrics
        """
        # This would integrate with actual system components
        # For now, return a mock structure that shows what would be collected
        
        return OrchestrationMetrics(
            intent_parsing_time=0.5,
            agent_coordination_time=2.0,
            template_generation_time=1.0,
            deployment_time=30.0,
            total_orchestration_time=33.5,
            resources_requested={"vms": 2, "networks": 1, "routers": 1},
            resources_created={"vms": 2, "networks": 1, "routers": 1},
            resource_utilization_efficiency=0.95,
            decision_accuracy=0.92,
            template_validity_score=0.98,
            deployment_success_rate=1.0,
            agent_performance={
                "nova": {"decisions_made": 5, "avg_response_time": 0.8, "accuracy": 0.95},
                "neutron": {"decisions_made": 3, "avg_response_time": 1.2, "accuracy": 0.90},
                "glance": {"decisions_made": 2, "avg_response_time": 0.6, "accuracy": 0.93}
            },
            mcp_performance={
                "total_entries": 15,
                "avg_access_time": 0.05,
                "cache_hit_rate": 0.85
            },
            system_throughput=3.5,
            static_orchestration_baseline={
                "deployment_time": 45.0,
                "resource_utilization": 0.85,
                "success_rate": 0.95
            },
            improvement_percentage={
                "deployment_time": 25.6,
                "resource_utilization": 11.8,
                "success_rate": 5.3
            }
        )
    
    async def collect_orchestration_session_metrics(self, session_data: Dict[str, Any]) -> OrchestrationMetrics:
        """
        Collect metrics for a specific orchestration session.
        
        Args:
            session_data: Session data from workflow controller
            
        Returns:
            Session metrics
        """
        try:
            # Extract timing information
            intent_time = session_data.get('intent_parsing_time', 0)
            coordination_time = session_data.get('agent_coordination_time', 0)
            template_time = session_data.get('template_generation_time', 0)
            deployment_time = session_data.get('deployment_time', 0)
            total_time = intent_time + coordination_time + template_time + deployment_time
            
            # Extract resource information
            resources_requested = session_data.get('resources_requested', {})
            resources_created = session_data.get('resources_created', {})
            
            # Calculate efficiency
            requested_total = sum(resources_requested.values())
            created_total = sum(resources_created.values())
            efficiency = created_total / requested_total if requested_total > 0 else 0
            
            # Extract quality metrics
            agent_decisions = session_data.get('agent_decisions', {})
            decision_accuracy = self._calculate_decision_accuracy(agent_decisions)
            
            template_validity = session_data.get('template_validity', 1.0)
            deployment_success = session_data.get('deployment_success', False)
            
            # Get agent performance
            agent_performance = await self._get_agent_performance(session_data)
            
            # Get MCP performance
            mcp_performance = await self._get_mcp_performance(session_data)
            
            # Calculate throughput
            throughput = len(resources_created) / total_time if total_time > 0 else 0
            
            # Compare with baseline
            baseline = await self._get_baseline_metrics()
            improvements = await self._calculate_improvements(total_time, efficiency, deployment_success, baseline)
            
            metrics = OrchestrationMetrics(
                intent_parsing_time=intent_time,
                agent_coordination_time=coordination_time,
                template_generation_time=template_time,
                deployment_time=deployment_time,
                total_orchestration_time=total_time,
                resources_requested=resources_requested,
                resources_created=resources_created,
                resource_utilization_efficiency=efficiency,
                decision_accuracy=decision_accuracy,
                template_validity_score=template_validity,
                deployment_success_rate=1.0 if deployment_success else 0.0,
                agent_performance=agent_performance,
                mcp_performance=mcp_performance,
                system_throughput=throughput,
                static_orchestration_baseline=baseline,
                improvement_percentage=improvements
            )
            
            self.collected_metrics.append(metrics)
            return metrics
            
        except Exception as e:
            logger.error(f"Failed to collect session metrics: {e}")
            raise
    
    def _calculate_decision_accuracy(self, agent_decisions: Dict[str, Any]) -> float:
        """
        Calculate decision accuracy from agent decisions.
        
        Args:
            agent_decisions: Agent decision data
            
        Returns:
            Accuracy score
        """
        total_decisions = 0
        valid_decisions = 0
        
        for agent_name, decision in agent_decisions.items():
            total_decisions += 1
            if 'error' not in decision:
                valid_decisions += 1
        
        return valid_decisions / total_decisions if total_decisions > 0 else 0.0
    
    async def _get_agent_performance(self, session_data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """
        Get agent performance metrics.
        
        Args:
            session_data: Session data
            
        Returns:
            Agent performance data
        """
        performance = {}
        
        # This would integrate with actual agent status
        # For now, return mock data structure
        for agent_name in ['nova', 'neutron', 'glance']:
            if agent_name in session_data.get('agents', {}):
                agent_data = session_data['agents'][agent_name]
                performance[agent_name] = {
                    "decisions_made": agent_data.get('decisions_made', 0),
                    "avg_response_time": agent_data.get('avg_response_time', 1.0),
                    "accuracy": agent_data.get('accuracy', 0.9)
                }
        
        return performance
    
    async def _get_mcp_performance(self, session_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Get MCP performance metrics.
        
        Args:
            session_data: Session data
            
        Returns:
            MCP performance data
        """
        # This would integrate with actual MCP metrics
        # For now, return mock data structure
        return {
            "total_entries": session_data.get('mcp_entries', 10),
            "avg_access_time": 0.05,
            "cache_hit_rate": 0.85,
            "communication_efficiency": 0.92
        }
    
    async def _get_baseline_metrics(self) -> Dict[str, Any]:
        """
        Get baseline metrics for comparison.
        
        Returns:
            Baseline metrics
        """
        if self.baseline_metrics:
            return self.baseline_metrics
        
        # Load baseline from file or use defaults
        baseline_file = Path("evaluation/baselines/static_heat_baseline.json")
        if baseline_file.exists():
            try:
                with open(baseline_file, 'r') as f:
                    self.baseline_metrics = json.load(f)
                    return self.baseline_metrics
            except Exception as e:
                logger.error(f"Failed to load baseline metrics: {e}")
        
        # Default baseline
        self.baseline_metrics = {
            "deployment_time": 45.0,
            "resource_utilization": 0.85,
            "success_rate": 0.95,
            "template_generation_time": 5.0
        }
        
        return self.baseline_metrics
    
    async def _calculate_improvements(self, orchestration_time: float, 
                                    efficiency: float, success_rate: bool,
                                    baseline: Dict[str, Any]) -> Dict[str, float]:
        """
        Calculate improvement percentages compared to baseline.
        
        Args:
            orchestration_time: Current orchestration time
            efficiency: Current resource efficiency
            success_rate: Current success rate
            baseline: Baseline metrics
            
        Returns:
            Improvement percentages
        """
        baseline_time = baseline.get('deployment_time', 45.0)
        baseline_efficiency = baseline.get('resource_utilization', 0.85)
        baseline_success_rate = baseline.get('success_rate', 0.95)
        
        improvements = {
            "deployment_time": ((baseline_time - orchestration_time) / baseline_time) * 100,
            "resource_utilization": ((efficiency - baseline_efficiency) / baseline_efficiency) * 100,
            "success_rate": ((success_rate - baseline_success_rate) / baseline_success_rate) * 100
        }
        
        return improvements
    
    async def _log_metrics(self, metrics: OrchestrationMetrics) -> None:
        """
        Log metrics to file.
        
        Args:
            metrics: Metrics to log
        """
        try:
            # Ensure logs directory exists
            log_dir = Path("logs")
            log_dir.mkdir(exist_ok=True)
            
            # Log file path
            log_file = log_dir / "orchestration_metrics.log"
            
            # Format metrics for logging
            metrics_dict = asdict(metrics)
            log_entry = {
                "timestamp": time.time(),
                "metrics": metrics_dict
            }
            
            # Append to log file
            with open(log_file, 'a') as f:
                f.write(json.dumps(log_entry) + '\n')
                
        except Exception as e:
            logger.error(f"Failed to log metrics: {e}")
    
    async def _save_metrics_to_file(self) -> None:
        """
        Save collected metrics to file.
        """
        try:
            # Ensure output directory exists
            output_dir = Path("output/metrics")
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Save file path
            timestamp = int(time.time())
            save_file = output_dir / f"metrics_collection_{timestamp}.json"
            
            # Convert to serializable format
            metrics_data = []
            for metrics in self.collected_metrics:
                metrics_data.append(asdict(metrics))
            
            # Save to file
            with open(save_file, 'w') as f:
                json.dump({
                    "collection_config": self.config,
                    "baseline_metrics": self.baseline_metrics,
                    "collected_metrics": metrics_data
                }, f, indent=2)
                
            logger.info(f"Metrics saved to: {save_file}")
            
        except Exception as e:
            logger.error(f"Failed to save metrics to file: {e}")
    
    async def generate_evaluation_report(self) -> Dict[str, Any]:
        """
        Generate comprehensive evaluation report.
        
        Returns:
            Evaluation report
        """
        try:
            if not self.collected_metrics:
                logger.warning("No metrics collected for evaluation")
                return {"error": "No metrics available"}
            
            # Calculate aggregate metrics
            report = {
                "evaluation_period": {
                    "start_time": self.collected_metrics[0].total_orchestration_time if self.collected_metrics else 0,
                    "end_time": time.time(),
                    "total_sessions": len(self.collected_metrics)
                },
                "performance_summary": await self._calculate_performance_summary(),
                "quality_assessment": await self._calculate_quality_assessment(),
                "resource_efficiency": await self._calculate_resource_efficiency(),
                "system_reliability": await self._calculate_system_reliability(),
                "comparison_analysis": await self._generate_comparison_analysis(),
                "recommendations": await self._generate_recommendations()
            }
            
            # Save report
            await self._save_evaluation_report(report)
            
            return report
            
        except Exception as e:
            logger.error(f"Failed to generate evaluation report: {e}")
            return {"error": str(e)}
    
    async def _calculate_performance_summary(self) -> Dict[str, Any]:
        """
        Calculate performance summary metrics.
        
        Returns:
            Performance summary
        """
        if not self.collected_metrics:
            return {}
        
        # Extract timing metrics
        total_times = [m.total_orchestration_time for m in self.collected_metrics]
        intent_times = [m.intent_parsing_time for m in self.collected_metrics]
        coordination_times = [m.agent_coordination_time for m in self.collected_metrics]
        template_times = [m.template_generation_time for m in self.collected_metrics]
        deployment_times = [m.deployment_time for m in self.collected_metrics]
        
        return {
            "total_orchestration_time": {
                "mean": statistics.mean(total_times),
                "median": statistics.median(total_times),
                "std_dev": statistics.stdev(total_times) if len(total_times) > 1 else 0,
                "min": min(total_times),
                "max": max(total_times)
            },
            "component_timing": {
                "intent_parsing": {
                    "mean": statistics.mean(intent_times),
                    "std_dev": statistics.stdev(intent_times) if len(intent_times) > 1 else 0
                },
                "agent_coordination": {
                    "mean": statistics.mean(coordination_times),
                    "std_dev": statistics.stdev(coordination_times) if len(coordination_times) > 1 else 0
                },
                "template_generation": {
                    "mean": statistics.mean(template_times),
                    "std_dev": statistics.stdev(template_times) if len(template_times) > 1 else 0
                },
                "deployment": {
                    "mean": statistics.mean(deployment_times),
                    "std_dev": statistics.stdev(deployment_times) if len(deployment_times) > 1 else 0
                }
            },
            "system_throughput": {
                "mean": statistics.mean([m.system_throughput for m in self.collected_metrics]),
                "std_dev": statistics.stdev([m.system_throughput for m in self.collected_metrics]) if len(self.collected_metrics) > 1 else 0
            }
        }
    
    async def _calculate_quality_assessment(self) -> Dict[str, Any]:
        """
        Calculate quality assessment metrics.
        
        Returns:
            Quality assessment
        """
        if not self.collected_metrics:
            return {}
        
        return {
            "decision_accuracy": {
                "mean": statistics.mean([m.decision_accuracy for m in self.collected_metrics]),
                "std_dev": statistics.stdev([m.decision_accuracy for m in self.collected_metrics]) if len(self.collected_metrics) > 1 else 0
            },
            "template_validity": {
                "mean": statistics.mean([m.template_validity_score for m in self.collected_metrics]),
                "std_dev": statistics.stdev([m.template_validity_score for m in self.collected_metrics]) if len(self.collected_metrics) > 1 else 0
            },
            "deployment_success_rate": {
                "mean": statistics.mean([m.deployment_success_rate for m in self.collected_metrics]),
                "std_dev": statistics.stdev([m.deployment_success_rate for m in self.collected_metrics]) if len(self.collected_metrics) > 1 else 0
            }
        }
    
    async def _calculate_resource_efficiency(self) -> Dict[str, Any]:
        """
        Calculate resource efficiency metrics.
        
        Returns:
            Resource efficiency assessment
        """
        if not self.collected_metrics:
            return {}
        
        efficiencies = [m.resource_utilization_efficiency for m in self.collected_metrics]
        
        return {
            "resource_utilization_efficiency": {
                "mean": statistics.mean(efficiencies),
                "std_dev": statistics.stdev(efficiencies) if len(efficiencies) > 1 else 0,
                "min": min(efficiencies),
                "max": max(efficiencies)
            },
            "resource_optimization": {
                "average_improvement": statistics.mean([
                    m.improvement_percentage.get("resource_utilization", 0) 
                    for m in self.collected_metrics
                ])
            }
        }
    
    async def _calculate_system_reliability(self) -> Dict[str, Any]:
        """
        Calculate system reliability metrics.
        
        Returns:
            System reliability assessment
        """
        if not self.collected_metrics:
            return {}
        
        success_rates = [m.deployment_success_rate for m in self.collected_metrics]
        
        return {
            "overall_reliability": {
                "mean_success_rate": statistics.mean(success_rates),
                "system_availability": statistics.mean(success_rates) * 100
            },
            "error_analysis": {
                "total_sessions": len(self.collected_metrics),
                "successful_sessions": sum(1 for m in self.collected_metrics if m.deployment_success_rate > 0.9),
                "failed_sessions": sum(1 for m in self.collected_metrics if m.deployment_success_rate < 0.9)
            }
        }
    
    async def _generate_comparison_analysis(self) -> Dict[str, Any]:
        """
        Generate comparison analysis with baseline.
        
        Returns:
            Comparison analysis
        """
        if not self.collected_metrics:
            return {}
        
        # Calculate average improvements
        improvements = {
            "deployment_time": [],
            "resource_utilization": [],
            "success_rate": []
        }
        
        for metrics in self.collected_metrics:
            for key in improvements.keys():
                if key in metrics.improvement_percentage:
                    improvements[key].append(metrics.improvement_percentage[key])
        
        analysis = {}
        for key, values in improvements.items():
            if values:
                analysis[key] = {
                    "average_improvement": statistics.mean(values),
                    "max_improvement": max(values),
                    "min_improvement": min(values),
                    "improvement_trend": "positive" if statistics.mean(values) > 0 else "negative"
                }
        
        return {
            "baseline_comparison": analysis,
            "performance_gains": {
                "total_time_reduction": analysis.get("deployment_time", {}).get("average_improvement", 0),
                "efficiency_gain": analysis.get("resource_utilization", {}).get("average_improvement", 0),
                "reliability_improvement": analysis.get("success_rate", {}).get("average_improvement", 0)
            }
        }
    
    async def _generate_recommendations(self) -> List[str]:
        """
        Generate system improvement recommendations.
        
        Returns:
            List of recommendations
        """
        recommendations = []
        
        if not self.collected_metrics:
            return recommendations
        
        # Analyze performance bottlenecks
        avg_coordination_time = statistics.mean([m.agent_coordination_time for m in self.collected_metrics])
        avg_template_time = statistics.mean([m.template_generation_time for m in self.collected_metrics])
        
        if avg_coordination_time > 5.0:
            recommendations.append("Consider optimizing agent coordination to reduce coordination time")
        
        if avg_template_time > 3.0:
            recommendations.append("Template generation time is high - consider caching or optimization")
        
        # Analyze resource efficiency
        avg_efficiency = statistics.mean([m.resource_utilization_efficiency for m in self.collected_metrics])
        if avg_efficiency < 0.8:
            recommendations.append("Resource utilization efficiency is low - review resource allocation strategies")
        
        # Analyze success rate
        avg_success_rate = statistics.mean([m.deployment_success_rate for m in self.collected_metrics])
        if avg_success_rate < 0.95:
            recommendations.append("Deployment success rate is below target - investigate failure causes")
        
        return recommendations
    
    async def _save_evaluation_report(self, report: Dict[str, Any]) -> None:
        """
        Save evaluation report to file.
        
        Args:
            report: Evaluation report to save
        """
        try:
            # Ensure output directory exists
            output_dir = Path("output/reports")
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Save file path
            timestamp = int(time.time())
            report_file = output_dir / f"evaluation_report_{timestamp}.json"
            
            # Save to file
            with open(report_file, 'w') as f:
                json.dump(report, f, indent=2)
                
            logger.info(f"Evaluation report saved to: {report_file}")
            
        except Exception as e:
            logger.error(f"Failed to save evaluation report: {e}")
    
    async def cleanup(self) -> None:
        """
        Clean up metrics collector resources.
        """
        await self.stop_collection()
        logger.info("Metrics collector cleaned up")