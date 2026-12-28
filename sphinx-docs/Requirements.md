# Requirements

Requirements are a mechanism used by Caldera to determine whether an ability should be run in the course of an
operation. By default, Caldera supplies several requirements [within the Stockpile plugin](https://github.com/mitre/stockpile/tree/master/app/requirements)
that can be used by an ability to ensure the ability only runs when the facts being used by the ability command meet
certain criteria.

Requirements are defined in a Python module and are then referenced inside an ability. All requirements must be provided
at least a `source` fact to enforce the defined requirement on. Depending on the requirement module, a requirement
module may also need an `edge` value and a `target` fact to be provided as arguments to enforce the defined requirement.

See [Relationships](Relationships.md) for more information on relationship `source`, `edge`, and `target` values.

## Available requirements

Stockpile brings eight requirements. To use one, put its name from the table at the end of the module path:

```yaml
  requirements:
    - plugins.stockpile.app.requirements.not_exists:
      - source: remote.host.fqdn
        edge: has_admin
```

| Requirement             | The ability only runs if                    | Fields                       |
| ----------------------- | ------------------------------------------- | ---------------------------- |
| `basic`                 | the fact has the relationship               | `source`, `edge`, (`target`) |
| `req_like`              | like `basic`, with a similar target         | `source`, `edge`, (`target`) |
| `not_exists`            | the fact does not have the relationship     | `source`, `edge`, (`target`) |
| `paw_provenance`        | this agent found the fact                   | `source`                     |
| `reachable`             | the fact was linked from this agent's host  | `source`                     |
| `no_backwards_movement` | the host in the fact has no active agent    | `source`                     |
| `existential`           | this agent found at least one such fact     | `source`, (`edge`)           |
| `universal`             | all such facts have the relationship        | `source`, `edge`             |

Fields in brackets are optional. "The fact" is the `source` fact that the command uses. `existential` and `universal`
look at all `source` facts the agent has found, also when the command does not use them.

One example for each:

- `basic` with `host.user.name`, `has_password` and `host.user.password` only tries a user name with its own password.
- `req_like` with `remote.host.fqdn`, `has_admin` and `domain.user.name` also accepts `CORP\bob.smith` when the known
  admin is `CORP\bob`. One value has to start with the other, or contain the same domain and user name.
- `not_exists` with `remote.host.fqdn` and `has_admin` skips hosts that already have a known admin.
- `paw_provenance` with `host.file.path` keeps an agent from using file paths that were found on another host.
- `reachable` with `remote.host.fqdn` only uses hosts that have a relationship found from the agent's own host. The
  abilities in Stockpile also give an `edge` here, but it is not checked.
- `no_backwards_movement` with `remote.host.fqdn` skips `db01.corp.local` when there is already an active agent on `DB01`.
- `existential` with `host.user.name` and `has_password` waits until the agent has found a user with a password.
- `universal` with `host.user.name` and `has_password` does not run while the agent knows a user without a password. It
  does run when the agent has not found any user yet.

If an ability has more than one requirement, all of them must be met. They are checked for each combination of facts the
command could use, so the same ability can run with some facts and be skipped with others. A command that uses no facts
is not checked.


## Example

Let's look at the **Impersonate User** ability from Stockpile as an example.

```yaml
- id: 3796a00b-b11d-4731-b4ca-275a07d83299
  name: Impersonate user
  description: Run an application as a different user
  tactic: execution
  technique:
    attack_id: T1059.001
    name: "Command and Scripting Interpreter: PowerShell"
  platforms:
    windows:
      psh:
        command: |
          $job = Start-Job -ScriptBlock {
            $username = '#{host.user.name}';
            $password = '#{host.user.password}';
            $securePassword = ConvertTo-SecureString $password -AsPlainText -Force;
            $credential = New-Object System.Management.Automation.PSCredential $username, $securePassword;
            Start-Process Notepad.exe -NoNewWindow -PassThru -Credential $credential;
          };
          Receive-Job -Job $job -Wait;
  requirements:
    - plugins.stockpile.app.requirements.paw_provenance:
      - source: host.user.name
    - plugins.stockpile.app.requirements.basic:
      - source: host.user.name
        edge: has_password
        target: host.user.password
```

Notice in the ability command, two facts `host.user.name` and `host.user.password` will be used. The `paw_provenance`
requirement enforces that only `host.user.name` facts that were discovered by the agent running the ability can be used
(i.e. fact originated from the same `paw`). In the scenario this ability is run against two agents on two different
hosts where multiple `host.user.name` and `host.user.password` facts were discovered, the `paw_provenance` prevents
facts discovered by the first agent on the first host from being used by the second agent on the second host. This
ensures facts discovered locally on one host are only used on the host where those facts would apply, such as in the
scenario the `host.user.name` is a local account that only exists on the host it was discovered on. Other possible
usages could apply the `paw_provenance` requirement to files discovered, file paths, and running processes, all of
which would be discovered information that should only be used by the host they were discovered on and not globally by
other agents running on other hosts in an operation.

Additionally, the `basic` requirement enforces that only `host.user.name` facts with an existing `has_password`
relationship to an existing `host.user.password` fact may be used. Brute forcing all available combinations of
`host.user.name` facts and `host.user.password` facts could result in high numbers of failed login attempts or locking
out an account entirely. The `basic` requirement ensures that the user and password combination used has a high chance
of success since the combination's relationship has already been established by a previous ability.

The combined effect these requirements have ensures that the Caldera operation will only attempt reliable combinations
of `host.user.name` and `host.user.password` facts specific to the agent running the ability, instead of arbitrarily
attempting all possible combinations of `host.user.name` and `host.user.password` facts available to the agent.
