from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import probe_nvidia_api as probe
import scan_nvidia_usage as scanner


class ScanAndProbeTests(unittest.TestCase):
    def fixture_repo(self) -> Path:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        target = Path(directory.name)
        source = ROOT / "tests" / "fixtures"
        for item in source.iterdir():
            if item.is_file():
                (target / item.name).write_text(item.read_text(encoding="utf-8"), encoding="utf-8")
        return target

    def test_detects_python_requests_typescript_fetch_axios_and_openai_sdk(self):
        report = scanner.scan(self.fixture_repo())
        types = {site["client_type"] for site in report["call_sites"]}
        self.assertTrue({"REQUESTS", "FETCH", "AXIOS", "OPENAI_SDK"}.issubset(types))

    def test_detects_proxy_rewrite_and_protects_internal_route(self):
        report = scanner.scan(self.fixture_repo())
        proxy = next(site for site in report["call_sites"] if site["file"] == "vite.config.ts")
        self.assertEqual(proxy["base_url"], "INTERNAL_PROXY:/api/nvidia")
        self.assertEqual(proxy["credential_source"], "PROXY_INJECTED:NVIDIA_API_KEY")

    def test_detects_yaml_models_and_documentation_code_drift(self):
        report = scanner.scan(self.fixture_repo())
        self.assertIn("acme/chat-current", {model["MODEL_ID"] for model in report["models"]})
        self.assertEqual(report["summary"]["DOCUMENTATION_CODE_DRIFT"], "YES")

    def test_detects_embedding_chat_confusion_duplicate_v1_and_qdrant_risk(self):
        report = scanner.scan(self.fixture_repo())
        self.assertTrue(report["findings"]["possible_endpoint_mismatch"])
        self.assertEqual(report["summary"]["EMBEDDING_DIMENSION_RISK"], "YES")
        self.assertIn(1024, report["findings"]["qdrant_dimensions_found"])

    def test_masks_key_and_rejects_unrecognized_prefix(self):
        self.assertEqual(probe.redact("Bearer nvapi-abcdefghijklmnopqrstuvwxyz"), "<redacted>")
        with patch.dict("os.environ", {"NVIDIA_API_KEY": "not-a-nvidia-key"}, clear=False):
            self.assertEqual(probe.key_state()["KEY_PREFIX_FORMAT"], "UNRECOGNIZED")

    def test_reports_secret_literal_location_without_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / "client.py").write_text('url = "https://integrate.api.nvidia.com/v1/models"\nkey = "nvapi-example-not-a-real-secret"\n', encoding="utf-8")
            report = scanner.scan(target)
        self.assertEqual(report["summary"]["SECRET_EXPOSURE_RISK"], "YES")
        self.assertEqual(report["findings"]["secret_literal_locations"], ["client.py"])

    def test_discovery_marks_missing_project_model_not_advertised(self):
        args = argparse.Namespace(no_network=False, timeout=1, model=["acme/missing"], config=None)
        result = {}
        with patch.dict("os.environ", {"NVIDIA_API_KEY": "nvapi-abcdefghijk"}, clear=False), patch.object(probe, "_request", return_value=(200, {}, b'{"data":[{"id":"acme/available"}]}')):
            probe.discovery(args, result)
        self.assertEqual(result["MODEL_DISCOVERY"], "PASS")
        self.assertEqual(result["PROJECT_MODELS_NOT_ADVERTISED"], ["acme/missing"])

    def test_models_network_failure_is_not_model_retirement(self):
        args = argparse.Namespace(no_network=False, timeout=1, model=None, config=None)
        result = {}
        with patch.dict("os.environ", {"NVIDIA_API_KEY": "nvapi-abcdefghijk"}, clear=False), patch.object(probe, "_request", side_effect=URLError("offline")):
            probe.discovery(args, result)
        self.assertEqual(result["ERROR_CLASS"], "NETWORK_UNREACHABLE")
        self.assertEqual(result["MODEL_DISCOVERY"], "FAIL")

    def test_401_404_429_504_error_classification(self):
        expected = {401: "AUTH_FAILED", 404: "MODEL_CALL_REJECTED", 429: "RATE_LIMITED", 504: "TIMEOUT"}
        for status, verdict in expected.items():
            with self.subTest(status=status):
                self.assertEqual(probe.classify_http_error(status), verdict)

    def test_streaming_sse_and_embedding_dimension_are_recorded_without_vectors(self):
        args = argparse.Namespace(no_network=False, timeout=1, model=["acme/embed"], capability="text-embedding", check_streaming=True)
        result = {}
        responses = [
            (200, {}, b'{"data":[{"embedding":[0.1,0.2,0.3]}]}'),
            (200, {"Content-Type": "text/event-stream"}, b'data: {"x":1}\n\n'),
        ]
        with patch.dict("os.environ", {"NVIDIA_API_KEY": "nvapi-abcdefghijk"}, clear=False), patch.object(probe, "_request", side_effect=responses):
            probe.smoke(args, result)
        self.assertEqual(result["EMBEDDING_DIMENSION"], 3)
        self.assertEqual(result["STREAMING"], "PASS")
        self.assertNotIn("0.1", json.dumps(result))

    def test_cuda_only_repository_does_not_trigger(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / "train.py").write_text("import torch\n# nvidia-smi CUDA GPU\n", encoding="utf-8")
            report = scanner.scan(target)
        self.assertEqual(report["summary"]["NVIDIA_API_USAGE_FOUND"], "NO")

    def test_no_network_and_missing_key_are_explicit(self):
        args = argparse.Namespace(no_network=True, timeout=1, model=None, config=None)
        result = {}
        with patch.dict("os.environ", {}, clear=True):
            probe.discovery(args, result)
        self.assertEqual(result["NETWORK_PROBE"], "NOT_RUN_NO_NETWORK")
        self.assertEqual(result["NVIDIA_API_KEY_PRESENT"], "NO")

    def test_request_bypasses_unavailable_environment_proxy(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"data":[]}')

            def log_message(self, _format, *_args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        fake_proxy = "http://127.0.0.1:9"
        try:
            with patch.dict("os.environ", {"HTTP_PROXY": fake_proxy, "HTTPS_PROXY": fake_proxy, "ALL_PROXY": fake_proxy, "NO_PROXY": "", "no_proxy": ""}, clear=False), patch.object(probe, "build_opener", wraps=probe.build_opener) as mocked_builder:
                status, _, body = probe._request(f"http://127.0.0.1:{server.server_port}/v1/models", "", timeout=2)
        finally:
            server.shutdown()
            thread.join(timeout=2)
        self.assertEqual(status, 200)
        self.assertEqual(body, b'{"data":[]}')
        proxy_handler = mocked_builder.call_args.args[0]
        self.assertEqual(proxy_handler.proxies, {})


if __name__ == "__main__":
    unittest.main()
