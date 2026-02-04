# MCP-Enabled Multi-Agent Framework for Enhanced Service Orchestration in OpenStack

## 📋 Project Overview

This project implements a **Model Context Protocol (MCP)-Enabled Multi-Agent Framework** for enhanced service orchestration in OpenStack cloud platforms. The system uses AI-driven orchestration with specialized agents for compute (Nova), networking (Neutron), and image (Glance) services, coordinated through a shared context protocol.

## 🎯 Research Objectives

1. **Service Orchestration Platform**: Implement using existing OpenStack components
2. **Specialized AI Agents**: Develop for Nova (compute), Neutron (network), and Glance (image) decisions
3. **Model Context Protocol (MCP)**: Enable shared context and inter-agent communication
4. **Heat Integration**: Use OpenStack Heat as the execution layer
5. **Performance Evaluation**: Compare against traditional orchestration methods

## 🏗️ System Architecture

```
Configuration Layer
   ↓
Model Context Protocol (MCP)
   ↓
Specialized Agents (Nova / Neutron / Glance)
   ↓
Orchestrator (Workflow Controller)
   ↓
Heat Orchestration (Execution)
   ↓
OpenStack Cloud
```

## 📦 Project Structure

```
openstack-orchestration/
├── config/                    # Configuration management
│   ├── config.yaml           # Main configuration file
│   ├── .env.example          # Environment variables template
│   └── config_loader.py      # Configuration loading utilities
├── core/                     # Core system components
│   ├── mcp.py               # Model Context Protocol implementation
│   └── llm_integration.py   # LLM integration for intent parsing
├── agents/                   # Specialized agents
│   ├── base_agent.py        # Base agent class
│   ├── nova_agent.py        # Compute resource agent
│   ├── neutron_agent.py     # Network resource agent
│   └── glance_agent.py      # Image resource agent
├── orchestrator/             # Orchestration workflow
│   └── workflow_controller.py # Main orchestrator
├── heat/                     # Heat orchestration layer
│   ├── template_generator.py # Heat template generation
│   └── stack_manager.py     # Stack deployment management
├── evaluation/               # Performance evaluation
│   └── metrics_collector.py # Metrics collection and analysis
├── utils/                    # Utility modules
│   └── logging_config.py    # Centralized logging
├── tests/                    # Test suite
├── output/                   # Generated outputs
├── logs/                     # System logs
└── main.py                  # Main entry point
```

## 🚀 Quick Start

### Prerequisites

- **OpenStack DevStack** installed and running locally
- **Python 3.8+**
- **Ollama** for LLM inference (recommended: Mistral 7B Instruct)

### Installation

1. **Clone and setup the project:**
```bash
cd openstack-orchestration
pip install -r requirements.txt
```

2. **Configure OpenStack credentials:**
```bash
cp config/.env.example .env
# Edit .env with your OpenStack credentials
```

3. **Start Ollama with Mistral model:**
```bash
ollama pull mistral:7b-instruct
ollama run mistral:7b-instruct
```

4. **Run the orchestration system:**
```bash
python main.py --request "Deploy 2 Ubuntu VMs with a private network"
```

## 📊 Usage Examples

### Basic Orchestration
```bash
# Deploy VMs with natural language request
python main.py --request "Create 3 web servers with Ubuntu 22.04"

# Show system status
python main.py --status

# Generate evaluation report
python main.py --report
```

### Advanced Configuration
```bash
# Use custom configuration
python main.py --config config/custom.yaml --request "Deploy database cluster"

# Monitor orchestration progress
python main.py --request "Scale application to 10 instances" --status
```

## 🔧 Configuration

### Main Configuration (config/config.yaml)
```yaml
# OpenStack Configuration
openstack:
  auth_url: "http://localhost:5000/v3"
  project_name: "admin"
  project_domain_name: "default"
  user_domain_name: "default"
  region_name: "RegionOne"

# LLM Configuration
llm:
  provider: "ollama"
  model: "mistral:7b-instruct"
  base_url: "http://localhost:11434"

# MCP Configuration
mcp:
  max_context_size: 1000
  ttl_seconds: 3600
  persistence_enabled: true

# Agent Configuration
agents:
  nova:
    enabled: true
    max_retries: 3
    timeout: 60
  neutron:
    enabled: true
    max_retries: 3
    timeout: 60
  glance:
    enabled: true
    max_retries: 3
    timeout: 60
```

### Environment Variables (.env)
```bash
# OpenStack Environment Variables
OS_AUTH_URL=http://localhost:5000/v3
OS_PROJECT_NAME=admin
OS_PROJECT_DOMAIN_NAME=default
OS_USER_DOMAIN_NAME=default
OS_USERNAME=admin
OS_PASSWORD=your_admin_password_here

# LLM Environment Variables
OLLAMA_HOST=localhost
OLLAMA_PORT=11434
```

## 🤖 LLM Integration

The system uses **free, open-source LLMs** for:

- **Intent Parsing**: Convert natural language requests to structured orchestration requests
- **Agent Reasoning**: Assist specialized agents with decision-making
- **Template Validation**: Validate Heat templates using LLM analysis

### Supported LLM Providers

- **Ollama** (Recommended): Local LLM inference
  - Models: Mistral 7B Instruct, LLaMA-2-7B-Chat, Phi-2
- **Local inference**: Direct model loading

## 🤖 Specialized Agents

### Nova Agent (Compute)
- **VM Flavor Selection**: Based on resource requirements
- **Instance Placement**: Optimize for performance and availability
- **Resource Allocation**: Efficient compute resource distribution
- **Quota Validation**: Ensure compliance with project limits

### Neutron Agent (Networking)
- **Network Topology Design**: Create optimal network layouts
- **Subnet Configuration**: IP addressing and DHCP settings
- **Router Setup**: External connectivity and routing
- **Security Groups**: Firewall rules and access control

### Glance Agent (Images)
- **Base Image Selection**: Choose appropriate OS images
- **Image Customization**: Package installation and configuration
- **Storage Optimization**: Image size and format optimization
- **Image Validation**: Ensure image integrity and compatibility

## 🔄 Workflow Process

1. **Intent Parsing**: LLM converts natural language to structured request
2. **Agent Coordination**: Specialized agents make resource decisions
3. **Context Sharing**: MCP enables inter-agent communication
4. **Template Generation**: Convert decisions to Heat templates
5. **Deployment Execution**: Heat creates and manages resources
6. **Monitoring & Evaluation**: Collect metrics and performance data

## 📈 Evaluation Framework

The system includes comprehensive metrics collection for:

- **Deployment Time**: Time from request to resource availability
- **Resource Utilization**: Efficiency of resource allocation
- **Scalability**: Performance with increasing resource demands
- **Success Rate**: Deployment completion and stability
- **Comparison Analysis**: Benchmark against static Heat templates

### Metrics Collected

- **Timing Metrics**: Intent parsing, agent coordination, template generation, deployment
- **Resource Metrics**: Requested vs. created resources, utilization efficiency
- **Quality Metrics**: Decision accuracy, template validity, deployment success
- **System Metrics**: Agent performance, MCP efficiency, system throughput

## 📋 Research Paper Integration

This implementation is designed to support MTech dissertation and research paper requirements:

### Academic Validity
- **Reproducible Results**: Standardized evaluation framework
- **Comparative Analysis**: Baseline comparison with static orchestration
- **Performance Metrics**: Quantitative data for academic analysis
- **System Documentation**: Comprehensive architecture and design rationale

### Evaluation Methodology
- **Controlled Experiments**: Standardized test scenarios
- **Statistical Analysis**: Performance improvement quantification
- **Scalability Testing**: Resource demand variation analysis
- **Reliability Assessment**: Failure rate and recovery analysis

## 🔍 Monitoring and Logging

### Structured Logging
- **Performance Logs**: Operation timing and efficiency
- **Audit Trails**: Complete action history for analysis
- **Error Tracking**: Detailed failure analysis and debugging
- **System Health**: Resource usage and system status

### Real-time Monitoring
- **Orchestration Status**: Live progress tracking
- **Agent Performance**: Individual agent metrics
- **Resource Tracking**: Real-time resource allocation
- **System Metrics**: Overall system health

## 🧪 Testing

### Unit Tests
```bash
# Run all tests
python -m pytest tests/

# Run specific test modules
python -m pytest tests/agents/ -v
python -m pytest tests/core/ -v
```

### Integration Tests
```bash
# Test end-to-end orchestration
python -m pytest tests/integration/ -v

# Test specific scenarios
python -m pytest tests/scenarios/ -k "vm_deployment"
```

### Performance Tests
```bash
# Benchmark orchestration performance
python -m pytest tests/performance/ -v

# Compare with static templates
python -m pytest tests/benchmark/ -v
```

## 📚 Documentation

### API Documentation
- **Module Documentation**: Comprehensive docstrings
- **Configuration Guide**: Detailed setup instructions
- **Usage Examples**: Real-world deployment scenarios
- **Troubleshooting Guide**: Common issues and solutions

### Academic Documentation
- **Architecture Overview**: System design rationale
- **Research Methodology**: Evaluation approach and metrics
- **Results Analysis**: Performance comparison and insights
- **Future Work**: Potential improvements and extensions

## 🤝 Contributing

### Development Setup
1. Fork the repository
2. Create a feature branch
3. Make changes with comprehensive tests
4. Update documentation
5. Submit pull request

### Code Standards
- **PEP 8**: Python coding standards
- **Type Hints**: Comprehensive type annotations
- **Documentation**: Detailed docstrings
- **Testing**: 100% test coverage requirement

## 📄 License

This project is part of an academic research initiative and follows appropriate licensing for educational and research use.

## 🆘 Support

### Getting Help
- **Issue Tracking**: GitHub issues for bugs and feature requests
- **Documentation**: Comprehensive guides and examples
- **Academic Support**: Research methodology and evaluation guidance

### Troubleshooting

#### Common Issues

1. **OpenStack Connection Failed**
   - Verify DevStack is running
   - Check authentication credentials
   - Validate network connectivity

2. **LLM Integration Issues**
   - Ensure Ollama is running
   - Verify model availability
   - Check network access to LLM service

3. **Agent Initialization Failed**
   - Check OpenStack service availability
   - Verify agent configuration
   - Review error logs for details

#### Debug Mode
```bash
# Enable debug logging
export LOG_LEVEL=DEBUG

# Run with verbose output
python main.py --request "your request" --verbose
```

## 🎓 Academic Context

This project supports:

- **MTech Dissertation**: Complete implementation for thesis research
- **Research Paper**: Quantitative analysis and comparison studies
- **Academic Publication**: Novel approach to AI-driven orchestration
- **Educational Use**: Teaching tool for cloud orchestration concepts

### Research Contributions

1. **Novel Architecture**: MCP-enabled multi-agent coordination
2. **Performance Analysis**: Quantitative comparison with traditional methods
3. **Scalability Study**: Resource demand impact on orchestration efficiency
4. **Reliability Assessment**: Failure analysis and recovery mechanisms

---

## 📞 Contact

For academic inquiries, research collaboration, or technical support:

- **Project Maintainer**: [Your Name]
- **Institution**: [Your University/Institution]
- **Research Area**: Cloud Computing, AI-driven Orchestration
- **Email**: [Your Contact Information]

---

**Note**: This implementation is designed for academic research and educational purposes. Always follow best practices for production deployments and security considerations.