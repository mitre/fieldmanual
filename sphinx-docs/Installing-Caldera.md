# Installing Apache Caldera

Caldera can be installed in a few commands using the [concise installation instructions](#concise) and, optionally, be installed and run using a [docker container](#docker-deployment).

## Requirements

Caldera aims to support a wide range of target systems, the core requirements are listed below:

* Linux or MacOS operating system
* Python 3.11 or later (with pip3)
* Node.js 22.12 or later, to build the web interface. Node.js 26 LTS is recommended.
* A modern browser (Google Chrome is recommended)
* The packages listed in the [requirements file](https://github.com/apache/caldera/blob/master/requirements.txt), and those that the enabled plugins need

### Recommended

To set up a development environment for Caldera, and to dynamically compile agents, the following is recommended:

* GoLang 1.26+ (for optimal agent functionality); GoLang 1.21 to 1.25 also works when the computer has Internet access, because it then downloads the newer version by itself
* Hardware: 8GB+ RAM and 2+ CPUs
* The packages listed in the [dev requirements file](https://github.com/apache/caldera/blob/master/requirements-dev.txt)

## Installation

### Get a release

Official releases of Apache Caldera are source packages. Download `apache-caldera-x.x.x-incubating-src.tar.gz` from the [Apache download servers](https://www.apache.org/dyn/closer.lua/incubator/caldera/), where x.x.x is the version, [check it](https://www.apache.org/info/verification.html) and unpack it. It holds the core system only. The commands that fetch the plugins of that version are in its `README.md`, under "Get a release".

### Concise

First [get a release](#get-a-release) and fetch its plugins. Then run these commands in its top directory:

```sh
pip3 install -r requirements.txt
pip3 install -r plugins/fieldmanual/requirements.txt
pip3 install -r plugins/training/requirements.txt
pip3 install lxml==6.2.1
python3 server.py --insecure --build
```

### Step-by-step Explanation

Start by [getting a release](#get-a-release) with its plugins.

To work on Caldera itself, clone the Git repository instead. `--recursive` also fetches the plugins, and `--branch` gives you the code of a released version (in x.x.x format). Without `--branch` you get unreleased code, which may have bugs:

```sh
git clone https://github.com/apache/caldera.git --recursive --branch x.x.x
```

Then go to the top directory of the package or of the clone:

```sh
cd caldera   # source package: cd apache-caldera-x.x.x-incubating
```

Next, install the pip requirements. We recommend a Python virtual environment for them (`python3 -m venv .calderavenv`, then `source .calderavenv/bin/activate`):

```sh
pip3 install -r requirements.txt
```

The fieldmanual, training and debrief plugins are enabled by default and need packages of their own. The fieldmanual plugin builds this documentation with them; the other two do not load without them. Debrief needs `lxml`, and `reportlab` from the requirements of the training plugin:

```sh
pip3 install -r plugins/fieldmanual/requirements.txt
pip3 install -r plugins/training/requirements.txt
pip3 install lxml==6.2.1
```

If you enable another plugin that has a `requirements.txt`, install that file in the same way.

Finally, start the server (optionally with startup [flags](Server-Configuration.md#startup-parameters) for additional logging):

```sh
python3 server.py --build
```

The `--build` argument is only required on the first boot of the Caldera server, or when latest changes are pulled.

Once started, log in to http://localhost:8888 as the user `red` with the password shown on screen at the first server start.

To learn how to use Caldera, navigate to the Training plugin and complete the capture-the-flag style course.

## Updating

The `README.md` of the new version has the complete steps, under "Update an installation". In short:

1. Stop the server and keep a copy of the whole `caldera` directory. An older version may not be able to read what a newer one has saved, so the copy is your way back.
1. Get the new version. A new source package goes into a directory of its own; fetch its plugins and copy your `conf` and `data` directories into it, as its `README.md` says. In a Git clone, run this with the new version for x.x.x. The first line sets your changes to Caldera's own files aside (the `README.md` says how to bring them back), and the last one updates the plugins:
   ```sh
   git stash && git submodule foreach 'git stash'
   git fetch https://github.com/apache/caldera.git tag x.x.x
   git checkout x.x.x
   git submodule update --init --recursive
   ```
1. In your virtual environment, install the packages again with all `pip3 install` commands of the [installation](#step-by-step-explanation).
1. Check the result with the doctor:
   ```sh
   python3 -B -m app.utility.doctor
   ```
   No line may start with `[FAIL]`, except the one of `web-ui`, which the next step puts right. A `[WARN]` line about the `requirements.txt` of fieldmanual, training or debrief means that packages of this plugin are missing or in the wrong version; only `svglib` is optional.
1. Start the server with `--build`.

With old packages, the server can stop at once, or start without some functions. For example, when AsyncSSH is too old, the log says `Error starting SSH server` and there is no [SSH tunnel](C2-Tunneling.md). After about 45 seconds, the agents that use the tunnel then contact the address of the server directly, in plain HTTP if it starts with `http://`. They also do this after three failed contacts while the server is away, as in an update, and do not go back to the tunnel by themselves: start them again.

Without `--build`, a Git clone keeps showing the web interface that was built last. A new source package then has no web interface.

## Docker Deployment

Caldera can be installed and run in a Docker container.

Start by [getting a release](#get-a-release) with its plugins, or clone the Git repository in that version:

```sh
git clone https://github.com/apache/caldera.git --recursive --branch x.x.x
```

Next, build the docker image in the top directory of the package or of the clone, changing the image tag as desired.

```sh
cd caldera   # source package: cd apache-caldera-x.x.x-incubating
docker build . -t caldera:server
```

Alternatively, you can use the `docker-compose.yml` file by running:

```sh
docker-compose build
```

Finally, run the docker Caldera server, changing port forwarding as required.  More information on Caldera's configuration is [available here](Server-Configuration.md#configuration-file).

```sh
docker run -p 7010:7010 -p 7011:7011/udp -p 7012:7012 -p 8888:8888 caldera:server
```

To gracefully terminate your docker container, do the following:

```
# Find the container ID for your docker container running Caldera
docker ps

# Send interrupt signal, e.g. "docker kill --signal=SIGINT 5b9220dd9c0f"
docker kill --signal=SIGINT [container ID]
```

## Offline Installation

It is possible to use pip to install Caldera on a server without internet access. Dependencies will be downloaded to a machine with internet access, then copied to the offline server and installed.

To minimize issues with this approach, the internet machine's platform and Python version should match the offline server: the same operating system in the same version, and the same version of Python.

Run the following commands on the machine with internet access. The first one clones the Caldera repository with its plugins, in the version x.x.x. Leave it out if you have [a release](#get-a-release) with its plugins, and name its directory `caldera`. The others download the dependencies using pip:

```sh
git clone https://github.com/apache/caldera.git --recursive --branch x.x.x
mkdir caldera/python_deps
pip3 download -r caldera/requirements.txt -r caldera/plugins/fieldmanual/requirements.txt -r caldera/plugins/training/requirements.txt lxml==6.2.1 --dest caldera/python_deps
```

The `caldera` directory now needs to be copied to the offline server (via `scp`, sneakernet, etc).

On the offline server, the dependencies can then be installed with `pip3`:

```sh
pip3 install -r caldera/requirements.txt -r caldera/plugins/fieldmanual/requirements.txt -r caldera/plugins/training/requirements.txt lxml==6.2.1 --no-index --find-links caldera/python_deps
```

Caldera can then be started as usual on the offline server:

```sh
cd caldera
python3 server.py
```

Leave out `--build` there, because it downloads packages with npm. Instead, build the web interface on the machine with internet access, before you copy the `caldera` directory:

```sh
cd caldera/plugins/magma
npm install
npm run build
```
