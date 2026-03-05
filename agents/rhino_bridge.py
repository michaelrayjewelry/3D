"""
Rhino Integration Bridge — Connects to Rhino 3D via RhinoMCP or Hops.

Supports:
- RhinoMCP: Direct socket communication with Rhino (port 9876)
- Hops: HTTP-based Grasshopper function server (port 9999)
- Rhino.Compute: Headless Grasshopper evaluation

Note: Peacock plugin is not available. All jewelry-specific geometry
(bezels, prongs, channels, pave) is built using native Rhino commands.
"""

import json
import logging
import socket
import time
from dataclasses import dataclass

import requests

logger = logging.getLogger("augm3nt")


@dataclass
class RhinoConnection:
    host: str = "127.0.0.1"
    rhino_port: int = 9876
    hops_port: int = 9999
    timeout: float = 30.0


class RhinoMCPBridge:
    """
    Communicate with Rhino via the RhinoMCP socket protocol.
    Sends RhinoScript commands and receives results.
    """

    def __init__(self, connection: RhinoConnection | None = None):
        self.conn = connection or RhinoConnection()
        self._socket: socket.socket | None = None

    def connect(self) -> bool:
        """Establish socket connection to Rhino."""
        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._socket.settimeout(self.conn.timeout)
            self._socket.connect((self.conn.host, self.conn.rhino_port))
            logger.info("Connected to Rhino at %s:%d", self.conn.host, self.conn.rhino_port)
            return True
        except (ConnectionRefusedError, socket.timeout) as e:
            logger.error("Failed to connect to Rhino: %s", e)
            self._socket = None
            return False

    def disconnect(self):
        if self._socket:
            self._socket.close()
            self._socket = None

    def send_command(self, command: str) -> dict:
        """Send a Rhino command string and return the response."""
        if not self._socket:
            raise ConnectionError("Not connected to Rhino. Call connect() first.")

        payload = json.dumps({"command": command}).encode("utf-8")
        try:
            self._socket.sendall(len(payload).to_bytes(4, "big") + payload)
            # Read response length
            length_bytes = self._socket.recv(4)
            if not length_bytes:
                return {"error": "Connection closed by Rhino"}
            length = int.from_bytes(length_bytes, "big")
            # Read response data
            data = b""
            while len(data) < length:
                chunk = self._socket.recv(min(4096, length - len(data)))
                if not chunk:
                    break
                data += chunk
            return json.loads(data.decode("utf-8"))
        except Exception as e:
            logger.error("Command failed: %s", e)
            return {"error": str(e)}

    def execute_script(self, script: str) -> dict:
        """Execute a full Python script in Rhino."""
        return self.send_command(f"_-RunPythonScript ({script})")

    def is_connected(self) -> bool:
        return self._socket is not None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.disconnect()


class HopsBridge:
    """
    Communicate with Grasshopper via the Hops HTTP protocol.
    Sends function calls and receives geometry results.
    """

    def __init__(self, connection: RhinoConnection | None = None):
        self.conn = connection or RhinoConnection()
        self.base_url = f"http://{self.conn.host}:{self.conn.hops_port}"

    def is_available(self) -> bool:
        """Check if the Hops server is running."""
        try:
            resp = requests.get(f"{self.base_url}/", timeout=5)
            return resp.status_code == 200
        except requests.ConnectionError:
            return False

    def call_function(self, endpoint: str, inputs: dict) -> dict:
        """Call a Hops function endpoint with inputs."""
        try:
            resp = requests.post(
                f"{self.base_url}/{endpoint}",
                json=inputs,
                timeout=self.conn.timeout,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error("Hops call failed: %s", e)
            return {"error": str(e)}

    def list_endpoints(self) -> list[str]:
        """List available Hops function endpoints."""
        try:
            resp = requests.get(f"{self.base_url}/endpoints", timeout=5)
            if resp.ok:
                return resp.json()
        except requests.RequestException:
            pass
        return []


class RhinoComputeBridge:
    """
    Communicate with Rhino.Compute for headless Grasshopper evaluation.
    """

    def __init__(self, url: str = "http://localhost:8081", api_key: str = ""):
        self.url = url.rstrip("/")
        self.api_key = api_key

    def is_available(self) -> bool:
        try:
            resp = requests.get(f"{self.url}/healthcheck", timeout=5)
            return resp.ok
        except requests.ConnectionError:
            return False

    def evaluate_definition(self, definition_path: str, inputs: dict) -> dict:
        """Evaluate a Grasshopper definition with inputs."""
        headers = {}
        if self.api_key:
            headers["RhinoComputeKey"] = self.api_key

        try:
            resp = requests.post(
                f"{self.url}/grasshopper",
                json={"definition": definition_path, "inputs": inputs},
                headers=headers,
                timeout=120,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            return {"error": str(e)}


def detect_available_integrations(connection: RhinoConnection | None = None) -> dict:
    """Detect which Rhino integrations are currently available."""
    conn = connection or RhinoConnection()
    results = {}

    # Check RhinoMCP
    bridge = RhinoMCPBridge(conn)
    results["rhinomcp"] = bridge.connect()
    bridge.disconnect()

    # Check Hops
    hops = HopsBridge(conn)
    results["hops"] = hops.is_available()

    # Check Rhino.Compute
    compute = RhinoComputeBridge()
    results["rhino_compute"] = compute.is_available()

    logger.info("Available integrations: %s",
                {k: v for k, v in results.items() if v})
    return results
