# Headless MODAL on ai.amsab.be

This deployment uses Docker Engine and Docker Compose v2.24.4 or later on Debian 13 (Trixie). The app and API share one browser address, `http://ai.amsab.be:4210`. The VM's existing Ollama keeps host port `11434`. MODAL runs its own Ollama on the Compose network at `http://ollama:11434`.

## Prepare the VM

Deploy `modal-amsab-custom` from the `amsab-ish` fork at `/usr/local/ai/modal-headless`. Keep `origin` pointed at the original `AboutCodingBE` repository and `fork` pointed at `amsab-ish`. For a fresh installation, run the following in a shell with access to both repositories and permission to create the checkout. [Amsab deployment branch](https://github.com/amsab-ish/modal-docker-monorepo/tree/modal-amsab-custom)

```bash
git clone https://github.com/AboutCodingBE/modal-docker-monorepo.git /usr/local/ai/modal-headless
cd /usr/local/ai/modal-headless
git remote add fork https://github.com/amsab-ish/modal-docker-monorepo.git
git fetch fork
git switch --track -c modal-amsab-custom fork/modal-amsab-custom
```

For an existing VM checkout, use the update steps below. If you need to install Docker Engine and the Compose plugin, follow the [Docker installation instructions for Debian](https://docs.docker.com/engine/install/debian/).

Set Docker Engine's `data-root` to `/usr/local/ai/docker` in `/etc/docker/daemon.json` before building. This puts Docker's build cache and daemon data under `/usr/local/ai`. If Docker uses the separate containerd image store, also set the top-level `root = "/usr/local/ai/containerd"` in `/etc/containerd/config.toml`. Merge these settings into the existing configuration. If either daemon already stores data elsewhere, migrate that data before switching roots so existing containers and images stay available. Restart the affected daemons after applying the changes. [Docker daemon storage documentation](https://docs.docker.com/engine/daemon/#daemon-data-directory)

Run the following as the account that will maintain MODAL. The export directory is writable by this account's numeric UID and GID. Keep the input folders and files readable by that UID or GID.

```bash
cd /usr/local/ai/modal-headless
sudo mkdir -p /usr/local/ai/modal-upload-dir /usr/local/ai/modal-state/exports
sudo chown "$(id -u):$(id -g)" /usr/local/ai/modal-state/exports
if [ ! -e .env ]; then cp .env.headless.example .env; fi
id -u
id -g
```

In the project-root `.env`, use these values and set `MODAL_UID` and `MODAL_GID` to the numbers printed above if they differ from the defaults of `1000`.

```dotenv
COMPOSE_FILE=docker-compose.prod.yml:docker-compose.headless.yml
ARCHIVE_ROOT_HOST=../modal-upload-dir
MODAL_STATE_DIR=/usr/local/ai/modal-state
MODAL_HTTP_PORT=4210
```

The relative archive mount points to `/usr/local/ai/modal-upload-dir`. Compose stores PostgreSQL data, Ollama models, backend logs, and exports under `/usr/local/ai/modal-state`.

## Start and verify

Deploy the full set of headless source changes to the VM before building. Compose needs the new `agent/Dockerfile` and `frontend/src/environments/environment.headless.ts` alongside the updated source files.

```bash
ls -l agent/Dockerfile frontend/src/environments/environment.headless.ts
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec ollama ollama pull gemma3:1b
docker compose exec ollama ollama pull qwen3-embedding:0.6b
docker compose ps
curl -fsS http://127.0.0.1:4210/api/health
```

From a LAN browser, open `http://ai.amsab.be:4210`. LAN DNS must resolve `ai.amsab.be` to the VM. The frontend is the sole published service. If the VM has multiple network interfaces, set `MODAL_HTTP_BIND` to the VM's LAN IP and use that IP for the health check. Keep the web port reachable only from the intended LAN since MODAL has no login. If restricting access at the VM firewall, use rules that apply to Docker-published ports. To serve the app at `http://ai.amsab.be` directly, set `MODAL_HTTP_PORT=80` if that port is available and use port `80` for the health check. [Docker port publishing and firewall rules](https://docs.docker.com/engine/network/packet-filtering-firewalls/)

## Merge and deploy future updates

Start with a clean working tree. If your VM checkout still points `fork` at the former personal fork, update that remote once from `/usr/local/ai/modal-headless`:

```bash
git remote set-url fork https://github.com/amsab-ish/modal-docker-monorepo.git
```

Check that `origin` points to `AboutCodingBE/modal-docker-monorepo` and `fork` points to `amsab-ish/modal-docker-monorepo`. Run these commands on the VM to bring the local branch up to date with the fork before merging upstream changes.

```bash
cd /usr/local/ai/modal-headless
git status --short --branch
git remote -v
git switch modal-amsab-custom
git fetch fork
git merge --ff-only fork/modal-amsab-custom
git fetch origin
git merge origin/main
```

If Git reports divergence during the fast-forward or conflicts during the upstream merge, stop and resolve them before proceeding. Check the headless Compose overrides, archive path handling, and browser upload build settings when resolving conflicts. Keep the VM's existing `.env` and check for any new settings in `.env.headless.example`. Review upstream database migration notes and back up PostgreSQL before deploying schema changes.

Push the merged branch to your fork, then rebuild and check the stack.

```bash
git push -u fork modal-amsab-custom
```

```bash
docker compose config --quiet
docker compose --progress plain up -d --build --wait
docker compose ps
curl -fsS http://127.0.0.1:4210/api/health
```

Use the configured bind address and port in the health check if they differ from the defaults. From the LAN, open MODAL and verify that an existing archive is visible and a test folder can be ingested. Archive files, database data, models, and exports remain in the VM's existing storage directories across rebuilds.

## Upgrade Ollama on an existing deployment

If a model pull returns HTTP `412` and asks for a newer Ollama version, use the updated headless Compose file. If you have an older `MODAL_OLLAMA_IMAGE` override in `.env`, update it to `ollama/ollama:0.40.19` or remove the override to use the default. Run these commands from `/usr/local/ai/modal-headless`.

```bash
docker compose pull ollama
docker compose up -d --no-deps --force-recreate ollama
docker compose exec ollama ollama --version
docker compose exec ollama ollama pull gemma3:1b
```

Compose replaces only MODAL's Ollama container. Its existing models stay in the bind-mounted model directory and the VM's separate Ollama service keeps host port `11434`.

## Ingest and export

Stage each archive in a folder inside `/usr/local/ai/modal-upload-dir`. For example, place files in `/usr/local/ai/modal-upload-dir/Project_Antwerpen_2026` and enter `Project_Antwerpen_2026` as the archive folder in MODAL. The server's full path also works. The VM uses that stored folder for later OCR checks. Exports are written on the VM under `/usr/local/ai/modal-state/exports`.

Use `docker compose logs -f` to view service logs or `docker compose down` to stop MODAL. The bind-mounted data remains under `/usr/local/ai`.
