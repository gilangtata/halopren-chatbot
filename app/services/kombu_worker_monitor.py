"""
Kombu-based Celery Worker Monitoring Service

Provides reliable worker detection for database-backed Celery deployments.
Uses Kombu connection testing and database activity analysis to determine
worker status, overcoming the limitations of celery.control.inspect() with SQL brokers.

This service maintains the "minimal dependencies" philosophy by leveraging
existing Kombu installation (part of Celery) and current database setup.
"""

import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from kombu import Connection
from kombu.exceptions import ConnectionError as KombuConnectionError
from app.core.config import settings
from app.core.database import get_async_session

logger = logging.getLogger(__name__)


class KombuWorkerMonitor:
    """
    Monitor Celery workers using Kombu for database-backed brokers.

    This class provides reliable worker detection by combining:
    1. Direct Kombu connection testing
    2. Database activity analysis
    3. Queue state monitoring
    """

    def __init__(self, broker_url: Optional[str] = None):
        """
        Initialize the worker monitor.

        Args:
            broker_url: Celery broker URL (defaults to settings.celery_broker)
        """
        self.broker_url = broker_url or settings.celery_broker
        self.connection_timeout = 5.0
        self.activity_window_minutes = 5  # Check activity in last 5 minutes

    async def check_connectivity(self) -> bool:
        """
        Test connectivity to the Celery broker using Kombu.

        Returns:
            bool: True if broker is accessible, False otherwise
        """
        try:
            logger.debug("Testing Kombu broker connectivity")

            # Use Kombu to test connection
            conn = Connection(self.broker_url)

            # Test connection in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: conn.connect()
            )

            # Connection successful
            conn.release()
            logger.debug("Kombu broker connectivity test passed")
            return True

        except KombuConnectionError as e:
            logger.warning(f"Kombu broker connection failed: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error testing broker connectivity: {e}")
            return False

    async def check_database_activity(self) -> Dict[str, Any]:
        """
        Check recent worker activity through database queries.

        Looks for evidence of worker activity in:
        - celery_taskmeta (recent task executions)
        - kombu_message (message queue activity)
        - kombu_queue (queue definitions)

        Returns:
            Dict with activity statistics
        """
        try:
            async with get_async_session() as db:
                activity_stats = {
                    "recent_tasks": 0,
                    "recent_messages": 0,
                    "active_queues": 0,
                    "last_activity": None
                }

                # Check for recent task executions
                activity_threshold = datetime.utcnow() - timedelta(minutes=self.activity_window_minutes)

                # Query recent task completions
                task_query = text("""
                    SELECT COUNT(*) as count, MAX(date_done) as last_done
                    FROM celery_taskmeta
                    WHERE date_done > :threshold
                """)
                task_result = await db.execute(task_query, {"threshold": activity_threshold})
                task_row = task_result.first()

                if task_row:
                    activity_stats["recent_tasks"] = task_row.count or 0
                    if task_row.last_done:
                        activity_stats["last_activity"] = task_row.last_done.isoformat()

                # Query recent message activity
                message_query = text("""
                    SELECT COUNT(*) as count
                    FROM kombu_message
                    WHERE timestamp > :threshold
                """)
                message_result = await db.execute(message_query, {"threshold": activity_threshold})
                message_row = message_result.first()

                if message_row:
                    activity_stats["recent_messages"] = message_row.count or 0

                # Count active queues
                queue_query = text("""
                    SELECT COUNT(*) as count
                    FROM kombu_queue
                """)
                queue_result = await db.execute(queue_query)
                queue_row = queue_result.first()

                if queue_row:
                    activity_stats["active_queues"] = queue_row.count or 0

                logger.debug(f"Database activity stats: {activity_stats}")
                return activity_stats

        except Exception as e:
            logger.error(f"Database activity check failed: {e}")
            return {
                "recent_tasks": 0,
                "recent_messages": 0,
                "active_queues": 0,
                "last_activity": None,
                "error": str(e)
            }

    async def detect_running_processes(self) -> int:
        """
        Detect running Celery worker processes.

        Uses psutil to find processes matching the worker command pattern.
        This is a fallback method when database activity is minimal.

        Returns:
            int: Number of running worker processes
        """
        try:
            import psutil

            worker_count = 0
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    cmdline = proc.info['cmdline'] or []
                    if not cmdline:
                        continue

                    cmdline_str = ' '.join(cmdline)

                    # More specific filtering for actual Celery worker processes
                    if (len(cmdline) >= 4 and
                        'celery' in cmdline_str and
                        'worker' in cmdline_str and
                        'app.celery_app' in cmdline_str and
                        '--loglevel' in cmdline_str and
                        # Exclude the current process and shell processes
                        'python' in cmdline[0] and
                        not 'python -c' in cmdline_str and
                        not '/bin/bash' in cmdline_str):
                        worker_count += 1
                        logger.debug(f"Found worker process: PID {proc.info['pid']}")
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            logger.debug(f"Detected {worker_count} running worker processes")
            return worker_count

        except ImportError:
            logger.warning("psutil not available, skipping process detection")
            return 0
        except Exception as e:
            logger.error(f"Process detection failed: {e}")
            return 0

    async def get_worker_status(self) -> Dict[str, Any]:
        """
        Get comprehensive worker status using multiple detection methods.

        Combines connectivity testing, database activity analysis,
        and process detection for reliable worker status.

        Returns:
            Dict with complete worker status information
        """
        try:
            # Method 1: Test broker connectivity
            is_connected = await self.check_connectivity()

            # Method 2: Check database activity
            activity_stats = await self.check_database_activity()

            # Method 3: Detect running processes
            process_count = await self.detect_running_processes()

            # Determine worker status
            status = "disconnected"
            workers = 0
            active_tasks = 0

            if is_connected:
                status = "connected"

                # Count workers from processes (most reliable)
                workers = process_count

                # If no processes found but there's recent activity,
                # assume workers are active
                if workers == 0 and activity_stats.get("recent_tasks", 0) > 0:
                    workers = 1  # Assume at least one worker
                    logger.info("Inferred worker activity from database")

                # Estimate active tasks from recent activity
                active_tasks = activity_stats.get("recent_tasks", 0)

            # Prepare comprehensive status
            worker_status = {
                "status": status,
                "workers": workers,
                "active_tasks": active_tasks,
                "connectivity": {
                    "broker_connected": is_connected,
                    "connection_url": self.broker_url.split('@')[-1] if '@' in self.broker_url else "localhost"
                },
                "activity": activity_stats,
                "detection_methods": {
                    "kombu_connection": is_connected,
                    "database_activity": activity_stats.get("recent_tasks", 0) > 0,
                    "process_detection": process_count > 0
                }
            }

            logger.info(f"Worker status determined: {status}, {workers} workers, {active_tasks} active tasks")
            return worker_status

        except Exception as e:
            logger.error(f"Worker status check failed: {e}")
            return {
                "status": "error",
                "workers": 0,
                "active_tasks": 0,
                "error": str(e),
                "detection_methods": {}
            }


# Singleton instance for reuse
_worker_monitor: Optional[KombuWorkerMonitor] = None


def get_worker_monitor() -> KombuWorkerMonitor:
    """
    Get singleton instance of the worker monitor.

    Returns:
        KombuWorkerMonitor: Worker monitor instance
    """
    global _worker_monitor
    if _worker_monitor is None:
        _worker_monitor = KombuWorkerMonitor()
    return _worker_monitor


# Convenience functions for backward compatibility
async def check_celery_health() -> Dict[str, Any]:
    """
    Check Celery health using Kombu-based monitoring.

    This is a drop-in replacement for the failing check_celery_health()
    function in the health check module.

    Returns:
        Dict with Celery health status
    """
    monitor = get_worker_monitor()
    return await monitor.get_worker_status()