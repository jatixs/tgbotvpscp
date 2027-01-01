"""Private watchdog API. Never forward a caller-supplied path, filter or container."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import docker


def target(mode):
    if mode not in {"secure", "root"}:
        raise ValueError("Invalid installation mode")
    return f"tg-bot-{mode}"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            if self.path == "/state":
                state = self.server.engine.containers.get(self.server.target).attrs["State"]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({key: state[key] for key in ("Status", "StartedAt")}).encode())
            elif self.path == "/events":
                self.stream_events()
            else:
                self.send_error(404)
        except docker.errors.NotFound:
            self.send_error(404)
        except docker.errors.DockerException:
            self.send_error(503)

    def stream_events(self):
        filters = {"container": self.server.target, "event": ["die", "start", "restart"]}
        events = self.server.engine.events(filters=filters, decode=True)
        try:
            self.send_response(200)
            self.end_headers()
            for event in events:
                attrs = event.get("Actor", {}).get("Attributes", {})
                if attrs.get("name") != self.server.target:
                    continue
                item = {"Action": event["Action"], "exitCode": attrs.get("exitCode", "0")}
                self.wfile.write(json.dumps(item).encode() + b"\n")
        finally:
            events.close()

    def do_POST(self):
        if self.path != "/restart":
            self.send_error(404)
            return
        try:
            container = self.server.engine.containers.get(self.server.target)
            if container.status in {"dead", "exited"}:
                container.restart(timeout=10)
            self.send_response(204)
            self.end_headers()
        except docker.errors.DockerException:
            self.send_error(503)


if __name__ == "__main__":
    # Compose exposes no host port. Both attached networks are internal.
    with ThreadingHTTPServer(("0.0.0.0", 8765), Handler) as server:  # nosec B104
        server.target = target(os.environ["INSTALL_MODE"])
        server.engine = docker.from_env()
        server.serve_forever()
