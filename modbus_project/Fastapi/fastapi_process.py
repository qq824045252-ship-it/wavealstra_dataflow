"""
FastAPI Process Module - Child process entry point for running FastAPI server.

This module runs FastAPI in a separate process, communicating with the GUI via
multiprocessing.Queue (replaced Pipe to prevent deadlock under high log volume).
It handles:
- Asyncio event loop management
- Uvicorn server lifecycle
- IPC message handling
- Structured logging via Queue (non-blocking put_nowait)
- Graceful shutdown

IPC Protocol (via multiprocessing.Queue):
    Child -> GUI: {"type": "log", "level": "info|warning|error", "message": "...", "timestamp": "..."}
    Child -> GUI: {"type": "status", "state": "starting|running|stopping|stopped|error", "port": ...}
    Child -> GUI: {"type": "error", "message": "..."}

    GUI -> Child (via separate cmd_queue):
    {"cmd": "start", "config": {"host": "...", "port": ...}}
    {"cmd": "stop"}
    {"cmd": "status"}
"""

import asyncio
import importlib
import logging
import multiprocessing
from queue import Empty, Full
import sys
import traceback
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from uvicorn import Config, Server


class QueueLogHandler(logging.Handler):
    """
    Custom logging handler that sends log records through a multiprocessing Queue.

    Uses put_nowait() to avoid blocking the child process. If the queue is full
    (under extreme log volume), messages are silently dropped to preserve service
    availability over log completeness.
    """

    def __init__(self, msg_queue: multiprocessing.Queue, level: int = logging.INFO):
        super().__init__(level)
        self.msg_queue = msg_queue
        self.formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    def emit(self, record: logging.LogRecord) -> None:
        """Send log record through the queue (non-blocking)."""
        try:
            message = self.format(record)

            if record.levelno >= logging.ERROR:
                level = "error"
            elif record.levelno >= logging.WARNING:
                level = "warning"
            else:
                level = "info"

            log_msg = {
                "type": "log",
                "level": level,
                "message": message,
                "timestamp": datetime.now().isoformat(),
            }

            self.msg_queue.put_nowait(log_msg)
        except Full:
            pass  # Silently drop: service availability > log completeness
        except Exception:
            self.handleError(record)


class FastAPIProcess:
    """
    Manages FastAPI server lifecycle in a child process.

    This class handles:
    - IPC communication with the GUI process
    - Asyncio event loop setup and management
    - Uvicorn server integration
    - Graceful shutdown handling
    - Log forwarding to GUI
    """

    STARTUP_TIMEOUT_SECONDS = 30.0

    def __init__(self, msg_queue: multiprocessing.Queue, cmd_queue: multiprocessing.Queue):
        self.msg_queue = msg_queue
        self.cmd_queue = cmd_queue
        self.server: Optional[Server] = None
        self.config: Optional[Config] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.shutdown_event: Optional[asyncio.Event] = None
        self.is_running = False
        self.host = "0.0.0.0"
        self.port = 8000
        self.state = "stopped"
        self._server_task: Optional[asyncio.Task] = None
        self._stop_requested = False
        self._app_module = "run_fastapi"
        self._app_attr = "app"

    def send_status(self, state: str, port: Optional[int] = None, message: Optional[str] = None) -> None:
        """Send a status update to the GUI via Queue."""
        try:
            status_msg: Dict[str, Any] = {
                "type": "status",
                "state": state,
                "timestamp": datetime.now().isoformat(),
            }
            if port is not None:
                status_msg["port"] = port
            if message is not None:
                status_msg["message"] = message

            self.msg_queue.put_nowait(status_msg)
        except Full:
            print(f"Warning: msg_queue full, dropping status: {state}", file=sys.stderr)
        except Exception as exc:
            print(f"Failed to send status: {exc}", file=sys.stderr)

    def send_error(self, message: str) -> None:
        """Send an error message to the GUI via Queue."""
        try:
            error_msg = {
                "type": "error",
                "message": message,
                "timestamp": datetime.now().isoformat(),
            }
            self.msg_queue.put_nowait(error_msg)
        except Full:
            print(f"Warning: msg_queue full, dropping error: {message}", file=sys.stderr)
        except Exception as exc:
            print(f"Failed to send error: {exc}", file=sys.stderr)

    def get_current_state(self) -> str:
        """Return the externally visible server state."""
        if self.state == "running" and self.is_running:
            return "running"
        if self.state in {"starting", "stopping", "error"}:
            return self.state
        return "stopped"

    def setup_logging(self) -> None:
        """Configure logging to forward records through the Queue."""
        queue_handler = QueueLogHandler(self.msg_queue, level=logging.INFO)

        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)

        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)

        root_logger.addHandler(queue_handler)

        stderr_handler = logging.StreamHandler(sys.stderr)
        stderr_handler.setLevel(logging.WARNING)
        root_logger.addHandler(stderr_handler)

    async def handle_ipc_messages(self) -> None:
        """Poll the cmd_queue for incoming messages without blocking the event loop."""
        while self.shutdown_event and not self.shutdown_event.is_set():
            try:
                message = self.cmd_queue.get_nowait()
                await self.process_message(message)
            except Empty:
                pass  # No command pending
            except EOFError:
                logging.info("IPC cmd_queue closed, initiating shutdown")
                if self.shutdown_event:
                    self.shutdown_event.set()
                break
            except Exception as exc:
                logging.error(f"Error handling IPC message: {exc}")

            await asyncio.sleep(0.05)

    def _build_port_error_message(self, host: str, port: int, exc: BaseException) -> str:
        return f"Port {port} is already in use on {host}: {exc}"

    async def process_message(self, message: Dict[str, Any]) -> None:
        """Process an IPC message from the GUI."""
        cmd = message.get("cmd")

        if cmd == "start":
            await self.start_server(message.get("config", {}))
        elif cmd == "stop":
            await self.stop_server()
        elif cmd == "status":
            state = self.get_current_state()
            self.send_status(
                state,
                port=self.port if state in {"starting", "running", "stopping"} else None,
            )
        else:
            logging.warning(f"Unknown command: {cmd}")

    async def start_server(self, config: Dict[str, Any]) -> None:
        """Start the Uvicorn server in the background so IPC stays responsive."""
        if self._server_task and not self._server_task.done():
            logging.warning(f"Server is already {self.get_current_state()}")
            self.send_status(self.get_current_state(), port=self.port)
            return

        self._stop_requested = False
        self.host = config.get("host", "0.0.0.0")
        self.port = config.get("port", 8000)
        self._app_module = config.get("app_module", "run_fastapi")
        self._app_attr = config.get("app_attr", "app")
        self.state = "starting"

        logging.info(f"Starting FastAPI server on {self.host}:{self.port}")
        self.send_status("starting", port=self.port)

        self._server_task = asyncio.create_task(self._run_server())

    async def _wait_for_server_startup(self, serve_task: asyncio.Task, timeout: float = 10.0) -> bool:
        """Wait until Uvicorn reports startup completion or exits."""
        if not self.loop:
            self.loop = asyncio.get_running_loop()

        deadline = self.loop.time() + timeout
        while self.loop.time() < deadline:
            if self.server and getattr(self.server, "started", False):
                return True
            if serve_task.done():
                return False
            await asyncio.sleep(0.05)

        return bool(self.server and getattr(self.server, "started", False))

    def _format_server_error(self, exc: BaseException) -> str:
        """Convert low-level server failures into GUI-friendly messages."""
        if isinstance(exc, SystemExit):
            return f"FastAPI server exited during startup with code {exc.code} (port {self.port} may be in use)"

        message = str(exc).strip()
        if isinstance(exc, OSError):
            return message or self._build_port_error_message(self.host, self.port, exc)
        return message or exc.__class__.__name__

    async def _run_server(self) -> None:
        """Run the full Uvicorn lifecycle in the background."""
        serve_task: Optional[asyncio.Task] = None
        server_started = False

        try:
            current_dir = Path(__file__).parent.resolve()
            current_dir_str = str(current_dir)
            if current_dir_str not in sys.path:
                sys.path.insert(0, current_dir_str)

            app_module = importlib.import_module(self._app_module)
            app = getattr(app_module, self._app_attr)

            self.config = Config(
                app=app,
                host=self.host,
                port=self.port,
                log_level="info",
                access_log=True,
                use_colors=False,
                loop="asyncio",
                timeout_graceful_shutdown=3,
            )
            self.server = Server(config=self.config)

            serve_task = asyncio.create_task(self.server.serve())
            server_started = await self._wait_for_server_startup(
                serve_task,
                timeout=self.STARTUP_TIMEOUT_SECONDS,
            )

            if not server_started:
                if serve_task.done():
                    await serve_task
                    if self._stop_requested:
                        self.state = "stopped"
                        self.send_status("stopped")
                        logging.info("Server stopped before startup completed")
                        return
                    raise RuntimeError("FastAPI server exited before startup completed")
                raise TimeoutError("Timed out while waiting for FastAPI to start")

            self.is_running = True
            self.state = "running"
            self.send_status("running", port=self.port)

            logging.info(f"FastAPI server started successfully on {self.host}:{self.port}")
            logging.info(f"  - Local:   http://127.0.0.1:{self.port}")
            logging.info(f"  - Network: http://{self.host}:{self.port}")
            logging.info(f"  - Docs:    http://127.0.0.1:{self.port}/docs")

            await serve_task

            self.is_running = False
            self.state = "stopped"
            self.send_status("stopped")
            logging.info("Server stopped")

        except asyncio.CancelledError:
            raise
        except BaseException as exc:
            self.is_running = False
            self.state = "error"
            prefix = "Server crashed" if server_started else "Failed to start server"
            error_msg = f"{prefix}: {self._format_server_error(exc)}"
            logging.error(error_msg)
            logging.error(traceback.format_exc())
            self.send_error(error_msg)
            self.send_status("error", message=error_msg)
        finally:
            if serve_task and not serve_task.done():
                serve_task.cancel()
                with suppress(asyncio.CancelledError, BaseException):
                    await serve_task

            self.is_running = False
            self.server = None
            self.config = None
            if self._server_task is asyncio.current_task():
                self._server_task = None

            if self.shutdown_event and not self.shutdown_event.is_set():
                self.shutdown_event.set()

    async def stop_server(self) -> None:
        """Stop the Uvicorn server gracefully."""
        task = self._server_task
        if not task:
            logging.info("Server is not running")
            self.state = "stopped"
            self.send_status("stopped")
            if self.shutdown_event and not self.shutdown_event.is_set():
                self.shutdown_event.set()
            return

        logging.info("Initiating graceful shutdown...")
        self._stop_requested = True
        self.state = "stopping"
        self.send_status("stopping", port=self.port)

        try:
            if self.server:
                self.server.should_exit = True
                if hasattr(self.server, "force_exit"):
                    self.server.force_exit = False

            await asyncio.wait_for(asyncio.shield(task), timeout=5.0)
        except asyncio.TimeoutError:
            logging.warning("Graceful shutdown timed out, cancelling server task")
            if self.server and hasattr(self.server, "force_exit"):
                self.server.force_exit = True
            if task and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError, BaseException):
                    await task
            self.state = "stopped"
            self.send_status("stopped")
            logging.info("Server stopped after forced cancellation")
        except Exception as exc:
            logging.error(f"Error during shutdown: {exc}")
        finally:
            self.is_running = False
            if self.shutdown_event and not self.shutdown_event.is_set():
                self.shutdown_event.set()

    async def run(self) -> None:
        """Set up logging, the event loop, and the IPC message pump."""
        try:
            self.setup_logging()
            logging.info("FastAPI process started")

            try:
                self.loop = asyncio.get_running_loop()
            except RuntimeError:
                self.loop = asyncio.new_event_loop()
                asyncio.set_event_loop(self.loop)

            self.shutdown_event = asyncio.Event()

            logging.info("Starting IPC message handler")
            await self.handle_ipc_messages()

        except Exception as exc:
            error_msg = f"Process error: {exc}"
            logging.error(error_msg)
            logging.error(traceback.format_exc())
            self.send_error(error_msg)
        finally:
            if self._server_task and not self._server_task.done():
                await self.stop_server()
            elif self._server_task:
                with suppress(asyncio.CancelledError, BaseException):
                    await self._server_task

            if self.msg_queue:
                try:
                    self.msg_queue.close()
                    self.msg_queue.join_thread()
                except Exception:
                    pass

            logging.info("FastAPI process exiting")


def fastapi_process_entry(msg_queue: multiprocessing.Queue, cmd_queue: multiprocessing.Queue) -> None:
    """
    Entry point for the FastAPI child process.

    This function is called when the child process starts. It creates
    a FastAPIProcess instance and runs the event loop.

    Args:
        msg_queue: Queue for sending messages (log/status/error) to the GUI
        cmd_queue: Queue for receiving commands from the GUI
    """
    try:
        process = FastAPIProcess(msg_queue, cmd_queue)
        asyncio.run(process.run())
    except KeyboardInterrupt:
        print("Process interrupted", file=sys.stderr)
    except Exception as exc:
        print(f"Process crashed: {exc}", file=sys.stderr)
        traceback.print_exc()
    finally:
        for q in (msg_queue, cmd_queue):
            try:
                q.close()
            except Exception:
                pass


if __name__ == "__main__":
    print("This module should be imported and started via multiprocessing.Process")
    sys.exit(1)
