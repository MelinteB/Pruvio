import React, { useState, useEffect, useRef } from "react";
import {
  MapPin,
  Users,
  MessageCircle,
  UserRound,
  ArrowLeft,
  Plus,
  Smile,
  Mic,
  Send,
  Camera,
  Image as Gallery,
  Check,
  CheckCheck,
  MoreHorizontal,
  X,
  Square,
  Heart,
  Shield,
  ChevronRight,
  Lock,
} from "lucide-react";
import { request, send } from "./api";
import { explain } from "./LiveNotice";
import { stickers, makeGif, picture, voice } from "./liveMedia";
import "./liveChat.css";

const root = "/live/chat";
const reactions = ["❤️", "👍", "😂", "🔥", "😮", "😢", "👏"];
const time = (t) =>
  new Date(t * 1000).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
const summary = (m) =>
  ({
    deleted: "Message removed",
    voice: "Voice note",
    photo: "Photo",
    gif: "GIF",
  })[m.kind] || m.body;
const matches = {
  Meet: ["Meet", "Social"],
  Social: ["Meet", "Social", "Groups", "Invitations"],
  Flirt: ["Flirt"],
  Groups: ["Groups", "Social"],
  Invitations: ["Invitations", "Social"],
  Networking: ["Networking"],
};
const accepts = (modes, mode) =>
  modes.split(",").some((m) => matches[m]?.includes(mode));
const act = (id, op, extra = {}) =>
  send(root + "/" + id + "/change", { op, ...extra });

export function useChats(enabled, refreshPeople) {
  const [list, set] = useState([]),
    [tick, update] = useState(0),
    [online, onlineSet] = useState(true);
  const [selected, open] = useState(""),
    [tab, show] = useState(
      new URLSearchParams(location.search).get("tab") === "chats"
        ? "Chats"
        : "Explore",
    );
  const refresh = () => update((t) => t + 1);
  const latest = useRef({});
  latest.current = { refreshPeople, tab };
  useEffect(() => {
    if (!enabled) {
      set([]);
      open("");
      return;
    }
    let stopped = false,
      ws,
      retry,
      retries = 0;
    function connect() {
      if (stopped) return;
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/v1/live/chat/events",
      );
      ws.onopen = () => {
        retries = 0;
        refresh();
      };
      ws.onmessage = (e) => {
        if (e.data === "refresh" && !document.hidden) {
          refresh();
          if (latest.current.tab === "People") latest.current.refreshPeople();
        }
      };
      ws.onclose = () => {
        if (!stopped)
          retry = setTimeout(connect, Math.min(30000, 1000 * 2 ** retries++));
      };
    }
    connect();
    function visible() {
      if (!document.hidden) refresh();
    }
    const timer = setInterval(visible, 6500);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("online", visible);
    return () => {
      stopped = true;
      clearTimeout(retry);
      clearInterval(timer);
      ws.close();
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("online", visible);
    };
  }, [enabled]);
  useEffect(() => {
    if (!enabled) return;
    let valid = true;
    request(root)
      .then((rows) => {
        if (!valid) return;
        set(rows);
        onlineSet(true);
        for (const c of rows)
          if (c.unread && c.status === "open" && c.delivered < c.last)
            act(c.id, "delivered", { num: c.last }).catch(() => {});
      })
      .catch(() => {
        if (valid) {
          set([]);
          onlineSet(false);
        }
      });
    return () => {
      valid = false;
    };
  }, [enabled, tick]);
  function navigate(t) {
    show(t);
    open("");
    refresh();
  }
  function enter(id) {
    show("Chats");
    open(id);
    refresh();
  }
  const total = list.reduce(
    (sum, c) =>
      sum +
      c.unread +
      c.requests +
      Number(c.status === "invite") +
      Number(c.otherKept && !c.kept),
    0,
  );
  return {
    list,
    tab,
    selected,
    open,
    enter,
    navigate,
    refresh,
    total,
    tick,
    online,
  };
}

export function Tabs({ chat, waves }) {
  return (
    <nav className="lcTabs" aria-label="Pruvs Live">
      {[
        [MapPin, "Explore"],
        [Users, "People"],
        [MessageCircle, "Chats"],
        [UserRound, "Profile"],
      ].map(([Icon, label]) => {
        const count =
          label === "Chats" ? chat.total : label === "People" ? waves : 0;
        return (
          <button
            key={label}
            aria-current={chat.tab === label ? "page" : undefined}
            onClick={() => chat.navigate(label)}
          >
            <Icon size={18} />
            {label}
            {count > 0 && <b>{count}</b>}
          </button>
        );
      })}
    </nav>
  );
}

export function Introduction({ person: p, chat, work, action }) {
  const [show, S] = useState(false),
    [intro, I] = useState("");
  function connect() {
    work(async () => {
      const result = await send(root + "/create", { target: p.token, intro });
      if (result.id) chat.enter(result.id);
      S(false);
      I("");
    });
  }
  if (!p.can_chat) return <small>Different availability</small>;
  return (
    <div>
      {p.intro && <blockquote>{p.intro}</blockquote>}
      {p.state === "connected" ? (
        <button className="pvNext" onClick={connect}>
          Chat
        </button>
      ) : p.state === "sent" ? (
        <small>Wave sent</small>
      ) : p.state === "closed" ? (
        <small>Closed</small>
      ) : (
        <>
          {show && (
            <input
              placeholder="Optional introduction"
              value={intro}
              maxLength={240}
              onChange={(e) => I(e.target.value)}
            />
          )}
          <button className="pvNext" onClick={connect}>
            {p.state === "incoming"
              ? "Accept & chat"
              : show
                ? "Send wave"
                : "Wave 👋"}
          </button>
          {p.state === "new" && !show && (
            <button onClick={() => S(true)}>Add a note</button>
          )}
        </>
      )}
    </div>
  );
}

function GroupForm({ me, people, create, back, busy, error }) {
  const [avatar, photo] = useState(""),
    [mode, M] = useState(me.modes.split(",")[0]);
  return (
    <form
      className="lcForm"
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.target);
        create({
          ...Object.fromEntries(f),
          invites: f.getAll("invites"),
          avatar,
        });
      }}
    >
      <h2>Start a group</h2>
      <p>{me.name} · Guests must check in to join.</p>
      {avatar && <img className="pvAvatar" src={avatar} alt="Group preview" />}
      <label>
        Group picture
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) =>
            e.target.files[0] &&
            picture(e.target.files[0], true)
              .then(photo)
              .catch((e) => error(explain(e)))
          }
        />
      </label>
      <label>
        Name
        <input
          name="title"
          placeholder="Coffee after the show"
          required
          maxLength={48}
        />
      </label>
      <label>
        Description
        <input
          name="about"
          maxLength={180}
          placeholder="What are you planning?"
        />
      </label>
      <label>
        Availability
        <select
          name="audience"
          value={mode}
          onChange={(e) => M(e.target.value)}
        >
          {Object.keys(matches)
            .filter((m) => accepts(me.modes, m))
            .map((m) => (
              <option key={m}>{m}</option>
            ))}
        </select>
      </label>
      <label>
        Access
        <select name="policy">
          <option value="public">Anyone eligible here</option>
          <option value="approval">Ask to join</option>
          <option value="private">Invitation only</option>
        </select>
      </label>
      <div className="lcFlex">
        <label>
          Guests
          <input
            name="capacity"
            type="number"
            defaultValue="8"
            required
            min={2}
            max={30}
          />
        </label>
        <label>
          Hours
          <input
            name="hours"
            type="number"
            defaultValue="3"
            required
            min={1}
            max={24}
          />
        </label>
      </div>
      <strong>Invite guests</strong>
      <div key={mode}>
        {people
          .filter((p) => accepts(p.modes, mode))
          .map((p) => (
            <label key={p.token}>
              <input type="checkbox" name="invites" value={p.token} /> {p.alias}
            </label>
          ))}
      </div>
      <button type="button" onClick={back}>
        Cancel
      </button>
      <button className="pvNext" disabled={busy}>
        Create group
      </button>
    </form>
  );
}

function Face({ c }) {
  return c.avatar ? (
    <img className="lcFace" src={c.avatar} alt="" />
  ) : (
    <span className="lcFace">
      {c.direct ? c.title[0] : <Users size={20} />}
    </span>
  );
}

export default function LiveChat({ chat, people, me, error }) {
  const { list, selected, open, enter, refresh, tick } = chat;
  const [busy, B] = useState(false),
    [query, Q] = useState("");
  const c = list.find((x) => x.id === selected);
  async function run(fn) {
    if (busy) return;
    B(true);
    try {
      await fn();
      refresh();
    } catch (e) {
      error(explain(e));
      refresh();
    } finally {
      B(false);
    }
  }
  const modify = (op, extra = {}, back = false) =>
    run(async () => {
      await act(selected, op, extra);
      if (back) open("");
    });
  function report(num = 0) {
    const value = prompt(
      "Report and block. What happened? A moderator will receive your reason and the reported text.",
    );
    if (value?.trim()) modify("report", { value, num }, true);
  }
  if (selected === "new" && me)
    return (
      <GroupForm
        {...{ people, me, busy, error }}
        back={() => open("")}
        create={(data) =>
          run(async () => enter((await send(root + "/create", data)).id))
        }
      />
    );
  const rows = list.filter((x) =>
    x.title.toLowerCase().includes(query.toLowerCase()),
  );
  const listView = (
    <div className="lcList">
      <div className="lcFlex">
        <h2>Chats</h2>
        {me && !me.away && (
          <button onClick={() => open("new")}>
            <Plus size={16} /> Group
          </button>
        )}
      </div>
      <input
        type="search"
        value={query}
        onChange={(e) => Q(e.target.value)}
        placeholder="Find a conversation"
        aria-label="Find a conversation"
      />
      {!chat.online && <p role="status">Reconnecting…</p>}
      {["Conversations", "Groups here"].map((title, i) => {
        const items = rows.filter((x) => Number(x.status === "discover") === i);
        return items.length ? (
          <section key={title}>
            <h3>{title}</h3>
            {items.map((x) => (
              <button
                key={x.id}
                className="lcRow"
                onClick={() => open(x.id)}
                aria-current={selected === x.id ? "true" : undefined}
              >
                <Face c={x} />
                <span>
                  <strong>{x.title}</strong>
                  <small>
                    {x.testing ? "TEST · " : ""}
                    {x.direct
                      ? !x.until
                        ? "Keep in touch"
                        : x.otherKept
                          ? "Wants to keep in touch"
                          : x.status === "paused"
                            ? "Paused"
                            : "At your venue"
                      : x.count +
                        "/" +
                        x.capacity +
                        " · " +
                        {
                          invite: "Invited",
                          waiting: "Awaiting approval",
                          discover: x.audience,
                          open: x.requests
                            ? x.requests + " requests"
                            : "Joined",
                        }[x.status]}
                  </small>
                </span>
                {x.unread ? <b>{x.unread}</b> : <ChevronRight size={16} />}
              </button>
            ))}
          </section>
        ) : null;
      })}
      {!rows.length && (
        <div className="lcEmpty">
          <MessageCircle />
          <h3>{query ? "No matches" : "Your conversations start here"}</h3>
          {!query && (
            <>
              <p>
                {me
                  ? "Wave to a guest who shares your availability."
                  : "Check in to meet people. Chats you both keep will stay here."}
              </p>
              <button onClick={() => chat.navigate(me ? "People" : "Explore")}>
                {me ? "Meet people" : "Explore venues"}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
  return (
    <div className={"lcShell" + (selected ? " lcSelected" : "")}>
      {listView}
      {!c ? (
        <div className="lcEmpty lcMain">
          <button onClick={() => open("")}>All chats</button>
          <p>
            {selected
              ? "Opening chat… If unavailable, return to your conversations."
              : "Select a conversation to start chatting."}
          </p>
        </div>
      ) : (
        <div className="lcMain" key={selected}>
          <div className="lcHead">
            <button aria-label="All chats" onClick={() => open("")}>
              <ArrowLeft size={20} />
            </button>
            <Face c={c} />
            <div>
              <strong>{c.title}</strong>
              <small>
                {c.testing ? "TEST · " : ""}
                {c.direct
                  ? c.until
                    ? "Venue chat"
                    : "Keep in touch"
                  : c.count + " guests · until " + time(c.until)}
              </small>
            </div>
            {c.direct && (
              <button
                aria-label={c.kept ? "Withdraw consent" : "Keep in touch"}
                title="Keep in touch"
                onClick={() => {
                  if (
                    confirm(
                      c.kept
                        ? c.until
                          ? "Withdraw your request?"
                          : "End permanent chat and delete this conversation for both of you?"
                        : "Allow this conversation to continue after checkout if you both agree?",
                    )
                  )
                    modify(c.kept ? "withdraw" : "keep");
                }}
              >
                <Heart size={20} fill={c.kept ? "currentColor" : "none"} />
              </button>
            )}
          </div>
          {c.direct && c.until && (
            <button
              className="lcKeep"
              onClick={() => {
                if (
                  confirm(
                    c.kept
                      ? "Withdraw your request?"
                      : "Keep this chat after checkout if both agree?",
                  )
                )
                  modify(c.kept ? "withdraw" : "keep");
              }}
            >
              {c.kept
                ? "Waiting for their consent"
                : c.otherKept
                  ? "Accept Keep in touch"
                  : "Keep in touch after checkout?"}
            </button>
          )}
          {c.status === "open" ? (
            <Thread
              {...{ c, people, busy, modify, error, report, refresh, tick }}
            />
          ) : (
            <div className="lcEmpty">
              <Lock />
              <h2>{c.status === "paused" ? "Conversation paused" : c.title}</h2>
              <p>
                {c.status === "paused"
                  ? "Both of you can choose Keep in touch until " +
                    new Date(c.until * 1000).toLocaleString()
                  : c.about}
              </p>
              {!c.direct && (
                <p>
                  {c.audience} · {c.policy} · Joining shares your Live nickname
                  with members. Previous messages stay private.
                </p>
              )}
              {["invite", "discover"].includes(c.status) && (
                <button className="pvNext" onClick={() => modify("join")}>
                  {c.status === "invite"
                    ? "Accept invitation"
                    : c.policy === "approval"
                      ? "Request to join"
                      : "Join group"}
                </button>
              )}
              {["invite", "waiting"].includes(c.status) && (
                <button onClick={() => modify("leave", {}, true)}>
                  {c.status === "invite" ? "Decline" : "Cancel request"}
                </button>
              )}
              {!c.owner && (
                <button onClick={() => report()}>Report & block</button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
function Media({ m, id, error }) {
  const [src, S] = useState(""),
    [revealed, R] = useState(m.mine || m.kind === "voice");
  useEffect(() => {
    let alive = true;
    request(root + "/" + id + "/file/" + m.num)
      .then((x) => {
        if (alive) S(x.attachment);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [id, m.num]);
  if (!src) return <small>Loading attachment…</small>;
  if (m.kind === "voice")
    return <audio controls preload="metadata" src={src} />;
  return (
    <button
      className="lcPhoto"
      onClick={() => R(!revealed)}
      aria-label={revealed ? "Hide image" : "Reveal image"}
    >
      <img
        className={revealed ? "" : "hiddenPhoto"}
        src={src}
        alt={m.kind === "gif" ? "GIF" : "Shared photo"}
      />
      {!revealed && <span>Tap to reveal</span>}
    </button>
  );
}

function Thread({ c, people, busy, modify, error, report, refresh, tick }) {
  const [room, set] = useState(null),
    [menu, choose] = useState(0),
    [details, toggle] = useState(false);
  const [quote, reply] = useState(null),
    [edit, editing] = useState(0),
    [draft, D] = useState(""),
    [panel, P] = useState(""),
    [search, find] = useState("");
  const [media, attach] = useState(null),
    [pending, wait] = useState(false),
    [recording, record] = useState(false);
  const view = useRef(),
    box = useRef(),
    start = useRef(),
    lastType = useRef(0),
    mic = useRef(),
    alive = useRef(true),
    retry = useRef(),
    bottom = useRef(true);
  const id = c.id;
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      stopMic(true);
    };
  }, []);
  useEffect(() => {
    let valid = true;
    const load = () => {
      if (!document.hidden)
        request(root + "/" + id + "/messages")
          .then((data) => {
            if (!valid) return;
            set((old) => {
              if (!old || !data.more) return data;
              if (old.chat.last < data.items[0].num - 1) return data;
              const older = old.items.filter((m) => m.num < data.items[0].num);
              return {
                ...data,
                items: [...older, ...data.items],
                more: older.length ? old.more : data.more,
              };
            });
            if (
              data.chat.unread &&
              !document.hidden &&
              !details &&
              bottom.current
            )
              act(id, "read", { num: data.chat.last })
                .then(refresh)
                .catch(() => {});
          })
          .catch(() => {
            if (valid) set(null);
          });
    };
    load();
    const visible = () => {
      if (document.hidden) {
        set(null);
        stopMic(true);
      } else load();
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      valid = false;
      document.removeEventListener("visibilitychange", visible);
    };
  }, [id, tick, details]);
  useEffect(() => {
    if (view.current && bottom.current)
      view.current.scrollTop = view.current.scrollHeight;
  }, [room?.chat.last, details, panel, media]);
  async function older() {
    try {
      const history = await request(
        root + "/" + id + "/messages?before=" + room.items[0].num,
      );
      const prev = view.current?.scrollHeight || 0;
      set(
        (old) =>
          old && {
            ...old,
            more: history.more,
            items: [
              ...history.items.filter((x) => x.num < old.items[0].num),
              ...old.items,
            ],
          },
      );
      requestAnimationFrame(() => {
        if (view.current)
          view.current.scrollTop += view.current.scrollHeight - prev;
      });
    } catch (e) {
      error(explain(e));
    }
  }
  function reset() {
    D("");
    reply(null);
    editing(0);
    attach(null);
    P("");
    choose(0);
    retry.current = null;
  }
  async function submit(e) {
    e?.preventDefault();
    if (pending || (!draft.trim() && !media) || recording) return;
    wait(true);
    try {
      if (edit) await act(id, "edit", { num: edit, value: draft });
      else {
        const payload = { body: draft, reply: quote?.num || 0, ...media };
        const key = JSON.stringify(payload);
        if (retry.current?.key !== key)
          retry.current = { key, nonce: crypto.randomUUID() };
        await send(root + "/" + id + "/send", {
          ...payload,
          nonce: retry.current.nonce,
        });
      }
      bottom.current = true;
      reset();
      refresh();
    } catch (e) {
      error(explain(e));
    } finally {
      wait(false);
    }
  }
  async function file(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    wait(true);
    try {
      attach({ kind: "photo", data: await picture(file) });
      P("");
    } catch (e) {
      error(explain(e));
    } finally {
      wait(false);
    }
  }
  function stopMic(cancel) {
    const r = mic.current;
    if (!r) return;
    mic.current = null;
    r.cancel = cancel;
    clearTimeout(r.timer);
    if (r.recorder.state !== "inactive") r.recorder.stop();
    r.stream.getTracks().forEach((t) => t.stop());
    record(false);
  }
  async function capture() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive.current || document.hidden || mic.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const recorder = new MediaRecorder(stream),
        chunks = [];
      const r = (mic.current = { recorder, stream });
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.onstop = async () => {
        if (r.cancel || !alive.current) return;
        wait(true);
        try {
          attach({
            kind: "voice",
            data: await voice(new Blob(chunks, { type: recorder.mimeType })),
          });
        } catch {
          error("Could not read the recording. Please retry.");
        } finally {
          wait(false);
        }
      };
      recorder.start();
      r.timer = setTimeout(() => stopMic(false), 45000);
      record(true);
      P("");
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      error(
        "Allow microphone access in a supported browser to record a voice note.",
      );
    }
  }
  function respond(m) {
    editing(0);
    reply(m);
    choose(0);
    box.current?.focus();
  }
  if (!room) return <div className="lcEmpty">Loading messages…</div>;
  const readers = room.members.filter((x) => !x.mine && x.state === "joined");
  const typing = readers.filter((x) => x.typing).map((x) => x.name);
  const matchesSearch = stickers.filter(([name]) =>
    name.toLowerCase().includes(search.toLowerCase()),
  );
  return (
    <>
      <button className="lcManage" onClick={() => toggle(!details)}>
        <Shield size={15} />
        {details
          ? "Back to messages"
          : c.direct
            ? "Privacy & safety"
            : "Group details · " + c.count}
      </button>
      {details ? (
        <div className="lcOptions">
          <p>{c.about}</p>
          {!c.direct &&
            room.members.map((m) => (
              <div className="lcFlex" key={m.handle}>
                <span>
                  {m.name}{" "}
                  {m.mine
                    ? "(you)"
                    : m.state !== "joined"
                      ? "· " + m.state
                      : ""}
                </span>
                {!m.mine && (
                  <span>
                    {c.owner && m.state === "requested" && (
                      <button
                        onClick={() => modify("approve", { handle: m.handle })}
                      >
                        Approve
                      </button>
                    )}
                    {c.owner ? (
                      <button
                        onClick={() => modify("remove", { handle: m.handle })}
                      >
                        Remove
                      </button>
                    ) : (
                      <button
                        onClick={() => {
                          if (confirm("Block this person and leave the group?"))
                            modify("block", { handle: m.handle }, true);
                        }}
                      >
                        Block
                      </button>
                    )}
                  </span>
                )}
              </div>
            ))}
          {!c.direct && c.owner && (
            <>
              <h3>Invite guests</h3>
              {people
                .filter(
                  (p) =>
                    accepts(p.modes, c.audience) &&
                    !room.members.some((m) => m.presence === p.token),
                )
                .map((p) => (
                  <button
                    key={p.token}
                    onClick={() => modify("invite", { handle: p.token })}
                  >
                    + {p.alias}
                  </button>
                ))}
            </>
          )}
          {!c.owner || c.direct ? (
            <button onClick={() => report()}>Report & block</button>
          ) : null}
          {c.direct ? (
            <button
              onClick={() => {
                if (confirm("Block this person?")) modify("block", {}, true);
              }}
            >
              Block
            </button>
          ) : (
            <button
              onClick={() => {
                if (
                  confirm(
                    c.owner
                      ? "Close the group and delete all messages?"
                      : "Leave this group?",
                  )
                )
                  modify(c.owner ? "close" : "leave", {}, true);
              }}
            >
              {c.owner ? "Close group" : "Leave group"}
            </button>
          )}
        </div>
      ) : (
        <>
          <div
            className="lcStream"
            ref={view}
            onLoadCapture={() => {
              if (bottom.current && view.current)
                view.current.scrollTop = view.current.scrollHeight;
            }}
            onScroll={(e) => {
              const el = e.currentTarget;
              bottom.current =
                el.scrollHeight - el.scrollTop - el.clientHeight < 80;
            }}
          >
            {room.more && <button onClick={older}>Earlier messages</button>}
            {!room.items.length && (
              <div className="lcEmpty">
                <span>👋</span>
                <h3>Say hello</h3>
                <p>
                  Share a message or a photo. Please respect others’ privacy.
                </p>
              </div>
            )}
            {room.items.map((m, i) => {
              const quoted = room.items.find((x) => x.num === m.reply);
              const seen =
                readers.length && readers.every((x) => x.seen >= m.num);
              const delivered =
                readers.length && readers.every((x) => x.delivered >= m.num);
              return (
                <React.Fragment key={m.num}>
                  {(!i ||
                    new Date(room.items[i - 1].stamp * 1000).toDateString() !==
                      new Date(m.stamp * 1000).toDateString()) && (
                    <div className="lcDay">
                      {new Date(m.stamp * 1000).toLocaleDateString()}
                    </div>
                  )}
                  <div
                    className={"lcBubble" + (m.mine ? " own" : "")}
                    onTouchStart={(e) => (start.current = e.touches[0])}
                    onTouchEnd={(e) => {
                      const end = e.changedTouches[0];
                      if (
                        start.current &&
                        end.clientX - start.current.clientX > 55 &&
                        Math.abs(end.clientY - start.current.clientY) < 35
                      )
                        respond(m);
                    }}
                  >
                    {!m.mine && !c.direct && <strong>{m.name}</strong>}
                    {m.reply > 0 && (
                      <blockquote>
                        {quoted ? summary(quoted) : "Earlier message"}
                      </blockquote>
                    )}
                    {["gif", "photo", "voice"].includes(m.kind) && (
                      <Media {...{ m, id, error }} />
                    )}
                    {m.kind === "deleted" ? (
                      <em>Message removed</em>
                    ) : (
                      <div className="lcText">{m.body}</div>
                    )}
                    <div className="lcMeta">
                      {Object.values(m.reactions).join(" ")}{" "}
                      {m.edited ? "Edited · " : ""}
                      {time(m.stamp)}
                      {m.mine &&
                        (seen || delivered ? (
                          <CheckCheck
                            size={16}
                            aria-label={seen ? "Read" : "Delivered"}
                            color={seen ? "#85ffdb" : "currentColor"}
                          />
                        ) : (
                          <Check size={16} aria-label="Sent" />
                        ))}
                      {m.kind !== "deleted" && (
                        <button
                          aria-label="Message actions"
                          onClick={() => choose(menu === m.num ? 0 : m.num)}
                        >
                          <MoreHorizontal size={17} />
                        </button>
                      )}
                    </div>
                  </div>
                  {menu === m.num && (
                    <div className="lcMenu">
                      {reactions.map((value) => (
                        <button
                          key={value}
                          onClick={() => {
                            modify("react", { num: m.num, value });
                            choose(0);
                          }}
                        >
                          {value}
                        </button>
                      ))}
                      <br />
                      <button onClick={() => respond(m)}>Reply</button>
                      {m.mine ? (
                        <>
                          {m.kind === "text" && (
                            <button
                              onClick={() => {
                                reset();
                                editing(m.num);
                                D(m.body);
                                box.current?.focus();
                              }}
                            >
                              Edit
                            </button>
                          )}
                          <button
                            onClick={() => {
                              if (confirm("Delete this message for everyone?"))
                                modify("delete", { num: m.num });
                              choose(0);
                            }}
                          >
                            Delete
                          </button>
                        </>
                      ) : (
                        <button onClick={() => report(m.num)}>
                          Report & block
                        </button>
                      )}
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
          {!!typing.length && (
            <small className="lcTyping">{typing.join(", ")} typing…</small>
          )}
          <div className="lcComposer">
            {(quote || edit > 0 || media) && (
              <div className="lcFlex">
                <div>
                  {quote && (
                    <small>Reply · {summary(quote).slice(0, 70)}</small>
                  )}
                  {edit > 0 && "Editing message"}
                  {media &&
                    (media.kind === "voice" ? (
                      <audio controls src={media.data} />
                    ) : (
                      <img width="74" src={media.data} alt="Ready to send" />
                    ))}
                </div>
                <button aria-label="Discard" onClick={reset}>
                  <X size={18} />
                </button>
              </div>
            )}
            {panel === "files" && (
              <div className="lcFlex">
                {["Gallery", "Camera"].map((name, i) => (
                  <label key={name}>
                    {i ? <Camera /> : <Gallery />} {name}
                    <input
                      type="file"
                      accept="image/jpeg,image/webp,image/png"
                      capture={i ? "environment" : undefined}
                      hidden
                      onChange={file}
                    />
                  </label>
                ))}
              </div>
            )}
            {panel === "fun" && (
              <div className="lcPicker">
                {[
                  ...reactions,
                  ...stickers.map((x) => x[1]),
                  "😊",
                  "🙏",
                  "🥳",
                  "💙",
                  "🤩",
                  "🚀",
                  "🥰",
                  "🤣",
                  "💯",
                  "👀",
                  "😅",
                  "🫶",
                ].map((x, i) => (
                  <button
                    key={i}
                    onClick={() => D((d) => (d + x).slice(0, 2000))}
                  >
                    {x}
                  </button>
                ))}
                {!edit && <button onClick={() => P("gif")}>GIFs</button>}
              </div>
            )}
            {panel === "gif" && (
              <div className="lcPicker">
                <input
                  type="search"
                  placeholder="Search GIFs"
                  value={search}
                  onChange={(e) => find(e.target.value)}
                />
                {matchesSearch.map(([label, emoji]) => (
                  <button
                    key={label}
                    title={label}
                    disabled={pending}
                    onClick={async () => {
                      wait(true);
                      try {
                        attach({ kind: "gif", data: await makeGif(emoji) });
                        P("");
                      } catch {
                        error("Could not prepare GIF.");
                      } finally {
                        wait(false);
                      }
                    }}
                  >
                    {emoji}
                  </button>
                ))}
                {!matchesSearch.length && <p>No GIFs found.</p>}
              </div>
            )}
            {recording ? (
              <div className="lcFlex">
                <button onClick={() => stopMic(true)}>Cancel</button>
                <span>Recording · 45s max</span>
                <button
                  aria-label="Stop recording"
                  onClick={() => stopMic(false)}
                >
                  <Square size={18} />
                </button>
              </div>
            ) : (
              <div className="lcComposeRow">
                {!edit && (
                  <button
                    aria-label="Attach photo"
                    onClick={() => P(panel === "files" ? "" : "files")}
                  >
                    <Plus size={19} />
                  </button>
                )}
                <button
                  aria-label="Emoji and GIFs"
                  onClick={() => P(panel ? "" : "fun")}
                >
                  <Smile size={19} />
                </button>
                <textarea
                  disabled={pending}
                  rows={1}
                  placeholder="Message"
                  ref={box}
                  value={draft}
                  maxLength={2000}
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing &&
                      matchMedia("(pointer:fine)").matches
                    )
                      submit(e);
                  }}
                  onChange={(e) => {
                    D(e.target.value);
                    if (Date.now() - lastType.current > 3000) {
                      lastType.current = Date.now();
                      act(id, "typing").catch(() => {});
                    }
                  }}
                />
                {draft.trim() || media || edit ? (
                  <button
                    className="pvNext"
                    disabled={pending || busy}
                    aria-label="Send message"
                    onClick={submit}
                  >
                    <Send size={18} />
                  </button>
                ) : (
                  <button
                    disabled={pending}
                    aria-label="Record voice note"
                    onClick={capture}
                  >
                    <Mic size={19} />
                  </button>
                )}
              </div>
            )}
          </div>
        </>
      )}
    </>
  );
}
