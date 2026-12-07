# Sessions

With `App(sessions=True)`, one running App serves several people at once, each with their
own scene, workspaces and plugin data, while `app.py` and the plugins stay one instance
for everyone. Each browser is a **session** with its own **`State`**.

```mermaid
flowchart TB
    App["App + plugins: one instance, the same code for everyone"]
    subgraph A["session A: browser A"]
        A1(["tab 1"])
        A2(["tab 2"])
    end
    subgraph B["session B: browser B"]
        B1(["tab"])
    end
    D[("default session: everyone's<br/>what app.py adds at startup")]
    App --- A
    App --- B
    A -. sees .-> D
    B -. sees .-> D
```

## State: everything a client has

A `State` holds everything one client of the App has: its workspaces and the registries
that map what the browser refers to (a guid) to the live Python objects. It replaces the
App's `workspaces` dictionary and the `Inbox`'s registries, which kept the same data in
two places.

```mermaid
flowchart LR
    App["App"] --> State
    subgraph State["State"]
        direction TB
        W["workspaces<br/>main, beam_1, ..."]
        R["geometry · materials · metadata<br/>object_actions · brep_viewmeshes"]
        A["buttons · actions"]
    end
    WS["Workspace.add_geometry, add_ui_element, ..."] -- registers into --> State
    Inbox["Inbox: a message from the browser"] -- resolves guids with --> State
```

- Each `Workspace` registers what it shows into its `State` (`workspace.state`).
- The `Inbox` resolves incoming messages with the same `State`. Its old attributes
  (`inbox.geometry_registry`, `inbox.buttons`, ...) are views onto the `State`, so code
  reading them keeps working.
- A `Remote` keeps a `State` of its own.

```python
app = App()
box = Box(1)
app.add_geometry(box)

state = app.main.state
state.geometry[str(box.guid)] is box  # True
app.workspaces is state.workspaces    # True
```

Nothing changes in behaviour: one App still has one `State`, shared by every browser tab.

## Sessions: a State for each client

A **session** is one client of the App: a browser, with all its tabs, or a `Remote`. Each
session has its own `State`. The App and its plugins stay **one instance for everyone**;
only the session changes.

```mermaid
flowchart TD
    App["App + plugins<br/>one instance, the same code for everyone"]
    App --> SM["app.sessions: SessionManager"]
    SM --> D["default session<br/>everyone's, never expires"]
    SM --> A["session A"]
    SM --> B["session B"]
    A --> SA["State"]
    B --> SB["State"]
    D --> SD["State"]
    SA --> WA1["workspace main"]
    SA --> WA2["workspace beam_1"]
    WA1 --> T1(["tab 1"])
    WA1 --> T2(["tab 2"])
    WA2 --> T3(["tab 3"])
```

| Level | What it is |
|---|---|
| App + plugins | one object each, shared by every session: settings, callbacks, links between plugins |
| `Session` | one client: its id, when it was last seen, its open tabs, and its `State` |
| `State` | everything that client has: workspaces, registries, actions, the plugins' data |
| `Workspace` | one view of that client (`main`, `beam_1`, ...), shown in one or more tabs |
| Connection | one WebSocket; it comes and goes |

A session is not a workspace: it has all the App's features, several workspaces included.

### The default session

There is always a **default session**, which never expires. Until sessions are switched on,
every client is in it, so an App has one `State` as before. What is added outside of any
session (at startup, in `app.py`) goes into the default session's `State` and is
**everyone's**: every session gets the buttons and actions registered there, and a shared
callback runs with the clicking session bound.

### Finding the current session

The App binds a message's session and workspace while it handles it (a `ContextVar`), so
code anywhere below it (a plugin's handler, a UI callback) reaches them without being
handed them:

```python
from compas_threejs.viewer import current_session, current_state, current_workspace

def on_click():
    session = current_session()      # the client whose message this is
    state = current_state()          # session.state
    workspace = current_workspace()  # the tab's workspace
```

Outside of a client's message (at startup, in a thread) these raise `NoSession` rather than
guess: acting on the wrong client's data is worse than an error. `app.sessions.current()`
is the bound session or, outside of one, the default one.

A thread or timer doesn't inherit the binding. Start it with `Session.bind`:

```python
threading.Thread(target=current_session().bind(work)).start()
```

### Where sessions are kept

```mermaid
flowchart LR
    SM["SessionManager<br/>live sessions and their State,<br/>in this process"] -- create, touch, expire --> Store["SessionStore<br/>records: id, created, last seen"]
    Store --- Mem["MemorySessionStore<br/>(default)"]
    Store --- Redis["RedisSessionStore<br/>pip install compas_threejs[sessions]"]
```

A `State` holds live Python objects (geometry, a model), which can't be stored in Redis.
So the **records** of sessions go in a `SessionStore`, which expires them by itself, and
the live sessions stay in the server's memory. A session whose record exists but isn't
live here (the server restarted) starts again with an empty `State`.

```python
app = App(session_store=RedisSessionStore("redis://localhost:6379/0"), session_timeout=30 * 60)
```

`docker compose up -d redis` starts one for development and tests (`docker-compose.yml`).

## Who a message reaches

The open WebSockets are kept by session and by workspace (`ConnectionManager`), so a
message can reach one workspace, one session, or everyone. Messages kept for replay (the
scene, a plugin's state) are kept the same way, and replayed to a tab that connects or
reconnects.

```mermaid
flowchart TB
    subgraph E["everyone: every session, and sessions that start later"]
        subgraph S["one session: every workspace of one browser"]
            subgraph W["one workspace: its tabs"]
                T1(["tab"])
                T2(["tab"])
            end
            W2["another workspace"]
        end
        S2["another session"]
    end
```

**One rule decides the reach:** code that runs while handling a client's message affects
that client's session; code that runs outside of one (at startup, in `attached()`)
affects everyone. What the default session sends is everyone's, so what `app.py` adds at
startup reaches every session, and is replayed to new ones.

| Call | Inside a session | Outside (startup) |
|---|---|---|
| `Workspace.add_geometry(...)`, `send(..., workspace=w)` | that workspace's tabs | that workspace's tabs |
| `Plugin.send_all(...)` | every workspace of this session | everyone |
| `Plugin.notify(..., workspace="all")` | every tab of this session | everyone |

So data that is the same for every client (a clock, a shared feed) is sent from outside a
session: at startup, or from a thread the plugin starts.

## Turning sessions on

```python
app = App(sessions=True)

app.add_geometry(Box(1))  # at startup: everyone's

def add_sphere():
    # runs for the browser that clicked: into its own main workspace
    app.add_geometry(Sphere(0.3))

app.add_ui_element(Button("Add a sphere", action=add_sphere))
app.start()
```

With `sessions=True`, each browser gets its own session, found from a cookie. Without it
(the default), every client shares the default session, as before.

### How a request finds its session

```mermaid
sequenceDiagram
    participant B as Browser or Remote
    participant M as SessionMiddleware
    participant S as app.sessions
    participant H as Handler (UI callback, plugin)
    B->>M: HTTP request or /ws handshake, cookie compas_threejs_session
    M->>S: get(id)
    alt no cookie, unknown or expired
        S-->>M: a new session
        M-->>B: Set-Cookie
    end
    M->>M: authorize_session callbacks (403 if one refuses)
    M->>H: the session bound for the call
    H->>H: current_session(), app.main, plugin data
```

- One ASGI middleware for HTTP and the WebSocket, so plugin routes answer for the asking
  session too.
- The cookie is `compas_threejs_session`: a random id (`secrets.token_urlsafe`),
  `HttpOnly`, `SameSite=Lax`. A forged or expired one gets a new session.
- **The page and its WebSocket must use the same host name** (`127.0.0.1` or `localhost`,
  not one of each): the cookie belongs to one.
- Two tabs of one browser share a session; a private window or another browser gets its own.
- No change in the frontend: the cookie travels by itself.

### A Python client

A `Remote` joins a session with its id; without one, it gets a new, empty session:

```python
remote = Remote(session=session_id)
```

### Who may use a session

Logging in is the host application's job. It says who may use a session with
`authorize_session`; a falsy answer refuses the request (403):

```python
@app.authorize_session
def allowed(connection, session):  # connection: a starlette HTTPConnection
    return "user" in connection.cookies
```

### Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: first request without a valid cookie
    Open --> Idle: last tab closed
    Idle --> Open: a tab reconnects (same session, state replayed)
    Idle --> Ended: session_timeout passed (default 30 minutes), swept
    Ended --> [*]: its State and kept messages are dropped
```

### Trying it

```bash
python examples/sessions.py
```

Open the viewer in two browsers (or a normal and a private window): the box added at
startup is in both; "Add a sphere" adds one for the clicking browser only. With the
session records in Redis, in Docker: `docker compose up --build`, then open
http://127.0.0.1:9001.

## What app.py adds is everyone's: copied when a session changes it

Every session sees what `app.py` adds at startup, without copying it: each session's
`State` reads through to the default session's (`state.shared`). The first time a session
changes one of those objects (a gizmo move, a colour edit, an object action,
`Workspace.transform_geometry`), it gets **its own copy, with the same guid**, so the
browser swaps it in that session's tabs only.

```mermaid
flowchart LR
    subgraph before["Before"]
        A1["session A"] -- reads --> E1[("everyone's box")]
        B1["session B"] -- reads --> E1
    end
    subgraph after["After A moves the box"]
        A2["session A"] --> C2["A's own copy<br/>same guid, moved"]
        B2["session B"] -- reads --> E2[("everyone's box<br/>unchanged")]
    end
    before --> after
```

Code that changes an object from inside a session takes it from `State.own(guid)`, or
`State.own_material(guid)` for the material only:

```python
box = current_state().own(guid)  # this session's copy, made the first time
box.transform(T)
```

Without sessions, objects are changed in place, as before.

Two limits: code that changes everyone's object **in place** from a session, instead of
through `own`, changes it for everyone. And a later change to everyone's object (from
`app.loop`, say) reaches every session, including those holding their own copy.

The reach rule applies to a plugin's buttons too: `hide`, `show`, `disable` and `enable`
inside a session change that session's buttons only, starting from everyone's.

## Writing a plugin for sessions

A plugin is **one object for every session**. Of each attribute, ask: is it the same for
everyone? Then keep it on `self` (settings, callbacks, links to other plugins). Does it
belong to one client? Then keep it in the session.

```mermaid
flowchart TD
    Q{"Is the value the same<br/>for every client?"}
    Q -- yes --> Self["self.attribute"]
    Q -- "no, one value" --> St["session_state() + self.state"]
    Q -- "no, several attributes" --> PS["name = per_session(default)"]
    St --> I{"Start from what<br/>app.py set up?"}
    PS --> I
    I -- yes --> Inh["inherit_state(everyone)<br/>per_session(..., inherit=...)"]
    I -- no --> Fresh["a fresh value per session"]
```

**One value:** `session_state()` returns a new session's data; `self.state` is the current
session's.

```python
class Views(Plugin):
    def session_state(self):  # a new session starts with this
        return []

    def inherit_state(self, everyone):  # optional: start from what app.py set up
        return list(everyone)

    @action("save")
    def save(self, data, workspace):
        self.state.append(data)  # this session's list
```

**Several attributes:** declare them with `per_session` on the class, and read and set them
like any attribute.

```python
from compas_threejs.viewer import per_session

class Draw(Plugin):
    _history = per_session(None)           # each session starts with None
    _deleted = per_session(dict)           # ... with a new dict
    _snap = per_session(set, inherit=set)  # ... with a copy of everyone's

    def snap_reset(self):
        self._snap = set(Draw._snap.everyone(self))  # back to everyone's value
```

Outside of a session, `self.state` and `per_session` attributes are everyone's (the
default session's). Set before the plugin is added to an App, they become everyone's then.
So a plugin written for sessions also runs unchanged in a script without them.

### What to keep in mind

1. **No client data on `self`.** The plugin object is shared: an attribute set in a handler
   is seen by every browser. Pass a callable (`dict`, `list`) as a default, never a shared
   mutable value.
2. **Decide where a session starts:** empty, or from what `app.py` set up
   (`inherit_state`, `inherit=`). Copy everyone's value; don't share it.
3. **Change everyone's geometry through `State.own`** (or `own_material`), never in place.
4. **Threads and timers have no session.** Start them with `current_session().bind(fn)`, or
   let them touch only shared data and use `send_everyone`.
5. **Choose the reach on purpose.** Inside a handler, `send_all` reaches this session; what
   is the same for everyone (a clock, the weather) goes with `send_everyone`.
6. **Use the hooks.** `new_session(session)` and `end_session(session)` run with the session
   bound; free files, models and caches in `end_session`.
7. **HTTP routes are per session too.** The session is bound for plugin routes, so a route
   reads `self.state`. Don't keep one session's object in a closure made at startup.
8. **Big models: one copy per session, made when first needed**, not at startup.
9. **Don't name a method `state`**: it hides `Plugin.state`.
10. **Test with two sessions:**

    ```python
    app = App()
    app.plugins = [plugin]
    a, b = app.sessions.create(), app.sessions.create()
    app.on_message(json.dumps(message).encode("utf-8"), "main", session=a)
    with b.active():
        assert plugin.state == plugin.session_state()  # b saw nothing of a
    ```

### What the plugins keep per session

The plugins of `compas_threejs_plugins` and `compas_threejs_timber`, as adapted on their
`feature/sessions` branches:

| Plugin | Per session | Starts from everyone's |
|---|---|---|
| Views | saved views | yes |
| Essentials | locked objects | yes |
| IO | last imported meshes | no |
| Layers | layers (shown, ghosted, colors, locked, isolated), objects; restyling copies the material | yes |
| Draw | drawn, deleted, claimed objects, edits, history, snap and lengths settings | settings |
| Weather | nothing: the weather is everyone's, sent with `send_everyone` | - |
| Pixels, Wizard | nothing: app settings | - |
| Timber, its editors | the model and everything shown of it, element apps, drafts | its own copy of the model, made on the session's first Timber action |

## Is this multi-tenancy?

For the data, yes: one App instance and one set of plugin objects serve several clients,
and each client's data is kept apart. A tenant is a session: a browser with its tabs, or a
`Remote`. The separation is by convention, inside one Python process, not a security
boundary: it holds as long as the core and every plugin keep a client's data in its
session.
