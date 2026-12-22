# Adversary Profile Steps

An adversary profile lists the steps that an operation runs, in order. A step can be a plain ability, as in older
versions of Caldera, or an ability with its own values. With values, one ability can be used several times in a profile,
each time with a different target: for example the same file search for PDF files, then for Word files.

This page explains:

- [how a step is written](#steps-in-a-profile) and [what its values do](#step-values);
- [step groups](#step-groups-one-step-several-uses), [one ability in several places](#one-ability-in-several-places),
  and [copying and moving steps](#editing-steps-in-the-web-interface) in the web interface;
- [which planners can run such profiles](#running-a-profile-that-has-step-values);
- [what happens to older profiles and on older servers](#older-profiles-and-older-servers), and
  [what the API and the operation report show](#api-and-operation-report);
- [how to read the results of an operation as a ladder](#reading-the-results-ladder).

```{warning}
Profiles with step values need a Caldera server and web interface that support them. An older server (5.3.0 and
before) refuses them, and a refused file in its data folders stops the loading of the data after it. The Import of an
older web interface saves such a file damaged, without a message. See
[Older profiles and older servers](#older-profiles-and-older-servers).
```

## Steps in a profile

The steps are kept in `atomic_ordering`. Each entry is one of:

1. **A plain ability ID**, exactly as before:

   ```yaml
   atomic_ordering:
     - 52177cc1-b9ab-4411-ac21-2eadc4b5d3b8  # List Directory
   ```

2. **A step object**: the ability ID and the step's `metadata`:

   ```yaml
   atomic_ordering:
     - ability_id: 90c2efaa-8205-480d-8bb6-61d90dbaf81b  # Find files
       metadata:
         step_id: find-pdf
         group: find-documents
         executor_facts:
           linux:
             - trait: file.sensitive.extension
               value: pdf
           windows:
             - trait: file.sensitive.extension
               value: pdf
   ```

| Field | Required | Meaning |
|---|---|---|
| `ability_id` | yes | The ability that this step runs. |
| `metadata.step_id` | no | A name for the step, unique in the profile. The web interface always writes one. Without it, Caldera uses the step's position in the profile and does not write that into the profile. |
| `metadata.group` | no | Steps next to each other with the same group and the same ability are shown as **one step with several uses** (see [Step groups](#step-groups-one-step-several-uses)). It does not change how they run. |
| `metadata.executor_facts` | no | The values of this step for each system: `darwin`, `linux` and `windows`. Each system has a list of `trait` and `value` pairs, with at most one value per trait. |

A profile can mix plain IDs and step objects. A step that has no values, no group and no repeat is written as a plain ID,
so a profile edited in the web interface stays in the old form until you give a step values.

Caldera checks every step when a profile is saved. It refuses, with a message, a step without `ability_id`, an ability
ID that is not text, `executor_facts` that are not in the form above, an unknown system name, two values for one trait on
one system, and a `step_id` that is used twice. System names are compared without regard to case. Nothing is stored when
a step is refused.

A profile that saves can still be refused when an operation starts: see
[Running a profile that has step values](#running-a-profile-that-has-step-values).

## Step values

A value fills in a variable of the ability's command, such as `#{file.sensitive.extension}`, for this step only.

- **The step's value wins** over the facts of the operation. It applies to that step alone and never to another step.
- **A value is not a finding.** It is never stored as a fact that was found on a target, and never saved into a fact
  source.
- **Values are treated exactly like facts.** They are escaped in the same way, and the same rules, requirements and
  limits apply. Numbers become text. Special characters are escaped too, so a value such as `*.txt` is meant
  literally, not as a wildcard for every text file. What the command then does with the value depends on the
  ability.
- **Requirements still apply.** An ability with a requirement on a fact checks the step's value like any other fact.
  For example, Stockpile's `paw_provenance` requirement asks for a fact that the agent itself found, so a step value
  for that fact does not satisfy it and the step does not run.
- **Missing values:** if a step sets a variable for some systems but not for the agent's system, the step is
  **skipped** on that agent, and the operation report says why. It does not take the value from the operation's facts
  instead, because that could run the step against a different target than the one written. A variable that the step
  sets for no system comes from the operation's facts, as before.
- **Values are not secret.** Everyone who can see the profile can read them, and they appear in the commands and in the
  operation report. Do not enter passwords or keys.

## Step groups: one step, several uses

A group is several steps of one ability, next to each other, that belong together: one step with several uses. Each
use runs the ability once, with its own values. The web interface shows the group as one row with its uses listed below
it, and the results show the uses as 2a, 2b, 2c.

The examples on this page use abilities of the Stockpile plugin. Like any adversary profile, they act on the computers
of the agents: the first two search for files and copy up to three of the files they find into a folder named `staged`
in the agent's working folder, which the operation's clean-up removes. Run them only on computers meant for testing.

This example finds PDF, Word and Excel files with one step that uses the Find files ability three times
({download}`download <examples/adversary-steps/example-step-group.yml>`):

```{literalinclude} examples/adversary-steps/example-step-group.yml
:language: yaml
```

On a Linux agent, the three uses run `find / -name '*.pdf' ...`, `find / -name '*.docx' ...` and
`find / -name '*.xlsx' ...`, each once.

## One ability in several places

**Plain IDs:** if a profile lists the same plain ability ID twice, the ability runs only once, as it always has. The
Stockpile profile "Ransack" lists Find files twice, and it runs once.

**Step objects:** to run an ability again, at another place or with other values, use a step object with its own
`step_id`. Each such step runs once, even if two steps happen to produce the same command. This example looks for
configuration files first, named differently on each system, and for PDF files later
({download}`download <examples/adversary-steps/example-step-twice.yml>`):

```{literalinclude} examples/adversary-steps/example-step-twice.yml
:language: yaml
```

A **singleton** ability still runs a given command only once per operation, also when two steps ask for it. The
operation report gives that reason for the second step.

The last example sets a value for Linux and macOS only. On a Windows agent, the Find files step is skipped with the
reason "The step has no value for file.sensitive.extension on windows". The Discover Mail Server step has no values, so
it takes `target.org.domain` from the operation's fact source, as before
({download}`download <examples/adversary-steps/example-step-systems.yml>`):

```{literalinclude} examples/adversary-steps/example-step-systems.yml
:language: yaml
```

## Editing steps in the web interface

On the Adversaries page, each row of a profile is one step. A step with several uses lists them below its name, with
the value of each use for each system.

- **Values:** click a step to open it. For each use, the form shows every variable of the ability's commands and a
  field for each system. A field left empty on every system takes its value from the operation's facts. A field left
  empty on only some systems means that the step is skipped there, and the form says so.
- **Add another use** adds a use to the step. **Remove** takes one away. A step with one use left is no longer a group.
- **Copy** (the copy button of a row) adds a copy of the step, with all its uses and values. The copy gets new step IDs.
- **Move:** drag a step by its handle. A step moves with all its uses.
- **Save** sends the profile to the server. Steps that you did not change are sent back as they came, including fields
  that this version does not know.

The page also marks steps that will not run as written:

- an ability that is not on this server (the step is kept, so that the profile can be used on a server that has it);
- a plain ID that is listed before, which does not run again;
- a step with fields that this version does not know: such a profile can be saved but not started (see below).

**Export** writes the profile as a YAML file in the form shown above. **Import** reads files in this form and in the
old form. Tags and the objective survive the round trip. The plugin that a profile belongs to does not: Caldera sets it
from where the file is stored.

## Running a profile that has step values

Not every planner can run step objects. Each planner says whether it can, in the `supports_steps` field of its YAML
file (shown by `GET /api/v2/planners`). The atomic planner, and Stockpile's batch, buckets and look ahead planners, can.
The bayes and guided planners cannot. Caldera refuses to create an operation or a schedule that combines a profile with
step objects and a planner that cannot run them, and says why, for example:

```
The planner "bayes" does not support steps with their own values, and the profile "Example - find documents with one step" has such steps.
```

A scheduled operation that meets this when its time comes is not started, and the server log says why.

A planner that can run steps gets them in the order of the profile. The atomic planner runs them in that order; a planner
that chooses its own order, such as look ahead, still does. Profiles that hold only plain IDs run with every planner, as
before.

Caldera also refuses to start a profile with a field in a step that this version does not know, and names the field.
A misspelt or newer field that was silently ignored could run a step against a different target than the one written.

Each run of a scheduled operation takes its own copy of the profile when it starts, so editing the profile does not
change an operation that is already running.

If you write a planner, see [How to Build Planners](How-to-Build-Planners.md#profiles-with-step-values).

## Older profiles and older servers

**Older profiles load and save unchanged.** A profile that lists plain IDs keeps that form: nothing is turned into
step objects. The very old `phases` form still loads, as before.

**Each profile file loads on its own.** A file that Caldera refuses is logged with its name and does not stop the other
files, planners or fact sources from loading.

**Older Caldera servers (5.3.0 and before) cannot read step objects:**

- their API refuses such a profile with "Not a valid string";
- **do not copy such files into the data folders of an older server.** In 5.3.0, a refused profile file stops the
  loading of the data after it;
- **do not import such files with an older web interface.** Its import does not read nested YAML: it saves a damaged
  profile, with the values lost, and gives no message.

The example files start with a comment that says so.

## API and operation report

**The API:** `/api/v2/adversaries` takes and returns steps in the form above. A bad step is refused with status 422 and
a message that names `atomic_ordering`; nothing is stored. The older `/api/rest` interface answers 400 in the same case.

**Operation report:** each command of the report has a `step_id` when it belongs to a step object, and the report has
a list `skipped_steps` next to `skipped_abilities` (see [Operation Results](Operation-Results.md#operation-report)).

## Reading the results ladder

The Operations page has two buttons above the table of an operation: **Commands**, the table of commands as before, and
**Results**, which shows the operation step by step, as a ladder.

**Waiting for you.** While the operation runs in manual mode, each command that waits for approval is listed with its
text and two buttons, **Approve** and **Skip**.

**Counts.** At the top, three lines count the steps and the commands, for example:

```
2 of 3 steps started, 1 did not
3 commands: 2 worked, 1 timed out
Of the 3 commands that started: 1 detected, 1 not detected, 1 unknown
```

There is no score and no percentage. **Unknown** means that nobody has marked the command yet, or that the person who
checked could not tell. It never counts as not detected.

**The ladder.** Each rung is one step of the profile, numbered in profile order, with the ability's name and its
ATT&CK technique. The uses of a step group are listed under one rung as 2a, 2b, 2c. Under each step, one entry for each
command: its result and the computer it ran on. A step can have several commands on one computer, for example one for
each value of a fact:

| Shown | Meaning |
|---|---|
| ✓ Worked, ✗ Failed, ✗ Timed out, ? No answer | the result of the command, and the computer it ran on |
| ▶ Running, … Not yet taken by the agent, … Waiting for approval | the command has not finished |
| ⊘ Skipped | somebody decided not to run it, or it was more visible than the operation allows |
| ? Not known | the server reported a state that this page does not know; the state is shown as given |
| Taken by the agent, finished | the times of the command |
| `name = value` (where it came from) | the values the command used and where each came from: set in this step, found by another step (for example "found by step 1"), known at the start, imported, typed in by a person, or the default of the ability |
| Found | what the command found, at most ten values |
| Clean-up | not needed, not tried, not done yet, "done, not checked", confirmed, or failed |
| Seen by defenders? | the detection mark: Detected, Not detected or Unknown, with a note. **Save** stores it; earlier marks are kept and can be opened. A server that does not record marks shows "not recorded" |

A step that has no command stays on the ladder, with the reason for each computer, for example "No value for
host.file.path". Commands that belong to no step of the profile, such as commands added by hand, are listed below the
ladder under "Commands without a known step".

**Objective.** On the side: the purpose of the objective, each goal with whether it is reached and how much was found
(for example "1 of 2 found"), and the limits used. The default objective shows that there are no goals.

**Not recorded by this server.** A server that does not record some of this information (for example which step a
command came from, who approved or skipped a command, or whether defenders detected it) says so in a box on the side,
instead of guessing. If a profile lists the same ability twice and the server did not record which step a command came
from, its commands are listed below the steps, and none is assigned to a step. "Not recorded by this server" is about
what the server keeps; Unknown is a detection mark. Neither means that defenders missed a command.

**Export CSV** writes one line for each command and one for each step without a command: the step, the ability, the
values, the computer, the result, the reason, the times, everything that was found, the clean-up and the detection
mark.
