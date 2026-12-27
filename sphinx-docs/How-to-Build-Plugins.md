# How to Build Plugins

Building your own plugin allows you to add custom functionality to Caldera. 

A plugin can be nearly anything, from a RAT/agent (like Sandcat) to a new GUI or a collection of abilities that you want to keep in "closed-source". 

Plugins are stored in the plugins directory. If a plugin is also listed under `plugins` in the `conf/local.yml` file, it will be loaded into Caldera each time the server starts. A plugin is loaded through its hook.py file, which is "hooked" into the core system via the server.py (main) module.

> When constructing your own plugins, you should avoid importing modules from the core code base, as these can change. 
> There are two exceptions to this rule
> 1. The services dict() passed to each plugin can be used freely. Only utilize the public functions on these services 
> however. These functions will be defined on the services' corresponding interface.
> 2. Any c_object that implements the FirstClassObjectInterface. Only call the functions on this interface, as the others
> are subject to changing.

This guide is useful as it covers how to create a simple plugin from scratch. 
However, if this is old news to you and you're looking for an even faster start, 
consider trying out [Skeleton](https://github.com/mitre/skeleton)
(a plugin for building other plugins). 
Skeleton will generate a new plugin directory that contains all the standard
boilerplate. 

Do you have a plugin that was written for Caldera 5.3.0? See [Update your own plugin for 5.4.0](Update-Your-Own-Plugin.md).

## Creating the structure

Start by creating a new directory called "abilities" in Caldera's plugins directory. In this directory, create a hook.py file and ensure it looks like this:
```python
name = 'Abilities'
description = 'A sample plugin for demonstration purposes'
address = None


async def enable(services):
    pass
```

The name should always be a single word, the description a phrase, and the address should be None: only a plugin with an
[older page](#making-it-visual) needs one. Our example plugin will be called "abilities".

## The _enable_ function

The enable function is what gets hooked into Caldera at boot time. This function accepts one parameter:

1. **services**: a list of core services that Caldera creates at boot time, which allow you to interact with the core system in a safe manner. 

Core services can be found in the app/service directory.

## Writing the code

Now it's time to fill in your own enable function. Let's start by appending a new REST API endpoint to the server. The address of
an endpoint starts with `/api/v2/plugins/` and the name of the plugin's directory. Caldera answers there only to a user, so the
plugin does not check the login itself. When this endpoint is hit, we will direct the request to a new class (AbilityFetcher) and
function (get_abilities). The full hook.py file now looks like:
```python
from aiohttp import web

name = 'Abilities'
description = 'A sample plugin for demonstration purposes'
address = None


async def enable(services):
    app = services.get('app_svc').application
    fetcher = AbilityFetcher(services)
    app.router.add_route('GET', '/api/v2/plugins/abilities/list', fetcher.get_abilities)


class AbilityFetcher:

    def __init__(self, services):
        self.auth_svc = services.get('auth_svc')
        self.data_svc = services.get('data_svc')

    async def get_abilities(self, request):
        access = tuple(await self.auth_svc.get_permissions(request))
        abilities = await self.data_svc.locate('abilities', match=dict(access=access))
        return web.json_response(dict(abilities=[a.display for a in abilities]))
```

The function asks only for the abilities that the user may see. Do the same with everything that belongs to the red or to the
blue team.

Now that our enable function is filled in, let's stop Caldera, add `abilities` to the `plugins` list in the `conf/local.yml` file and start Caldera again. Once running, log in and navigate to 127.0.0.1:8888/api/v2/plugins/abilities/list in the same browser, or use cURL with your [API key](The-REST-API.md):
```bash
curl -H "KEY:$API_KEY" http://localhost:8888/api/v2/plugins/abilities/list
```
If all worked, you should get a JSON response back, with all the abilities that you may see.

## Making it visual

Now we have a usable plugin, but we want to make it more visually appealing.

The pages of the web interface are Vue components. The page of a plugin is the file `gui/views/<name>.vue`, with the name of the
plugin's directory. Start by creating a "gui" directory inside your plugin directory (abilities), and in it a "views" directory.
There, create a new file called abilities.vue. Ensure the content looks like:
```vue
<script setup>
import { inject, onMounted, ref } from "vue";

const $api = inject("$api");
const abilities = ref([]);

onMounted(async () => {
  const response = await $api.get("/api/v2/plugins/abilities/list");
  abilities.value = response.data.abilities;
});
</script>

<template lang="pug">
.content
  h2 Abilities
  table.table.is-fullwidth
    thead
      tr
        th Name
        th Tactic
        th Description
    tbody
      tr(v-for="ability in abilities" :key="ability.ability_id")
        td {{ ability.name }}
        td {{ ability.tactic }}
        td {{ ability.description }}
</template>
```

The page asks the endpoint of the plugin; the browser sends the login of the user with it. The hook.py file stays as it is.

Stop Caldera and start it once with `--build`, because the pages of all plugins are built into the web interface. Do this
again after each change of the page. Then log in.

You should see "abilities" under "Plugins" in the side menu. Click it to open the page.

A plugin can still have an older page, which it makes itself, for example from a template. Without a file in `gui/views`, the web
interface shows what the plugin answers at `/plugin/<name>/gui`, with a note above it that the page uses the legacy plugin
interface. Such an address is outside `/api/v2`, so there the plugin checks the login itself.

## Turning the plugin on and off while Caldera runs

By default, turning a plugin on or off needs a restart. A plugin that can do it while Caldera runs says so in its hook.py file, on one plain line beside its name:
```python
live = ('on', 'off', 'reload')
```
List only what the plugin can do; `reload` needs the other two. With `on`, the plugin promises that its start does not download, install or run software. Caldera itself takes away the routes and the abilities of a plugin that is turned off. What else the plugin has started, it stops in a function `async def destroy(services)` in hook.py. Caldera calls this function also when the server stops.

## Adding documentation

Any Markdown or reStructured text in the plugin's `docs/` directory will appear in the documentation generated by the fieldmanual plugin. Any resources, such as images and videos, will be added as well.
