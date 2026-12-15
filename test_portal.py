from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
BASE = [sys.executable,str(ROOT/"portal.py")]


class PortalTests(unittest.TestCase):
    def test_render_cli_combines_query_and_category(self):
        result = subprocess.run(BASE+["render","--query","temporary","--category","Hardware"],
                                capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('data-service="loaner-request"',result.stdout)
        self.assertNotIn('data-service="device-repair"',result.stdout)

    def test_config_text_is_escaped(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)/"catalog.json"
            data = json.loads((ROOT/"services.json").read_text())
            data["portal_title"] = '<script>alert("title")</script>'
            data["services"][0]["summary"] = '<img src=x onerror=alert(1)>'
            p.write_text(json.dumps(data))
            rendered = subprocess.run(BASE+["--config",str(p),"render"],capture_output=True,text=True,timeout=10)
            self.assertEqual(rendered.returncode,0,rendered.stderr)
            self.assertNotIn("<script>",rendered.stdout)
            self.assertNotIn("<img",rendered.stdout)
            self.assertIn("&lt;script&gt;",rendered.stdout)
        checked = subprocess.run(BASE+["render","--query",'" autofocus'],capture_output=True,text=True,timeout=10)
        self.assertIn('value="&quot; autofocus"',checked.stdout)

    def test_invalid_category_and_config(self):
        result = subprocess.run(BASE+["render","--category","unknown"],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,2)
        with TemporaryDirectory() as directory:
            p = Path(directory)/"catalog.json"
            p.write_text('{"portal_title":"light","portal_title":"duplicate","services":[]}')
            result = subprocess.run(BASE+["--config",str(p),"render"],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,2)
            self.assertIn("Duplicate JSON key",result.stderr)

    def test_real_loopback_server_and_read_only(self):
        with subprocess.Popen(BASE+["serve","--port","0"],stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,text=True) as server:
            try:
                address = urlsplit(server.stdout.readline().strip())
                self.assertEqual(address.hostname,"127.0.0.1")
                conn = HTTPConnection(address.hostname,address.port,timeout=3)
                for method,target,status in (("GET","/?q=laptop&category=Hardware",200),
                                             ("GET","/?q=a&q=b",400),("POST","/",405),("GET","/unknown",404)):
                    conn.request(method,target)
                    with conn.getresponse() as response:
                        body = response.read().decode()
                        self.assertEqual(response.status,status)
                        self.assertIn("default-src 'none'",response.headers["Content-Security-Policy"])
                        if status == 200:
                            self.assertIn('data-service="device-repair"',body)
                            self.assertNotIn('data-service="account-recovery"',body)
                conn.close()
            finally:
                server.terminate()
                server.wait(timeout=5)
