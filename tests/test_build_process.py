"""The documentation is built while the server runs. No process that this starts may hold a port of the server when the server
is killed, or go on when the server stops.

A small program takes the place of the server: it listens on a port and builds with the hook of this plugin. The pages to build
are stand-ins that never get done, so the server always ends during the build.
"""
import os
import pathlib
import signal
import socket
import subprocess
import sys
import time

import pytest

pytest.importorskip('sphinx')
pytest.importorskip('aiohttp')

PLUGIN_DIR = pathlib.Path(__file__).resolve().parent.parent
SERVER = """
import asyncio, multiprocessing, signal, socket

multiprocessing.set_start_method('fork')  # what Linux does, also on a Mac
from plugins.fieldmanual import hook

listener = socket.create_server(('127.0.0.1', 0))


async def main():
    build = asyncio.ensure_future(hook.build_docs())
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, build.cancel)
    print(listener.getsockname()[1], flush=True)
    await asyncio.gather(build, return_exceptions=True)

asyncio.run(main())
"""


def _wait_for(condition, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.1)
    return False


def _is_free(port):
    with socket.socket() as test_socket:
        try:
            test_socket.bind(('127.0.0.1', port))
            return True
        except OSError:
            return False


def _is_running(group):
    try:
        os.killpg(group, 0)
        return True
    except (ProcessLookupError, PermissionError):  # a Mac says the second when only an ended process is left
        return False


@pytest.fixture
def server(tmp_path):
    """The program, when it is building."""
    files = {
        'server.py': SERVER,
        'app/utility/base_world.py': 'class BaseWorld:\n    class Access:\n        APP = 0\n',
        'plugins/fieldmanual/hook.py': (PLUGIN_DIR / 'hook.py').read_text(encoding='utf-8'),
        'plugins/fieldmanual/sphinx-docs/index.rst': 'Test\n====\n',
        'plugins/fieldmanual/sphinx-docs/conf.py': 'import time\nopen("building", "w").close()\ntime.sleep(300)\n',
    }
    for name, content in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(content, encoding='utf-8')
    process = subprocess.Popen([sys.executable, 'server.py'], cwd=tmp_path, stdout=subprocess.PIPE, text=True, start_new_session=True)
    try:
        process.port = int(process.stdout.readline())
        assert _wait_for(lambda: list(tmp_path.rglob('building')))
        yield process
    finally:
        if _is_running(process.pid):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        process.stdout.close()


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='this system never copies a process')
class TestEndDuringTheBuild:
    def test_a_killed_server_leaves_its_port_free(self, server):
        assert not _is_free(server.port)
        server.kill()
        server.wait()
        assert _wait_for(lambda: _is_free(server.port), seconds=5)

    def test_a_server_that_stops_leaves_no_process(self, server):
        server.terminate()
        assert _wait_for(lambda: server.poll() is not None, seconds=30), 'The server waits for the build.'
        assert _wait_for(lambda: not _is_running(server.pid), seconds=5)
