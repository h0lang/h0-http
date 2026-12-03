"""Inject two startup failures into the optional replay using real owned children."""
import http.server
import json
from pathlib import Path
import runpy
import subprocess
import sys
import threading

if len(sys.argv) != 4:
    raise SystemExit('Usage: python -B test_startup_cleanup.py H0_HTTP_EXE INSO_EXE SHORT_OUTPUT_PARENT')
arguments = sys.argv[1:]
source = Path(__file__).with_name('run-trial.py')
results = []
for failing_start in (1, 2):
    owned = []
    servers = []
    original_popen = subprocess.Popen
    original_start = threading.Thread.start
    original_server_init = http.server.ThreadingHTTPServer.__init__
    starts = [0]
    def capture_popen(*args, **kwargs):
        child = original_popen(*args, **kwargs)
        owned.append(child)
        return child
    def fail_start(self, *args, **kwargs):
        starts[0] += 1
        if starts[0] == failing_start:
            raise RuntimeError('injected owned startup failure')
        return original_start(self, *args, **kwargs)
    def capture_server(self, *args, **kwargs):
        original_server_init(self, *args, **kwargs)
        servers.append(self)
    caught = False
    try:
        subprocess.Popen = capture_popen
        threading.Thread.start = fail_start
        http.server.ThreadingHTTPServer.__init__ = capture_server
        sys.argv = [str(source), *arguments]
        try:
            runpy.run_path(str(source), run_name='__main__')
        except RuntimeError as error:
            if str(error) != 'injected owned startup failure':
                raise
            caught = True
        if not caught or len(owned) != 1:
            raise RuntimeError('Expected injected startup failure with exactly one owned child')
        child = owned[0]
        if child.poll() is None:
            raise RuntimeError('Owned child was not reaped by replay cleanup')
        if not child.stdout.closed or not child.stderr.closed:
            raise RuntimeError('Owned child pipes were not closed')
        if any(server.socket.fileno() != -1 for server in servers):
            raise RuntimeError('Owned relay server socket was not closed')
        results.append({'failing_thread_start': failing_start, 'native_pid': child.pid,
                        'owned_child_reaped': True, 'stdout_closed': True,
                        'stderr_closed': True, 'relay_sockets_closed': True})
    finally:
        subprocess.Popen = original_popen
        threading.Thread.start = original_start
        http.server.ThreadingHTTPServer.__init__ = original_server_init
        # A failing regression must still clean up only its own captured child.
        for child in owned:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=10)
            for stream in (child.stdout, child.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
        for server in servers:
            server.server_close()
print(json.dumps({'passed': True, 'startup_failures_checked': results}, indent=2))
