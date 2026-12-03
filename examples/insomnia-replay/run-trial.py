"""Run official Inso against an owned H0 HTTP fixture, with native wire evidence."""
import base64
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import uuid
if len(sys.argv) != 4:
    raise SystemExit('Usage: python -B run-trial.py PATH_TO_H0_HTTP_EXE PATH_TO_INSO_EXE SHORT_OUTPUT_PARENT')
ROOT = Path(sys.argv[3]).resolve() / ('inso-' + uuid.uuid4().hex)
NATIVE = Path(sys.argv[1]).resolve()
CLI = Path(sys.argv[2]).resolve()
if not hashlib.sha256(NATIVE.read_bytes()).hexdigest() == 'e6e9e5945d595dd8f78587b7f34910518b5a1fd69a154e80ef8221650c5d2e66':
    raise RuntimeError("Replay verification failed: hashlib.sha256(NATIVE.read_bytes()).hexdigest() == 'e6e9e5945d595dd8f78587b7f34910518b5a1fd69a154e80ef8221650c5d2e66'")
if not hashlib.sha256(CLI.read_bytes()).hexdigest() == '9901f8f78901487e23703dd8ca8760e16cc1cdd4dc1b74f3de82f445b17ab410':
    raise RuntimeError("Replay verification failed: hashlib.sha256(CLI.read_bytes()).hexdigest() == '9901f8f78901487e23703dd8ca8760e16cc1cdd4dc1b74f3de82f445b17ab410'")
ROOT.mkdir()
print('Run evidence: ' + str(ROOT), flush=True)
env = os.environ.copy()
for key in ['APPDATA', 'LOCALAPPDATA', 'USERPROFILE', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'TEMP', 'TMP']:
    path = ROOT / 'runtime' / key
    path.mkdir(parents=True, exist_ok=True)
    env[key] = str(path)
env['INSO_TELEMETRY_DISABLED'] = '1'
env['DEFAULT_APP_NAME'] = 'H0InsoTrial'
for key in list(env):
    if key.upper() in {'INSOMNIA_ENCRYPTION_KEY', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'}:
        env.pop(key)
env['NO_PROXY'] = '127.0.0.1,localhost'
www = ROOT / 'fixture-root'
www.mkdir(exist_ok=True)
(www / 'index.html').write_bytes(b'<h1>H0 Inso fixture</h1>')
records = []
ready = queue.Queue()
native = None
proxy = None
relay_started = False
try:
    native = subprocess.Popen([str(NATIVE), '0', '--root', str(www)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    threading.Thread(target=lambda : ready.put(native.stdout.readline()), daemon=True).start()
    native_port = int(ready.get(timeout=15).strip())
    if not 0 < native_port < 65536:
        raise RuntimeError('Replay verification failed: 0 < native_port < 65536')

    class Relay(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def forward(self):
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 <= length <= 262144:
                raise RuntimeError('Replay verification failed: 0 <= length <= 262144')
            body = self.rfile.read(length)
            conn = http.client.HTTPConnection('127.0.0.1', native_port, timeout=10)
            try:
                headers = {k: v for (k, v) in self.headers.items() if k.lower() not in {'host', 'connection', 'transfer-encoding'}}
                conn.request(self.command, self.path, body=body, headers=headers)
                response = conn.getresponse()
                raw = response.read()
                native_headers = dict(response.getheaders())
                records.append({'method': self.command, 'path': self.path, 'request_base64': base64.b64encode(body).decode(), 'status': response.status, 'headers': native_headers, 'response_base64': base64.b64encode(raw).decode()})
                self.send_response_only(response.status)
                for (key, value) in native_headers.items():
                    if key.lower() not in {'connection', 'transfer-encoding', 'content-length'}:
                        self.send_header(key, value)
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection = True
            finally:
                conn.close()
        do_GET = do_PUT = do_POST = do_DELETE = forward
    proxy = ThreadingHTTPServer(('127.0.0.1', 0), Relay)
    proxy.daemon_threads = True
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    relay_started = True
    address = 'http://127.0.0.1:' + str(proxy.server_port)
    cases = [('health', 'GET', '/api/health', None, 200, {'status': 'ok', 'engine': 'h0-http', 'version': '0.1.0'}), ('missing', 'GET', '/api/kv/h0-inso', None, 404, {'error': 'key not found'}), ('create', 'PUT', '/api/kv/h0-inso', 'hello-h0', 200, {'ok': True, 'bytes': 8}), ('read', 'GET', '/api/kv/h0-inso', None, 200, 'hello-h0'), ('update', 'POST', '/api/kv/h0-inso', 'updated', 200, {'ok': True, 'bytes': 7}), ('read update', 'GET', '/api/kv/h0-inso', None, 200, 'updated'), ('delete', 'DELETE', '/api/kv/h0-inso', None, 200, {'deleted': True}), ('read deleted', 'GET', '/api/kv/h0-inso', None, 404, {'error': 'key not found'}), ('static', 'GET', '/', None, 200, '<h1>H0 Inso fixture</h1>')]

    def collection(negative=False, direct=False):
        target = 'http://127.0.0.1:' + str(native_port) if direct else address
        resources = [{'_id': 'wrk_h0_inso', '_type': 'workspace', 'parentId': None, 'name': 'H0 Inso native fixture', 'scope': 'collection'}, {'_id': 'env_h0_inso', '_type': 'environment', 'parentId': 'wrk_h0_inso', 'name': 'Base Environment', 'data': {}, 'isPrivate': False}]
        for (index, (name, method, path, body, status, expected)) in enumerate(cases[:1] if negative else cases):
            script = "insomnia.test('native status', () => insomnia.expect(insomnia.response.code).to.eql(%s));\n" % (599 if negative else status)
            if not negative:
                if expected is not None:
                    actual = 'JSON.parse(insomnia.response.body)' if isinstance(expected, dict) else 'insomnia.response.body'
                    script += "insomnia.test('native body', () => insomnia.expect(%s).to.deep.eql(%s));\n" % (actual, json.dumps(expected))
                script += "insomnia.test('security header', () => insomnia.expect(insomnia.response.headers.find(h => h.key.toLowerCase() === 'x-content-type-options').value).to.eql('nosniff'));\n"
            resources.append({'_id': 'req_h0_' + str(index), '_type': 'request', 'parentId': 'wrk_h0_inso', 'name': '%02d %s' % (index, name), 'url': target + path, 'method': method, 'metaSortKey': index, 'headers': [], 'parameters': [], 'authentication': {}, 'body': {'mimeType': 'text/plain', 'text': body} if body is not None else {}, 'afterResponseScript': script, 'settingSendCookies': False, 'settingStoreCookies': False})
        return {'_type': 'export', '__export_format': 4, '__export_source': 'h0-native-inso-trial', 'resources': resources}
    results = {}
    config = ROOT / '.insorc.json'
    config.write_text('{}\n')
    for (label, negative, direct) in [('direct-positive', False, True), ('positive', False, False), ('negative', True, False)]:
        source = ROOT / (label + '.json')
        source.write_text(json.dumps(collection(negative, direct), indent=2), encoding='utf-8')
        command = [str(CLI), '--ci', '--config', str(config), '--workingDir', str(source), 'run', 'collection', 'wrk_h0_inso', '--requestTimeout', '10000', '--reporter', 'spec', '--output', str(ROOT / (label + '-results.json'))]
        start = len(records)
        run = subprocess.run(command, env=env, cwd=ROOT, capture_output=True, timeout=90)
        (ROOT / (label + '.stdout.txt')).write_bytes(run.stdout)
        (ROOT / (label + '.stderr.txt')).write_bytes(run.stderr)
        results[label] = {'exit': run.returncode, 'wire_start': start, 'wire_count': len(records) - start}
        print(label, run.returncode, run.stdout.decode('utf-8', 'replace')[-3500:], flush=True)
    (ROOT / 'wire-records.json').write_text(json.dumps(records, indent=2))
    (ROOT / 'trial-results.json').write_text(json.dumps(results, indent=2))
    if not (results['positive']['exit'] == 0 and results['positive']['wire_count'] == len(cases)):
        raise RuntimeError("Replay verification failed: results['positive']['exit'] == 0 and results['positive']['wire_count'] == len(cases)")
    if not (results['direct-positive']['exit'] == 0 and results['direct-positive']['wire_count'] == 0):
        raise RuntimeError("Replay verification failed: results['direct-positive']['exit'] == 0 and results['direct-positive']['wire_count'] == 0")
    if not (results['negative']['exit'] != 0 and results['negative']['wire_count'] == 1):
        raise RuntimeError("Replay verification failed: results['negative']['exit'] != 0 and results['negative']['wire_count'] == 1")
    positive = json.loads((ROOT / 'positive-results.json').read_text())
    direct = json.loads((ROOT / 'direct-positive-results.json').read_text())
    negative = json.loads((ROOT / 'negative-results.json').read_text())
    if not positive['stats']['tests'] == {'total': 27, 'failed': 0}:
        raise RuntimeError("Replay verification failed: positive['stats']['tests'] == {'total': 27, 'failed': 0}")
    if not direct['stats']['tests'] == {'total': 27, 'failed': 0}:
        raise RuntimeError("Replay verification failed: direct['stats']['tests'] == {'total': 27, 'failed': 0}")
    if not len(direct['executions']) == 9:
        raise RuntimeError("Replay verification failed: len(direct['executions']) == 9")
    if not all((t['status'] == 'passed' for e in direct['executions'] for t in e['tests'])):
        raise RuntimeError("Replay verification failed: all(t['status'] == 'passed' for e in direct['executions'] for t in e['tests'])")
    if not len(positive['executions']) == 9:
        raise RuntimeError("Replay verification failed: len(positive['executions']) == 9")
    if not all((t['status'] == 'passed' for e in positive['executions'] for t in e['tests'])):
        raise RuntimeError("Replay verification failed: all(t['status'] == 'passed' for e in positive['executions'] for t in e['tests'])")
    if not negative['stats']['tests'] == {'total': 1, 'failed': 1}:
        raise RuntimeError("Replay verification failed: negative['stats']['tests'] == {'total': 1, 'failed': 1}")
    if not negative['executions'][0]['response']['code'] == 200:
        raise RuntimeError("Replay verification failed: negative['executions'][0]['response']['code'] == 200")
    if not '599' in negative['executions'][0]['tests'][0]['errorMessage']:
        raise RuntimeError("Replay verification failed: '599' in negative['executions'][0]['tests'][0]['errorMessage']")
    for (index, (_, method, path, body, status, expected)) in enumerate(cases):
        actual = records[index]
        if not (actual['method'], actual['path'], actual['status']) == (method, path, status):
            raise RuntimeError("Replay verification failed: (actual['method'], actual['path'], actual['status']) == (method, path, status)")
        if not base64.b64decode(actual['request_base64']) == (body.encode() if body is not None else b''):
            raise RuntimeError("Replay verification failed: base64.b64decode(actual['request_base64']) == (body.encode() if body is not None else b'')")
        headers = {k.lower(): v for (k, v) in actual['headers'].items()}
        if not (headers['x-content-type-options'] == 'nosniff' and headers['x-frame-options'] == 'DENY'):
            raise RuntimeError("Replay verification failed: headers['x-content-type-options'] == 'nosniff' and headers['x-frame-options'] == 'DENY'")
        response = base64.b64decode(actual['response_base64']).decode()
        if expected is not None:
            if not (json.loads(response) if isinstance(expected, dict) else response) == expected:
                raise RuntimeError('Replay verification failed: (json.loads(response) if isinstance(expected, dict) else response) == expected')
        if not positive['executions'][index]['response']['code'] == status:
            raise RuntimeError("Replay verification failed: positive['executions'][index]['response']['code'] == status")
    negative_record = records[-1]
    if not (negative_record['method'] == 'GET' and negative_record['path'] == '/api/health' and negative_record['status'] == 200):
        raise RuntimeError('Replay verification failed: negative health method, path or status')
    if base64.b64decode(negative_record['request_base64'], validate=True) != b'':
        raise RuntimeError('Replay verification failed: negative health request body is not empty')
    negative_headers = {k.lower(): v for (k, v) in negative_record['headers'].items()}
    if not (negative_headers['x-content-type-options'] == 'nosniff' and negative_headers['x-frame-options'] == 'DENY'):
        raise RuntimeError('Replay verification failed: negative health security headers')
    negative_body = base64.b64decode(negative_record['response_base64'], validate=True)
    if json.loads(negative_body) != cases[0][5]:
        raise RuntimeError('Replay verification failed: negative health response JSON')
    (ROOT / 'verified.json').write_text(json.dumps({'direct_requests': 9, 'direct_assertions': 27, 'relayed_requests': 9, 'relayed_assertions': 27, 'relayed_application_pairs': 10, 'negative_expected_599_actual_200_exit': results['negative']['exit'], 'inso_version': '13.5.0', 'native_bytes': NATIVE.stat().st_size}, indent=2))
finally:
    if proxy:
        if relay_started:
            proxy.shutdown()
        proxy.server_close()
    if native is not None:
        if native.poll() is None:
            native.terminate()
        try:
            native.wait(timeout=10)
        except subprocess.TimeoutExpired:
            native.kill()
            native.wait(timeout=10)
        native.stdout.close()
        native.stderr.close()
        (ROOT / 'cleanup.json').write_text(json.dumps({'native_pid': native.pid, 'owned_fixture_reaped': native.poll() is not None, 'fixture_stopped_by_harness': True, 'exit_code': native.returncode}, indent=2))
