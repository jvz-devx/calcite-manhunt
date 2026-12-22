"""A small headless Minecraft 26.4.1 client, for playing a round without people.

It only knows what the round test needs: joining, transfers, moving, clicking and reading text.
Packet IDs are read from the Calcite sources, so they follow the version that is built.
"""
import hashlib, re, socket, struct, threading, time, uuid, zlib


def packet_ids(path):
    lists = re.findall(r'return \[("[^\]]*")\]', open(path).read())
    names = [re.findall(r'"([^"]+)"', l) for l in lists]
    # Handshake, status in/out, login in/out, configuration in/out, play in/out.
    return {"login": (names[3], names[4]), "configuration": (names[5], names[6]), "play": (names[7], names[8])}


def varint(n):
    n &= 0xFFFFFFFF
    out = b""
    while n > 127:
        out += bytes([n & 127 | 128])
        n >>= 7
    return out + bytes([n])


def text(s):
    b = s.encode()
    return varint(len(b)) + b


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, n):
        out = self.data[self.at:self.at + n]
        self.at += n
        return out

    def varint(self):
        out = shift = 0
        while True:
            b = self.take(1)[0]
            out |= (b & 127) << shift
            shift += 7
            if b < 128:
                return out - (1 << 32) if out >> 31 & 1 else out

    def unpack(self, form):
        return struct.unpack(">" + form, self.take(struct.calcsize(">" + form)))

    def text(self):
        return self.take(self.varint()).decode()


def words(data):
    """The readable text in a packet, which is enough to recognise a component or an item."""
    return [w.decode() for w in re.findall(rb"[\x20-\x7e]{3,}", data)]


def nbt(r, kind):
    if kind in (1, 2, 3, 4, 5, 6):
        return r.unpack("bhiqfd"[kind - 1])[0]
    if kind in (7, 11, 12):
        n = r.unpack("i")[0]
        return list(r.unpack(str(n) + {7: "b", 11: "i", 12: "q"}[kind]))
    if kind == 8:
        return r.take(r.unpack("H")[0]).decode("utf-8", "replace")
    if kind == 9:
        inner, n = r.unpack("bi")
        return [nbt(r, inner) for _ in range(n)]
    out = {}
    while kind == 10:
        inner = r.unpack("b")[0]
        if inner == 0:
            break
        name = nbt(r, 8)
        out[name] = nbt(r, inner)
    return out


def flat(c):
    """A text component's words in reading order, translation keys and arguments included."""
    if isinstance(c, list):
        return "".join(flat(x) for x in c)
    if not isinstance(c, dict):
        return str(c)
    # A list of mixed kinds wraps its elements under an empty name.
    if "" in c:
        return flat(c[""])
    own = c.get("text", "") or c.get("translate", "")
    return str(own) + "".join(" " + flat(x) for x in c.get("with", [])) + flat(c.get("extra", []))


class Bot:
    def __init__(self, name, port, ids):
        self.name, self.ids = name, ids
        self.lock = threading.RLock()
        self.events = []
        self.transfers = []
        self.alive = True
        self.connect("127.0.0.1", port, 2)
        threading.Thread(target=self.run, daemon=True).start()
        threading.Thread(target=self.tick, daemon=True).start()

    def connect(self, host, port, intent):
        self.port = port
        self.sock = socket.create_connection((host, port), timeout=30)
        self.state, self.threshold = "login", -1
        self.joined = self.loaded = False
        self.pos = (0.0, 0.0, 0.0)
        self.window, self.stamp, self.title, self.menu = 0, 0, "", {}
        self.hotbar, self.bar, self.boss, self.board, self.mode, self.sequence = {}, "", "", [], None, 0
        self.looks, self.teams = {}, {}
        self.dimension = None
        self.around, self.health = {}, 20.0
        self.raw(varint(0) + varint(779) + text(host) + struct.pack(">H", port) + varint(intent))
        self.raw(varint(0) + text(self.name) + hashlib.md5(b"OfflinePlayer:" + self.name.encode()).digest())

    def raw(self, body):
        if self.threshold >= 0:
            body = varint(len(body)) + zlib.compress(body) if len(body) >= self.threshold else b"\0" + body
        with self.lock:
            self.sock.sendall(varint(len(body)) + body)

    def send(self, name, body=b""):
        self.raw(varint(self.ids[self.state][0].index(name)) + body)

    def exactly(self, n):
        out = b""
        while len(out) < n:
            part = self.sock.recv(n - len(out))
            if not part:
                raise ConnectionError("closed")
            out += part
        return out

    def packet(self):
        n = shift = 0
        while True:
            b = self.exactly(1)[0]
            n |= (b & 127) << shift
            shift += 7
            if b < 128:
                break
        body = self.exactly(n)
        if self.threshold >= 0:
            r = Reader(body)
            size = r.varint()
            body = zlib.decompress(body[r.at:]) if size else body[r.at:]
        return Reader(body)

    def sees(self, who):
        """The color and role in front of a name, as this player sees it."""
        looks = self.looks.get(self.teams.get(who), "")
        return " ".join(w for w in ("green", "red", "white", "Runner", "Hunter") if w in looks)

    def note(self, kind, what):
        self.events.append((time.time(), kind, what))

    def run(self):
        while self.alive:
            try:
                r = self.packet()
                name = self.ids[self.state][1][r.varint()]
                self.handle(name, r)
            except (OSError, ConnectionError) as e:
                if self.alive:
                    self.note("closed", str(e))
                self.alive = False

    def handle(self, name, r):
        if name == "keep_alive":
            self.send("keep_alive", r.take(8))
        elif name == "disconnect" or name == "login_disconnect":
            self.note("kicked", words(r.data))
        elif self.state == "login":
            if name == "setup_compression":
                self.pending = r.varint()
            elif name == "login_finished":
                self.send("login_acknowledged")
                if r.data[-1] & 2:
                    self.threshold = self.pending
                self.state = "configuration"
                self.send("client_information", text("en_us") + bytes([8, 0, 1, 127, 1, 0, 1, 0]))
                self.send("select_known_packs", varint(1) + text("minecraft") + text("core") + text("26.4.1"))
        elif self.state == "configuration":
            if name == "finish_configuration":
                self.send("finish_configuration")
                self.state = "play"
        elif name == "player_position":
            ident = r.varint()
            self.pos = r.unpack("ddd")
            self.send("accept_teleportation", varint(ident) + struct.pack(">dddff", *self.pos, 0, 0))
            self.joined = True
        elif name == "chunk_batch_finished":
            self.send("chunk_batch_received", struct.pack(">f", 20.0))
            self.loaded = True
        elif name in ("login", "respawn"):
            found = [w for w in words(r.data) if "minecraft:" in w]
            self.dimension = found[-1] if found else None
            self.loaded = False
        elif name == "add_entity":
            ident = r.varint()
            self.around[r.take(16)] = ident
            self.newest = ident
        elif name == "set_health":
            self.health = r.unpack("f")[0]
            self.note("health", self.health)
        elif name == "transfer":
            host, port = r.text(), r.varint()
            self.transfers.append(port)
            self.note("transfer", port)
            self.sock.close()
            self.connect(host, port, 3)
        elif name == "system_chat":
            said = flat(nbt(r, r.unpack("b")[0]))
            if r.data[-1]:
                self.bar = said
            else:
                self.note("chat", said)
        elif name in ("set_title_text", "set_subtitle_text"):
            self.note("title", flat(nbt(r, r.unpack("b")[0])))
        elif name == "open_screen":
            self.window, _ = r.varint(), r.varint()
            self.title, self.menu = " ".join(words(r.data[r.at:])), {}
        elif name == "container_set_content":
            if r.varint() == self.window and self.window:
                self.stamp = r.varint()
                self.menu = {"all": words(r.data)}
        elif name == "container_set_slot":
            if r.varint() == self.window and self.window:
                self.stamp = r.varint()
                self.menu[r.unpack("h")[0]] = words(r.data[r.at:])
        elif name == "container_close":
            self.window = 0
        elif name == "set_player_inventory":
            self.hotbar[r.varint()] = r.data[r.at:]
        elif name == "boss_event":
            # Only a new bar and a new title carry words, not its progress or color.
            r.take(16)
            if r.varint() in (0, 3):
                self.boss = " ".join(words(r.data[r.at:]))
        elif name == "set_player_team":
            team, method = r.text(), r.unpack("b")[0]
            said = words(r.data[r.at:])
            # 0 makes a team with its members, 2 changes its looks, 3 and 4 add and remove members.
            if method in (0, 2):
                self.looks[team] = " ".join(said)
            if method in (3, 4):
                said = [r.text() for _ in range(r.varint())]
            for who in ("Runa", "Hugo"):
                if method in (0, 3) and who in said:
                    self.teams[who] = team
                elif method in (1, 4) and self.teams.get(who) == team and (method == 1 or who in said):
                    del self.teams[who]
        elif name == "set_score":
            self.board.append(" ".join(words(r.data)))
        elif name == "game_event":
            kind, value = r.unpack("Bf")
            if kind == 3:
                self.mode = int(value)
        elif name == "player_combat_kill":
            self.note("died", " ".join(words(r.data)))

    def tick(self):
        told = None
        while self.alive:
            time.sleep(0.05)
            try:
                if self.state != "play" or not self.joined or not self.loaded:
                    continue
                if told is not self.sock:
                    self.send("player_loaded")
                    told = self.sock
                self.send("move_player_pos", struct.pack(">dddB", *self.pos, 1))
                self.send("client_tick_end")
            except OSError:
                pass

    def shows(self, slot, part):
        """Whether the menu's slot reads so. A whole menu sent at once isn't split by slot."""
        return part in str(self.menu.get(slot, self.menu.get("all")))

    # What a person does.
    def use(self, slot):
        self.send("set_carried_item", struct.pack(">h", slot))
        time.sleep(0.1)
        self.sequence += 1
        self.send("use_item", varint(0) + varint(self.sequence) + struct.pack(">ff", 0, 0))

    def click(self, slot, button=0, shift=False):
        self.send("container_click", varint(self.window) + varint(self.stamp) + struct.pack(">hb", slot, button) + varint(1 if shift else 0) + b"\0\0")
        time.sleep(0.6)

    def punch(self, other):
        who = hashlib.md5(b"OfflinePlayer:" + other.encode()).digest()
        ident = self.around[uuid.UUID(bytes=who, version=3).bytes]
        self.send("attack", varint(ident))

    def command(self, line):
        self.send("chat_command", text(line))

    def respawn(self):
        self.send("client_command", varint(0))

    def close_menu(self):
        self.send("container_close", varint(self.window))
        self.window = 0
        time.sleep(0.2)

    def leave(self):
        self.alive = False
        self.sock.close()

    def heard(self, kind, part, since=0):
        return any(k == kind and part in str(w) for t, k, w in self.events if t >= since)
