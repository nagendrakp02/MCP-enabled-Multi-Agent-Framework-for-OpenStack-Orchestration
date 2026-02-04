"""
Model Context Protocol (MCP) Implementation

This module implements the shared context mechanism that enables
communication and coordination between specialized agents and the orchestrator.
"""

import json
import time
import asyncio
from typing import Dict, Any, Optional, List, Union
from dataclasses import dataclass, asdict
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


@dataclass
class ContextEntry:
    """Represents a single entry in the MCP context."""
    key: str
    value: Any
    timestamp: float
    source: str
    ttl: Optional[float] = None  # Time to live in seconds


class MCPContext:
    """
    Model Context Protocol (MCP) Context Manager
    
    Provides a shared, persistent context for inter-agent communication
    and coordinated decision-making.
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize MCP context.
        
        Args:
            config: MCP configuration dictionary
        """
        self.config = config
        self.max_context_size = config.get('max_context_size', 1000)
        self.ttl_seconds = config.get('ttl_seconds', 3600)
        self.persistence_enabled = config.get('persistence_enabled', True)
        self.persistence_path = Path(config.get('persistence_path', './data/mcp_context.json'))
        
        # Ensure persistence directory exists
        self.persistence_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Context storage
        self._context: Dict[str, ContextEntry] = {}
        self._lock = asyncio.Lock()
        
        # Load existing context if persistence is enabled
        if self.persistence_enabled:
            # Note: This will be called explicitly in initialize() method
            pass
    
    async def set(self, key: str, value: Any, source: str, ttl: Optional[float] = None) -> None:
        """
        Set a value in the MCP context.
        
        Args:
            key: The context key
            value: The value to store
            source: The source component (agent name)
            ttl: Optional time to live in seconds
        """
        async with self._lock:
            # Clean up expired entries
            await self._cleanup_expired()
            
            # Check context size limit
            if len(self._context) >= self.max_context_size:
                # Remove oldest entries
                oldest_key = min(self._context.keys(), key=lambda k: self._context[k].timestamp)
                del self._context[oldest_key]
                logger.debug(f"Removed oldest context entry: {oldest_key}")
            
            # Create new context entry
            entry = ContextEntry(
                key=key,
                value=value,
                timestamp=time.time(),
                source=source,
                ttl=ttl or self.ttl_seconds
            )
            
            self._context[key] = entry
            logger.debug(f"Set context entry: {key} = {value} (source: {source})")
            
            # Persist context
            if self.persistence_enabled:
                await self._save_context()
    
    async def get(self, key: str, default: Any = None) -> Any:
        """
        Get a value from the MCP context.
        
        Args:
            key: The context key
            default: Default value if key not found
            
        Returns:
            The stored value or default
        """
        async with self._lock:
            await self._cleanup_expired()
            
            entry = self._context.get(key)
            if entry:
                return entry.value
            return default
    
    async def get_all(self) -> Dict[str, Any]:
        """
        Get all non-expired context entries.
        
        Returns:
            Dictionary of all context entries
        """
        async with self._lock:
            await self._cleanup_expired()
            
            return {key: entry.value for key, entry in self._context.items()}
    
    async def get_by_source(self, source: str) -> Dict[str, Any]:
        """
        Get all context entries from a specific source.
        
        Args:
            source: The source component name
            
        Returns:
            Dictionary of context entries from the source
        """
        async with self._lock:
            await self._cleanup_expired()
            
            return {
                key: entry.value 
                for key, entry in self._context.items() 
                if entry.source == source
            }
    
    async def update(self, key: str, value: Any) -> bool:
        """
        Update an existing context entry.
        
        Args:
            key: The context key
            value: The new value
            
        Returns:
            True if updated, False if key not found
        """
        async with self._lock:
            if key in self._context:
                self._context[key].value = value
                self._context[key].timestamp = time.time()
                
                if self.persistence_enabled:
                    await self._save_context()
                
                logger.debug(f"Updated context entry: {key} = {value}")
                return True
            return False
    
    async def delete(self, key: str) -> bool:
        """
        Delete a context entry.
        
        Args:
            key: The context key
            
        Returns:
            True if deleted, False if key not found
        """
        async with self._lock:
            if key in self._context:
                del self._context[key]
                
                if self.persistence_enabled:
                    await self._save_context()
                
                logger.debug(f"Deleted context entry: {key}")
                return True
            return False
    
    async def clear(self) -> None:
        """Clear all context entries."""
        async with self._lock:
            self._context.clear()
            
            if self.persistence_enabled:
                await self._save_context()
            
            logger.debug("Cleared all context entries")
    
    async def _cleanup_expired(self) -> None:
        """Remove expired context entries."""
        current_time = time.time()
        expired_keys = [
            key for key, entry in self._context.items()
            if entry.ttl and (current_time - entry.timestamp) > entry.ttl
        ]
        
        for key in expired_keys:
            del self._context[key]
            logger.debug(f"Removed expired context entry: {key}")
    
    async def _save_context(self) -> None:
        """Save context to persistent storage."""
        try:
            context_data = {
                'context': {key: asdict(entry) for key, entry in self._context.items()},
                'timestamp': time.time()
            }
            
            with open(self.persistence_path, 'w') as f:
                json.dump(context_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save context: {e}")
    
    async def _load_context(self) -> None:
        """Load context from persistent storage."""
        try:
            if self.persistence_path.exists():
                with open(self.persistence_path, 'r') as f:
                    context_data = json.load(f)
                
                # Reconstruct context entries
                self._context = {}
                for key, entry_data in context_data.get('context', {}).items():
                    self._context[key] = ContextEntry(**entry_data)
                
                logger.info(f"Loaded {len(self._context)} context entries from persistent storage")
            else:
                logger.info("No existing context file found, starting with empty context")
                
        except Exception as e:
            logger.error(f"Failed to load context: {e}")
            self._context = {}
    
    async def get_metrics(self) -> Dict[str, Any]:
        """Get context metrics for monitoring."""
        async with self._lock:
            await self._cleanup_expired()
            
            return {
                'total_entries': len(self._context),
                'sources': list(set(entry.source for entry in self._context.values())),
                'oldest_entry': min(
                    (entry.timestamp for entry in self._context.values()), 
                    default=None
                ),
                'newest_entry': max(
                    (entry.timestamp for entry in self._context.values()), 
                    default=None
                )
            }
    
    async def merge(self, other_context: Dict[str, Any], source: str) -> None:
        """
        Merge another context dictionary into this one.
        
        Args:
            other_context: Dictionary of key-value pairs to merge
            source: Source of the merged context
        """
        async with self._lock:
            for key, value in other_context.items():
                await self.set(key, value, source)
    
    async def initialize(self) -> None:
        """
        Initialize MCP context (async method).
        """
        # Load existing context if persistence is enabled
        if self.persistence_enabled:
            await self._load_context()
    
    async def subscribe(self, callback) -> None:
        """
        Subscribe to context changes (basic implementation).
        
        Args:
            callback: Function to call on context changes
        """
        # This is a basic implementation
        # In a production system, you might want to use a proper pub/sub system
        pass
