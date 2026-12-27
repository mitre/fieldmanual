# The REST API

You can interact with all parts of Caldera through its REST API, whose addresses start with `/api/v2`. This page shows
the requests that are used most. The description of all of them is on the server itself: select "api docs" under
"Resources" in the navigation menu, or open `/api/docs`. The addresses of plugins, which start with `/api/v2/plugins`,
are not in that description.

Every request needs an API key in the `KEY` header or the cookie of a user who is logged in, also a request to
"localhost". The keys are the settings `api_key_red` and `api_key_blue` in the
[configuration file](Server-Configuration.md#configuration-file). In the examples below, the variable `API_KEY` holds the
key. The other names with a `$`, such as `$operation_id`, stand for a value that you write there yourself: the shell does
not fill in variables inside single quotes.

A request that sends JSON names it in the header `Content-Type`, and is about one object. The status of the answer says
whether it worked:

- 200: the answer has what you asked for, or the object as it is now. 204: the object is deleted.
- 400 or 422: a value is wrong or missing. The answer names it.
- 401: the key or the login is missing or wrong.
- 403 or 404: your key may not use this object, or there is no such object.

## Agents

View all agents. The ID of an agent is its `paw`.
```bash
curl -H "KEY:$API_KEY" http://localhost:8888/api/v2/agents
```

Delete an agent.
```bash
curl -H "KEY:$API_KEY" -X DELETE 'http://localhost:8888/api/v2/agents/$agent_paw'
```

View the abilities a given agent could execute. The [Access plugin](Plugin-library.md#access) answers this request, so it has to be on.
```bash
curl -H "KEY:$API_KEY" -H "Content-Type: application/json" http://localhost:8888/api/v2/plugins/access/abilities -d '{"paw":"$agent_paw"}'
```

Execute a given ability against an agent, outside the scope of an operation.
```bash
curl -H "KEY:$API_KEY" -H "Content-Type: application/json" 'http://localhost:8888/api/v2/agents/$agent_paw/links' -d '{"ability_id":"$ability_id","obfuscator":"plain-text"}'
```
> The obfuscator is required: *plain-text* sends the command as it is. The facts are optional. They are a list of objects, each with a `trait` and a `value`, and fill in the variables that the chosen ability requires.
```bash
curl -H "KEY:$API_KEY" -H "Content-Type: application/json" 'http://localhost:8888/api/v2/agents/$agent_paw/links' -d '{"ability_id":"$ability_id","obfuscator":"base64","facts":[{"trait":"username","value":"admin"},{"trait":"password","value":"123"}]}'
```

The answer is a list with a link for each command that the agent gets. With the `id` of a link you can ask for its result.
The field `result` is empty until the agent has sent its output. The output is JSON, encoded in base64, with `stdout`, `stderr` and `exit_code`.
```bash
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/v2/agents/$agent_paw/links/$link_id/result'
```

## Adversaries

View one adversary profile, or all of them. The field `atomic_ordering` has the [steps](Adversary-Profile-Steps.md) of the profile, with the IDs of the abilities.
```bash
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/v2/adversaries/$adversary_id'
curl -H "KEY:$API_KEY" http://localhost:8888/api/v2/adversaries
```

View an ability of the profile.
```bash
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/v2/abilities/$ability_id'
```

## Operations

Create a new operation. All that is required is the operation name, similar to creating a new operation
in the browser.
```bash
curl -H "KEY:$API_KEY" -H "Content-Type: application/json" http://localhost:8888/api/v2/operations -d '{"name":"testoperation1"}'
```
Optionally, you can include:

1) group (defaults to empty string): the agents of this group take part. Without it, all agents do
2) adversary (defaults to an empty profile)
3) planner (defaults to *atomic*)
4) source (defaults to *basic*)
5) jitter (defaults to *2/8*)
6) obfuscator (defaults to *plain-text*)
7) visibility (defaults to *50*)
8) autonomous (defaults to *1*)
9) auto_close (defaults to *true*)
10) use_learning_parsers (defaults to *true*)
11) state (defaults to *running*)

The adversary, the planner and the source are named by their IDs. With an ID that does not exist, the operation is not created.
```bash
curl -H "KEY:$API_KEY" -H "Content-Type: application/json" http://localhost:8888/api/v2/operations -d '{"name":"testoperation2","adversary":{"adversary_id":"$adversary_id"},"planner":{"id":"$planner_id"},"source":{"id":"$source_id"}}'
```

To learn more about these options, read about [operations](Basic-Usage.md#operations).

Change the state of an operation. In addition to finished, you can also use: paused, run_one_link or running.

After `finished`, the operation first waits for the commands that agents still run, and then cleans up. It saves its fact source and its event log only after that, so do not read them at once.
```bash
curl -H "KEY:$API_KEY" -H "Content-Type: application/json" -X PATCH 'http://localhost:8888/api/v2/operations/$operation_id' -d '{"state":"finished"}'
```

Delete an operation.
```bash
curl -H "KEY:$API_KEY" -X DELETE 'http://localhost:8888/api/v2/operations/$operation_id'
```

## Files

View the files that agents have sent to the server, or only those of one operation.
```bash
curl -H "KEY:$API_KEY" http://localhost:8888/api/v2/exfil_files
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/v2/exfil_files?operation_id=$operation_id'
```

Download one of them. Its address has the names that lead to it in the list, mostly the agent, the operation and the file. Write `%20` for a space in a name.
```bash
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/v2/exfil_files/$agent/$operation/$file' > file.txt
```

Add a payload. The answer has the name under which the server keeps it.
```bash
curl -H "KEY:$API_KEY" -F 'file=@path/to/file' http://localhost:8888/api/v2/payloads
```

The next two addresses are for agents. They need no key.

### /file/upload

Files can be uploaded to Caldera by POST'ing a file to the /file/upload endpoint. Uploaded files will be put in the `exfil_dir` location specified in the [configuration file](Server-Configuration.md#configuration-file).

The `X-Request-Id` header has to be `<agent_hostname>-<agent_paw_print>` of an agent that the server knows. Otherwise the server answers with status 400 and does not keep the file.

#### Example (linux)
```bash
curl -F 'data=@path/to/file' --header "X-Request-Id:`hostname`-#{paw}" http://localhost:8888/file/upload
```

### /file/download

Files can be downloaded from Caldera through the /file/download endpoint. This endpoint requires an HTTP header called "file" with the file name as the value. When a file is requested, Caldera will look inside the payload directories of the enabled plugins first, and then inside its own (`data/payloads`), until it finds a file matching the name.

Files can also be downloaded indirectly through the [payload block of an ability](Learning-the-terminology.md).

> Additionally, the [Sandcat plugin](Plugin-library.md) delivery commands utilize the file download endpoint to drop the agent on a host

#### Example
```bash
curl -X POST -H "file:wifi.sh" http://localhost:8888/file/download > wifi.sh
```

## From the older API to this one

Up to version 5.3.0 there was an older API beside this one. It takes no more changes: its addresses answer with status 410, and
those of Caldera's own plugins with 404. Only a few addresses of these plugins stay the same.

One part still reads, so that older plugins of other people have time to change: POST `/api/rest` with the `index` `abilities`,
`adversaries`, `agents`, `exfil_files`, `objectives`, `obfuscators`, `operations`, `planners`, `plugins`, `result`, `schedules` or
`sources`. All of it goes in the next release. For a plugin of your own, see [Update your own plugin for 5.4.0](Update-Your-Own-Plugin.md).

The table has the new request for each older one:

- The first column has the method and the `index` of a request to `/api/rest`, or a whole address.
- All new addresses start with `/api/v2`. Their fields are described at `/api/docs`.
- Where a row has POST and PATCH, POST makes a new object, and PATCH changes one and keeps what you do not send.
- There is no `bulk`: send a request for each object. The answer is the object itself, not a list.
- Without a key or a login the answer is 401, not the page for the login.

| Older request | New request | What is different |
|---|---|---|
| DELETE `agents` | DELETE `/agents/{paw}` | |
| DELETE `operations`, `abilities`, `adversaries` | DELETE `/operations/{id}`<br>DELETE `/abilities/{id}`<br>DELETE `/adversaries/{id}` | |
| PUT `agents` with a `paw` | PATCH `/agents/{paw}` | |
| PUT `agents` without a `paw` | PATCH `/config/agents` | `untrusted` is now `untrusted_timer`. `bootstrap_abilities` and `deadman_abilities` are lists. |
| PUT `abilities` | POST `/abilities`<br>PATCH `/abilities/{id}` | The ID is `ability_id`. A list of `executors` stands in place of `platforms`, and the `cleanup` of each is a list. `code` is kept as you send it: send the text, not the name of a payload. |
| PUT `adversaries` | POST `/adversaries`<br>PATCH `/adversaries/{id}` | The ID is `adversary_id`. `atomic_ordering` is a list of ability IDs or [steps](Adversary-Profile-Steps.md). |
| PUT `sources`, `objectives` | POST `/sources`<br>PATCH `/sources/{id}`<br>POST `/objectives`<br>PATCH `/objectives/{id}` | The older request took out the facts and rules of a source that it did not name. PUT `/sources/{id}` does that too. |
| PUT `planners` | PATCH `/planners/{id}` | The ID, not the name. |
| PUT `operations` | POST `/operations` | See [Operations](#operations). Without a value, `auto_close` and `use_learning_parsers` are now on. |
| POST `operation` | PATCH `/operations/{id}` | `autonomous` sets the value. The older request switched it. |
| PUT `schedule` | POST `/schedules` | `schedule` is a cron line such as `5 4 * * *`. `task` holds the operation. An adversary, planner or source in it that does not exist is an error. |
| POST `link` | GET `/operations/{id}/potential-links`<br>for one agent GET `/operations/{id}/potential-links/{paw}` | The answer is the bare list. |
| PUT `link`, `manual_command` | POST `/operations/{id}/potential-links` | The command stands inside `executor`, as plain text. The agent has to be in the operation. While the operation is paused, the answer comes only when it goes on. |
| PUT `chain` | PATCH `/operations/{id}/links/{link_id}`<br>without an operation PATCH `/agents/{paw}/links/{link_id}` | The command is plain text, not base64. A command that the agent already has cannot be changed. |
| POST `result` | GET `/operations/{id}/links/{link_id}/result`<br>without an operation GET `/agents/{paw}/links/{link_id}/result` | The field is `result`, not `output`. |
| POST `task` | POST `/agents/{paw}/links` | See [Agents](#agents). |
| POST `operation_report` | POST `/operations/{id}/report`<br>for the `format` `event-logs` POST `/operations/{id}/event-logs` | `enable_agent_output` stands in place of `agent_output`. |
| POST `contact` | GET `/contacts/{name}` | The answer is the bare list. |
| POST `agent_configuration` | GET `/deploy_commands`<br>for one ability GET `/deploy_commands/{ability_id}` | Without an ability, only those that the setting `deployments` names. |
| POST `configuration` | PATCH `/config/main`<br>to turn on a plugin PATCH `/plugins/{name}` | For a plugin, send `{"enabled": true}`. |
| POST `exfil_files` | GET `/exfil_files` | See [Files](#files). |
| POST `abilities`, `adversaries`, `agents`, `objectives`, `obfuscators`, `operations`, `planners`, `plugins`, `schedules`, `sources`; GET `/api/<name>` | GET `/<name>`<br>for one object GET `/<name>/{id}` | The ID of an agent is its `paw`, that of an obfuscator or a plugin its `name`. There is no filter by a field. An adversary has the IDs of its abilities and its objective. Nothing replaces `data_encoders`. |
| The list `humans` or `workflows` | GET `/plugins/human/humans`<br>GET `/plugins/human/workflows` | |
| The list `sessions` | GET `/plugins/manx/sessions` | The answer has the list in `sessions`. |
| The list `processtrees` | GET `/plugins/response/processtrees` | |
| The list `certifications` | GET `/plugins/training/certs` | The answer has the list in `certificates`. |
| GET `/file/download_exfil` | GET `/exfil_files/{path}` | See [Files](#files). The older request took the path on the server, in base64. |
| POST `/file/upload` with the header `Directory` | POST `/payloads` | See [Files](#files). |
| POST `/plugin/access/exploit` | POST `/agents/{paw}/links` | See [Agents](#agents). |
| `/plugin/human/api` | POST `/plugins/human/humans`<br>for `load_human` GET `/plugins/human/humans` | Without the field `index`. The list has all humans. |
| POST `/plugin/manx/sessions` | GET `/plugins/manx/sessions` | The answer has the list in `sessions`. |
| `/plugin/training/solution-guides/<rest>`<br>`/plugin/training/assets/<rest>`<br>`/plugin/fieldmanual/gui` | The same address | The solution guides and the pictures of the Training plugin, and the page that opens this manual, are not below `/api/v2`. |
| Any other page `/plugin/<name>/gui` | A page of the web interface | A plugin of your own keeps its page. |
| `/plugin/responder/<rest>` | `/plugins/response/<rest>` | |
| Any other `/plugin/<name>/<rest>` | `/plugins/<name>/<rest>` | |
