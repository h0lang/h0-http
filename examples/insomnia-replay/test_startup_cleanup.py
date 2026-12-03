"""Bounded startup-failure checks using real owned native children."""
import argparse
import http.server
import json
from pathlib import Path
import runpy
import subprocess
import sys
import threading

parser = argparse.ArgumentParser()
parser.add_argument('native')
parser.add_argument('cli')
parser.add_argument('output_parent')
parser.add_argument('--source', type=Path, default=Path(__file__).with_name('run-trial.py'))
parser.add_argument('--case', type=int, choices=(1, 2))
args = parser.parse_args()
results = []
for failing_start in ([args.case] if args.case else (1, 2)):
    owned = []
    servers = []
    errors = []
    done = threading.Event()
    original_popen = subprocess.Popen
    original_start = threading.Thread.start
    original_server_init = http.server.ThreadingHTTPServer.__init__
    starts = [0]
    def capture_popen(*a, **kw):
        child = original_popen(*a, **kw)
        owned.append(child)
        return child
    def fail_start(self, *a, **kw):
        starts[0] += 1
        if starts[0] == failing_start:
            raise RuntimeError('injected owned startup failure')
        return original_start(self, *a, **kw)
    def capture_server(self, *a, **kw):
        original_server_init(self, *a, **kw)
        servers.append(self)
    def run_case():
        try:
            subprocess.Popen = capture_popen
            threading.Thread.start = fail_start
            http.server.ThreadingHTTPServer.__init__ = capture_server
            sys.argv = [str(args.source), args.native, args.cli, args.output_parent]
            runpy.run_path(str(args.source), run_name='__main__')
        except BaseException as error:
            errors.append(error)
        finally:
            done.set()
    worker = threading.Thread(target=run_case, daemon=True)
    try:
        # Bypass the injected start method for the supervising worker itself.
        original_start(worker)
        if not done.wait(timeout=8):
            raise RuntimeError('Startup cleanup exceeded the eight-second deadline')
        if len(errors) != 1 or type(errors[0]) is not RuntimeError or str(errors[0]) != 'injected owned startup failure':
            raise RuntimeError('Expected injected startup failure, got: ' + repr(errors))
        if len(owned) != 1:
            raise RuntimeError('Expected exactly one real owned native child')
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
        # The supervisor retains the actual Popen objects, never kills by PID.
        # Even a stuck daemon worker cannot prevent this bounded owned cleanup.
        for child in owned:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=10)
            for stream in (child.stdout, child.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
        for server in servers:
            server.server_close()
        print(json.dumps({'case': failing_start, 'supervisor_cleanup': [
            {'pid': child.pid, 'reaped': child.poll() is not None} for child in owned]}), flush=True)
print(json.dumps({'passed': True, 'startup_failures_checked': results}, indent=2))
