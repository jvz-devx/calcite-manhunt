# Manhunt for Calcite

Minecraft Manhunt on [Calcite](https://github.com/ellipog/calcite), for Minecraft Java 26.4.1. Runners
have to kill the ender dragon. Hunters have to stop them, with a compass that points at the runners.
Players join with a normal client.

- A lobby where everything is an item in your hotbar: role preference, info, a red or green ready
  block, and the settings for admins.
- Every round has a new world. Its seed is checked first: there is land at the start, and the
  structures you require are close enough and inside the border.
- The world is generated up to its borders while everyone is in the lobby. You can start before that's done.
- Runners get a head start while the hunters wait on a glass platform in the sky.
- The compass points at the runner, or in another dimension at the place where they left yours. Click to
  switch runner.
- The menu sets lives, a time limit, random events (supply drops, speed, jammed compasses, glowing runners),
  whether a dead runner joins the hunters, and whether hunters can hurt each other. Save your favourites as presets.
- Dream Luck, off by default, gives the drop rates [counted in Dream's 2020 speedruns](https://en.wikipedia.org/wiki/Dream_(YouTuber)#Speedrun_cheating_scandal):
  ender pearls from 16% of piglin trades instead of 2%, and a rod from 69% of the blazes a runner kills instead
  of 50%. Runners also get a pearl from 69% of endermen, though that one wasn't part of Dream's numbers.
- Everyone's name says Runner or Hunter, in green for your own side and red for the other.
- An admin can pause a round and let it go on. Nobody can move or be hurt meanwhile, and every clock stands still.
- Click the horn to taunt. With the Simple Voice Chat plugin, everyone hears you for a few seconds.
- With that plugin, hunters and runners each hear their own side everywhere, a voice carries 32 blocks to the
  others, and only spectators hear spectators. Each of these has its own setting. Without the plugin the menu
  leaves them out and the horn is only a horn.

## How it works

There are two servers. The lobby always runs. The round server plays one round, and its world is then
deleted. Players are moved between them and only need the lobby's address. A launcher starts both, looks for
seeds and passes settings along.

It takes two servers because Calcite's extra worlds have no dragon fight or working Nether portals.

## Set up

You need Linux on x86-64 and [Calx](https://github.com/ellipog/calcite/blob/main/docs/plugins/first-plugin.md)
from 24 December 2026 or later on your `PATH`. The setup script builds Calcite from source, at the commit these
rounds were tested on. If you use another one, take 24 December 2026 or later: the one of 22 December needed two
to three times as long for a tick with players far apart.

```sh
scripts/setup.sh      # builds Calcite in .deps, which takes a few minutes
scripts/package.sh    # builds dist/manhunt.calcite and dist/manhunt-launcher
cp launcher.example.toml launcher.toml    # then fill it in
```

Calcite needs you to accept [Minecraft's EULA](https://aka.ms/MinecraftEULA). If you do, put `eula=true` in
`eula.txt` in both `lobby/` and `game/` under your `root`. Then start it:

```sh
dist/manhunt-launcher launcher.toml
```

If the round server can't keep up once players spread out, lower `simulation_distance` and `view_distance` in
`launcher.toml` first. On 6 and 12, twelve bots far apart took 39 ms of the 50 ms a tick has, on 8 virtual cores of
a Ryzen 9 7950X. They didn't fight or build, so real players cost more.

If the game stops for seconds at a time while the processor has little to do, the server is waiting for the
disk, which is common on a VPS. Set `world_dir = "/dev/shm/manhunt"` in `launcher.toml` to keep the round's world
and the server program in memory. A world takes 1 to 2 GB there, and as much on the disk: during a round, the
launcher copies what changed to `game/spare/` every minute. If the machine restarts in mid-round, the launcher puts
that copy back and the round goes on from at most about a minute earlier, so let the launcher start with the machine.
To update Calcite under a running round, put the new program in `world_dir` too before you send `SIGUSR2`.

Open both ports to your players. Stop with Ctrl+C or `SIGTERM`, which saves both servers. If a round was under
way, it goes on at the next start.

Files in `overlay/lobby/` and `overlay/game/` under your `root` are copied over the servers' own at each start.
Use them for `ops.json` and other plugins' configs. The launcher writes `server.properties` itself.

If you set `require-trusted-plugins=true` in `calcite.properties`, give `manhunt` the grant `providers` in
`plugins/capabilities.toml`, or Dream Luck can't load.

### Voice chat, LSS and Section Store

All three are optional. List them under `plugins` in `launcher.toml` and both servers run them.

Taunts by voice need [calcite-voicechat](https://github.com/jvz-devx/calcite-voicechat). Give each server a voice port of its own in
`overlay/<server>/plugins/voicechat/config.toml`, for example 24454 and 24455, and open both for UDP. The grants
these plugins need go in `overlay/<server>/plugins/capabilities.toml`.

With [Section Store](https://github.com/jvz-devx/calcite-section-store) in the list, the World page gets a switch to keep the round's world in Section Store
instead of region files. It needs `grant = ["providers", "dynamic_worlds"]`. The launcher
doesn't pregenerate such a world, because the store is too slow for that. I'd leave it off for now: with 8 players
on an older Calcite the server fell seconds behind and then stopped. I haven't tried it on this one.

[LSS](https://github.com/jvz-devx/calcite-lss) sends distant terrain to players with Voxy. It keeps a map of the
world, so list its database under `wipe` or players see the previous round's land. After pregenerating a world, the
launcher has LSS store all of it, and the lobby shows the progress. LSS needs `"console"` in its grant for that. The
World page has a switch for it.

LSS also shows players with Voxy where others are, up to 2048 blocks away, which gives the runners away. Turn that
off with `far_players_mode = "off"` in `overlay/<server>/plugins/lss/config.toml`, for both servers.

## Play

| Slot | Item | Does |
| --- | --- | --- |
| 1 | Compass | Say what you want to be |
| 5 | Book | The next round's rules and players |
| 8 | Red or green block | Not ready or ready |
| 9 | Command block | The settings, for players with `manhunt.admin` (operators by default) |

Save the settings as a preset on the Presets page, or with a name of your own: `/manhunt save <name>`. `/manhunt load
<name>` and `/manhunt delete <name>` work too. Presets hold everything except who runs, and survive restarts.

`/manhunt` also opens the settings. `/taunt` does the same as the horn. During a round, for players with `manhunt.admin`:

- `/manhunt pause` freezes the round. It stays paused if the server restarts.
- `/manhunt resume` lets it go on after a countdown of 5 seconds.
- `/manhunt stop` ends it.

## Test

```sh
calx test tests/rules_test.calx
calx test tests/spare_test.calx
python3 tests/round_test.py .deps/calcite 25565
```

The last plays rounds with two bots against a running launcher in offline mode, where `Runa` is an operator on
both servers.

## License

MIT
