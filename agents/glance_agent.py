"""
Glance Agent

Specialized agent for image resource decisions in OpenStack.
Handles base image selection, image customization, and image storage optimization.
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass

from openstack import connection
from openstack.image.v2.image import Image

from agents.base_agent import BaseAgent
from core.mcp import MCPContext
from core.llm_integration import LLMManager

logger = logging.getLogger(__name__)


@dataclass
class GlanceDecision:
    """Glance agent decision structure."""
    selected_images: List[Dict[str, Any]]
    image_customizations: List[Dict[str, Any]]
    storage_optimizations: List[str]
    image_validation: Dict[str, Any]


class GlanceAgent(BaseAgent):
    """
    Glance Agent for image resource orchestration.
    
    Responsible for:
    - Base image selection based on requirements
    - Image customization recommendations
    - Image storage optimization
    - Image quota validation
    """
    
    def __init__(self, config: Dict[str, Any], mcp_context: MCPContext, llm_manager: LLMManager):
        """
        Initialize Glance agent.
        
        Args:
            config: Glance agent configuration
            mcp_context: MCP context instance
            llm_manager: LLM manager instance
        """
        super().__init__("glance", config, mcp_context, llm_manager)
        
        # Glance-specific configuration
        self.preferred_images = config.get('preferred_images', [
            'ubuntu-22.04', 'ubuntu-20.04', 'centos-8', 'debian-11'
        ])
        self.default_image = config.get('default_image', 'ubuntu-22.04')
    
    async def _init_agent(self) -> None:
        """Initialize Glance-specific components."""
        logger.info("Initializing Glance agent")
        
        # Load available images
        self.available_images = await self._get_available_images()
        logger.info(f"Loaded {len(self.available_images)} available images")
    
    async def _get_available_images(self) -> Dict[str, Image]:
        """
        Get all available images.
        
        Returns:
            Dictionary of image names to image objects
        """
        try:
            images = await asyncio.to_thread(
                list, self.openstack_conn.image.images()
            )
            
            return {image.name: image for image in images}
            
        except Exception as e:
            logger.error(f"Failed to get available images: {e}")
            return {}
    
    async def _make_decisions(self, context: Dict[str, Any], llm_recommendations: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make Glance-specific image decisions.
        
        Args:
            context: Current orchestration context
            llm_recommendations: LLM recommendations
            
        Returns:
            Glance agent decisions
        """
        try:
            # Extract image requirements from context
            vm_specs = context.get('vm_specs', {})
            image_req = vm_specs.get('image')
            
            # Select appropriate images
            selected_images = await self._select_images(image_req, vm_specs, context)
            
            # Determine image customizations
            customizations = await self._determine_customizations(selected_images, context)
            
            # Generate storage optimizations
            optimizations = await self._generate_storage_optimizations(selected_images, context)
            
            # Validate images
            validation = await self._validate_images(selected_images)
            
            # Validate against quota
            quota_check = await self.check_quota({
                'images': len(selected_images),
                'storage_gb': sum(img.get('size_gb', 0) for img in selected_images)
            })
            
            decision = GlanceDecision(
                selected_images=selected_images,
                image_customizations=customizations,
                storage_optimizations=optimizations,
                image_validation=validation
            )
            
            # Convert to dict for MCP storage
            decision_dict = {
                "selected_images": decision.selected_images,
                "image_customizations": decision.image_customizations,
                "storage_optimizations": decision.storage_optimizations,
                "image_validation": decision.image_validation,
                "quota_check": quota_check,
                "llm_recommendations": llm_recommendations
            }
            
            return decision_dict
            
        except Exception as e:
            logger.error(f"Glance decision making failed: {e}")
            return {"error": str(e)}
    
    async def _select_images(self, image_req: Optional[str], vm_specs: Dict[str, Any], 
                           context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Select appropriate base images.
        
        Args:
            image_req: User-requested image (if any)
            vm_specs: VM specifications
            context: Orchestration context
            
        Returns:
            List of selected image configurations
        """
        selected_images = []
        vm_count = vm_specs.get('count', 1)
        
        # If specific image requested, try to use it
        if image_req and image_req in self.available_images:
            image = self.available_images[image_req]
            selected_images = [{
                "name": image.name,
                "id": image.id,
                "os_type": self._detect_os_type(image),
                "size_gb": self._bytes_to_gb(image.size),
                "architecture": getattr(image, 'architecture', 'x86_64'),
                "version": self._extract_version(image.name),
                "count": vm_count
            }]
            return selected_images
        
        # Otherwise, select based on requirements and preferences
        os_preference = context.get('os_preference', 'ubuntu')
        workload_type = context.get('workload_type', 'general')
        
        # Find best matching image
        best_image = None
        
        # Try preferred images first
        for preferred_image in self.preferred_images:
            if preferred_image in self.available_images:
                image = self.available_images[preferred_image]
                if self._matches_requirements(image, os_preference, workload_type):
                    best_image = image
                    break
        
        # Fall back to any available image
        if not best_image and self.available_images:
            best_image = list(self.available_images.values())[0]
        
        # If still no image, use default
        if not best_image:
            logger.warning(f"No suitable images found, using default: {self.default_image}")
            selected_images = [{
                "name": self.default_image,
                "id": None,
                "os_type": "linux",
                "size_gb": 5.0,
                "architecture": "x86_64",
                "version": "latest",
                "count": vm_count
            }]
        else:
            selected_images = [{
                "name": best_image.name,
                "id": best_image.id,
                "os_type": self._detect_os_type(best_image),
                "size_gb": self._bytes_to_gb(best_image.size),
                "architecture": getattr(best_image, 'architecture', 'x86_64'),
                "version": self._extract_version(best_image.name),
                "count": vm_count
            }]
        
        return selected_images
    
    def _detect_os_type(self, image: Image) -> str:
        """
        Detect OS type from image properties.
        
        Args:
            image: Image object
            
        Returns:
            OS type string
        """
        properties = getattr(image, 'properties', {})
        
        # Check image properties for OS type
        os_type = properties.get('os_type', '').lower()
        if os_type:
            return os_type
        
        # Check image name for OS hints
        name = image.name.lower()
        if 'ubuntu' in name:
            return 'linux'
        elif 'centos' in name or 'rhel' in name:
            return 'linux'
        elif 'debian' in name:
            return 'linux'
        elif 'windows' in name:
            return 'windows'
        elif 'fedora' in name:
            return 'linux'
        
        return 'unknown'
    
    def _extract_version(self, image_name: str) -> str:
        """
        Extract version from image name.
        
        Args:
            image_name: Name of the image
            
        Returns:
            Version string
        """
        import re
        
        # Common version patterns
        patterns = [
            r'(\d+\.\d+)',  # e.g., 22.04, 8.5
            r'(\d{4}\.\d+)',  # e.g., 2022.04
            r'(\d+\.\d+\.\d+)'  # e.g., 10.0.0
        ]
        
        for pattern in patterns:
            match = re.search(pattern, image_name)
            if match:
                return match.group(1)
        
        return 'latest'
    
    def _bytes_to_gb(self, size_bytes: int) -> float:
        """
        Convert bytes to gigabytes.
        
        Args:
            size_bytes: Size in bytes
            
        Returns:
            Size in gigabytes
        """
        if not size_bytes:
            return 5.0  # Default size
        
        return round(size_bytes / (1024 ** 3), 2)
    
    def _matches_requirements(self, image: Image, os_preference: str, workload_type: str) -> bool:
        """
        Check if image matches requirements.
        
        Args:
            image: Image to check
            os_preference: Preferred OS type
            workload_type: Type of workload
            
        Returns:
            True if matches, False otherwise
        """
        os_type = self._detect_os_type(image)
        
        # Check OS preference
        if os_preference.lower() not in image.name.lower() and os_preference.lower() != os_type:
            return False
        
        # Check if image is active
        if getattr(image, 'status', '').lower() != 'active':
            return False
        
        return True
    
    async def _determine_customizations(self, selected_images: List[Dict[str, Any]], 
                                      context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Determine image customization requirements.
        
        Args:
            selected_images: Selected image configurations
            context: Orchestration context
            
        Returns:
            List of customization requirements
        """
        customizations = []
        
        # Check for common customizations based on context
        special_requirements = context.get('special_requirements', [])
        
        for requirement in special_requirements:
            requirement_lower = requirement.lower()
            
            if 'web' in requirement_lower or 'http' in requirement_lower:
                customizations.append({
                    "type": "package_installation",
                    "packages": ["nginx", "apache2"],
                    "description": "Web server packages"
                })
            
            if 'database' in requirement_lower or 'db' in requirement_lower:
                customizations.append({
                    "type": "package_installation",
                    "packages": ["mysql-server", "postgresql"],
                    "description": "Database server packages"
                })
            
            if 'dev' in requirement_lower or 'development' in requirement_lower:
                customizations.append({
                    "type": "package_installation",
                    "packages": ["git", "vim", "curl", "wget"],
                    "description": "Development tools"
                })
        
        # Add common customizations for all images
        customizations.append({
            "type": "system_update",
            "description": "Update system packages to latest versions"
        })
        
        customizations.append({
            "type": "security_hardening",
            "description": "Apply security hardening measures"
        })
        
        return customizations
    
    async def _generate_storage_optimizations(self, selected_images: List[Dict[str, Any]], 
                                            context: Dict[str, Any]) -> List[str]:
        """
        Generate image storage optimization recommendations.
        
        Args:
            selected_images: Selected image configurations
            context: Orchestration context
            
        Returns:
            List of optimization recommendations
        """
        optimizations = []
        
        # Check for image size optimization
        total_size = sum(img.get('size_gb', 0) for img in selected_images)
        if total_size > 20:
            optimizations.append("Consider using smaller base images to reduce storage requirements")
        
        # Check for image deduplication
        image_names = [img['name'] for img in selected_images]
        if len(set(image_names)) < len(image_names):
            optimizations.append("Multiple VMs using same image - good for storage efficiency")
        
        # Check for caching optimization
        vm_count = context.get('vm_specs', {}).get('count', 1)
        if vm_count > 5:
            optimizations.append("Consider implementing image caching for faster deployment")
        
        # Check for compression
        for image in selected_images:
            if image.get('size_gb', 0) > 10:
                optimizations.append(f"Consider compressing {image['name']} to reduce storage footprint")
        
        return optimizations
    
    async def _validate_images(self, selected_images: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validate selected images.
        
        Args:
            selected_images: Selected image configurations
            
        Returns:
            Validation results
        """
        validation = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "image_details": []
        }
        
        for image_config in selected_images:
            image_name = image_config['name']
            
            # Check if image exists in available images
            if image_name in self.available_images:
                image = self.available_images[image_name]
                
                # Check image status
                if getattr(image, 'status', '').lower() != 'active':
                    validation["warnings"].append(f"Image {image_name} is not active")
                
                # Check image size
                size_gb = self._bytes_to_gb(image.size)
                if size_gb > 20:
                    validation["warnings"].append(f"Image {image_name} is large ({size_gb}GB)")
                
                validation["image_details"].append({
                    "name": image.name,
                    "status": getattr(image, 'status', 'unknown'),
                    "size_gb": size_gb,
                    "architecture": getattr(image, 'architecture', 'unknown'),
                    "checksum": getattr(image, 'checksum', 'unknown')
                })
            else:
                validation["errors"].append(f"Image {image_name} not found in available images")
                validation["valid"] = False
        
        return validation
    
    async def validate_resources(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate image resource specifications.
        
        Args:
            resources: Resource specifications to validate
            
        Returns:
            Validation results
        """
        errors = []
        warnings = []
        
        # Check image configurations
        for image in resources.get('selected_images', []):
            if not image.get('name'):
                errors.append("Image name is required")
            
            if image.get('size_gb', 0) <= 0:
                errors.append(f"Invalid image size for {image['name']}")
        
        # Check for duplicate images
        image_names = [img['name'] for img in resources.get('selected_images', [])]
        if len(image_names) != len(set(image_names)):
            warnings.append("Duplicate images detected - consider using same image for multiple VMs")
        
        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings
        }
    
    async def get_available_resources(self) -> Dict[str, Any]:
        """
        Get available image resources.
        
        Returns:
            Available image resources information
        """
        try:
            # Get image statistics
            images = await asyncio.to_thread(
                list, self.openstack_conn.image.images()
            )
            
            # Categorize images by type
            image_types = {}
            total_size = 0
            
            for image in images:
                os_type = self._detect_os_type(image)
                if os_type not in image_types:
                    image_types[os_type] = 0
                image_types[os_type] += 1
                
                total_size += self._bytes_to_gb(image.size)
            
            return {
                "total_images": len(images),
                "image_types": image_types,
                "total_storage_gb": round(total_size, 2),
                "available_images": list(self.available_images.keys()),
                "image_formats": list(set(getattr(img, 'disk_format', 'unknown') for img in images)),
                "container_formats": list(set(getattr(img, 'container_format', 'unknown') for img in images))
            }
            
        except Exception as e:
            logger.error(f"Failed to get available image resources: {e}")
            return {}
    
    async def check_quota(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """
        Check image quota.
        
        Args:
            resources: Resource requirements
            
        Returns:
            Quota check results
        """
        try:
            # Get image quotas
            quotas = await asyncio.to_thread(
                self.openstack_conn.get_image_quotas,
                self.openstack_conn.current_project_id
            )
            
            # Check specific quotas
            checks = {}
            
            # Image quota
            image_limit = quotas.get('images', 100)
            image_used = quotas.get('images_used', 0)
            image_needed = resources.get('images', 0)
            
            checks['images'] = {
                'limit': image_limit,
                'used': image_used,
                'needed': image_needed,
                'available': image_limit - image_used,
                'within_quota': (image_used + image_needed) <= image_limit
            }
            
            # Storage quota (if available)
            storage_limit = quotas.get('gigabytes', 1000)  # GB
            storage_used = quotas.get('gigabytes_used', 0)
            storage_needed = resources.get('storage_gb', 0)
            
            checks['storage'] = {
                'limit': storage_limit,
                'used': storage_used,
                'needed': storage_needed,
                'available': storage_limit - storage_used,
                'within_quota': (storage_used + storage_needed) <= storage_limit
            }
            
            # Overall quota status
            within_quota = all(check['within_quota'] for check in checks.values())
            
            return {
                "within_quota": within_quota,
                "quota_details": checks,
                "quota_summary": {
                    "total_images": image_limit,
                    "used_images": image_used,
                    "available_images": image_limit - image_used,
                    "total_storage_gb": storage_limit,
                    "used_storage_gb": storage_used,
                    "available_storage_gb": storage_limit - storage_used
                }
            }
            
        except Exception as e:
            logger.error(f"Image quota check failed: {e}")
            return {
                "within_quota": False,
                "error": str(e)
            }