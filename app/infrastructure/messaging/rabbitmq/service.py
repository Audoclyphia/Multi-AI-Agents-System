"""
RabbitMQ Messaging Service

Unified service for handling RabbitMQ communication with protobuf serialization.

Queue Architecture:
    audoc_generation  ->  Multi-Agent Service (this service listens here, inbound TaskWrapper)
    audoc_results     <-  Publishes results to GitHub Integration Service
"""

from __future__ import annotations

import logging
import threading
import time
import asyncio
import aio_pika
import os
from typing import Callable, Optional, Dict, Any, List

try:
    import pika
    AMQPConnectionError = pika.exceptions.AMQPConnectionError
except ModuleNotFoundError:  # pragma: no cover - depends on runtime environment
    pika = None

    class AMQPConnectionError(Exception):
        """Fallback AMQP connection error when pika is unavailable."""

from google.protobuf.message import DecodeError

from ..protobuf.generated import documentation_service_pb2 as pb
from ..protobuf.mapper import ProtobufMapper
from ....config.settings import get_settings
from ....domain.entities.task import DocumentationTask
from ....domain.enums.task_type import TaskStatus


logger = logging.getLogger(__name__)


class RabbitMQService:
    """
    RabbitMQ service for the Multi-Agent documentation generation system.
    
    Responsibilities:
    - Consume TaskWrapper messages from `audoc_generation` queue (from Indexing Pipeline)
    - Process documentation generation via agent orchestrator
    - Publish TaskResult messages to `audoc_results` queue (to GitHub Integration Service)
    - Handle retries and dead letter scenarios
    - Serialize/deserialize protobuf messages
    """
    
    def __init__(self):
        self.settings = get_settings().rabbitmq
        self.connection: Optional[pika.BlockingConnection] = None
        # Use separate channels for consuming and publishing to avoid blocking
        self.consume_channel: Optional[pika.adapters.blocking_connection.BlockingChannel] = None
        self.publish_channel: Optional[pika.adapters.blocking_connection.BlockingChannel] = None
        self.mapper = ProtobufMapper()
        self._is_consuming = False
        self._lock = threading.Lock()

    def _require_pika(self) -> None:
        """Ensure optional pika dependency is available before broker operations."""
        if pika is None:
            raise RuntimeError(
                "RabbitMQ support requires 'pika'. Install dependencies to enable messaging operations."
            )
    
    # ==================== Connection Management ====================
    
    def connect(self) -> None:
        """Establish connection to RabbitMQ with queue setup."""
        self._require_pika()
        with self._lock:
            if self.connection and self.connection.is_open:
                return
            
            try:
                params = pika.URLParameters(self.settings.url)
                params.heartbeat = 600
                params.blocked_connection_timeout = 300
                
                self.connection = pika.BlockingConnection(params)
                # Create separate consume and publish channels
                self.consume_channel = self.connection.channel()
                self.publish_channel = self.connection.channel()

                # Declare queues (durable for persistence) using consume channel
                self._declare_queues()

                # Set QoS for fair dispatch on consume channel
                self.consume_channel.basic_qos(prefetch_count=self.settings.prefetch_count)
                
                logger.info("✅ Connected to RabbitMQ")
                logger.info(f"   📥 Listening on: {self.settings.input_queue}")
                logger.info(f"   📤 Publishing to: {self.settings.output_queue}")
                
            except AMQPConnectionError as e:
                logger.error(f"❌ Failed to connect to RabbitMQ: {e}")
                raise
    
    def _declare_queues(self) -> None:
        """
        Declare queues if they don't exist.
        
        Note: We use passive=False but don't specify arguments that might
        conflict with existing queue settings. The queues are expected to
        be created by the Node.js backend or Indexing Pipeline.
        """
        try:
            # Ensure the input queue exists (audoc_generation - from Indexing Pipeline)
            self.consume_channel.queue_declare(
                queue=self.settings.input_queue,
                durable=True,
                passive=False
            )
            logger.info(f"   ✅ Queue ready: {self.settings.input_queue}")
        except Exception as e:
            logger.warning(f"   ⚠️ Input queue issue (may already exist): {e}")
        
        try:
            # Ensure output queue exists (audoc_results - to GitHub Integration Service)
            self.consume_channel.queue_declare(
                queue=self.settings.output_queue,
                durable=True,
                passive=False
            )
            logger.info(f"   ✅ Queue ready: {self.settings.output_queue}")
        except Exception as e:
            logger.warning(f"   ⚠️ Output queue issue (may already exist): {e}")

        try:
            # Ensure backend queue exists (audoc_backend - state updates to Platform Backend)
            backend_queue = getattr(self.settings, "backend_queue", "audoc_backend")
            self.consume_channel.queue_declare(
                queue=backend_queue,
                durable=True,
                passive=False
            )
            logger.info(f"   ✅ Queue ready: {backend_queue}")
        except Exception as e:
            logger.warning(f"   ⚠️ Backend queue issue (may already exist): {e}")
    
    def disconnect(self) -> None:
        """Gracefully close the connection."""
        with self._lock:
            self._is_consuming = False
            
            if self.consume_channel and self.consume_channel.is_open:
                try:
                    self.consume_channel.close()
                except Exception as e:
                    logger.warning(f"Error closing consume channel: {e}")
            if self.publish_channel and self.publish_channel.is_open:
                try:
                    self.publish_channel.close()
                except Exception as e:
                    logger.warning(f"Error closing publish channel: {e}")
            
            if self.connection and self.connection.is_open:
                try:
                    self.connection.close()
                except Exception as e:
                    logger.warning(f"Error closing connection: {e}")
            
            self.channel = None
            self.connection = None
            logger.info("🔌 Disconnected from RabbitMQ")
    
    def _ensure_connected(self) -> None:
        """Ensure we have a valid connection, reconnect if needed."""
        if not self.connection or self.connection.is_closed:
            self.connect()
        if not self.consume_channel or self.consume_channel.is_closed:
            self.consume_channel = self.connection.channel()
            self._declare_queues()
            self.consume_channel.basic_qos(prefetch_count=self.settings.prefetch_count)
        # Ensure a dedicated publish channel exists as well
        if not self.publish_channel or getattr(self.publish_channel, "is_closed", False):
            self.publish_channel = self.connection.channel()
    
    # ==================== Message Parsing ====================
    
    def _parse_task_wrapper(self, body: bytes) -> pb.TaskWrapper:
        """Parse raw bytes into TaskWrapper protobuf."""
        wrapper = pb.TaskWrapper()
        wrapper.ParseFromString(body)
        return wrapper
    
    def _task_from_protobuf(
        self,
        wrapper: pb.TaskWrapper,
        correlation_id: Optional[str] = None,
    ) -> DocumentationTask:
        """Convert inbound TaskWrapper to domain DocumentationTask."""
        return self.mapper.task_from_wrapper(wrapper, correlation_id=correlation_id)

    def _serialize_task_result(self, result: pb.TaskResult) -> bytes:
        """Serialize TaskResult and validate it round-trips through protobuf parsing."""
        payload = result.SerializeToString()

        # Guard against accidental schema/type mismatches before publishing.
        probe = pb.TaskResult()
        probe.ParseFromString(payload)

        return payload
    
    # ==================== Publishing ====================
    
    def publish_result(self, result: pb.TaskResult, correlation_id: str = None) -> bool:
        """
        Publish a TaskResult to the results queue.
        
        Args:
            result: Protobuf TaskResult message
            correlation_id: Optional correlation ID for message tracing
            
        Returns:
            True if published successfully, False otherwise
        """
        try:
            self._require_pika()
            self._ensure_connected()

            payload = self._serialize_task_result(result)
            effective_correlation_id = correlation_id or result.correlation_id or None
            
            # Publish over a dedicated publish channel to avoid interfering with consume QoS
            publish_chan = getattr(self, "publish_channel", None) or getattr(self, "channel", None)
            if publish_chan is None:
                raise RuntimeError("No publish channel available for RabbitMQ")

            publish_chan.basic_publish(
                exchange='',
                routing_key=self.settings.output_queue,
                body=payload,
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent
                    content_type='application/x-protobuf',
                    content_encoding='binary',
                    type='documentation.TaskResult',
                    headers={
                        'protobuf_message_type': 'documentation.TaskResult',
                        'protobuf_schema': 'documentation_service.proto',
                    },
                    correlation_id=effective_correlation_id,
                    timestamp=int(time.time()),
                )
            )
            
            logger.info(f"📤 Published result for task {result.task_id} (status: {pb.TaskResult.TaskStatus.Name(result.status)})")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to publish result: {e}")
            return False
    
    def publish_task_result(
        self,
        task: DocumentationTask,
        status: TaskStatus,
        commit_sha: List[str] = None,
        commit_messages: List[str] = None,
        generated_files: List[Dict[str, Any]] = None,
        pull_request_url: str = None,
        errors: List[Dict[str, Any]] = None,
        repo_id: str = None,
        project_id: str = None,
        original_task_wrapper: Optional[pb.TaskWrapper] = None,
    ) -> bool:
        """
        Publish task result to audoc_results queue for GitHub Integration Service.
        
        Args:
            task: The documentation task
            status: Task completion status
            commit_sha: List of commit SHAs
            commit_messages: List of commit messages
            generated_files: List of generated documentation files
            pull_request_url: URL of created PR
            errors: List of errors encountered
            repo_id: Repository ID from knowledge graph
            project_id: Project ID (optional)
        """
        result = self.mapper.create_task_result(
            task=task,
            status=status,
            commit_sha=commit_sha,
            commit_message=commit_messages,
            generated_files=generated_files,
            pull_request_url=pull_request_url,
            errors=errors,
            repo_id=repo_id,
            project_id=project_id,
            original_task=original_task_wrapper,
        )
        return self.publish_result(result, correlation_id=task.metadata.correlation_id)
    
    def publish_state_update(self, repo_id: str, state: pb.RepositoryStateUpdate.State) -> bool:
        """
        Publish a repository state update to the backend queue (audoc_backend).
        Used by the sync _handle_message path.
        """
        try:
            self._ensure_connected()

            update = pb.RepositoryStateUpdate()
            update.repo_id = repo_id
            update.state = state

            backend_queue = getattr(self.settings, "backend_queue", "audoc_backend")

            self.publish_channel.basic_publish(
                exchange='',
                routing_key=backend_queue,
                body=update.SerializeToString(),
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent
                    content_type='application/x-protobuf',
                    headers={
                        'x-message-type': 'documentation.RepositoryStateUpdate',
                    },
                ),
            )

            logger.info(f"📤 Published repository state update for repo {repo_id}: {pb.RepositoryStateUpdate.State.Name(state)}")
            return True

        except Exception as e:
            logger.error(f"❌ Failed to publish repository state update: {e}")
            return False

    async def _publish_state_update_async(
        self,
        exchange: aio_pika.Exchange,
        repo_id: str,
        state: pb.RepositoryStateUpdate.State,
    ) -> None:
        """
        Async version of publish_state_update. Uses the aio_pika exchange already
        open in start_consuming_async — no extra connection needed.
        Non-fatal: logs and swallows errors so a state-update failure never
        drops the main task result.
        """
        try:
            update = pb.RepositoryStateUpdate()
            update.repo_id = repo_id
            update.state = state

            backend_queue = getattr(self.settings, "backend_queue", "audoc_backend")

            await exchange.publish(
                aio_pika.Message(
                    body=update.SerializeToString(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    content_type='application/x-protobuf',
                    headers={
                        'x-message-type': 'documentation.RepositoryStateUpdate',
                    },
                ),
                routing_key=backend_queue,
            )

            logger.info(
                "📤 Published async repository state update for repo %s: %s",
                repo_id,
                pb.RepositoryStateUpdate.State.Name(state),
            )
        except Exception as e:
            logger.error("❌ Failed to publish async repository state update: %s", e)

    def _log_failed_message(
        self, 
        body: bytes, 
        reason: str,
        original_properties: pika.BasicProperties = None
    ) -> None:
        """Log a failed message for debugging (dead letter queue handled by RabbitMQ if configured)."""
        try:
            # Try to parse for better logging
            wrapper = pb.TaskWrapper()
            try:
                wrapper.ParseFromString(body)
                task_field = wrapper.WhichOneof("task")
                if task_field == "multi_agent_task":
                    task_id = wrapper.multi_agent_task.task_id or "unknown"
                elif task_field == "initialize_task":
                    task_id = wrapper.initialize_task.metadata.task_id or "unknown"
                elif task_field == "update_task":
                    task_id = wrapper.update_task.metadata.task_id or "unknown"
                elif task_field == "project_init_task":
                    task_id = wrapper.project_init_task.metadata.task_id or "unknown"
                else:
                    task_id = "unknown"
            except DecodeError:
                task_id = "unparseable"
            
            logger.error(f"💀 Message failed - Task: {task_id}, Reason: {reason}")
            
        except Exception as e:
            logger.error(f"❌ Failed to log failed message: {e}")
    
    # ==================== Consuming ====================
    
    def start_consuming(
        self, 
        handler: Callable[[DocumentationTask], Optional[Dict[str, Any]]]
    ) -> None:
        """Start consuming inbound TaskWrapper messages from the input queue.

        Args:
            handler: Function that processes a mapped DocumentationTask and
                returns a result dict with status/repo/project/generated files.
        """
        self._is_consuming = True
        retry_count = 0
        max_retry_delay = 60  # Max delay between reconnection attempts
        
        while self._is_consuming:
            try:
                self.connect()
                logger.info(f"📥 Waiting for tasks on {self.settings.input_queue}...")
                
                # Reset retry count on successful connection
                retry_count = 0
                
                # Define the callback
                def on_message(ch, method, properties, body):
                    self._handle_message(ch, method, properties, body, handler)

                self.consume_channel.basic_consume(
                    queue=self.settings.input_queue,
                    on_message_callback=on_message,
                    auto_ack=False
                )

                self.consume_channel.start_consuming()
                
            except KeyboardInterrupt:
                logger.info("🛑 Received interrupt, stopping consumer...")
                self._is_consuming = False
                break
                
            except AMQPConnectionError as e:
                retry_count += 1
                delay = min(self.settings.retry_delay_seconds * retry_count, max_retry_delay)
                logger.error(f"❌ Connection lost: {e}")
                logger.info(f"🔄 Reconnecting in {delay}s (attempt {retry_count})...")
                time.sleep(delay)
                
            except Exception as e:
                logger.error(f"❌ Unexpected error in consumer: {e}")
                time.sleep(self.settings.retry_delay_seconds)
        
        self.disconnect()
    
    def _handle_message(
        self,
        channel: pika.adapters.blocking_connection.BlockingChannel,
        method: pika.spec.Basic.Deliver,
        properties: pika.BasicProperties,
        body: bytes,
        handler: Callable
    ) -> None:
        """Handle a single message from the queue."""
        task = None
        wrapper = None
        acked = False
        
        try:
            # Parse the protobuf message
            wrapper = self._parse_task_wrapper(body)
            task = self._task_from_protobuf(
                wrapper,
                correlation_id=(properties.correlation_id if properties else None),
            )
            
            repo_name = task.repository.full_name if getattr(task, 'repository', None) else "unknown"
            logger.info(f"⚡ Received task: {task.task_id} (type: {task.metadata.task_type.value})")
            logger.info(f"   Repository: {repo_name}")
            
            # Execute the handler (documentation generation via orchestrator)
            result = handler(task)

            if result:
                # Extract result fields
                generated_files = result.get('generated_files', [])
                repo_id = result.get('repo_id')
                project_id = result.get('project_id')
                status = result.get('status', TaskStatus.FAILED)
                errors = result.get('errors')
                
                # Publish TaskResult to audoc_results queue
                self.publish_task_result(
                    task=task,
                    status=status,
                    commit_messages=task.commit_message,
                    generated_files=generated_files,
                    errors=errors,
                    repo_id=repo_id,
                    project_id=project_id,
                    original_task_wrapper=wrapper,
                )

                if status == TaskStatus.COMPLETED:
                    self.publish_state_update(repo_id=repo_id, state=pb.RepositoryStateUpdate.State.INDEXED)


                logger.info(
                    "✅ Task %s processed and result published (status=%s)",
                    task.task_id,
                    status,
                )
            
            # Acknowledge after successful processing
            channel.basic_ack(delivery_tag=method.delivery_tag)
            acked = True
            
        except DecodeError as e:
            logger.error(f"❌ Failed to parse protobuf message: {e}")
            self._log_failed_message(body, f"Protobuf decode error: {e}", properties)
            if not acked:
                channel.basic_ack(delivery_tag=method.delivery_tag)
            
        except Exception as e:
            logger.error(f"❌ Error processing task: {e}", exc_info=True)
            
            # Publish error result if we have the task
            if task:
                self.publish_task_result(
                    task=task,
                    status=TaskStatus.FAILED,
                    errors=[{
                        'code': 'PROCESSING_ERROR',
                        'message': str(e),
                    }],
                    original_task_wrapper=wrapper,
                )
            else:
                self._log_failed_message(body, f"Processing error: {e}", properties)
            
            # Acknowledge to prevent requeue loops
            if not acked:
                try:
                    channel.basic_ack(delivery_tag=method.delivery_tag)
                except Exception:
                    pass

    async def start_consuming_async(
        self, 
        handler: Callable
    ) -> None:
        if not hasattr(self, "_TASK_SEM"):
            self._TASK_SEM = asyncio.Semaphore(int(os.getenv("MAX_CONCURRENT_TASKS", "4")))

        self._is_consuming = True
        max_retry_delay = 60
        retry_count = 0
        
        while self._is_consuming:
            try:
                connection = await aio_pika.connect_robust(self.settings.url)
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=self.settings.prefetch_count)
                
                # Input queue
                queue = await channel.declare_queue(self.settings.input_queue, durable=True)

                # Output queue (audoc_results)
                await channel.declare_queue(self.settings.output_queue, durable=True)

                # Backend queue (audoc_backend - state updates to Platform Backend)
                backend_queue_name = getattr(self.settings, "backend_queue", "audoc_backend")
                await channel.declare_queue(backend_queue_name, durable=True)

                # Output exchange/routing key
                exchange = channel.default_exchange

                logger.info(f"📥 Waiting for tasks on {self.settings.input_queue} (async)...")
                retry_count = 0
                
                async with queue.iterator() as messages:
                    async for message in messages:
                        # process each message concurrently
                        asyncio.create_task(self._handle_message_async(message, handler, exchange))
                        
            except asyncio.CancelledError:
                logger.info("🛑 Consumer task cancelled")
                self._is_consuming = False
                break
            except Exception as e:
                retry_count += 1
                delay = min(self.settings.retry_delay_seconds * retry_count, max_retry_delay)
                logger.error(f"❌ Connection lost or error in async consumer: {e}")
                logger.info(f"🔄 Reconnecting in {delay}s (attempt {retry_count})...")
                await asyncio.sleep(delay)

    async def _handle_message_async(self, message: aio_pika.IncomingMessage, handler: Callable, exchange: aio_pika.Exchange):
        async with self._TASK_SEM:
            task = None
            wrapper = None
            try:
                wrapper = self._parse_task_wrapper(message.body)
                task = self._task_from_protobuf(
                    wrapper,
                    correlation_id=message.correlation_id,
                )
                
                repo_name = task.repository.full_name if getattr(task, 'repository', None) else "unknown"
                logger.info(f"⚡ Received task: {task.task_id} (type: {task.metadata.task_type.value})")
                
                result = await handler(task)
                
                if result:
                    generated_files = result.get('generated_files', [])
                    repo_id = result.get('repo_id')
                    project_id = result.get('project_id')
                    status = result.get('status', TaskStatus.FAILED)
                    errors = result.get('errors')
                    
                    task_result = self.mapper.create_task_result(
                        task=task,
                        status=status,
                        commit_sha=task.config.get("commit_sha") if task.config else None,
                        commit_message=task.commit_message,
                        generated_files=generated_files,
                        pull_request_url=None,
                        errors=errors,
                        repo_id=repo_id,
                        project_id=project_id,
                        original_task=wrapper,
                    )
                    payload = self._serialize_task_result(task_result)
                    effective_correlation_id = task.metadata.correlation_id or task_result.correlation_id or None
                    
                    await exchange.publish(
                        aio_pika.Message(
                            body=payload,
                            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                            content_type='application/x-protobuf',
                            content_encoding='binary',
                            headers={
                                'protobuf_message_type': 'documentation.TaskResult',
                                'protobuf_schema': 'documentation_service.proto',
                            },
                            correlation_id=effective_correlation_id,
                        ),
                        routing_key=self.settings.output_queue
                    )

                    if status == TaskStatus.COMPLETED:
                        await self._publish_state_update_async(exchange, repo_id, pb.RepositoryStateUpdate.State.INDEXED)
                    logger.info(f"✅ Task {task.task_id} processed and result published")
                
                # Acknowledge after successful processing
                await message.ack()
            except Exception as e:
                logger.error(f"❌ Error processing task asynchronously: {e}", exc_info=True)
                # If we encountered an error BEFORE acknowledging, nack it so it doesn't get lost
                try:
                    await message.nack(requeue=False)
                except Exception:
                    pass
                
                # Publish failure result so the system is notified of the failure
                if task:
                    try:
                        task_result = self.mapper.create_task_result(
                            task=task,
                            status=TaskStatus.FAILED,
                            commit_sha=task.config.get("commit_sha") if task.config else None,
                            commit_message=task.commit_message,
                            generated_files=[],
                            pull_request_url=None,
                            errors=[{'code': 'PROCESSING_ERROR', 'message': str(e)}],
                            repo_id=task.config.get("repo_id") or task.repository.full_name,
                            project_id=task.config.get("project_id"),
                            original_task=wrapper,
                        )
                        payload = self._serialize_task_result(task_result)
                        effective_correlation_id = task.metadata.correlation_id or task_result.correlation_id or None
                        await exchange.publish(
                            aio_pika.Message(
                                body=payload,
                                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                                content_type='application/x-protobuf',
                                content_encoding='binary',
                                headers={
                                    'protobuf_message_type': 'documentation.TaskResult',
                                    'protobuf_schema': 'documentation_service.proto',
                                },
                                correlation_id=effective_correlation_id,
                            ),
                            routing_key=self.settings.output_queue
                        )
                    except Exception as pub_ex:
                        logger.error("Failed to publish async task error: %s", pub_ex)
    
# ==================== Singleton Instance ====================

mq_service = RabbitMQService()


# ==================== Convenience Functions ====================

def get_mq_service() -> RabbitMQService:
    """Get the singleton MQ service instance."""
    return mq_service
