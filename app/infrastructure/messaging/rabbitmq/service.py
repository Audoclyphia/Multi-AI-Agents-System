"""
RabbitMQ Messaging Service

Unified service for handling RabbitMQ communication with protobuf serialization.

Queue Architecture:
    audoc_indexing    ->  Indexing Pipeline (this service listens here)
    audoc_generation  <-  Forwards to Multi-Agents service after indexing
"""

import pika
import logging
import threading
import time
from typing import Callable, Optional, Dict, Any, List
from dataclasses import dataclass
from datetime import datetime, timezone
from contextlib import contextmanager
import json

from google.protobuf.message import DecodeError

from ..protobuf.generated import documentation_service_pb2 as pb
from ..protobuf.mapper import ProtobufMapper
from ....core.config import get_settings
from ....schemas.entities.task import DocumentationTask
from ....schemas.enums.task_type import TaskStatus

from src.schemas.entities.indexing_result import IndexingResult


logger = logging.getLogger(__name__)


@dataclass
class MessageContext:
    """Context for a received message."""
    delivery_tag: int
    correlation_id: Optional[str]
    reply_to: Optional[str]
    retry_count: int
    timestamp: datetime


class RabbitMQService:
    """
    Unified RabbitMQ service for the AI documentation generation system.
    
    Responsibilities:
    - Connect to RabbitMQ with automatic reconnection
    - Consume tasks from `audoc_generation` queue
    - Publish results to `audoc_results` queue
    - Handle dead letters for failed messages
    - Serialize/deserialize protobuf messages
    """
    
    def __init__(self):
        self.settings = get_settings().rabbitmq
        self.connection: Optional[pika.BlockingConnection] = None
        self.channel: Optional[pika.adapters.blocking_connection.BlockingChannel] = None
        self.mapper = ProtobufMapper()
        self._is_consuming = False
        self._lock = threading.Lock()
    
    # ==================== Connection Management ====================
    
    def connect(self) -> None:
        """Establish connection to RabbitMQ with queue setup."""
        with self._lock:
            if self.connection and self.connection.is_open:
                return
            
            try:
                params = pika.URLParameters(self.settings.url)
                params.heartbeat = 600
                params.blocked_connection_timeout = 300
                
                self.connection = pika.BlockingConnection(params)
                self.channel = self.connection.channel()
                
                # Declare queues (durable for persistence)
                self._declare_queues()
                
                # Set QoS for fair dispatch
                self.channel.basic_qos(prefetch_count=self.settings.prefetch_count)
                
                logger.info("✅ Connected to RabbitMQ")
                logger.info(f"   📥 Listening on: {self.settings.input_queue}")
                logger.info(f"   📤 Publishing to: {self.settings.output_queue}")
                
            except pika.exceptions.AMQPConnectionError as e:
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
            # Ensure the input queue exists (where we listen for tasks)
            self.channel.queue_declare(
                queue=self.settings.input_queue,
                durable=True,
                passive=False  # Create if doesn't exist, but don't fail if it does
            )
            logger.info(f"   ✅ Queue ready: {self.settings.input_queue}")
        except Exception as e:
            logger.warning(f"   ⚠️ Input queue issue (may already exist): {e}")
        
        try:
            # Ensure output queue exists (where we publish to Multi-Agents)
            self.channel.queue_declare(
                queue=self.settings.output_queue,
                durable=True,
                passive=False
            )
            logger.info(f"   ✅ Queue ready: {self.settings.output_queue}")
        except Exception as e:
            logger.warning(f"   ⚠️ Output queue issue (may already exist): {e}")
    
    def disconnect(self) -> None:
        """Gracefully close the connection."""
        with self._lock:
            self._is_consuming = False
            
            if self.channel and self.channel.is_open:
                try:
                    self.channel.close()
                except Exception as e:
                    logger.warning(f"Error closing channel: {e}")
            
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
        if not self.channel or self.channel.is_closed:
            self.channel = self.connection.channel()
            self._declare_queues()
            self.channel.basic_qos(prefetch_count=self.settings.prefetch_count)
    
    # ==================== Message Parsing ====================
    
    def _parse_task_wrapper(self, body: bytes) -> pb.TaskWrapper:
        """Parse raw bytes into TaskWrapper protobuf."""
        wrapper = pb.TaskWrapper()
        wrapper.ParseFromString(body)
        return wrapper
    
    def _task_from_protobuf(self, wrapper: pb.TaskWrapper) -> DocumentationTask:
        """Convert TaskWrapper to domain DocumentationTask."""
        return self.mapper.task_from_wrapper(wrapper)
    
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
            self._ensure_connected()
            
            self.channel.basic_publish(
                exchange='',
                routing_key=self.settings.output_queue,
                body=result.SerializeToString(),
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent
                    content_type='application/x-protobuf',
                    correlation_id=correlation_id,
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
        indexing_result: IndexingResult = None,
        pull_request_url: str = None,
        errors: List[Dict[str, Any]] = None
    ) -> bool:
        """
        Convenience method to publish a task result.
        
        Builds the protobuf result and publishes it.
        """
        result = self.mapper.create_task_result(
            task=task,
            status=status,
            commit_sha=commit_sha,
            commit_message=commit_messages,
            indexing_result=indexing_result,
            pull_request_url=pull_request_url
        )
        return self.publish_result(result, correlation_id=task.metadata.correlation_id)
    
    def publish_to_generation(self, wrapper: pb.TaskWrapper) -> bool:
        """
        Forward the enriched TaskWrapper to the generation queue.
        
        Args:
            wrapper: The TaskWrapper protobuf (possibly enriched with indexed data)
            
        Returns:
            True if published successfully
        """
        try:
            self._ensure_connected()
            
            # Serialize the TaskWrapper (NOT TaskResult!)
            self.channel.basic_publish(
                exchange='',
                routing_key=self.settings.output_queue,  # Publish to Multi-Agents service
                body=wrapper.SerializeToString(),
                properties=pika.BasicProperties(
                    delivery_mode=2,  # Persistent
                    content_type='application/x-protobuf',
                    headers={
                        'proto-schema': 'documentation.TaskWrapper',
                        'x-retry-count': wrapper.retry_count,
                    }
                )
            )
            
            # Get task_id for logging
            task_field = wrapper.WhichOneof('task')
            if task_field == 'initialize_task':
                task_id = wrapper.initialize_task.metadata.task_id
            elif task_field == 'update_task':
                task_id = wrapper.update_task.metadata.task_id
            else:
                task_id = "unknown"
            
            logger.info(f"📤 Forwarded task {task_id} to generation queue")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to forward task to generation: {e}")
            return False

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
                task_field = wrapper.WhichOneof('task')
                if task_field == 'initialize_task':
                    task_id = wrapper.initialize_task.metadata.task_id
                elif task_field == 'update_task':
                    task_id = wrapper.update_task.metadata.task_id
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
        """
        Start consuming messages from the generation queue.
        
        Args:
            handler: Async or sync function that processes a DocumentationTask
                     and returns a result dict or None
        
        The handler should return a dict with:
            - status: TaskStatus
            - generated_files: list of dicts with path, content
            - errors: list of error dicts (optional)
            - warnings: list of warning strings (optional)
            - stats: dict with processing stats (optional)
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
                
                self.channel.basic_consume(
                    queue=self.settings.input_queue,
                    on_message_callback=on_message,
                    auto_ack=False
                )
                
                self.channel.start_consuming()
                
            except KeyboardInterrupt:
                logger.info("🛑 Received interrupt, stopping consumer...")
                self._is_consuming = False
                break
                
            except pika.exceptions.AMQPConnectionError as e:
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
        
        try:
            # Parse the protobuf message
            wrapper = self._parse_task_wrapper(body)
            task = self._task_from_protobuf(wrapper)
            retry_count = wrapper.retry_count
            
            repo_name = task.repository.full_name if getattr(task, 'repository', None) else "unknown"
            logger.info(f"⚡ Received task: {task.task_id} (type: {task.metadata.task_type.value})")
            logger.info(f"   Repository: {repo_name}")
            
            # Execute the handler (indexing/enrichment logic)
            result = handler(task)
            try:
                pretty = json.dumps(result, default=lambda o: o.name if hasattr(o, "name") else str(o), indent=2)
            except Exception:
                pretty = str(result)
            
            indexing_result: IndexingResult = result.get('result')
            
            if result and result.get('status') == TaskStatus.COMPLETED:
                self.publish_task_result(
                    task=task,
                    status=TaskStatus.COMPLETED,
                    commit_messages=task.commit_message,
                    indexing_result=indexing_result
                )

                self.publish_to_generation(wrapper)
            # Acknowledge the message
            channel.basic_ack(delivery_tag=method.delivery_tag)
            logger.info(f"✅ Task {task.task_id} completed")
            
        except DecodeError as e:
            logger.error(f"❌ Failed to parse protobuf message: {e}")
            self._log_failed_message(body, f"Protobuf decode error: {e}", properties)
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
                    }]
                )
            else:
                self._log_failed_message(body, f"Processing error: {e}", properties)
            
            # Acknowledge to prevent requeue loops
            # In production, you might want to implement retry logic
            channel.basic_ack(delivery_tag=method.delivery_tag)
    
    def stop_consuming(self) -> None:
        """Stop the consumer gracefully."""
        self._is_consuming = False
        if self.channel and self.channel.is_open:
            try:
                self.channel.stop_consuming()
            except Exception as e:
                logger.warning(f"Error stopping consumer: {e}")


# ==================== Singleton Instance ====================

mq_service = RabbitMQService()


# ==================== Convenience Functions ====================

def get_mq_service() -> RabbitMQService:
    """Get the singleton MQ service instance."""
    return mq_service
