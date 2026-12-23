import asyncio
import logging
import os
import pathlib
import sys

from aiohttp import web

from app.utility.base_world import BaseWorld


name = 'fieldmanual'
description = 'Holds and serves Caldera documentation'
address = f'/plugin/{name}/gui'
access = BaseWorld.Access.APP

plugin_root = pathlib.Path('plugins') / name
plugin_root = plugin_root.absolute()
sphinx_docs_root = plugin_root / 'sphinx-docs'
sphinx_build_dir = sphinx_docs_root / '_build' 
html_docs_root = sphinx_build_dir / 'html'

logger = logging.getLogger('fieldmanual')


async def landing(_):
    return web.FileResponse(plugin_root / 'static' / 'opener.html')


async def build_docs(loop=None):
    """Build the documentation in a new process. It is a program of its own, not a copy of the server: a copy also holds the
    ports of the server, and goes on holding them when the server is killed. When the server stops, the build ends too."""
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'sphinx', '-M', 'html', str(sphinx_docs_root), str(sphinx_build_dir),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        out, err = (text.decode('utf-8', errors='replace') for text in await process.communicate())
    except Exception:
        logger.warning('Encountered problem while building documentation.', exc_info=True)
        return
    finally:
        if process and process.returncode is None:
            process.kill()
            await process.wait()

    if 'build succeeded' in out and err:
        logger.info(f'Docs built successfully with the following warnings\n{err}')
    elif 'build succeeded' in out:
        logger.info('Docs built successfully.')
    else:
        logger.warning(f'Unable to build docs:\n{err}')


async def enable(services, loop=None):
    loop = loop if loop else asyncio.get_event_loop()
    html_docs_root.mkdir(parents=True, exist_ok=True)
    loop.create_task(build_docs(loop=loop))
    app_svc = services.get('app_svc')
    app_svc.application.router.add_route('GET', address, landing)
    app_svc.application.router.add_static('/docs/', str(html_docs_root.resolve()), append_version=True)
