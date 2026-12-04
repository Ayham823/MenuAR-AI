# CR-017 two-physical-host verification drill

Run this only after the owner identifies two distinct authorized physical computers and approves exchanging these generated synthetic packets. A and B are minimum verification participants, with no device cap. Each operator creates an independent checkout and fresh directory. A same-host rehearsal is useful for command checking and does not satisfy this drill. Use no historical or restricted payloads.

## 1. Pin the checkout and run the baseline

Set EXPECTED_HEAD to the exact reviewed PR head independently obtained from PR #178. The following commands use a fresh checkout and the existing approved Git credentials. In PowerShell set the variable with the first line. In Bash omit the initial dollar sign on the assignment. Stop if any command fails or the head differs.

~~~powershell
$EXPECTED_HEAD = '<full reviewed PR head>'
~~~

~~~bash
EXPECTED_HEAD='<full reviewed PR head>'
~~~

On both devices:

~~~text
git clone --branch chore/cr-017-multi-device-readiness https://github.com/Ayham823/MenuAR-AI.git MenuAR-AI-CR017-check
cd MenuAR-AI-CR017-check
git switch --detach $EXPECTED_HEAD
git rev-parse HEAD
git status --short
uv sync --locked
uv lock --check
uv run --locked --no-sync python -m unittest discover -s tests -v
npm --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm --prefix frontend run browser:install
uv run --locked --no-sync npm --prefix frontend test
~~~

Use the pinned Python 3.12 series, uv 0.13.0, and Node 22.17.1. An authorized Ubuntu host may use the existing approved Chromium system dependencies or follow [the frontend runbook](../../../frontend/README.md). Record checkout head, lock digests, OS, pipeline results and unique device label on both hosts. No OS or accelerator changes are part of this drill.

## 2. Provision a fresh private store on each computer

On A use these labels. On B reverse A/B, use the other scope and set PEER_SCOPE to A's scope. The scope strings and generated identity are synthetic identifiers. The token stays in the device's shell environment and is never copied or printed. Use a private checkout on a local filesystem supporting hard links. All paths below are inside a newly allocated ignored directory.

PowerShell:

~~~powershell
$LABEL = 'A'
$PEER = 'B'
$SCOPE = '11111111111111111111111111111111'
$PEER_SCOPE = '22222222222222222222222222222222'
$DRILL = ".local/cr017-$LABEL"
if (Test-Path $DRILL) { throw 'Choose a fresh drill directory' }
New-Item -ItemType Directory -Path $DRILL -Force | Out-Null
$env:MENUAR_DATA_DIR = "$DRILL/store"
$IDENTITY = (uv run --locked --no-sync python -c "from uuid import uuid4; print(uuid4().hex)")
$env:MENUAR_ACCESS_TOKEN = (uv run --locked --no-sync python -c "import secrets; print(secrets.token_urlsafe(32))")
~~~

Bash:

~~~bash
LABEL=A
PEER=B
SCOPE=11111111111111111111111111111111
PEER_SCOPE=22222222222222222222222222222222
DRILL=".local/cr017-$LABEL"
mkdir -p .local
mkdir "$DRILL" || exit 1
export MENUAR_DATA_DIR="$DRILL/store"
IDENTITY="$(uv run --locked --no-sync python -c 'from uuid import uuid4; print(uuid4().hex)')"
export MENUAR_ACCESS_TOKEN="$(uv run --locked --no-sync python -c 'import secrets; print(secrets.token_urlsafe(32))')"
~~~

## 3. Generate and export from A and from B

Run these commands on both devices once. The generator authors one JSON evidence file and one minimal GLB using only the public synthetic label. It records the committed lockfile digests and exact Git head.

~~~text
uv run --locked --no-sync python -m backend.admin grant $IDENTITY $SCOPE research development operator
uv run --locked --no-sync python -m backend.exchange_fixture --scope $SCOPE generate --recipient $PEER_SCOPE --label $LABEL "$DRILL/outbound-spec.json"
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE export "$DRILL/outbound-spec.json" "$DRILL/outbound-$LABEL.json"
~~~

Write down the returned export_id, sha256 and size_bytes. Provide the receiver with the origin scope, sender identity, expected recipient, and the approved digest through a separately authenticated owner-approved channel. Transfer only the generated outbound packet to the other host's private inbox as inbound-<origin label>.json. Authenticate and review the exact outbound packet and its purpose before approval. Never derive approval solely from the incoming file. Keep tokens, raw database files, sidecars and the source host's store local.

## 4. Import, replay, and verify in both directions

Set PEER_IDENTITY and PEER_SHA from the authenticated approval. In PowerShell prefix assignments with a dollar sign. Stop if the supplied approval is incomplete or any command fails. Both sides must verify that the received packet's commit and both locks match their independently checked-out environment.

~~~text
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE import "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA --sender $PEER_IDENTITY --source-scope $PEER_SCOPE
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE import "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA --sender $PEER_IDENTITY --source-scope $PEER_SCOPE
uv run --locked --no-sync python -m backend.exchange_fixture --scope $SCOPE verify "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA
~~~

The two import receipts must match, including local artifact IDs, and the verification command must return those same committed IDs. Record the packet SHA, item size and SHA, role, original and local IDs, lineage, both lock hashes and code head. Share only redacted evidence or receipt summaries approved by the owner.

For a denial exercise, deliberately pass a different valid-looking sender ID without modifying the packet. Expect nonzero exit with exchange_scope_or_sender_denied. Verify the accepted receipt again afterward.

~~~text
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE import "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA --sender 00000000000000000000000000000000 --source-scope $PEER_SCOPE
uv run --locked --no-sync python -m backend.exchange_fixture --scope $SCOPE verify "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA
~~~

For a conflict exercise, the origin operator sets EXPORT_ID to the earlier outbound export_id and generates a separately approved packet under that same export ID with different synthetic content. Keep both originals. Transfer the new file as conflict-<origin label>.json and obtain the separately approved CONFLICT_SHA. The receiving import must return nonzero with idempotency_conflict. The accepted receipt must still verify.

~~~text
uv run --locked --no-sync python -m backend.exchange_fixture --scope $SCOPE generate --recipient $PEER_SCOPE --label "$LABEL-conflict" --export-id $EXPORT_ID "$DRILL/conflict-spec.json"
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE export "$DRILL/conflict-spec.json" "$DRILL/conflict-$LABEL.json"
~~~

On the recipient after transfer:

~~~text
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE import "$DRILL/conflict-$PEER.json" --sha256 $CONFLICT_SHA --sender $PEER_IDENTITY --source-scope $PEER_SCOPE
uv run --locked --no-sync python -m backend.exchange_fixture --scope $SCOPE verify "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA
~~~

## 5. Restore into a fresh local path on each computer

Require the restore path to be absent. Generate a new token and provision the same intended receiving scope in the new empty store. The restore reads the approved packet, not a live SQLite store.

PowerShell:

~~~powershell
if (Test-Path "$DRILL/restore") { throw 'Choose a fresh restore path' }
$env:MENUAR_DATA_DIR = "$DRILL/restore"
$env:MENUAR_ACCESS_TOKEN = (uv run --locked --no-sync python -c "import secrets; print(secrets.token_urlsafe(32))")
~~~

Bash:

~~~bash
test ! -e "$DRILL/restore" || exit 1
export MENUAR_DATA_DIR="$DRILL/restore"
export MENUAR_ACCESS_TOKEN="$(uv run --locked --no-sync python -c 'import secrets; print(secrets.token_urlsafe(32))')"
~~~

On both:

~~~text
uv run --locked --no-sync python -m backend.admin grant $IDENTITY $SCOPE research development operator
uv run --locked --no-sync python -m backend.exchange --scope $SCOPE import "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA --sender $PEER_IDENTITY --source-scope $PEER_SCOPE
uv run --locked --no-sync python -m backend.exchange_fixture --scope $SCOPE verify "$DRILL/inbound-$PEER.json" --sha256 $PEER_SHA
~~~

Verify equal original IDs, sender and scope pins, sizes, hashes and lineage. The restored local artifact IDs are freshly allocated. Leave all files in place and close the shell to discard the in-memory token. Record both hosts' outcomes in the [acceptance evidence record](ACCEPTANCE.md) and obtain independent reviewer disposition before claiming physical acceptance. Pending protection, Linux recovery, backup custody, Windows patch eligibility and weight licensing remain separately open. Stage 13 stays held.
