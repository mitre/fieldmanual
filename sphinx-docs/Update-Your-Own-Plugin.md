# Update your own plugin for 5.4.0

This page is for everybody who has a plugin that was written for Caldera 5.3.0 and is not one of Caldera's own 16.
Those are up to date.

Much stays as it is: the folder of your plugin and its `hook.py`, its abilities and other data, its own pages, and its own
addresses such as `/plugin/<name>/gui`. This page lists what does not.

| What your plugin uses | In 5.4.0 |
|---|---|
| [The older API](#the-older-api) | It only reads, and all of it goes in the next release. |
| [Python packages](#python-packages) | Caldera brings fewer. Name yours in a file `requirements.txt`. |
| [marshmallow](#marshmallow-4) | Version 4 is in place of 3. A check that answers `False` lets everything through now. |
| [Core's web socket](#web-sockets) | Your plugin has to say who may use it. |
| [Addresses below `/api/v2`, middleware](#addresses-and-middleware) | Core takes `/api/v2` for itself. A middleware sees only its own plugin. |
| [Functions and values of core](#functions-and-values-of-core) | Some are gone. |
| [Files of core in your pages](#pages) | Some pictures, scripts and parts are gone. |

## How to do it

1. Work on a copy, and keep the server with 5.3.0 until you are done.
2. Search your plugin for the words in the first column of each table below.
3. Start 5.4.0 with your plugin and read the log. The table shows what it says if something is missing.
4. Open each page of your plugin and use it once.

| The log says | Read |
|---|---|
| `Error importing plugin=<name>, No module named '<package>'` | [Python packages](#python-packages) |
| `got an unexpected keyword argument` with `missing`, `default`, `data_key` or `unknown` | [marshmallow](#marshmallow-4) |
| `this plugin does not say who may use it` | [Web sockets](#web-sockets) |
| `object has no attribute` with `loop` or `update_config` | [Functions and values of core](#functions-and-values-of-core) |
| `goes in the next release` | [The older API](#the-older-api) |

After the first of these lines two more can follow, with `'NoneType' object has no attribute`. They have the same cause.

## The older API

Caldera has one API, `/api/v2`. The older one takes no more changes. In 5.4.0 it still gives lists and the output of a step, and its
functions still work, so that you have time to change your plugin. Everything else is gone, also what only reads, such as the report
of an operation. All of it goes in the next release. The log names each plugin that still uses it.

| Request or function | In 5.4.0 | Use instead |
|---|---|---|
| POST `/api/rest` with the `index` `abilities`, `adversaries`, `agents`, `exfil_files`, `objectives`, `obfuscators`, `operations`, `planners`, `plugins`, `result`, `schedules` or `sources` | It still answers. | [The table of the REST API](The-REST-API.md#from-the-older-api-to-this-one) has the new request for each. |
| `restRequest(...)` in an older page, without an address as its fourth value | It asks `/api/rest`. | `apiV2('GET', '/api/v2/agents')`, a function of the same script. It gives a promise of the answer. |
| Any other request to `/api/rest`, GET `/api/<name>`, `/file/download_exfil`, and `/file/upload` with the header `Directory` | It changes nothing and gets the error 410. | The same table |
| The functions of the rest service in the next table | They still work. | The second column there |

The new form of a function works in 5.3.0 too, so you can change your Python code before you update Caldera. Some of the new requests,
such as GET `/api/v2/exfil_files`, came with 5.4.0.

| Function of `rest_svc` | Use instead |
|---|---|
| `add_manual_command` | `Link.load(...)` and `operation.add_link(link)`, or `rest_svc.task_agent_with_ability(...)` |
| `apply_potential_link` | `await operation.apply(link)` |
| `create_schedule` | `await data_svc.store(Schedule(schedule='4 3 * * *', task=operation))` |
| `delete_ability` | `await data_svc.remove('abilities', dict(ability_id=...))`, and remove its file |
| `delete_agent` | `await data_svc.remove('agents', dict(paw=...))` |
| `display_operation_report` | `await operation.report(file_svc=..., data_svc=..., output=...)`, or `await operation.event_logs(...)` |
| `download_contact_report` | `contact_svc.report.get(name, {})` |
| `find_abilities` | `await agent.capabilities(await data_svc.locate('abilities'))` |
| `get_agent_configuration` | `ability.executors` and `self.get_config(name='agents')` |
| `get_link_pin` | `(await app_svc.find_link(link_id)).pin` |
| `get_potential_links` | `await rest_svc.build_potential_abilities(operation)`, then `await rest_svc.build_potential_links(operation, agents, abilities)` |
| `list_exfil_files` | `file_svc.list_exfilled_files()` |
| `list_payloads` | Read the folders `data/payloads` and `plugins/<name>/payloads` |
| `persist_ability` | Write the file, then `await data_svc.load_ability_file(file, access)` |
| `persist_objective` | `await data_svc.store(Objective(...))` |
| `update_agent_data` | Set the values of the agent, such as `agent.group` and `agent.sleep_max` |
| `update_chain_data` | `await app_svc.find_link(link_id)`, then set the values of the link |
| `update_operation` | Set `operation.state`. To end it, set `operation.finish` too, to `self.get_current_timestamp()` |
| `update_planner` | Set `planner.stopping_conditions`, then `await data_svc.store(planner)` |

The function `gui_modification` of an agent goes with them, but the log does not name it. Set the values of the agent instead.

## Python packages

Core no longer brings the packages in this table. If your plugin imports one of them, write its name on a line of the file
`requirements.txt` in the folder of your plugin. Then install what the file lists, in the environment of Caldera:
```bash
pip3 install -r plugins/<name>/requirements.txt
```

| Your plugin imports | Line in `requirements.txt` |
|---|---|
| `babel` | `Babel` |
| `certifi` | `certifi` |
| `charset_normalizer` | `charset-normalizer` |
| `cssselect2` | `cssselect2` |
| `docutils` | `docutils` |
| `imagesize` | `imagesize` |
| `ldap3` | `ldap3` |
| `lxml` | `lxml` |
| `markdown` | `Markdown` |
| `mdit_py_plugins` | `mdit-py-plugins` |
| `myst_parser` | `myst-parser` |
| `PIL` | `pillow` |
| `pyasn1` | `pyasn1` |
| `pytz` | `pytz` |
| `reportlab` | `reportlab` |
| `requests` | `requests` |
| `snowballstemmer` | `snowballstemmer` |
| `sphinx` | `Sphinx` |
| `sphinx_rtd_theme` | `sphinx_rtd_theme` |
| `svglib` | `svglib` |
| `tinycss2` | `tinycss2` |
| `urllib3` | `urllib3` |
| `webencodings` | `webencodings` |

Two more are gone: `marshmallow_enum`, see [marshmallow](#marshmallow-4), and `pkg_resources`. Python has `importlib.metadata` and
`importlib.resources` in its place.

## marshmallow 4

**Look at every `validate=` first.** With marshmallow 3 a check could answer `False` to refuse a value. Version 4 does not look at
the answer: the value goes through, and nothing says so. Raise a `ValidationError` instead. This works with both versions:
```python
from marshmallow import Schema, ValidationError, fields


def is_port(value):
    if not 0 < value < 65536:
        raise ValidationError('A port is a number from 1 to 65535.')


class SettingsSchema(Schema):
    port = fields.Integer(validate=is_port)  # before: validate=lambda value: 0 < value < 65536
```

The other changes stop your plugin with an error, apart from the two that the table names. All new forms work with
marshmallow 3 too, apart from `pass_collection` and `marshmallow.experimental`.

| Before | Now |
|---|---|
| `fields.String(missing='x')` | `fields.String(load_default='x')` |
| `fields.String(default='x')` | `fields.String(dump_default='x')` |
| `fields.String(description='x')`, or another word of your own | `fields.String(metadata={'description': 'x'})` |
| `fields.List(fields.Nested(Part), only=('a',))` | `fields.List(fields.Nested(Part, only=('a',)))` |
| `fields.Nested('self')` | `fields.Nested(lambda: MySchema())` |
| `fields.Number()` | `fields.Integer()` or `fields.Float()` |
| `fields.Mapping()` | `fields.Dict()` |
| `EnumField(Colour)` of the package `marshmallow_enum` | `fields.Enum(Colour)` |
| `@validates('a')` above `def check(self, value):` | `def check(self, value, **kwargs):` |
| `@pre_load`, `@post_load` or `@validates_schema` above `def f(self, data, many, partial):` | `def f(self, data, **kwargs):` |
| `@pre_load(pass_many=True)` | `@pre_load(pass_collection=True)` |
| `self.fail('invalid')` in a field | `raise self.make_error('invalid')` |
| `context` of a schema or a field, and `fields.Function(lambda obj, context: ...)` | `marshmallow.experimental.context`, or a value that you pass yourself |
| `additional = (...)` in `class Meta`. It is passed over without a word. | Write each field out in the schema. |
| `json_module = ...` in `class Meta`. It is passed over without a word. | `render_module = ...` |
| `marshmallow.pprint`, and the helpers of `marshmallow.utils` for dates and types, such as `from_iso_datetime`, `isoformat` and `get_func_args` | The functions of Python, such as `pprint`, `datetime.fromisoformat` and `inspect.signature` |
| `EXCLUDE`, `INCLUDE` and `RAISE` of `marshmallow.utils` | `from marshmallow import EXCLUDE` |

## Web sockets

Does your plugin add a handle to core's web socket (`handles.append(...)`)? Then its class needs one more function, `permits`. Core
asks it first. Only when it answers `True` does the function `run` get the connection. Without `permits` nobody gets one.
```python
import secrets


class Handle:

    def __init__(self, tag, key):
        self.tag = tag
        self.key = key

    async def permits(self, request):
        return secrets.compare_digest(request.headers.get('Authorization', ''), self.key)

    async def run(self, socket, path, services):
        await socket.send('hello')
```

This one fits a program that knows a key. For a page, take an address of your plugin below `/api/v2/plugins/<name>/`
that answers with a `web.WebSocketResponse` of aiohttp. There core asks for the login.

## Addresses and middleware

| What your plugin does | In 5.4.0 | Use instead |
|---|---|---|
| It adds an address such as `/api/v2/mine`. | Core answers everything below `/api/v2` itself, so nobody finds yours. | `/api/v2/plugins/<name>/...`, where core asks for the login, or `/plugin/<name>/...`, where your plugin does |
| It adds a middleware (`app.middlewares.append(...)`). | It sees the requests to your plugin, no longer those to core or to other plugins. | Nothing |
| It asks one of Caldera's own plugins at `/plugin/<name>/...`. | Most of these addresses are gone. | [The table of the REST API](The-REST-API.md#from-the-older-api-to-this-one) |

## Functions and values of core

| Before | Now |
|---|---|
| `rest_svc.update_config` | `self.set_config('main', name, value)` |
| `loop` of a service, such as `app_svc.loop` | `asyncio.create_task(...)` or `asyncio.get_running_loop()` |
| `prepend_to_file` | Write it in your plugin. |
| `app.utility.config_generator` | `ensure_local_config` is in `app.utility.config_util`. |
| `app.api.packs` | The pages behind it are gone. |
| `login_required` and `has_permission` of `aiohttp_security` | `@check_authorization` of `app.service.auth_svc` |
| `is_sensitive_prop` of `config_api_manager` | Write it in your plugin. |
| `copy_object` of `fact_api_manager` | `copy.deepcopy(fact)` |
| `ftp_server_python_old` and `ftp_server_python_new` | The FTP contact starts by itself. |
| `_is_missing_requirements` and `_do_enforcements` | `await planning_svc.add_test_variants(links, agent, operation=operation, trim_missing_requirements=True)` |
| `_prune_non_critical_data` | Write it in your plugin. |
| A class of your own that is made from core's `SSHServerTunnel` | It takes one more value at its start: `contacts`. |

A function whose name begins with `_` is for core alone and can change at any time. Copy what you need into your plugin.

## Pages

Your pages stay, the older ones (`/plugin/<name>/gui`) too. But some files of core that a page can use are gone:

| Before | Now |
|---|---|
| Core's pages, such as `{% extends 'core.html' %}` or `@template('agents.html')` | Put a page of your own into `templates` of your plugin. |
| `/gui/img/...`: most pictures, such as `back-red.png`, `group.png` and `operation.png` | Put the picture into your plugin. |
| The icon fonts in `/gui/css/webfonts` | `python3 tools/fetch_webfonts.py` in the folder of Caldera installs them. |
| `/gui/css/file-explorer.css` | Put the file into your plugin. |
| `/gui/jquery/jquery.min.js`, `/gui/jquery/jquery.multi-select.js`, `/gui/jquery/images`, `/gui/js/ability.js` and `/gui/js/lib/muuri.min.js` | Put the file into your plugin. |

A page in `gui/views` can use parts of the web interface. If one of them is gone, `--build` ends with an error:

| Before | Now |
|---|---|
| `@/components/objectives/GoalsTable.vue` and `@/components/operations/FiltersModal.vue` | Take the file from the web interface of 5.3.0 into your plugin. |
| The package `bulma` or `bulma-switch` | Put the style sheet into your plugin. |
| `getObjectives` of `adversaryStore` | `getObjectives($api)` of `objectiveStore` |
| `createObjective` and `saveObjective` of `adversaryStore` | POST `/api/v2/objectives` and PATCH `/api/v2/objectives/{id}` |
| `setExfilDir` of `exfilledStore` | GET `/api/v2/exfil_files` |
