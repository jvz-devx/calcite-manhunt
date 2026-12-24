"""Plays whole rounds with two bots against a running launcher.

    python3 tests/round_test.py CALCITE_SOURCE LOBBY_PORT [dragon] [lives] [events] [supply] [jam] [lava] [presets] [luck | noluck] [pregen] [early] [store] [reboot]

`Runa` must be an operator on both servers, which must be in offline mode. `lives`, `pause` and `reboot` stop what runs
in the folder LANE, which must be the launcher's `root` with its `launcher.toml` in it. `reboot` needs a `world_dir`.
"""
import atexit, os, re, shutil, signal, subprocess, sys, time
from bot import Bot, packet_ids, varint, words

ids = packet_ids(sys.argv[1] + "/src/protocol/ids.calx")
lobby = int(sys.argv[2])
wanted = sys.argv[3:] or ["dragon", "lives", "events", "pvp", "supply", "jam", "lava", "presets", "luck"]
failed = 0


def check(what, ok, seen=""):
    global failed
    failed += not ok
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"   saw: {seen}"), flush=True)


def wait(test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.1)
    return False


def ask(bot, line):
    """What the server answers to a command."""
    since = time.time()
    bot.command(line)
    time.sleep(0.7)
    return " ".join(str(w) for t, k, w in bot.events if k == "chat" and t >= since)


def menu_text(bot):
    return str(bot.menu)


def dry_feet(bot):
    x, y, z = (int(v // 1) for v in bot.pos)
    around = [ask(runa, f"execute in minecraft:overworld if block {x} {y + up} {z} {what}") for up in (-1, 0) for what in ("minecraft:lava", "minecraft:water")]
    # A death in the scenario before this one doesn't count.
    alive = not any(k == "died" and t > time.time() - 20 for t, k, _ in bot.events)
    check(f"{bot.name} lands below the platform", y < 248, bot.pos)
    check(f"{bot.name} lands dry and alive", alive and not any("conditional.pass" in a for a in around), (bot.pos, around))


def start_round(runa, hugo, lives, events=False, off=(), lava=False, luck=False, pregen=None, pvp=False):
    check("both see a ready world", wait(lambda: "The world is ready" in runa.bar, 120), runa.bar)
    time.sleep(1.5)
    check("everyone starts not ready", wait(lambda: b"Not ready" in runa.hotbar[43 - 36] if 7 in runa.hotbar else "0 of 2" in runa.bar, 10), runa.bar)
    runa.use(8)
    time.sleep(1)
    check("the command block opens the admin menu", "players" in runa.title, runa.title)
    hugo.use(8)
    time.sleep(0.7)
    check("a player without the permission gets no admin menu", hugo.window == 0, hugo.title)
    hugo.command("manhunt")
    time.sleep(0.7)
    check("nor with the command", hugo.window == 0, hugo.title)
    runa.click(46)
    check("the rules page opens", "Runner lives" in menu_text(runa), menu_text(runa)[:200])
    runa.click(12, 1, True)
    runa.click(12)
    for _ in range(4):
        runa.click(10, 1, True)
    for _ in range(lives - 1):
        runa.click(10)
    if luck:
        runa.click(30)
        check("Dream Luck is on", "Dream Luck: on" in menu_text(runa), menu_text(runa)[-300:])
    if pvp:
        check("hunters can't hurt each other by default", "Hunters can hurt each other: off" in menu_text(runa), menu_text(runa)[-300:])
        runa.click(32)
        check("that can be switched on", "Hunters can hurt each other: on" in menu_text(runa), menu_text(runa)[-300:])
    check("lives are set", f"Runner lives: {lives}" in menu_text(runa), menu_text(runa)[:300])
    check("the head start is set", "Head start: 0:15" in menu_text(runa), menu_text(runa)[:500])
    if pregen is None:
        # Keeps the other scenarios light.
        runa.click(47)
        # It stays off once an earlier scenario did this.
        if "Pregenerate the world: off" not in menu_text(runa):
            runa.click(31)
        check("pregenerating can be switched off", "Pregenerate the world: off" in menu_text(runa), menu_text(runa)[-300:])
    if events:
        runa.click(49)
        runa.click(4, 1, True)
        runa.click(4, 1, True)
        runa.click(4)
        check("events come every 30 seconds", "Time between events: 0:30" in menu_text(runa), menu_text(runa)[:200])
        for slot in off:
            runa.click(slot)
        runa.click(51)
        check("there is a taunt page", "Voice taunts: on" in menu_text(runa), menu_text(runa)[:200])
    runa.click(45)
    order = menu_text(runa)
    runa.click(0 if order.index("Runa:") < order.index("Hugo:") else 1)
    check("Runa is the runner", wait(lambda: "Runa: Runner" in menu_text(runa) and "Hugo: Runner" not in menu_text(runa), 3), menu_text(runa)[:300])
    runa.click(50)
    since = time.time()
    runa.click(20)
    check("starting warns when someone isn't ready", wait(lambda: runa.heard("chat", "ready", since), 3), runa.events[-3:])
    runa.close_menu()
    runa.use(7)
    hugo.use(7)
    check("both are ready", wait(lambda: "2 of 2" in runa.bar, 4), runa.bar)
    time.sleep(0.5)
    runa.use(8)
    time.sleep(1)
    runa.click(50)
    runa.click(20)
    check("both go to the round server", wait(lambda: runa.port == hugo.port == lobby + 1 and runa.loaded and hugo.loaded, 40), (runa.port, hugo.port))
    check("the runner starts on the platform", wait(lambda: abs(runa.pos[1] - 251) < 1, 8), runa.pos)
    check("the hunter starts on the platform", wait(lambda: abs(hugo.pos[1] - 251) < 1, 8), hugo.pos)
    check("the runner goes down first", wait(lambda: runa.pos[1] < 245, 20), runa.pos)
    dry_feet(runa)
    if lava:
        x, z = int(runa.pos[0]), int(runa.pos[2])
        for y, what in ((199, "stone"), (200, "lava")):
            said = ask(runa, f"fill {x - 55} {y} {z - 55} {x + 55} {y} {z + 55} minecraft:{what}")
            check(f"a lake of {what} covers the landing", "fill.success" in said, said)
    check("the hunter still waits", abs(hugo.pos[1] - 251) < 1, hugo.pos)
    check("the hunter follows", wait(lambda: hugo.pos[1] < 245, 25), hugo.pos)
    time.sleep(6.5)
    gone = ask(runa, "execute in minecraft:overworld if block 0 250 0 minecraft:air")
    dry_feet(hugo)
    check("the platform is gone", "conditional.pass" in gone, gone)
    teams = ask(runa, "team list hunters") + ask(runa, "team list runners")
    check("both are on their team", teams.index("Hugo") < teams.index("Runa"), teams)
    names = [runa.sees("Runa"), runa.sees("Hugo"), hugo.sees("Runa"), hugo.sees("Hugo")]
    check("friends are green and enemies red", names == ["green Runner", "red Hunter", "red Runner", "green Hunter"], names)
    border = ask(runa, "worldborder get")
    check("the border is 5000 wide", "5000" in border or "5,000" in border, border)


def compass(runa):
    return ask(runa, "data get entity Hugo Inventory")


def lands(runa, hugo):
    """Whether real punches from Runa hurt Hugo."""
    ask(runa, "effect clear Hugo")
    ask(runa, "effect give Hugo minecraft:instant_health 1 5")
    ask(runa, "tp Runa Hugo")
    time.sleep(1.5)
    since = time.time()
    for _ in range(3):
        runa.punch("Hugo")
        time.sleep(0.8)
    # Every step counts: a well-fed player heals a weak punch within the second.
    seen = [w for t, k, w in list(hugo.events) if k == "health" and t >= since]
    print("      health after three punches:", seen)
    return any(w < 20 for w in seen)


def punches(runa, hugo, pvp):
    check("a runner's punch hurts a hunter", lands(runa, hugo))
    runa.command("team join hunters Runa")
    time.sleep(1)
    check(f"a hunter's punch {'hurts' if pvp else 'does nothing to'} another hunter", lands(runa, hugo) == pvp)
    runa.command("team join runners Runa")
    runa.command("team join runners Hugo")
    time.sleep(1)
    check("a runner's punch does nothing to another runner", not lands(runa, hugo))
    runa.command("team join hunters Hugo")
    time.sleep(1)


def crash(runa, hugo):
    """The round server dies without a word."""
    game = os.environ["LANE"] + "/game"
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.readlink(f"/proc/{pid}/cwd") == game:
                os.kill(int(pid), 9)
        except OSError:
            pass
    time.sleep(1)
    runa.leave()
    hugo.leave()
    time.sleep(8)
    runa = Bot("Runa", lobby, ids)
    hugo = Bot("Hugo", lobby, ids)
    return runa, hugo


def reboot(runa, hugo):
    """The machine stops without a word and starts again: nothing runs any more and what was in memory is gone."""
    lane = os.environ["LANE"]
    ours = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            line = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")[:-1]
            if os.readlink(f"/proc/{pid}/cwd").startswith(lane + "/") or line[1:] == [f"{lane}/launcher.toml".encode()]:
                ours[int(pid)] = line
        except OSError:
            pass
    launcher = next(line for line in ours.values() if line[1:] == [f"{lane}/launcher.toml".encode()])
    for pid in ours:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
    time.sleep(1)
    memory = re.search(r'^world_dir = "(.+)"', open(f"{lane}/launcher.toml").read(), re.M)[1]
    shutil.rmtree(memory)
    runa.leave()
    hugo.leave()
    again = subprocess.Popen(launcher, stdout=open(f"{lane}/launcher.log", "a"), stderr=subprocess.STDOUT)
    atexit.register(lambda: (again.send_signal(signal.SIGTERM), again.wait()))
    time.sleep(10)
    return Bot("Runa", lobby, ids), Bot("Hugo", lobby, ids)


def back(runa, hugo, port=None):
    check("both go back to the lobby", wait(lambda: runa.port == hugo.port == lobby and runa.loaded and hugo.loaded, 45), (runa.port, hugo.port))
    time.sleep(12)
    check("nobody is sent to the round again", runa.port == hugo.port == lobby, (runa.transfers, hugo.transfers))


runa = Bot("Runa", lobby, ids)
time.sleep(0.5)
hugo = Bot("Hugo", lobby, ids)
wait(lambda: runa.loaded and hugo.loaded, 20)

if "presets" in wanted:
    def lives():
        runa.click(46)
        return re.findall(r"Runner lives: (\d+)", menu_text(runa))[-1]

    def said(part):
        return wait(lambda: runa.heard("chat", part, since), 3)

    wait(lambda: "The world is ready" in runa.bar, 60)
    hugo.command("manhunt save Mine")
    runa.use(8)
    time.sleep(1)
    before = int(lives())
    since = time.time()
    runa.click(52)
    check("there is a presets page", "Save the settings now" in menu_text(runa), menu_text(runa)[:300])
    check("a player without the permission saves nothing", "Mine" not in menu_text(runa), menu_text(runa)[:300])
    runa.click(42)
    check("the button saves a preset", said("Saved the settings as") and "Preset 1" in menu_text(runa), runa.events[-2:])
    lives()
    runa.click(10)
    runa.click(10)
    check("the lives are changed after it", int(lives()) == before + 2, lives())
    runa.close_menu()
    runa.command("manhunt save With friends <3")
    check("the command saves one with a name", said("With friends <3"), runa.events[-2:])
    runa.use(8)
    time.sleep(1)
    runa.click(52)
    check("both are on the page", "Preset 1" in menu_text(runa) and "With friends <3" in menu_text(runa), menu_text(runa)[:600])
    runa.click(0)
    check("a click loads the first", said("Loaded") and int(lives()) == before, lives())
    runa.click(52)
    runa.click(1)
    check("and the second", int(lives()) == before + 2, lives())
    runa.click(52)
    since = time.time()
    runa.click(0, 1)
    check("a right click alone does nothing", not runa.heard("chat", "Preset 1", since), runa.events[-2:])
    runa.click(0, 1, True)
    check("shift and right click deletes", said("Deleted"), runa.events[-2:])
    runa.click(38)
    check("the defaults come back", said("default settings") and lives() == "3", lives())
    runa.close_menu()
    since = time.time()
    runa.command("manhunt load with FRIENDS <3")
    check("the command loads it, in any capitals", said("Loaded"), runa.events[-2:])
    since = time.time()
    runa.command("manhunt load nothing")
    check("an unknown name says so", said("There is no preset"), runa.events[-2:])

if "dragon" in wanted:
    start_round(runa, hugo, 3)
    held = compass(runa)
    check("the hunter has a compass to the runner", "lodestone_tracker" in held and "Tracking Runa" in held, held[:400])
    check("only one", held.count("lodestone_tracker") == 1, held.count("lodestone_tracker"))
    check("its target isn't a real lodestone", "tracked: 0b" in held, held[:400])
    left = [int(v) for v in runa.pos]
    runa.command("execute in minecraft:the_nether run tp @s 100 100 100")
    wait(lambda: runa.dimension and "nether" in runa.dimension, 10)
    time.sleep(2)
    held = compass(runa)
    check("after a portal it points to where the runner left", "[I; %d, " % left[0] in held and '"minecraft:overworld"' in held, (left, held[:500]))
    since = time.time()
    runa.command("kill @s")
    check("a death costs a life", wait(lambda: runa.heard("chat", "Runa has 2 lives left", since), 5), runa.events[-4:])
    runa.respawn()
    time.sleep(2)
    since = time.time()
    hugo.command("kill @s")
    runa.command("kill Hugo")
    wait(lambda: hugo.heard("died", "", since), 5)
    hugo.respawn()
    time.sleep(3)
    held = compass(runa)
    check("a hunter has one compass after respawning", held.count("lodestone_tracker") == 1, held[:300])
    runa.command("execute in minecraft:the_end run tp @s 100 49 0")
    wait(lambda: runa.dimension and "end" in runa.dimension, 10)
    time.sleep(4)
    since = time.time()
    # With nobody to blame, which is the harder case: there is no advancement then.
    ask(runa, "kill @e[type=minecraft:ender_dragon]")
    check("killing the dragon wins it for the runners", wait(lambda: runa.heard("chat", "the dragon is dead", since), 25), runa.events[-5:])
    check("the runner sees the result", wait(lambda: runa.heard("title", "You win!", since), 5), runa.events[-5:])
    check("the hunter too", wait(lambda: hugo.heard("title", "You lose", since), 5), hugo.events[-5:])
    back(runa, hugo)

if "lives" in wanted:
    start_round(runa, hugo, 1)
    runa, hugo = crash(runa, hugo)
    check("after a crash the lobby sends them back in", wait(lambda: runa.port == hugo.port == lobby + 1 and runa.loaded and hugo.loaded, 40), (runa.port, hugo.port))
    time.sleep(2)
    check("they are still on the ground", runa.pos[1] < 245 and hugo.pos[1] < 245, (runa.pos, hugo.pos))
    check("the names have their colors again", runa.sees("Hugo") == "red Hunter" and hugo.sees("Runa") == "red Runner", (runa.sees("Hugo"), hugo.sees("Runa")))
    check("the board still has the runner", any("Runa: 1 life" in b for b in runa.board), runa.board[-4:])
    since = time.time()
    runa.command("kill @s")
    check("the last life ends it", wait(lambda: hugo.heard("chat", "no runners left", since), 5), hugo.events[-5:])
    check("the hunter wins", wait(lambda: hugo.heard("title", "You win!", since), 5), hugo.events[-5:])
    runa.respawn()
    back(runa, hugo)

if "reboot" in wanted:
    spare = os.environ["LANE"] + "/game/spare"
    start_round(runa, hugo, 3)
    runa.command("kill @s")
    time.sleep(1)
    runa.respawn()
    time.sleep(2)
    runa.command("give Hugo minecraft:diamond 7")
    x, z = int(hugo.pos[0] // 1), int(hugo.pos[2] // 1)
    runa.command(f"execute in minecraft:overworld run setblock {x} 200 {z} minecraft:gold_block")
    built = time.time()
    check("the world is copied to the disk", wait(lambda: os.path.exists(spare + "/rescue") and not os.path.exists(spare + "/next") and os.stat(spare + "/rescue").st_ctime > built + 2, 90))
    runa, hugo = reboot(runa, hugo)
    check("after a restart of the machine the lobby sends them back in", wait(lambda: runa.port == hugo.port == lobby + 1 and runa.loaded and hugo.loaded, 60), (runa.port, hugo.port))
    time.sleep(2)
    check("they are still on the ground", runa.pos[1] < 245 and hugo.pos[1] < 245, (runa.pos, hugo.pos))
    check("what they built is there", "conditional.pass" in ask(runa, f"execute in minecraft:overworld if block {x} 200 {z} minecraft:gold_block"))
    check("so is what they had", "conditional.pass" in ask(runa, "execute if items entity Hugo hotbar.* minecraft:diamond[count=7]"))
    check("the board still has the lives that are left", any("Runa: 2 lives" in b for b in runa.board), runa.board[-4:])
    since = time.time()
    runa.command("manhunt stop")
    check("an admin can stop the round", wait(lambda: hugo.heard("chat", "was stopped", since), 5), hugo.events[-3:])
    back(runa, hugo)
    check("the copy goes with the round", not os.path.exists(spare))

if "events" in wanted:
    start_round(runa, hugo, 3, True)
    punches(runa, hugo, False)
    since = time.time()
    runa.command("taunt")
    check("a taunt is heard by the other", wait(lambda: hugo.heard("chat", "Runa is taunting", since), 4), hugo.events[-3:])
    since = time.time()
    runa.command("taunt")
    time.sleep(1)
    check("not twice in a row", not hugo.heard("chat", "Runa is taunting", since), hugo.events[-3:])
    time.sleep(100)
    seen = [str(w) for t, k, w in hugo.events if k == "chat" and any(x in str(w) for x in ("supply drop", "Everyone is fast", "jammed", "glow"))]
    print("      events:", seen)
    check("there were events", len(seen) >= 3, seen)
    since = time.time()
    runa.command("manhunt stop")
    check("an admin can stop the round", wait(lambda: hugo.heard("chat", "was stopped", since), 5), hugo.events[-3:])
    runa.command("kill Hugo")
    check("the hunter is dead when the round ends", wait(lambda: hugo.heard("died", "", since), 3), hugo.events[-3:])
    back(runa, hugo)

if "switch" in wanted:
    # Two runners and no hunter, till one of them dies.
    check("there is a world", wait(lambda: "The world is ready" in runa.bar, 60), runa.bar)
    runa.use(8)
    time.sleep(1)
    runa.click(46)
    runa.click(12, 1, True)
    runa.click(12)
    for _ in range(4):
        runa.click(10, 1, True)
    runa.click(47)
    runa.click(31)
    runa.click(45)
    runa.click(0)
    runa.click(1)
    check("both are runners", wait(lambda: "Runa: Runner" in menu_text(runa) and "Hugo: Runner" in menu_text(runa), 3), menu_text(runa)[:300])
    runa.click(50)
    runa.click(20)
    runa.click(20)
    check("both go to the round server", wait(lambda: runa.port == hugo.port == lobby + 1 and runa.loaded and hugo.loaded, 40), (runa.port, hugo.port, runa.events[-3:]))
    check("both go down", wait(lambda: 0 < runa.pos[1] < 245 and 0 < hugo.pos[1] < 245, 30), (runa.pos, hugo.pos))
    time.sleep(3)
    names = [runa.sees("Runa"), runa.sees("Hugo"), hugo.sees("Runa"), hugo.sees("Hugo")]
    check("two runners see each other in green", names == ["green Runner"] * 4, names)
    since = time.time()
    runa.command("kill @s")
    check("who is out joins the hunters", wait(lambda: hugo.heard("chat", "joins the hunters", since), 5), hugo.events[-5:])
    runa.respawn()
    time.sleep(3)
    names = [runa.sees("Runa"), runa.sees("Hugo"), hugo.sees("Runa"), hugo.sees("Hugo")]
    check("and the two are enemies now", names == ["green Hunter", "red Runner", "red Hunter", "green Runner"], names)
    runa.command("manhunt stop")
    back(runa, hugo)

if "pvp" in wanted:
    start_round(runa, hugo, 3, pvp=True)
    punches(runa, hugo, True)
    runa, hugo = crash(runa, hugo)
    check("after a crash the lobby sends them back in", wait(lambda: runa.port == hugo.port == lobby + 1 and runa.loaded and hugo.loaded, 40), (runa.port, hugo.port))
    time.sleep(4)
    check("on the teams they had", "Hugo" in ask(runa, "team list hunters") and "Runa" in ask(runa, "team list runners"), ask(runa, "team list hunters"))
    punches(runa, hugo, True)
    runa.command("manhunt stop")
    back(runa, hugo)

if "pause" in wanted:
    start_round(runa, hugo, 3)
    number = lambda line: int((re.findall(r"-?\d+", ask(runa, line)) or ["-1"])[-1])
    clock = lambda: number("time query gametime")
    def paused_menu(word):
        runa.command("manhunt " + word)
        time.sleep(1.5)
    runa.command("gamemode survival @s")
    since = time.time()
    hugo.command("manhunt pause")
    time.sleep(1.5)
    check("a player without the permission can't pause", not runa.heard("chat", "The round is paused", since), runa.events[-3:])
    paused_menu("pause")
    check("the runner hears of the pause", runa.heard("chat", "The round is paused", since), runa.events[-5:])
    check("the hunter too", hugo.heard("chat", "The round is paused", since), hugo.events[-5:])
    time.sleep(2)
    check("the bar says so", "Paused" in runa.boss, runa.boss)
    check("the game is frozen", "frozen" in ask(runa, "tick query").lower(), ask(runa, "tick query"))
    left = list(runa.pos)
    runa.command("tp @s ~20 ~ ~")
    time.sleep(2)
    check("who moves comes back", abs(runa.pos[0] - left[0]) < 1.6 and abs(runa.pos[2] - left[2]) < 1.6, (left, runa.pos))
    check("nobody can be hurt", "resistance" in ask(runa, "data get entity Runa active_effects"), ask(runa, "data get entity Runa active_effects"))
    runa.command("summon minecraft:pig ~ ~ ~1 {Tags:[pause],NoAI:1b}")
    time.sleep(1)
    before = ask(runa, "data get entity @e[tag=pause,limit=1] Health")
    runa.send("attack", varint(runa.newest))
    time.sleep(1)
    after = ask(runa, "data get entity @e[tag=pause,limit=1] Health")
    check("nor can an animal", before == after and "10.0" in after, (before, after))
    runa, hugo = crash(runa, hugo)
    check("after a crash the lobby sends them back in", wait(lambda: runa.port == hugo.port == lobby + 1 and runa.loaded and hugo.loaded, 40), (runa.port, hugo.port))
    time.sleep(5)
    check("the round is still paused", "Paused" in runa.boss and "frozen" in ask(runa, "tick query").lower(), (runa.boss, ask(runa, "tick query")))
    since = time.time()
    paused_menu("resume")
    check("it counts down first", "Going on in" in runa.boss, runa.boss)
    check("then it goes on", wait(lambda: runa.heard("chat", "Go!", since), 8), runa.events[-5:])
    time.sleep(3)
    check("the clock of the hunt runs", "The hunt" in runa.boss, runa.boss)
    check("the game isn't frozen", "frozen" not in ask(runa, "tick query").lower(), ask(runa, "tick query"))
    left = list(runa.pos)
    runa.command("tp @s ~20 ~ ~")
    time.sleep(2)
    check("and everyone can move", abs(runa.pos[0] - left[0]) > 15, (left, runa.pos))
    # Back on the ground, as the server kicks who hangs in the air.
    runa.command("tp @s ~-20 ~ ~")
    time.sleep(1)
    paused_menu("pause")
    time.sleep(2)
    runa.command("manhunt stop")
    back(runa, hugo)
    check("a paused round can be stopped, and the next world is found", wait(lambda: "The world is ready" in runa.bar, 60), runa.bar)

if "supply" in wanted:
    start_round(runa, hugo, 3, True, off=(21, 23, 25))
    since = time.time()
    landed = lambda: [str(w) for t, k, w in hugo.events if k == "chat" and t >= since and "supply drop landed at" in str(w)]
    check("a supply drop lands", wait(landed, 45), hugo.events[-3:])
    spot = " ".join(re.findall(r"-?\d+", landed()[0].split("landed at")[1])[:3])
    found = ask(runa, f"data get block {spot}")
    check("with loot at that place", "LootTable" in found and "simple_dungeon" in found, found[:300])
    print("      crate:", found[:600])
    runa.command("manhunt stop")
    back(runa, hugo)

if "jam" in wanted:
    start_round(runa, hugo, 3, True, off=(19, 21, 25))
    since = time.time()
    check("the compass is jammed", wait(lambda: hugo.heard("chat", "jammed for 30 seconds", since), 45), hugo.events[-3:])
    time.sleep(1.5)
    held = compass(runa)
    check("it has no target then", "Tracking Runa" not in held and "minecraft:compass" in held, held[:500])
    print("      compass:", held[:500])
    runa.command("manhunt stop")
    back(runa, hugo)

if "store" in wanted:
    wait(lambda: "The world is ready" in runa.bar, 60)
    runa.use(8)
    time.sleep(1)
    runa.click(47)
    check("the Section Store switch is there, and off", "Section Store world: off" in menu_text(runa), menu_text(runa)[-400:])
    runa.click(33)
    check("it switches on", wait(lambda: "Section Store world: on" in menu_text(runa), 3), menu_text(runa)[-400:])
    runa.close_menu()
    check("that finds a new world", wait(lambda: "Looking for" in runa.bar, 15), runa.bar)
    check("which is ready", wait(lambda: "The world is ready" in runa.bar, 60), runa.bar)
    time.sleep(5)
    check("and doesn't get generated", "pregenerated" not in runa.bar, runa.bar)
    start_round(runa, hugo, 3, pregen=True)
    # Far away, so it has to generate and store new land while they play.
    runa.command("gamemode spectator Runa")
    runa.command("execute in minecraft:overworld run tp Runa 700 200 700")
    time.sleep(20)
    since = time.time()
    check("the round goes on", "commands.time" in ask(runa, "time query gametime"), runa.events[-1])
    check("without a delay", time.time() - since < 2, time.time() - since)
    runa.command("manhunt stop")
    back(runa, hugo)

if "pregen" in wanted or "early" in wanted:
    def percent():
        far = re.search(r"(\d+)% pregenerated", runa.bar)
        return int(far[1]) if far else 100 if "ready and pregenerated" in runa.bar else -1

    check("the lobby shows how far it is", wait(lambda: percent() >= 1, 60), runa.bar)
    if "pregen" in wanted:
        check("all of it gets done", wait(lambda: percent() == 100, 240), runa.bar)
    first = percent()
    start_round(runa, hugo, 3, pregen=True)
    said = ask(runa, "pregen progress")
    print("      at the start:", first, "in the round:", said[:300])
    if "early" in wanted:
        check("it waits during the round", "paused" in said.lower(), said)
    runa.command("manhunt stop")
    back(runa, hugo)
    check("and it starts over for the next world", wait(lambda: 0 <= percent() < 100, 60), runa.bar)

if "lava" in wanted:
    start_round(runa, hugo, 3, lava=True)
    check("the hunter stands on a floor above the lava", abs(hugo.pos[1] - 202) < 1.5, hugo.pos)
    runa.command("kill Runa")
    wait(lambda: any(k == "died" for _, k, _ in runa.events), 5)
    runa.respawn()
    runa.events.clear()
    time.sleep(3)
    dry_feet(runa)
    runa.command("manhunt stop")
    back(runa, hugo)

if "luck" in wanted or "noluck" in wanted:
    on = "luck" in wanted
    start_round(runa, hugo, 3, luck=on)
    runa.command("execute at Runa run summon minecraft:blaze ~ ~3 ~ {NoAI:1b,PersistenceRequired:1b,Invulnerable:1b}")
    runa.command("setblock 0 300 0 minecraft:barrel")

    def rate(source, item, times, who="Runa"):
        """How often `source` gives the item."""
        since = time.time()
        for _ in range(times):
            runa.command(f"execute as {who} at Runa run loot replace block 0 300 0 container.0 {source}")
            time.sleep(0.012)
        time.sleep(2)
        got = [str(w) for t, k, w in runa.events if k == "chat" and t >= since and "commands.drop" in str(w)]
        if len(got) < times:
            print("      answers:", len(got), "of", times, got[:2], runa.events[-1])
        return sum(item in g for g in got) / max(1, len(got))

    print("      sample:", ask(runa, "loot replace block 0 300 0 container.0 loot minecraft:gameplay/piglin_bartering")[:200])
    pearls = rate("loot minecraft:gameplay/piglin_bartering", "ender_pearl", 1500)
    blaze = "kill @e[type=minecraft:blaze,limit=1]"
    rods, theirs = rate(blaze, "blaze_rod", 1000), rate(blaze, "blaze_rod", 1000, "Hugo")
    runa.command("execute at Runa run summon minecraft:enderman ~ ~3 ~ {NoAI:1b,PersistenceRequired:1b,Invulnerable:1b}")
    time.sleep(1)
    man = "kill @e[type=minecraft:enderman,limit=1]"
    mine, others = rate(man, "ender_pearl", 1000), rate(man, "ender_pearl", 1000, "Hugo")
    print(f"      from endermen: a runner {mine:.3f}, a hunter {others:.3f}")
    check("a runner's endermen drop pearls as often as they should", abs(mine - (0.6918 if on else 0.5)) < 0.06, mine)
    check("and a hunter's as in vanilla", abs(others - 0.5) < 0.064, others)
    print(f"      pearls {pearls:.3f}, a runner's rods {rods:.3f}, a hunter's {theirs:.3f}")
    # Four standard deviations either way.
    check("pearls are as likely as they should be", abs(pearls - (0.1609 if on else 0.0213)) < (0.038 if on else 0.015), pearls)
    check("rods for a runner too", abs(rods - (0.6918 if on else 0.5)) < 0.06, rods)
    check("and a hunter has ordinary luck", abs(theirs - 0.5) < 0.064, theirs)

print(f"{failed} failed")
sys.exit(1 if failed else 0)
