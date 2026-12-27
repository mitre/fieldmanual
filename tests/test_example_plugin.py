"""The plugin that the page "How to Build Plugins" builds works in core, and its page asks for what the plugin answers."""
import re

import pytest

from app.objects.c_ability import Ability
from app.utility.base_world import BaseWorld
from plugins.fieldmanual.tests.core import EXAMPLE, EXAMPLE_PAGE, TEAMS, Core, write_example

FOR_ALL = 'app'  # what no team has for itself


@pytest.fixture
async def core(aiohttp_client, monkeypatch, tmp_path):
    write_example(tmp_path, monkeypatch)
    core = await Core().start(aiohttp_client, monkeypatch, tmp_path, [EXAMPLE])
    for name in (*TEAMS, FOR_ALL):
        await core.data_svc.store(Ability(ability_id=name, name=name, tactic='discovery', technique_id='T1033', technique_name=name,
                                          access=BaseWorld.Access[name.upper()]))
    return core


def _routes(core):
    return sorted({(route.method, route.resource.canonical) for route in core.services['app_svc'].plugin_routes if route.method != 'HEAD'})


async def test_every_route_is_in_the_api_and_needs_a_login(core):
    routes = _routes(core)
    assert routes
    for method, address in routes:
        assert address.startswith('/api/v2/plugins/%s/' % EXAMPLE)
        for team in (None, 'nobody'):
            assert (await core.ask(method, address, team))[0] == 401


@pytest.mark.parametrize('team', TEAMS)
async def test_a_user_gets_the_abilities_of_the_own_team_and_those_for_all(core, team):
    (method, address), = _routes(core)
    status, answer = await core.ask(method, address, team)
    assert status == 200
    assert {ability['ability_id'] for ability in answer['abilities']} == {team, FOR_ALL}


async def test_the_page_asks_for_what_the_plugin_answers(core, tmp_path):
    """The page has the name of the folder, and shows fields that the answer has."""
    page = (tmp_path / 'plugins' / EXAMPLE / 'gui' / 'views' / (EXAMPLE + '.vue')).read_text(encoding='utf-8')
    asked = [(method.upper(), address) for method, address in re.findall(r'\$api\.(\w+)\("([^"]+)"', page)]
    assert asked == _routes(core)
    name, = re.findall(r'response\.data\.(\w+)', page)
    answer = (await core.ask(*asked[0]))[1][name]
    shown = set(re.findall(r'\bability\.(\w+)', page))
    assert len(shown) >= 4 and answer
    assert shown <= set(answer[0])


def test_the_text_names_the_files_and_the_address_of_the_plugin(core):
    text = EXAMPLE_PAGE.read_text(encoding='utf-8')
    (_, address), = _routes(core)
    assert len(re.findall(re.escape(address), text)) >= 4  # hook.py, the browser, curl and the page
    for name in ('`gui/views/<name>.vue`', '`--build`', '`plugins` list', 'called %s.vue' % EXAMPLE):
        assert name in text
