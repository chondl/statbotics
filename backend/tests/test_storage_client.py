"""The storage packages the server runs with, against a local HTTP server: a gzip object read,
an object written. The suite's fake bucket stands for the package itself, so it cannot show
that the package and the installed urllib3 agree: google-cloud-storage 3.1.0 raised a
TypeError on every gzip read under urllib3 2.8 (Wed 2026-12-30: /info and every manifest read)."""

import gzip
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import boto3
import pytest
from google.auth.credentials import AnonymousCredentials
from google.cloud.storage.client import Client  # not storage.Client, which conftest refuses

CONTENT = json.dumps({"blobs": ["a"] * 5000}).encode()


@pytest.fixture()
def server():
    written = []

    class Handler(BaseHTTPRequestHandler):
        def _answer(self, body, headers=()):
            self.send_response(200)
            for name, value in (*headers, ("Content-Length", str(len(body)))):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer(gzip.compress(CONTENT), [("Content-Encoding", "gzip"), ("ETag", '"e"')])

        def _take(self):
            written.append(self.rfile.read(int(self.headers["Content-Length"])))
            json_api = self.command == "POST"
            self._answer(b"{}" if json_api else b"", [("Content-Type", "application/json"), ("ETag", '"e"')])

        do_POST = do_PUT = _take

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", written
    httpd.shutdown()
    httpd.server_close()


def test_the_private_bucket_s_package_reads_a_gzip_object_and_writes(server, tmp_path):
    address, written = server
    client = Client(project="p", credentials=AnonymousCredentials(), client_options={"api_endpoint": address})
    blob = client.bucket("b").blob("manifest.json")
    assert blob.download_as_bytes() == CONTENT
    blob.download_to_filename(str(tmp_path / "f"))
    assert (tmp_path / "f").read_bytes() == CONTENT
    blob.upload_from_string(CONTENT, content_type="application/json")
    assert CONTENT in written[0]


def test_the_site_store_s_package_reads_and_writes(server):
    address, written = server
    client = boto3.client("s3", endpoint_url=address, region_name="auto", aws_access_key_id="k", aws_secret_access_key="s")
    assert gzip.decompress(client.get_object(Bucket="b", Key="k")["Body"].read()) == CONTENT
    client.put_object(Bucket="b", Key="k", Body=CONTENT)
    assert CONTENT in written[0]
