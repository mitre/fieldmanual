"""Core with its API and some plugins turned on, in a folder of its own. Core loads the plugins and checks the login."""
import re
import shutil
from importlib import import_module
from pathlib import Path
from unittest.mock import AsyncMock

from aiohttp import web

from app.api.rest_api import RestApi
from app.api.v2 import make_app, request_size_middleware
from app.api.v2.security import pass_option_middleware
from app.objects.c_plugin import Plugin
from app.service.app_svc import AppService
from app.service.auth_svc import HEADER_API_KEY, AuthService
from app.service.contact_svc import ContactService
from app.service.data_svc import DataService
from app.service.event_svc import EventService
from app.service.file_svc import FileSvc
from app.service.knowledge_svc import KnowledgeService
from app.service.learning_svc import LearningService
from app.service.planning_svc import PlanningService
from app.service.rest_svc import RestService
from app.utility.base_service import BaseService
from app.utility.base_world import BaseWorld
from server import init_swagger_documentation

PLUGIN = Path(__file__).resolve().parents[1]
CALDERA = PLUGIN.parents[1]
SETTINGS = dict(main='default', agents='agents', payloads='payloads')  # the files in the folder conf of core
FOLDERS_OF_CORE = ('conf', 'static')
SERVICES = (DataService, KnowledgeService, ContactService, PlanningService, RestService, AuthService, FileSvc, LearningService, EventService)
WEB_CONTACTS = ('contact_http', 'contact_html')  # these answer on the web server and open no port of their own
PORT_CONTACTS = ('contact_tcp', 'contact_websocket')  # a plugin looks for these, but nothing starts them here
FOLDERS = ('payloads', 'results')  # of the folder data, beside one for each kind of object
EXAMPLE, EXAMPLE_PAGE = 'abilities', PLUGIN / 'sphinx-docs' / 'How-to-Build-Plugins.md'  # the plugin that this page builds
NOT_COPIED = shutil.ignore_patterns('.git', '__pycache__', 'tests', 'node_modules', '_build', '*.tar.gz', '*.zip')
TEAMS = ('red', 'blue')


def plugins_to_start():
    """The plugins beside this one that promise to download, install and run nothing at their start."""
    return sorted(hook.parent.name for hook in CALDERA.glob('plugins/*/hook.py')
                  if 'on' in Plugin.read_live(getattr(import_module('plugins.%s.hook' % hook.parent.name), 'live', ())))


def write_example(folder, monkeypatch):
    """The plugin of the page, as a reader has it in the end: the last hook.py and the last page that it shows. -> The folder of the plugin."""
    text = EXAMPLE_PAGE.read_text(encoding='utf-8')
    place = folder / 'plugins' / EXAMPLE
    for name, kind in (('hook.py', 'python'), ('gui/views/%s.vue' % EXAMPLE, 'vue')):
        (place / name).parent.mkdir(parents=True, exist_ok=True)
        complete = [block for block in re.findall(r'^```%s\n(.*?)^```' % kind, text, re.S | re.M) if '\n\n' in block]
        (place / name).write_text(complete[-1], encoding='utf-8')
    monkeypatch.syspath_prepend(folder)  # Python looks for plugins there too
    return place


class Core:

    async def start(self, aiohttp_client, monkeypatch, folder, plugins=()):
        """`folder` gets a copy of each of the plugins, unless a test has written one there, and core works in it."""
        monkeypatch.setattr(BaseService, '_services', {})
        monkeypatch.setattr(BaseWorld, '_app_configuration', {})
        monkeypatch.setattr(EventService, 'fire_event', AsyncMock())
        for name, file in SETTINGS.items():
            BaseWorld.apply_config(name, BaseWorld.strip_yml(CALDERA / 'conf' / f'{file}.yml')[0])
        self.keys = {team: BaseWorld.get_config('api_key_' + team) for team in TEAMS}
        self.settings = dict(BaseWorld.get_config(), plugins=list(plugins), exfil_dir='exfil', reports_dir='reports')
        BaseWorld.apply_config('main', self.settings, apply_hash=True)  # keeps only a hash of each key
        for name in ('data/' + kind for kind in (*DataService().schema, *FOLDERS)):
            (folder / name).mkdir(parents=True, exist_ok=True)
        for name in (*FOLDERS_OF_CORE, *('plugins/' + plugin for plugin in plugins)):
            if not (folder / name).exists():
                shutil.copytree(CALDERA / name, folder / name, ignore=NOT_COPIED, dirs_exist_ok=True)
        monkeypatch.chdir(folder)

        self.app = web.Application(middlewares=[pass_option_middleware, request_size_middleware])
        app_svc = AppService(self.app)
        for service in SERVICES:
            service()
        self.services = app_svc.get_services()
        self.data_svc = self.services['data_svc']
        contacts = {name: import_module('app.contacts.' + name).Contact(self.services) for name in (*WEB_CONTACTS, *PORT_CONTACTS)}
        for name in WEB_CONTACTS:
            await contacts[name].start()
        self.services['contact_svc'].contacts += contacts.values()
        for plugin in [Plugin(name=name) for name in plugins]:
            application = web.Application()
            assert plugin.load_plugin()
            await app_svc.run_plugin_hook(plugin.enable, application)
            assert plugin.enabled and not plugin.error, plugin.error
            await app_svc.plugin_routes.swap(plugin.name, application)
        await RestApi(self.services).enable()
        await self.services['auth_svc'].apply(self.app, self.settings['users'])
        await self.services['auth_svc'].set_login_handlers(self.services)
        app_svc.register_subapp('/api/v2', make_app(self.services))
        init_swagger_documentation(self.app)
        self.client = await aiohttp_client(self.app)
        return self

    async def ask(self, method, path, team='red', headers=None, **options):
        """-> The status and the answer to a user of this team, or without a team to somebody without a login. The key of any other team is wrong."""
        headers = {**(headers or {}), **({HEADER_API_KEY: self.keys.get(team, 'wrong')} if team else {})}
        async with self.client.request(method, path, headers=headers, allow_redirects=False, **options) as answer:
            return answer.status, await (answer.json() if answer.content_type == 'application/json' else answer.text())
