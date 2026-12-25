# The REST API

```{warning}
The original REST API has been deprecated. The new REST API v2 documentation is on the server itself: select "api docs" under "Resources" in the navigation menu, or open `/api/docs`.
```

### /api/rest

You can interact with all parts of Caldera through the core REST API endpoint /api/rest. Every request to it
needs an API key in the `KEY` header or the cookie of a user who is logged in, also a request to "localhost". The
keys are the settings `api_key_red` and `api_key_blue` in the [configuration file](Server-Configuration.md#configuration-file).
In the examples below, the variable `API_KEY` holds the key. The other names with a `$`, such as `$operation_id`, stand
for a value that you write there yourself: the shell does not fill in variables inside single quotes.

> Any request to this endpoint must include an "index" as part of the request, which routes it to the appropriate object type. 

Here are the available REST API functions:

## Agents

#### DELETE

Delete any agent. 
```
curl -H "KEY:$API_KEY" -X DELETE http://localhost:8888/api/rest -d '{"index":"agents","paw":"$agent_paw"}'
```

#### POST

View the abilities a given agent could execute.
```
curl -H "KEY:$API_KEY" -X POST localhost:8888/plugin/access/abilities -d '{"paw":"$PAW"}'
```

Execute a given ability against an agent, outside the scope of an operation. 
```
curl -H "KEY:$API_KEY" -X POST localhost:8888/plugin/access/exploit -d '{"paw":"$PAW","ability_id":"$ABILITY_ID","obfuscator":"plain-text"}'
```
> The obfuscator is optional: without it, the default of an operation is used (*plain-text*). The facts are optional too. They are a list of objects, each with a `trait` and a `value`, and fill in the variables that the chosen ability requires.
```
{"paw":"$PAW","ability_id":"$ABILITY_ID","obfuscator":"base64","facts":[{"trait":"username","value":"admin"},{"trait":"password", "value":"123"}]}
```

## Adversaries

View all abilities for a specific adversary_id (the UUID of the adversary).
```
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/rest' -H 'Content-Type: application/json' -d '{"index":"adversaries","adversary_id":"$adversary_id"}'
```

View all abilities for all adversaries.
```
curl -H "KEY:$API_KEY" 'http://localhost:8888/api/rest' -H 'Content-Type: application/json' -d '{"index":"adversaries"}'
```

## Operations

#### DELETE

Delete any operation.
```bash
curl -H "KEY:$API_KEY" -X DELETE http://localhost:8888/api/rest -d '{"index":"operations","id":"$operation_id"}'
```

#### POST

Change the state of any operation. In addition to finished, you can also use: paused, run_one_link or running.

After `finished`, the operation first waits for the commands that agents still run, and then cleans up. It saves its fact source and its event log only after that, so do not read them at once.
```bash
curl -X POST -H "KEY:$API_KEY" http://localhost:8888/api/rest -d '{"index":"operation", "op_id":"$operation_id", "state":"finished"}'
```

#### PUT

Create a new operation. All that is required is the operation name, similar to creating a new operation
in the browser.
```bash
curl -X PUT -H "KEY:$API_KEY" http://127.0.0.1:8888/api/rest -d '{"index":"operations","name":"testoperation1"}'
```
Optionally, you can include:

1) group (defaults to empty string)
2) adversary_id (defaults to empty string): without it, or with an ID that does not exist, the operation has an empty profile
3) planner (defaults to *atomic*)
4) source (defaults to *basic*)
5) jitter (defaults to *2/8*)
6) obfuscator (defaults to *plain-text*)
7) visibility (defaults to *50*)
8) autonomous (defaults to *1*)
9) auto_close (defaults to *0*)
10) use_learning_parsers (defaults to *0*)
11) state (defaults to *running*)

To learn more about these options, read about [operations](Basic-Usage.md#operations).

## /file/upload

Files can be uploaded to Caldera by POST'ing a file to the /file/upload endpoint. Uploaded files will be put in the `exfil_dir` location specified in the [configuration file](Server-Configuration.md#configuration-file).

The `X-Request-Id` header has to be `<agent_hostname>-<agent_paw_print>` of an agent that the server knows. Otherwise the server answers with status 400 and does not keep the file.

#### Example (linux)
```bash
curl -F 'data=@path/to/file' --header "X-Request-Id:`hostname`-#{paw}" http://localhost:8888/file/upload
```

## /file/download

Files can be downloaded from Caldera through the /file/download endpoint. This endpoint requires an HTTP header called "file" with the file name as the value. When a file is requested, Caldera will look inside its own payload directory (`data/payloads`) and those of the enabled plugins until it finds a file matching the name.

Files can also be downloaded indirectly through the [payload block of an ability](Learning-the-terminology.md).

> Additionally, the [Sandcat plugin](Plugin-library.md) delivery commands utilize the file download endpoint to drop the agent on a host

#### Example
```bash
curl -X POST -H "file:wifi.sh" http://localhost:8888/file/download > wifi.sh
```
