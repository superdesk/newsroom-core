# Setting up newsroom for development

## Repositories

Use `develop` branches of `newsroom-core` and `newsroom-app` repositories.

## Install dependencies

* docker engine - follow instructions at https://docs.docker.com/engine/install/ubuntu
* `sudo apt install docker-compose`
* `sudo apt install git`
* `sudo apt install python3.10-venv` (may vary depending on python version)
* `sudo apt-get install python3-dev`
* `sudo apt install nodejs`
* `sudo apt install npm`
* `sudo npm install -g n`
* use node 14 - `sudo n 14`

## Setup and link newsroom-core client
* navigate to `newsroom-core`
* `npm install`
* `npm link`

## Start client (needs to be started before back-end server)
* navigate to `newsroom-app/client`
* `npm install`
* `npm link newsroom-core`
* `npm start`

## Start server

There are two options, if you only need to develop UI go for A,
otherwise B.

### A) Start server via docker
* navigate to `newsroom-app`
* `docker-compose up server`

#### Updating local server after pulling new code via git
* `docker-compose stop`
* `docker-compose build --no-cache server`

### B) Running the server in dev mode

#### Starting required services via docker (redis, mongo, elastic)
* navigate to `newsroom-app`
* `docker-compose up redis mongo elastic`

#### Create .env file
* navigate to `newsroom-app/server`
* create .env file with the following contents:

```
WEBPACK_ASSETS_URL=http://localhost:8080
WEBPACK_SERVER_URL=http://localhost:8080
SECRET_KEY=newsroom
```

#### Start local server
* navigate to `newsroom-app`
* `cd server`
* create virtual environment `python3 -m venv env`
* activate virtual environment `source env/bin/activate`
* install python dependencies - `pip install -Ur requirements.txt`
* link local server - `pip install -Ue <path-to-newsroom-core>`
* prepare system including elastic `python manage.py initialize_data`
* create a user - `python manage.py create_user admin@example.com admin John Doe true`
* `python manage.py elastic_init`
* start server - `honcho start -p 5050`

#### Updating local server after pulling new code via git

After fetching latest code run the following commands:

* `python manage.py data_upgrade`
* `python manage.py schema_migrate || true `

It will run database migrations when needed.

### HTTPS reverse proxy

When `CLIENT_URL` uses HTTPS, the web app and News API use Hypercorn's
`ProxyFixMiddleware` in legacy mode. The `PROXY_FIX_TRUSTED_HOPS` app setting
is read from the environment and defaults to `1`; set it to `0` to disable
forwarded-header trust. Configure the
proxy to overwrite `X-Forwarded-Proto` with the original external scheme.
The middleware also trusts `X-Forwarded-For` and `X-Forwarded-Host`, so the proxy
must sanitize those headers and the application must not be directly accessible
to untrusted clients. Deployments with multiple forwarding proxies must set
`PROXY_FIX_TRUSTED_HOPS` to the number of proxies setting these headers
(for example, `PROXY_FIX_TRUSTED_HOPS=2`). Negative values are rejected.

Without `X-Forwarded-Proto`, the incoming request scheme is preserved; HTTPS
`CLIENT_URL` alone does not force HTTPS links during a request.

### Cache backend

`CACHE_TYPE` accepts Flask-Caching backend class names. The legacy names `null`,
`simple`, `redis`, and `filesystem` are translated to their class names;
other values, including custom import paths, are passed through unchanged.

### Debugging scheduled notification emails

The `newsroom.notifications.commands` logger records each scheduled run with a
`run_id`. INFO messages include per-user email attempts, template names, queued
item counts, send-call outcomes, queue clearing, and a summary of examined queues,
due users, completed send calls, skips, failures, and duration. User IDs are logged,
not recipient addresses or message bodies. Enable DEBUG for this logger to see
schedule-not-due skips with the user's timezone, configured times, and last run.

`send_completed` means the email send call returned without an exception, not
that a provider accepted or delivered the message. Check the run's
`mail_suppress_send` and `testing` settings; `mail_suppress_send=None` means it was
not explicitly configured, so the mail library's default applies. The mail
interface does not expose a provider message ID; use transport/provider logs to
confirm delivery. Existing behavior is unchanged: queues are also cleared when
user email preferences prevent sending, now explicitly logged as `email_skipped`.


## Setup Superdesk to publish news items to Newshub

### Create a subscriber

* Go to Superdesk settings -> Subscribers -> Add new
* Set "Target Type" to "All"
* Set "Sequence number settings" to 1 and 10.
* Click "Add new destination"
* Set "Format" to "Newsroom NINJS"
* Set "Delivery type" to "HTTP Push"
* Set "Resource URL" to "http://localhost:5050/push"
* Set "Assets URL" to "http://localhost:5050/push_binary"
* Set "Secret token" to "newsroom"
* Save destination
* Save subscriber

## Running local code against a remote instance

* Generate a SSH key if you don't have one already by running `ssh-keygen -t rsa`
* Share your public key with colleagues to get an account created on a test server
* Choose an instance you want to connect to and set `MONGO_DBNAME` environment variable in `newsroom-app/server/.env`. Example: `MONGO_DBNAME=nra-develop`
* Start **only redis** service via docker `docker-compose up redis`
* Run the following command in a terminal `ssh -L 9200:data-sd:9201 -L 27017:data-sd:27017 host7.sourcefabric.org` - it will connect to the test server and forward ports of mongo db and elastic search services
* start client and server using standard procedures (non-docker)


## Extensions API

Prerequisites:

* ensure `client/app.ts` file is present in the root repository. If it's not present, create an empty file.
* ensure `client/tsconfig.json` is present in the root repository. If it's not present, copy it from `newsroom-app`.

To enable extensions open `client/app.ts`, import and call `registerExtensions` function from `newsroom-core`.
